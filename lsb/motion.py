"""Reconoce recorridos completos y compara 16 pasos con los guardados en MySQL."""
import numpy as np
from . import MOTION


def segments(frames):
    current = []
    for frame in frames:
        if len(frame.hands) != 1:
            if current:
                yield current
                current = []
            continue
        points = frame.hands[0] / [1, frame.aspect, 1]
        size = np.linalg.norm(points[9]-points[0])
        if size < 0.035:
            continue
        if current:
            last, other, _ = current[-1]
            if frame.time-last.time < 45:
                continue
            if (frame.sides != last.sides or frame.time-last.time > 300 or
                    np.linalg.norm(points[0, :2]-other[0, :2]) > 1.3*size):
                yield current
                current = []
        current.append((frame, points, size))
    if current:
        yield current


def postures(shapes):
    joints = shapes.reshape(-1, 21, 3)
    distance = np.linalg.norm(joints[:, :, :2], axis=2)
    def extended(tip):
        return (distance[:, tip] > 1.2) & (distance[:, tip] > distance[:, tip-2]+0.12)
    index, middle, ring, pinky = map(extended, (8, 12, 16, 20))
    thumb_up = (distance[:, 4] > 1.21) & (-joints[:, 4, 1] > 1.04)
    thumb_out = abs(joints[:, 4, 0] - joints[:, 9, 0]) > 0.65
    pointing = index & ~middle & ~ring & ~pinky
    fist = ~index & ~middle & ~ring & ~pinky
    return {'LL': pointing & thumb_out, 'Z': pointing & ~thumb_out,
            'J': pinky & ~index & ~middle & ~ring, 'Ñ': fist & ~thumb_up, '10': fist & thumb_up}


def follows(label, path, size=1):
    x, y = path[0]
    u, v = path[-1]
    dx, dy = abs(u-x), v-y
    if label == 'LL' and dx < 0.55*size:
        return False
    if label == 'Z' and (dy < 0.5*size or dx < 0.35*size):
        return False
    steps = np.linalg.norm(np.diff(path, axis=0), axis=1)
    length = steps.sum()
    if steps.max() > min(1.35, length*0.42):
        return False
    width, height = abs(path-path[0]).max(axis=0)
    if label == 'LL':
        return height < 0.48*dx and length < 1.45*dx
    if label == 'J':
        bottom = path[:, 1].argmax()
        a, b = path[bottom]
        bend = path[np.argmax(path[:, 1]-y >= 0.8*(b-y))]
        return (b-y > 0.48*size and dx > 0.28*size and bottom > 1 and
                (b-v > 0.12*size or abs(u-a) > 0.24*size or abs(u-bend[0]) > dx*0.55) and
                abs(path[bottom//2, 0]-x) < dx*0.6 and length < 2.6*(dx+b-y))
    if label == 'Z':
        direction = np.sign(u-x)
        for i in range(2, len(path)-4):
            a, b = path[i]
            if (a-x)*direction < 0.45*size or abs(b-y) > 0.35*dy:
                continue
            for c, d in path[i+2:-2]:
                if ((a-c)*direction > 0.36*size and (u-c)*direction > 0.45*size and
                        abs(v-d) < 0.35*dy and d-b > dy*0.5):
                    return True
        return False
    turn = abs(path[:, 0]-x).argmax()
    minimum = (0.26 if label == '10' else 0.34)*size
    return (2 <= turn <= len(path)-3 and width >= minimum and
            abs(path[turn, 0]-u) >= max(minimum*0.72, width*0.55) and
            height < max(0.18, width*0.75) and length < 3.8*width)


def resample(path, shapes):
    lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    grid = np.linspace(0, lengths[-1], 16)
    xy = [np.interp(grid, lengths, values-values[0]) for values in path.T]
    nearest = abs(lengths[:, None]-grid).argmin(axis=0)
    return np.column_stack([*xy, shapes[nearest]]).round(4)


def similarity(trace, example):
    a, b = trace[:, :2], example[:, :2]
    def extent(points):
        return max(0.1, np.linalg.norm(points, axis=1).max())
    a, b = a/extent(a), b/extent(b)
    direct = ((a-b)**2).sum(1).mean()
    mirror = ((a-b*[-1, 1])**2).sum(1).mean()
    shape = ((trace[:, 2:]-example[:, 2:])**2).mean()
    return float(np.exp(-2.5*min(direct, mirror)-5*shape))


def recognize(frames, classes, target=None, vote=None):
    recordings = {c['label']: c.get('motions', []) for c in classes}
    candidates = []
    for segment in segments(frames):
        if len(segment) < 6:
            continue
        times = np.array([f.time for f, _, _ in segment])
        shapes = np.stack([f.features[1:64] for f, _, _ in segment])
        poses = postures(shapes)
        scale = np.median([s for _, _, s in segment])
        for label in [target] if target else MOTION:
            valid = poses[label]
            if valid.sum() < 4:
                continue
            raw = np.array([p[MOTION[label], :2] for _, p, _ in segment])/scale
            smooth = np.pad(raw, ((1, 1), (0, 0)), mode='edge')
            path = (smooth[:-2]+2*raw+smooth[2:])/4
            examples = recordings.get(label, [])
            agrees = vote and vote['label'] == label and vote['score'] >= 0.55
            flexible = bool(examples or agrees)
            hits = np.r_[0, valid.cumsum()]
            # Examinar primero ventanas largas y omitir las que no mejoran el resultado.
            best = None
            for n in range(len(segment), 5, -1):
                support = (hits[n:]-hits[:-n])/n
                duration = times[n-1:]-times[:len(support)]
                quality = support*np.minimum(1, duration/650)
                eligible = (valid[n-1:] & valid[:len(support)] & (duration >= 320) &
                            (support >= (0.6 if flexible else 0.75)))
                for i in np.flatnonzero(eligible):
                    if best and quality[i] <= best[0]:
                        continue
                    section = path[i:i+n]
                    if not follows(label, section, 0.8 if flexible else 1):
                        continue
                    trace = resample(section, shapes[i:i+n])
                    if abs(trace).max() > 12:
                        continue
                    fit = max((similarity(trace, np.asarray(e)) for e in examples), default=0)
                    if fit >= 0.65:
                        score, source = (support[i]+2*fit)/3, 'personalMotion'
                    elif agrees:
                        score, source = (quality[i]+vote['score'])/2, 'motion'
                    elif support[i] >= 0.75 and (not flexible or follows(label, section)):
                        score, source = 0.8*quality[i], 'motion'
                    else:
                        continue
                    best = (quality[i], dict(label=label, score=float(score), source=source, trace=trace.tolist()))
                if best and best[0] == 1:
                    break
            if best:
                candidates.append(best[1])
    return max(candidates, key=lambda c: c['score'], default=None)
