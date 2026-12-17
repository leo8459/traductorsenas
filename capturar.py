"""Recolección académica voluntaria, separada de la demo y de MySQL."""
import argparse
from pathlib import Path
import re
from uuid import uuid4

import cv2
import numpy as np

from lsb import ROOT, STATIC
from lsb.vision import Vision


def capture(folder, participant, labels):
    detector = Vision()
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        raise RuntimeError("Cierra la cámara de la demo y comprueba el permiso de cámara.")
    try:
        index = 0
        while True:
            ok, pixels = camera.read()
            if not ok:
                raise RuntimeError("Se interrumpió la cámara.")
            label = labels[index]
            target = folder / participant / label
            found = detector.detect(cv2.imencode('.jpg', pixels)[1].tobytes(), 0)
            preview = pixels.copy()
            crop = None
            if len(found.hands) == 1:
                height, width = pixels.shape[:2]
                xy = found.hands[0][:, :2]*[width, height]
                margin = np.ptp(xy, axis=0).max()*0.35
                x, y = np.maximum(0, xy.min(0)-margin).astype(int)
                u, v = np.minimum([width, height], xy.max(0)+margin).astype(int)
                if x < u and y < v:
                    crop = pixels[y:v, x:u]
                    cv2.rectangle(preview, (x,y), (u,v), (50,225,120), 2)
            preview = cv2.flip(preview, 1)
            message = f'{participant} | {label} | {len(list(target.glob("*.jpg")))} fotos'
            cv2.putText(preview, message, (12,28), cv2.FONT_HERSHEY_SIMPLEX, .7, (0,245,255), 2)
            cv2.putText(preview, 'Espacio: guardar   N: siguiente   Esc: salir',
                        (12,55), cv2.FONT_HERSHEY_SIMPLEX, .5, (0,245,255), 1)
            cv2.imshow('Muestras LSB', preview)
            key = cv2.waitKey(1) & 255
            if key == 27 or cv2.getWindowProperty('Muestras LSB', cv2.WND_PROP_VISIBLE) < 1:
                break
            if key in (ord('N'), ord('n')):
                index = (index+1) % len(labels)
            if key == 32 and crop is not None:
                target.mkdir(parents=True, exist_ok=True)
                (target / (uuid4().hex+'.jpg')).write_bytes(cv2.imencode('.jpg', crop)[1].tobytes())
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('carpeta', type=Path)
    parser.add_argument('participante', help='Usa un código anónimo, por ejemplo P01.')
    parser.add_argument('--letras', default='AEIOU')
    args = parser.parse_args()
    labels = list(dict.fromkeys(args.letras.upper()))
    if not labels or not set(labels) <= STATIC:
        parser.error('Elige únicamente señas estáticas.')
    if not re.fullmatch(r'P[0-9]{2,4}', args.participante):
        parser.error('Usa un código como P01.')
    path = args.carpeta.resolve()
    if ROOT.parent == path or ROOT.parent in path.parents:
        parser.error('Elige una carpeta privada fuera del directorio web.')
    capture(path, args.participante, labels)
