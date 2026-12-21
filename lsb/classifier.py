"""Normalización, vecinos cercanos y entrenamiento de la red personal."""
import numpy as np

from . import STATIC


def normalize(hands, sides, aspect):
    """Conserva los 131 valores de los ejemplos históricos, también con dos manos."""
    features = np.zeros(131)
    ordered = sorted(zip(sides, hands), key=lambda pair: (pair[0], pair[1][0, 0]))
    scales = []
    for index, (side, points) in enumerate(ordered):
        centered = (points - points[0]) / [1, aspect, 1]
        scale = max(0.01, np.linalg.norm(centered[9]))
        scales.append(scale)
        if len(hands) == 1 and side == "Left":
            centered[:, 0] *= -1
        start = 64 * index
        features[start] = 1
        features[start+1:start+64] = (centered / scale).ravel()
    if len(ordered) == 2:
        delta = ordered[1][1][0] - ordered[0][1][0]
        features[128:130] = delta[:2] / [1, aspect] / np.mean(scales)
        features[130] = np.log(scales[1] / scales[0])
    return features.clip(-5, 5)


def softmax(values):
    exp = np.exp(values - values.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def weights(model):
    return (np.asarray(model['pesos_entrada']).reshape(32, 131),
            np.asarray(model['sesgos_ocultos'], dtype=float),
            np.asarray(model['pesos_salida']).reshape(-1, 32),
            np.asarray(model['sesgos_salida'], dtype=float))


def train(classes, previous=None):
    """MLP con lotes balanceados. Reutiliza las salidas por nombre de seña."""
    rows = [item for item in classes if item['label'] in STATIC]
    if len(rows) < 2 or any(len(item['samples']) < 20 for item in rows):
        raise ValueError("Graba al menos 20 ejemplos de cada postura fija y dos posturas distintas.")
    labels = [entry['label'] for entry in rows]
    data = [np.asarray(entry['samples']) for entry in rows]
    rng = np.random.default_rng(42)
    w = rng.normal(0, 1/np.sqrt(131), (32, 131))
    b = np.zeros(32)
    v = rng.normal(0, 1/np.sqrt(32), (len(labels), 32))
    c = np.zeros(len(labels))
    if previous:
        w, b, old_v, old_c = weights(previous)
        for i, label in enumerate(labels):
            if label in previous['etiquetas']:
                old = previous['etiquetas'].index(label)
                v[i], c[i] = old_v[old], old_c[old]
    size = min(70, max(map(len, data)))
    targets = np.repeat(np.eye(len(rows)), size, axis=0)
    for epoch in range(60):
        inputs = np.vstack([samples[rng.integers(len(samples), size=size)] for samples in data])
        indices = rng.permutation(len(inputs))
        for start in range(0, len(inputs), 16):
            batch = indices[start:start+16]
            x = inputs[batch]
            hidden = np.tanh(x @ w.T + b)
            error = (softmax(hidden @ v.T + c) - targets[batch]) / len(batch)
            gradient = (error @ v) * (1 - hidden**2)
            rate = 0.22 / (1 + epoch/35)
            v -= rate * error.T @ hidden
            c -= rate * error.sum(axis=0)
            w -= rate * gradient.T @ x
            b -= rate * gradient.sum(axis=0)
    return dict(etiquetas=labels, pesos_entrada=w.ravel().tolist(), sesgos_ocultos=b.tolist(),
                pesos_salida=v.ravel().tolist(), sesgos_salida=c.tolist())


def distances(features, samples, reference=False):
    count = 2 if features[64] else 1
    a = features[:64*count].reshape(count, 64)[:, 1:].reshape(-1, 3)
    b = samples[:, :64*count].reshape(len(samples), count, 64)[:, :, 1:].reshape(len(samples), -1, 3)
    if reference:
        # Alinear la lámina con la cámara sin confundir U y H.
        x, y = b[:, :, 0], b[:, :, 1]
        dot = x @ a[:, 0] + y @ a[:, 1]
        cross = x @ a[:, 1] - y @ a[:, 0]
        angle = np.arctan2(cross, dot).clip(-0.55, 0.55)
        cos, sin = np.cos(angle), np.sin(angle)
        scale = ((dot*cos + cross*sin) / np.maximum(1e-8, (x*x+y*y).sum(1))).clip(0.87, 1.13)
        dx = a[:, 0] - scale[:, None]*(cos[:, None]*x - sin[:, None]*y)
        dy = a[:, 1] - scale[:, None]*(sin[:, None]*x + cos[:, None]*y)
        dz = a[:, 2] - b[:, :, 2]
        return np.sqrt((dx**2 + dy**2 + 0.12*dz**2).mean(1) + 0.015*angle**2)
    distance = ((a-b)**2 @ [1, 1, 0.35]).mean(1)
    if count == 2:
        distance += 0.1*((features[128:]-samples[:, 128:])**2).sum(1)
    return np.sqrt(distance)


class Classifier:
    def __init__(self, classes, model=None, reference=False):
        self.data = {row['label']: np.asarray(row['samples']) for row in classes
                     if row['label'] in STATIC and len(row['samples'])}
        self.reference = reference
        self.model = model if model and set(model['etiquetas']) <= self.data.keys() else None
        if self.model:
            self.parameters = weights(model)

    def predict(self, features):
        if features is None:
            return {}
        matches = []
        for label, samples in self.data.items():
            same = samples[samples[:, 64] == features[64]]
            if len(same):
                d = distances(features, same, self.reference)
                matches.append((float(np.sort(d)[:3].mean()), label))
        if not matches:
            return {}
        matches.sort()
        distance, label = matches[0]
        agrees = False
        if self.model:
            w, b, v, c = self.parameters
            probs = softmax(v @ np.tanh(w @ features + b) + c)
            agrees = self.model['etiquetas'][probs.argmax()] == label and probs.max() >= 0.8
        radius = 0.215 if self.reference else (0.22 if agrees else 0.17)
        if distance > radius:
            return {}
        clear = len(matches) == 1 or matches[1][0]-distance >= (0.015 if agrees else 0.04)
        score = min(1.0, 1 - 2*distance + (0.1 if agrees else 0))
        result = dict(label=label, score=score) if clear else {}
        start = int(clear)
        result['alternatives'] = [
            dict(label=name, score=float(score*np.exp((distance**2-d**2)/(2*0.17**2))))
            for d, name in matches[start:start+3]]
        return result
