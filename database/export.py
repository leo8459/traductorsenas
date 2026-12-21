"""Genera una copia privada y restaurable del esquema y los datos de MySQL."""
import base64
import json
import os
from pathlib import Path
import tempfile

import pymysql


ROOT = Path(__file__).resolve().parents[1]
TABLAS = (
    'perfiles', 'senas', 'movimientos_senas',
    'archivos_preentrenamiento', 'senas_precargadas',
)


def literal(cursor, value):
    """Usa el mismo escape UTF-8 de MySQL al crear valores del respaldo SQL."""
    if value is None:
        return 'NULL'
    return cursor.mogrify('%s', (value,))


def export():
    db = pymysql.connect(
        host=os.getenv('TRADUCTOR_DB_HOST', '127.0.0.1'),
        user=os.getenv('TRADUCTOR_DB_USER', 'root'),
        password=os.getenv('TRADUCTOR_DB_PASSWORD', ''),
        database=os.getenv('TRADUCTOR_DB_NAME', 'traductor_senas'),
        charset='utf8mb4', cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
    )
    try:
        with db.cursor() as cursor:
            cursor.execute("SET SESSION time_zone = '+00:00'")
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT')
            cursor.execute('SELECT id_perfil, modelo_json, actualizado_en FROM perfiles ORDER BY id_perfil')
            perfiles = cursor.fetchall()
            if not perfiles:
                raise RuntimeError('No hay perfiles. Se conserva el respaldo anterior.')

            sql = [
                '-- Copia privada. Contiene identificadores y coordenadas de las manos.',
                '-- Generada en UTC por database/export.py.',
                '-- Los perfiles existentes no se sobrescriben al importar.',
                'SET NAMES utf8mb4;',
                'CREATE DATABASE IF NOT EXISTS `traductor_senas` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;',
                'USE `traductor_senas`;',
                '',
            ]
            for tabla in TABLAS:
                cursor.execute(f'SHOW CREATE TABLE `{tabla}`')
                create = cursor.fetchone()['Create Table']
                sql.extend([
                    create.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';',
                    '',
                ])

            sql.extend([
                'SET @lsb_zona_anterior = @@SESSION.time_zone;',
                "SET SESSION time_zone = '+00:00';",
                'START TRANSACTION;',
            ])
            sena_count = ejemplo_count = 0
            for perfil in perfiles:
                id_perfil = literal(cursor, perfil['id_perfil'])
                modelo = literal(cursor, perfil['modelo_json'])
                actualizado = literal(cursor, perfil['actualizado_en'])
                sql.extend([
                    '',
                    f'SET @lsb_perfil = {id_perfil};',
                    'SET @lsb_importar = NOT EXISTS (SELECT 1 FROM `perfiles` WHERE `id_perfil` = @lsb_perfil);',
                    'INSERT INTO `perfiles` (`id_perfil`, `modelo_json`, `actualizado_en`)',
                    f'SELECT @lsb_perfil, {modelo}, {actualizado} WHERE @lsb_importar;',
                ])

                cursor.execute(
                    'SELECT etiqueta, orden, ejemplos_json FROM senas '
                    'WHERE id_perfil=%s ORDER BY orden', (perfil['id_perfil'],),
                )
                for sena in cursor.fetchall():
                    etiqueta = literal(cursor, sena['etiqueta'])
                    cuenta = len(json.loads(sena['ejemplos_json']))
                    sql.extend([
                        '',
                        f'-- Seña {sena["etiqueta"]} con {cuenta} ejemplos.',
                        'INSERT INTO `senas` (`id_perfil`, `etiqueta`, `orden`, `ejemplos_json`)',
                        'SELECT @lsb_perfil, '
                        f'{etiqueta}, {int(sena["orden"])}, '
                        f'{literal(cursor, sena["ejemplos_json"])} WHERE @lsb_importar;',
                    ])
                    sena_count += 1
                    ejemplo_count += cuenta

                cursor.execute(
                    'SELECT etiqueta, numero_grabacion, trayectoria_json FROM movimientos_senas '
                    'WHERE id_perfil=%s ORDER BY etiqueta, numero_grabacion', (perfil['id_perfil'],),
                )
                for movimiento in cursor.fetchall():
                    sql.extend([
                        'INSERT INTO movimientos_senas (id_perfil, etiqueta, numero_grabacion, trayectoria_json)',
                        f'SELECT @lsb_perfil, {literal(cursor, movimiento["etiqueta"])}, '
                        f'{int(movimiento["numero_grabacion"])}, '
                        f'{literal(cursor, movimiento["trayectoria_json"])} WHERE @lsb_importar;',
                    ])

            sql.extend(['', '-- Archivo de preentrenamiento dividido para respetar max_allowed_packet.'])
            cursor.execute('SELECT huella_sha256, numero_parte, nombre_archivo, datos '
                           'FROM archivos_preentrenamiento ORDER BY huella_sha256, numero_parte')
            for parte in cursor.fetchall():
                datos = parte['datos']
                sql.extend([
                    'INSERT INTO archivos_preentrenamiento (huella_sha256, numero_parte, nombre_archivo, datos)',
                    f'VALUES ({literal(cursor, parte["huella_sha256"])}, {int(parte["numero_parte"])}, '
                    f'{literal(cursor, parte["nombre_archivo"])}, '
                    f'FROM_BASE64({literal(cursor, base64.b64encode(datos).decode("ascii"))}))',
                    'ON DUPLICATE KEY UPDATE huella_sha256=VALUES(huella_sha256);',
                ])

            cursor.execute(
                'SELECT huella_sha256, etiqueta, tipo, rasgos_json '
                'FROM senas_precargadas ORDER BY huella_sha256, etiqueta'
            )
            plantilla_count = 0
            for plantilla in cursor.fetchall():
                sql.extend([
                    'INSERT INTO senas_precargadas (huella_sha256, etiqueta, tipo, rasgos_json)',
                    f'VALUES ({literal(cursor, plantilla["huella_sha256"])}, '
                    f'{literal(cursor, plantilla["etiqueta"])}, {literal(cursor, plantilla["tipo"])}, '
                    f'{literal(cursor, plantilla["rasgos_json"])})',
                    'ON DUPLICATE KEY UPDATE huella_sha256=VALUES(huella_sha256);',
                ])
                plantilla_count += 1

            sql.extend([
                '',
                'COMMIT;',
                'SET SESSION time_zone = @lsb_zona_anterior;',
                'SET @lsb_perfil = NULL, @lsb_importar = NULL, @lsb_zona_anterior = NULL;',
                f'-- Total de señas guardadas {sena_count}. Total de ejemplos {ejemplo_count}.',
                f'-- Imágenes de preentrenamiento incluidas {plantilla_count}.',
            ])
            db.commit()
    finally:
        db.close()

    destination = ROOT / 'database' / 'schema.sql'
    descriptor, temporary = tempfile.mkstemp(prefix='lsb', dir=destination.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as output:
            output.write('\n'.join(sql) + '\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    print(f'Base exportada a database/schema.sql con {len(perfiles)} perfiles, '
          f'{sena_count} señas y {ejemplo_count} ejemplos.')
    print(f'Se incluyeron {plantilla_count} imágenes y sus archivos ZIP.')


if __name__ == '__main__':
    export()
