"""Combina las predicciones de una sola lectura de cámara."""
from collections import defaultdict

from . import MOTION
from .classifier import Classifier
from .motion import recognize


def stable(frames, key):
    votes = defaultdict(list)
    for frame in frames:
        prediction = frame[key]
        if prediction.get('label'):
            votes[prediction['label']].append((frame['time'], prediction['score']))
    ordered = sorted(votes.items(), key=lambda pair: (len(pair[1]), sum(v for _, v in pair[1])), reverse=True)
    if not ordered:
        return None
    label, values = ordered[0]
    if len(values) < 3 or frames[-1]['time']-values[-1][0] > 800:
        return None
    if len(ordered) > 1 and len(values) < len(ordered[1][1])*1.25:
        return None
    share = len(values)/len(frames)
    score = sum(v for _, v in values)/len(values)
    if share < (0.3 if key == 'lsb' else 0.45) or (key == 'lsb' and score < 0.25):
        return None
    return dict(label=label, score=score, share=share)


def primary(saved, lsb, template):
    if saved:
        if lsb and lsb['label'] == saved['label']:
            return saved['label'], 'both'
        if (not lsb or (template and template['label'] == saved['label']) or
                (saved['share'] >= 0.6 and saved['score'] >= 0.75)):
            return saved['label'], 'saved'
    if template and not saved:
        if not lsb or lsb['label'] == template['label']:
            return template['label'], 'pretrained'
        if lsb['share'] < 0.6 or lsb['score'] < 0.55:
            if template['share'] >= 0.6 and template['score'] >= 0.65:
                return template['label'], 'pretrained'
            return None, None
    if lsb and (not saved or (lsb['share'] >= 0.6 and lsb['score'] >= 0.55)):
        return lsb['label'], 'lsb'
    return None, None


def choose(votes, frames, classes, after_digit):
    saved, lsb, template = [stable(votes, name) for name in ('saved', 'lsb', 'template')]
    movement = recognize(frames, classes, vote=lsb)
    shared = saved['label'] if saved and saved['label'] in ('0', 'O') else ('0' if after_digit else 'O')
    for prediction in [lsb, template]:
        if prediction and prediction['label'] == 'O':
            prediction['label'] = shared
    if lsb and lsb['label'] in MOTION:
        lsb = None
    label, source = primary(saved, lsb, template)
    totals, last, count = defaultdict(float), {}, defaultdict(int)
    for frame in votes:
        scores = defaultdict(float)
        for key in ('saved', 'lsb', 'template'):
            pred = frame[key]
            for option in [pred, *pred.get('alternatives', [])]:
                candidate = option.get('label')
                if not candidate or candidate in MOTION:
                    continue
                if candidate == 'O' and key != 'saved':
                    candidate = shared
                scores[candidate] = max(scores[candidate], option['score'])
        scale = max(1, sum(scores.values()))*len(votes)
        for candidate, score in scores.items():
            totals[candidate] += score/scale
            count[candidate] += 1
            last[candidate] = frame['time']
    if movement:
        label, source = movement['label'], movement['source']
        confidence = movement['score']
    else:
        confidence = totals.get(label)
    options = []
    for name in sorted(totals, key=totals.get, reverse=True):
        score = totals[name]*(1-confidence if movement else 1)
        if name != label and score >= 0.02 and count[name] >= 3 and votes[-1]['time']-last[name] <= 800:
            options.append(dict(label=name, confidence=score))
    if not label and (not options or options[0]['confidence'] < 0.1):
        return None
    if label == shared and source != 'saved':
        twin = 'O' if shared == '0' else '0'
        if not any(o['label'] == twin for o in options):
            options.insert(0, dict(label=twin, confidence=None))
    return dict(label=label, source=source, confidence=confidence, alternatives=options[:3])


def read(frames, profile, references, vision, after_digit=False):
    classes = profile['classes']
    saved = Classifier(classes, profile.get('model'))
    templates = Classifier(references, reference=True)
    votes, sequence = [], []
    for frame in frames:
        if frame.holistic is not None:
            if sequence and frame.time-sequence[-1].time > 420:
                sequence = []
            sequence.append(frame)
            while len(sequence) > 1 and frame.time-sequence[1].time <= 1000:
                sequence.pop(0)
        if votes and frame.time-votes[-1]['time'] < 145:
            continue
        votes.append(dict(time=frame.time, saved=saved.predict(frame.features),
                          template=templates.predict(frame.features),
                          lsb=vision.predict(sequence) if frame.holistic is not None else {}))
    return choose(votes, frames, classes, after_digit)
