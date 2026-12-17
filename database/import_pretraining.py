"""Importa una lámina de señas (un PNG por etiqueta) sin tocar los perfiles."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import zipfile

import mediapipe as mp
import numpy as np
from PIL import Image, ImageOps
import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lsb.classifier import normalize
LABELS = set("ABCDEFGHIJKLMNÑOPQRSTUVWXYZ123456789") | {"CH", "LL", "RR", "10"}
MOTION = {"CH", "J", "LL", "Ñ", "RR", "Z", "10"}
CHUNK = 192 * 1024  # El servidor de XAMPP admite paquetes de 1 MiB.


def detect(detector, photo):
    # Algunas puntas de los dedos tocan el borde. Probar varios márgenes
    # permite detectar la mano sin contar la misma foto como varias muestras.
    poses = []
    for ratio in (0, .15, .3, .5, .8):
        padded = ImageOps.expand(photo, round(ratio * photo.width), fill=(65, 65, 65))
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(padded))
        result = detector.recognize(image)
        if not result.hand_landmarks:
            continue
        side = result.handedness[0][0]
        points = [dict(x=p.x, y=p.y, z=p.z) for p in result.hand_landmarks[0]]
        poses.append(dict(points=points, side=side.category_name, aspect=padded.width / padded.height))
    return poses


def extract(data):
    vision = mp.tasks.vision
    options = vision.GestureRecognizerOptions(
        base_options=mp.tasks.BaseOptions(
            model_asset_buffer=(ROOT / "assets/mediapipe/gesture_recognizer.task").read_bytes()
        ),
        num_hands=1, min_hand_detection_confidence=.25, min_hand_presence_confidence=.5,
    )
    poses = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive, vision.GestureRecognizer.create_from_options(options) as detector:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            label = Path(entry.filename).stem.upper()
            if (entry.filename.upper() != label + ".PNG" or label not in LABELS
                    or label in poses or entry.file_size > 4_000_000):
                raise ValueError(f"Entrada no válida o repetida: {entry.filename}")
            with Image.open(io.BytesIO(archive.read(entry))) as photo:
                if photo.format != "PNG" or photo.width * photo.height > 4_000_000:
                    raise ValueError(f"Imagen no válida: {entry.filename}")
                poses[label] = [] if label in MOTION else detect(detector, photo.convert("RGB"))
    if set(poses) != LABELS:
        raise ValueError(f"Faltan imágenes: {sorted(LABELS - poses.keys())}")
    samples = {}
    for label, detections in poses.items():
        candidates = []
        finger = {'6': 20, '7': 16, '8': 12, '9': 8}.get(label)
        for detection in detections:
            points = np.array([[p['x'], p['y'], p['z']] for p in detection['points']])
            vector = normalize([points], [detection['side']], detection['aspect'])
            if finger and np.linalg.norm(vector[13:15] - vector[1+3*finger:3+3*finger]) >= 0.45:
                continue
            candidates.append(vector)
        samples[label] = None
        if candidates:
            center = np.mean(candidates, axis=0)
            samples[label] = min(candidates, key=lambda v: np.linalg.norm(v-center)).tolist()
    return samples


def save(path, data, samples):
    digest = hashlib.sha256(data).hexdigest()
    with pymysql.connect(
        host=os.getenv("TRADUCTOR_DB_HOST", "127.0.0.1"),
        user=os.getenv("TRADUCTOR_DB_USER", "root"),
        password=os.getenv("TRADUCTOR_DB_PASSWORD", ""),
        database=os.getenv("TRADUCTOR_DB_NAME", "traductor_senas"), charset="utf8mb4", binary_prefix=True,
    ) as db, db.cursor() as cursor:
        cursor.execute("""CREATE TABLE IF NOT EXISTS pretraining_archive (
            sha256 CHAR(64) CHARACTER SET ascii NOT NULL,
            part_no SMALLINT UNSIGNED NOT NULL,
            filename VARCHAR(255) NOT NULL,
            data MEDIUMBLOB NOT NULL,
            PRIMARY KEY (sha256, part_no)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS pretraining_signs (
            sha256 CHAR(64) CHARACTER SET ascii NOT NULL,
            label VARCHAR(2) NOT NULL,
            kind ENUM('static','motion') NOT NULL,
            features_json LONGTEXT NULL,
            PRIMARY KEY (sha256, label)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        db.begin()
        for start in range(0, len(data), CHUNK):
            cursor.execute("""INSERT INTO pretraining_archive (sha256, part_no, filename, data)
                VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE data=VALUES(data)""",
                (digest, start // CHUNK, path.name, data[start:start + CHUNK]))
        cursor.execute("SELECT data FROM pretraining_archive WHERE sha256=%s ORDER BY part_no", (digest,))
        if b"".join(row[0] for row in cursor) != data:
            raise RuntimeError("Falló la verificación del ZIP en MySQL.")
        for label, sample in samples.items():
            kind = "static" if sample else "motion"
            cursor.execute("""INSERT INTO pretraining_signs (sha256, label, kind, features_json)
                VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
                kind=VALUES(kind), features_json=VALUES(features_json)""",
                (digest, label, kind, json.dumps(sample, allow_nan=False) if sample else None))
        db.commit()
    print(f"ZIP verificado: {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    data = args.zip.read_bytes()
    samples = extract(data)
    missing = [label for label, sample in samples.items() if not sample and label not in MOTION]
    if missing:
        raise ValueError(f"No se pudo obtener una postura para {missing}. Se conserva la base anterior.")
    save(args.zip, data, samples)
    print(f"{len(samples)} imágenes, {len(samples) - len(MOTION)} posturas y {len(MOTION)} referencias de movimiento.")
