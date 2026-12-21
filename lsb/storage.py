"""Acceso al esquema MySQL en español para los perfiles de señas."""
import json
import os
from contextlib import contextmanager

import numpy as np
import pymysql

from . import LABELS, MOTION


@contextmanager
def transaccion():
    with pymysql.connect(host=os.getenv('TRADUCTOR_DB_HOST', '127.0.0.1'),
                         user=os.getenv('TRADUCTOR_DB_USER', 'root'),
                         password=os.getenv('TRADUCTOR_DB_PASSWORD', ''),
                         database=os.getenv('TRADUCTOR_DB_NAME', 'traductor_senas'),
                         charset='utf8mb4', connect_timeout=4) as base, base.cursor() as cursor:
        yield cursor
        base.commit()


def cargar_perfil(cursor, id_perfil, editar=False):
    if editar:
        cursor.execute('INSERT INTO perfiles (id_perfil) VALUES (%s) ON DUPLICATE KEY UPDATE id_perfil=id_perfil',
                       (id_perfil,))
    cursor.execute('SELECT modelo_json FROM perfiles WHERE id_perfil=%s', (id_perfil,))
    fila = cursor.fetchone()
    if fila is None:
        return None
    perfil = dict(classes=[], model=json.loads(fila[0]) if fila[0] else None)
    cursor.execute('SELECT etiqueta, ejemplos_json FROM senas WHERE id_perfil=%s ORDER BY orden', (id_perfil,))
    for etiqueta, ejemplos in cursor.fetchall():
        if etiqueta in LABELS:
            perfil['classes'].append(dict(label=etiqueta, samples=json.loads(ejemplos), motions=[]))
    por_etiqueta = {fila_sena['label']: fila_sena for fila_sena in perfil['classes']}
    cursor.execute('SELECT etiqueta, trayectoria_json FROM movimientos_senas '
                   'WHERE id_perfil=%s ORDER BY numero_grabacion', (id_perfil,))
    for etiqueta, trayectoria in cursor.fetchall():
        if etiqueta in por_etiqueta:
            por_etiqueta[etiqueta]['motions'].append(json.loads(trayectoria))
    return perfil


def cargar_referencias(cursor):
    cursor.execute('SELECT etiqueta, tipo, rasgos_json FROM senas_precargadas ORDER BY etiqueta, huella_sha256')
    posturas, movimientos = {}, []
    for etiqueta, tipo, rasgos in cursor.fetchall():
        if tipo == 'movimiento':
            if etiqueta not in movimientos:
                movimientos.append(etiqueta)
        else:
            posturas.setdefault(etiqueta, []).append(json.loads(rasgos))
    return [dict(label=etiqueta, samples=ejemplos) for etiqueta, ejemplos in posturas.items()], movimientos


def guardar_sena(cursor, id_perfil, sena):
    etiqueta = sena['label']
    cursor.execute('SELECT etiqueta, orden FROM senas WHERE id_perfil=%s', (id_perfil,))
    posiciones = dict(cursor.fetchall())
    if etiqueta in posiciones:
        orden = posiciones[etiqueta]
    else:
        orden = next(numero for numero in range(256) if numero not in posiciones.values())
    cursor.execute("""INSERT INTO senas (id_perfil,etiqueta,orden,ejemplos_json)
                   VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE ejemplos_json=VALUES(ejemplos_json)""",
                   (id_perfil, etiqueta, orden,
                    json.dumps(sena['samples'], separators=(',', ':'), allow_nan=False)))
    if etiqueta in MOTION:
        cursor.execute('INSERT INTO movimientos_senas '
                       '(id_perfil,etiqueta,numero_grabacion,trayectoria_json) VALUES (%s,%s,%s,%s)',
                       (id_perfil, etiqueta, len(sena['motions'])-1,
                        json.dumps(sena['motions'][-1], allow_nan=False)))
    cursor.execute('UPDATE perfiles SET actualizado_en=CURRENT_TIMESTAMP WHERE id_perfil=%s', (id_perfil,))


def migrar_perfil_anterior(cursor, id_perfil, perfil_anterior):
    if cargar_perfil(cursor, id_perfil) is not None:
        return
    if not isinstance(perfil_anterior, list) or len(perfil_anterior) > len(LABELS):
        raise ValueError('Perfil anterior no válido.')
    cargar_perfil(cursor, id_perfil, editar=True)
    for sena in perfil_anterior:
        if not isinstance(sena, dict) or sena.get('label') not in LABELS - MOTION.keys():
            raise ValueError('El perfil anterior contiene señas que requieren otra grabación.')
        ejemplos = np.array(sena.get('samples'), dtype=float)
        if ejemplos.ndim != 2 or ejemplos.shape[1] != 131 or len(ejemplos) > 180 or not np.isfinite(ejemplos).all():
            raise ValueError('Ejemplos anteriores no válidos.')
        guardar_sena(cursor, id_perfil, dict(label=sena['label'], samples=ejemplos.tolist()))
