"""Experimento independiente por persona. No utiliza MySQL ni las láminas de consulta."""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

from lsb import ROOT, STATIC
from lsb.classifier import softmax
from lsb.vision import Vision


def dataset(folder, labels, detector):
    rows = []
    missed = Counter()
    for person in sorted(p for p in folder.iterdir() if p.is_dir()):
        for category in sorted(p for p in person.iterdir() if p.is_dir()):
            label = category.name.upper()
            if label not in labels:
                continue
            for file in sorted(category.iterdir()):
                if file.suffix.lower() not in ('.jpg', '.jpeg', '.png'):
                    continue
                raw = file.read_bytes()
                frame = detector.detect(raw, 0)
                if len(frame.hands) != 1:
                    missed[label] += 1
                    continue
                img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                h, w = img.shape[:2]
                points = frame.hands[0][:, :2]*[w, h]
                border = np.ptp(points, axis=0).max()*0.2
                x, y = np.maximum(0, points.min(0)-border).astype(int)
                u, v = np.minimum([w, h], points.max(0)+border).astype(int)
                if x >= u or y >= v:
                    missed[label] += 1
                    continue
                crop = cv2.cvtColor(img[y:v, x:u], cv2.COLOR_BGR2GRAY)
                image = cv2.resize(crop, (32, 32), interpolation=cv2.INTER_AREA)
                rows.append((person.name, labels.index(label), frame.features[1:64], image))
    return rows, dict(missed)


def knn(train, y, test, classes):
    predictions = []
    for sample in test:
        nearest = np.argsort(((train-sample)**2).sum(axis=1))[:5]
        predictions.append(np.bincount(y[nearest], minlength=classes).argmax())
    return np.asarray(predictions)


def cnn(train, y, test, classes, epochs=35):
    """CNN pequeña entrenada desde cero en cada partición, con NumPy en CPU."""
    rng = np.random.default_rng(42)
    kernels = rng.normal(0, 0.28, (25, 12)).astype('f')
    bias = np.zeros(12, dtype='f')
    weights = rng.normal(0, 0.06, (7*7*12, classes)).astype('f')
    output = np.zeros(classes, dtype='f')

    def forward(images):
        x = images.astype('f')/127.5-1
        windows = np.lib.stride_tricks.sliding_window_view(x, (5, 5), axis=(1, 2))
        patches = windows[:, ::2, ::2].reshape(-1, 25)
        activation = np.maximum(0, patches @ kernels+bias)
        pooled = activation.reshape(-1, 7, 2, 7, 2, 12).mean(axis=(2, 4)).reshape(len(x), -1)
        return patches, activation, pooled, softmax(pooled @ weights+output)

    for epoch in range(epochs):
        order = rng.permutation(len(train))
        for k in range(0, len(order), 16):
            idx = order[k:k+16]
            patches, activation, pooled, prob = forward(train[idx])
            prob[np.arange(len(idx)), y[idx]] -= 1
            error = prob/len(idx)
            grad = (error @ weights.T).reshape(-1, 7, 7, 12)
            grad = grad.repeat(2, axis=1).repeat(2, axis=2).reshape(-1, 12)/4
            grad *= activation > 0
            rate = 0.045/(1+epoch/20)
            kernels -= rate * patches.T @ grad
            bias -= rate * grad.sum(0)
            weights -= rate * pooled.T @ error
            output -= rate * error.sum(0)
    return np.concatenate([forward(test[i:i+32])[-1].argmax(1) for i in range(0, len(test), 32)])


def metrics(matrix):
    diagonal = matrix.diagonal()
    total = matrix.sum(0)+matrix.sum(1)
    f1 = 2*diagonal/np.maximum(1, total)
    return dict(exactitud=float(diagonal.sum()/matrix.sum()), f1_macro=float(f1.mean()),
                f1_por_clase=f1.tolist(), matriz=matrix.tolist())


def evaluate(rows, labels):
    people = np.array([r[0] for r in rows])
    unique = np.unique(people)
    if len(unique) < 3:
        raise ValueError('Se requieren fotos válidas de al menos tres personas distintas.')
    y = np.array([r[1] for r in rows])
    features = np.stack([r[2] for r in rows])
    images = np.stack([r[3] for r in rows])
    n = len(labels)
    totals = {model: np.zeros((n, n), int) for model in ('KNN', 'CNN')}
    report = dict(etiquetas=labels, por_persona={}, filas='real', columnas='predicción')
    for person in unique:
        test = people == person
        if len(set(y[test])) != n or len(set(y[~test])) != n:
            raise ValueError(f'Faltan clases en la partición de {person}. Revisa las fotos y el encuadre.')
        fold = dict(fotos_por_clase=np.bincount(y[test], minlength=n).tolist())
        for model, method, data in [('KNN', knn, features), ('CNN', cnn, images)]:
            predictions = method(data[~test], y[~test], data[test], n)
            matrix = np.zeros((n, n), int)
            np.add.at(matrix, (y[test], predictions), 1)
            totals[model] += matrix
            fold[model] = metrics(matrix)
        report['por_persona'][str(person)] = fold
    report['general'] = {key: metrics(value) for key, value in totals.items()}
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('carpeta', type=Path)
    parser.add_argument('--letras', default='AEIOU')
    args = parser.parse_args()
    labels = list(dict.fromkeys(args.letras.upper()))
    if not labels or not set(labels) <= STATIC:
        parser.error('Usa letras estáticas, por ejemplo AEIOU.')
    if ROOT in args.carpeta.resolve().parents or args.carpeta.resolve() == ROOT:
        parser.error('Usa una carpeta de fotos privada fuera del servidor.')
    rows, missed = dataset(args.carpeta, labels, Vision())
    result = evaluate(rows, labels)
    result['excluidas_sin_una_mano_visible'] = missed
    destination = args.carpeta / 'resultados.json'
    destination.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(destination)
