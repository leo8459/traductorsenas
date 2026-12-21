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


def guardar_preentrenamiento(ruta_zip, contenido_zip, plantillas):
    huella = hashlib.sha256(contenido_zip).hexdigest()
    with pymysql.connect(
        host=os.getenv("TRADUCTOR_DB_HOST", "127.0.0.1"),
        user=os.getenv("TRADUCTOR_DB_USER", "root"),
        password=os.getenv("TRADUCTOR_DB_PASSWORD", ""),
        database=os.getenv("TRADUCTOR_DB_NAME", "traductor_senas"), charset="utf8mb4", binary_prefix=True,
    ) as db, db.cursor() as cursor:
        cursor.execute("""CREATE TABLE IF NOT EXISTS archivos_preentrenamiento (
            huella_sha256 CHAR(64) CHARACTER SET ascii NOT NULL,
            numero_parte SMALLINT UNSIGNED NOT NULL,
            nombre_archivo VARCHAR(255) NOT NULL,
            datos MEDIUMBLOB NOT NULL,
            PRIMARY KEY (huella_sha256, numero_parte)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS senas_precargadas (
            huella_sha256 CHAR(64) CHARACTER SET ascii NOT NULL,
            etiqueta VARCHAR(2) NOT NULL,
            tipo ENUM('estatica','movimiento') NOT NULL,
            rasgos_json LONGTEXT NULL,
            PRIMARY KEY (huella_sha256, etiqueta)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")
        db.begin()
        for inicio in range(0, len(contenido_zip), CHUNK):
            cursor.execute("""INSERT INTO archivos_preentrenamiento
                (huella_sha256, numero_parte, nombre_archivo, datos)
                VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE datos=VALUES(datos)""",
                (huella, inicio // CHUNK, ruta_zip.name, contenido_zip[inicio:inicio + CHUNK]))
        cursor.execute("SELECT datos FROM archivos_preentrenamiento "
                       "WHERE huella_sha256=%s ORDER BY numero_parte", (huella,))
        if b"".join(fila[0] for fila in cursor) != contenido_zip:
            raise RuntimeError("Fallo la verificacion del archivo ZIP en MySQL.")
        for etiqueta, muestra in plantillas.items():
            tipo = "estatica" if muestra else "movimiento"
            cursor.execute("""INSERT INTO senas_precargadas
                (huella_sha256, etiqueta, tipo, rasgos_json)
                VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
                tipo=VALUES(tipo), rasgos_json=VALUES(rasgos_json)""",
                (huella, etiqueta, tipo, json.dumps(muestra, allow_nan=False) if muestra else None))
        db.commit()
    print(f"ZIP verificado: {huella}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    contenido_zip = args.zip.read_bytes()
    plantillas = extract(contenido_zip)
    faltantes = [etiqueta for etiqueta, muestra in plantillas.items() if not muestra and etiqueta not in MOTION]
    if faltantes:
        raise ValueError(f"No se pudo obtener una postura para {faltantes}. Se conserva la base anterior.")
    guardar_preentrenamiento(args.zip, contenido_zip, plantillas)
    print(f"{len(plantillas)} imágenes, {len(plantillas) - len(MOTION)} posturas y {len(MOTION)} referencias de movimiento.")
