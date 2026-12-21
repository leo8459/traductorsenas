"""Servidor local del traductor. Ejecutar con python app.py."""
import json
import re
import time
from threading import Lock
from uuid import UUID

import pymysql
from flask import Flask, abort, jsonify, request, send_from_directory

from lsb import LABELS, MOTION, ROOT
from lsb.classifier import train
from lsb.motion import recognize
from lsb.reading import read
from lsb.storage import (cargar_perfil, cargar_referencias, guardar_sena,
                         migrar_perfil_anterior, transaccion)
from lsb.vision import Vision

app = Flask(__name__, static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
ORIGINS = {f'http://{host}{port}' for host in ('localhost', '127.0.0.1') for port in ('', ':8000', ':8001')}
engine = None
engine_lock = Lock()
clips = {}
clips_lock = Lock()


def vision():
    global engine
    with engine_lock:
        if engine is None:
            engine = Vision()
        return engine


@app.before_request
def local_only():
    if request.host.split(':')[0] not in ('localhost', '127.0.0.1'):
        abort(403)
    if request.origin and request.origin not in ORIGINS:
        abort(403)


@app.after_request
def headers(response):
    if request.origin in ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = request.origin
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response.headers['Vary'] = 'Origin'
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.errorhandler(ValueError)
def invalid(error):
    return jsonify(error=str(error)), 422


@app.errorhandler(pymysql.MySQLError)
def unavailable(error):
    app.logger.error('MySQL: %s', type(error).__name__)
    return jsonify(error='Revisa MySQL y la importación de database/schema.sql.'), 503


@app.get('/')
def index():
    return send_from_directory(ROOT, 'index.html')


@app.get('/<name>')
def frontend(name):
    if name not in {'app.mjs', 'sign-guide.mjs', 'examples.mjs', 'ui.mjs', 'styles.css'}:
        abort(404)
    return send_from_directory(ROOT, name, mimetype='text/javascript' if name.endswith('.mjs') else 'text/css')


@app.get('/assets/ui/<name>')
def assets(name):
    return send_from_directory(ROOT / 'assets/ui', name)


def identity(body):
    return str(UUID(str(body.get('id', ''))))


def public(profile):
    if profile is None:
        return None
    return dict(classes=profile['classes'], model=bool(profile['model']))


@app.post('/api/profile')
def profile():
    body = request.get_json()
    id_perfil = identity(body)
    with transaccion() as cursor:
        if 'legacy' in body:
            migrar_perfil_anterior(cursor, id_perfil, body['legacy'])
        return jsonify(profile=public(cargar_perfil(cursor, id_perfil)))


@app.get('/api/references')
def catalog():
    with transaccion() as cursor:
        posturas, movimientos = cargar_referencias(cursor)
    return jsonify(labels=[postura['label'] for postura in posturas], motion=movimientos)


@app.post('/api/train')
def training():
    id_perfil = identity(request.get_json())
    with transaccion() as cursor:
        perfil = cargar_perfil(cursor, id_perfil, editar=True)
        modelo = train(perfil['classes'], perfil['model'])
        cursor.execute('UPDATE perfiles SET modelo_json=%s WHERE id_perfil=%s',
                       (json.dumps(modelo, allow_nan=False), id_perfil))
        perfil['model'] = modelo
        return jsonify(profile=public(perfil), count=len(modelo['etiquetas']))


@app.post('/api/remove')
def remove():
    body = request.get_json()
    id_perfil, etiqueta = identity(body), body.get('label')
    if etiqueta not in LABELS:
        abort(400)
    with transaccion() as cursor:
        perfil = cargar_perfil(cursor, id_perfil, editar=True)
        cursor.execute('DELETE FROM senas WHERE id_perfil=%s AND etiqueta=%s', (id_perfil, etiqueta))
        if perfil['model'] and etiqueta in perfil['model']['etiquetas']:
            cursor.execute('UPDATE perfiles SET modelo_json=NULL WHERE id_perfil=%s', (id_perfil,))
        return jsonify(profile=public(cargar_perfil(cursor, id_perfil)))


@app.get('/api/ready')
def ready():
    vision()
    return jsonify(engine='Python', detector='MediaPipe', model='ONNX Runtime')


@app.post('/api/frame')
def frame():
    if request.mimetype != 'image/jpeg' or not 0 < (request.content_length or 0) <= 1024*1024:
        abort(400)
    clip = request.args.get('clip', '')
    mode = request.args.get('mode', 'preview')
    t = int(request.args.get('t', '0'))
    if mode not in LABELS | {'read', 'preview'} or not 0 <= t <= 5500:
        abort(400)
    if mode != 'preview' and not re.fullmatch('[0-9a-f]{32}', clip):
        abort(400)
    found = vision().detect(request.get_data(cache=False), t, mode == 'read')
    now = time.monotonic()
    with clips_lock:
        for key in list(clips):
            if now-clips[key][0] > 20:
                del clips[key]
        if mode != 'preview':
            if clip not in clips and len(clips) >= 16:
                abort(429)
            _, original, frames = clips.setdefault(clip, (now, mode, []))
            if original != mode or len(frames) >= 160 or (frames and t <= frames[-1].time):
                abort(400)
            frames.append(found)
    hands = [hand[:, :2].round(5).tolist() for hand in found.hands]
    point = hands[0][MOTION[mode]] if mode in MOTION and len(hands) == 1 else None
    return jsonify(hands=hands, point=point, pose=found.holistic is not None)


def record(frames, label, profile):
    item = next((row for row in profile['classes'] if row['label'] == label), None)
    if item is None:
        item = dict(label=label, samples=[], motions=[])
        profile['classes'].append(item)
    if label in MOTION:
        if len(item['motions']) >= 20:
            raise ValueError('Ya hay 20 movimientos de esta seña.')
        movement = recognize(frames, profile['classes'], target=label)
        if not movement:
            raise ValueError('No se detectó un recorrido completo. Usa una sola mano y repite más despacio.')
        item['motions'].append(movement['trace'])
        return item, 1
    last, added = -100, 0
    for sample in frames:
        if len(item['samples']) >= 180:
            break
        if sample.features is not None and sample.time-last >= 95:
            item['samples'].append(sample.features.round(4).tolist())
            added += 1
            last = sample.time
    if not added:
        raise ValueError('No se añadieron ejemplos. Revisa el encuadre y el límite de 180 posturas.')
    return item, added


@app.post('/api/finish')
def finish():
    body = request.get_json()
    with clips_lock:
        clip = clips.pop(body.get('clip'), None)
    if not clip or time.monotonic()-clip[0] > 20:
        raise ValueError('La captura caducó. Vuelve a intentarlo.')
    _, mode, frames = clip
    if mode == 'read':
        data, photos = None, []
        try:
            with transaccion() as cursor:
                perfil = cargar_perfil(cursor, identity(body)) if body.get('id') else None
                posturas, _ = cargar_referencias(cursor)
        except pymysql.MySQLError:
            app.logger.warning('Lectura sin MySQL. Solo se utiliza el modelo local.')
            perfil, posturas = None, []
        result = read(frames, perfil or {'classes': []}, posturas, vision(), body.get('afterDigit') is True)
        return jsonify(result=result)
    id_perfil = identity(body)
    with transaccion() as cursor:
        perfil = cargar_perfil(cursor, id_perfil, editar=True)
        sena, cantidad_agregada = record(frames, mode, perfil)
        guardar_sena(cursor, id_perfil, sena)
        return jsonify(profile=public(perfil), added=cantidad_agregada)


if __name__ == '__main__':
    import socket
    from waitress import serve
    listen = '127.0.0.1:8001'
    # Mantener el origen del navegador sin detener el servidor anterior de XAMPP.
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(('::1', 8000))
        listen += ' [::1]:8000'
    except OSError:
        print('El puerto anterior continúa en uso. Python atenderá la API en el 8001.')
    print('Servidor Python en http://localhost:8001/', flush=True)
    serve(app, listen=listen, threads=4, max_request_body_size=8*1024*1024)
