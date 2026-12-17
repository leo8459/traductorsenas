"""Acceso al esquema MySQL de XAMPP, compatible con los perfiles existentes."""
import json
import os
from contextlib import contextmanager

import numpy as np
import pymysql

from . import LABELS, MOTION


@contextmanager
def transaction():
    with pymysql.connect(host=os.getenv('TRADUCTOR_DB_HOST', '127.0.0.1'),
                         user=os.getenv('TRADUCTOR_DB_USER', 'root'),
                         password=os.getenv('TRADUCTOR_DB_PASSWORD', ''),
                         database=os.getenv('TRADUCTOR_DB_NAME', 'traductor_senas'),
                         charset='utf8mb4', connect_timeout=4) as db, db.cursor() as cur:
        yield cur
        db.commit()


def load(cur, uid, edit=False):
    if edit:
        cur.execute('INSERT INTO sign_profiles (id) VALUES (%s) ON DUPLICATE KEY UPDATE id=id', (uid,))
    cur.execute('SELECT model_json FROM sign_profiles WHERE id=%s', (uid,))
    row = cur.fetchone()
    if row is None:
        return None
    profile = dict(classes=[], model=json.loads(row[0]) if row[0] else None)
    cur.execute('SELECT label, samples_json FROM sign_classes WHERE profile_id=%s ORDER BY class_order', (uid,))
    for label, samples in cur.fetchall():
        if label in LABELS:
            profile['classes'].append(dict(label=label, samples=json.loads(samples), motions=[]))
    by_name = {item['label']: item for item in profile['classes']}
    cur.execute('SELECT label, trajectory_json FROM sign_motions WHERE profile_id=%s ORDER BY recording_no', (uid,))
    for label, trace in cur.fetchall():
        if label in by_name:
            by_name[label]['motions'].append(json.loads(trace))
    return profile


def references(cur):
    cur.execute('SELECT label, kind, features_json FROM pretraining_signs ORDER BY label, sha256')
    photos, movement = {}, []
    for label, kind, features in cur.fetchall():
        if kind == 'motion':
            if label not in movement:
                movement.append(label)
        else:
            photos.setdefault(label, []).append(json.loads(features))
    return [dict(label=k, samples=v) for k, v in photos.items()], movement


def save_class(cur, uid, item):
    label = item['label']
    cur.execute('SELECT label, class_order FROM sign_classes WHERE profile_id=%s', (uid,))
    positions = dict(cur.fetchall())
    if label in positions:
        order = positions[label]
    else:
        order = next(n for n in range(256) if n not in positions.values())
    cur.execute("""INSERT INTO sign_classes (profile_id,label,class_order,samples_json)
                   VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE samples_json=VALUES(samples_json)""",
                (uid, label, order, json.dumps(item['samples'], separators=(',', ':'), allow_nan=False)))
    if label in MOTION:
        cur.execute('INSERT INTO sign_motions (profile_id,label,recording_no,trajectory_json) VALUES (%s,%s,%s,%s)',
                    (uid, label, len(item['motions'])-1, json.dumps(item['motions'][-1], allow_nan=False)))
    cur.execute('UPDATE sign_profiles SET updated_at=CURRENT_TIMESTAMP WHERE id=%s', (uid,))


def migrate_legacy(cur, uid, legacy):
    if load(cur, uid) is not None:
        return
    if not isinstance(legacy, list) or len(legacy) > len(LABELS):
        raise ValueError('Perfil anterior no válido.')
    load(cur, uid, edit=True)
    for item in legacy:
        if not isinstance(item, dict) or item.get('label') not in LABELS - MOTION.keys():
            raise ValueError('El perfil antiguo contiene señas que requieren otra grabación.')
        samples = np.array(item.get('samples'), dtype=float)
        if samples.ndim != 2 or samples.shape[1] != 131 or len(samples) > 180 or not np.isfinite(samples).all():
            raise ValueError('Ejemplos antiguos no válidos.')
        save_class(cur, uid, dict(label=item['label'], samples=samples.tolist()))
