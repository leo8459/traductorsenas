"""Genera una copia privada y restaurable del esquema y los datos de MySQL."""
import base64
import json
import os
from pathlib import Path
import tempfile

import pymysql


ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    'sign_profiles', 'sign_classes', 'sign_motions',
    'pretraining_archive', 'pretraining_signs',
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
            cursor.execute('SELECT id, model_json, updated_at FROM sign_profiles ORDER BY id')
            profiles = cursor.fetchall()
            if not profiles:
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
            for table in TABLES:
                cursor.execute(f'SHOW CREATE TABLE `{table}`')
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
            class_count = sample_count = 0
            for profile in profiles:
                uid = literal(cursor, profile['id'])
                model = literal(cursor, profile['model_json'])
                updated = literal(cursor, profile['updated_at'])
                sql.extend([
                    '',
                    f'SET @lsb_perfil = {uid};',
                    'SET @lsb_importar = NOT EXISTS (SELECT 1 FROM `sign_profiles` WHERE `id` = @lsb_perfil);',
                    'INSERT INTO `sign_profiles` (`id`, `model_json`, `updated_at`)',
                    f'SELECT @lsb_perfil, {model}, {updated} WHERE @lsb_importar;',
                ])

                cursor.execute(
                    'SELECT label, class_order, samples_json FROM sign_classes '
                    'WHERE profile_id=%s ORDER BY class_order', (profile['id'],),
                )
                for item in cursor.fetchall():
                    label = literal(cursor, item['label'])
                    count = len(json.loads(item['samples_json']))
                    sql.extend([
                        '',
                        f'-- Seña {item["label"]} con {count} ejemplos.',
                        'INSERT INTO `sign_classes` (`profile_id`, `label`, `class_order`, `samples_json`)',
                        'SELECT @lsb_perfil, '
                        f'{label}, {int(item["class_order"])}, '
                        f'{literal(cursor, item["samples_json"])} WHERE @lsb_importar;',
                    ])
                    class_count += 1
                    sample_count += count

                cursor.execute(
                    'SELECT label, recording_no, trajectory_json FROM sign_motions '
                    'WHERE profile_id=%s ORDER BY label, recording_no', (profile['id'],),
                )
                for item in cursor.fetchall():
                    sql.extend([
                        'INSERT INTO sign_motions (profile_id, label, recording_no, trajectory_json)',
                        f'SELECT @lsb_perfil, {literal(cursor, item["label"])}, '
                        f'{int(item["recording_no"])}, '
                        f'{literal(cursor, item["trajectory_json"])} WHERE @lsb_importar;',
                    ])

            sql.extend(['', '-- Archivo de preentrenamiento dividido para respetar max_allowed_packet.'])
            cursor.execute('SELECT sha256, part_no, filename, data FROM pretraining_archive ORDER BY sha256, part_no')
            for part in cursor.fetchall():
                data = part['data']
                sql.extend([
                    'INSERT INTO pretraining_archive (sha256, part_no, filename, data)',
                    f'VALUES ({literal(cursor, part["sha256"])}, {int(part["part_no"])}, '
                    f'{literal(cursor, part["filename"])}, '
                    f'FROM_BASE64({literal(cursor, base64.b64encode(data).decode("ascii"))}))',
                    'ON DUPLICATE KEY UPDATE sha256=VALUES(sha256);',
                ])

            cursor.execute(
                'SELECT sha256, label, kind, features_json FROM pretraining_signs ORDER BY sha256, label'
            )
            template_count = 0
            for item in cursor.fetchall():
                sql.extend([
                    'INSERT INTO pretraining_signs (sha256, label, kind, features_json)',
                    f'VALUES ({literal(cursor, item["sha256"])}, {literal(cursor, item["label"])}, '
                    f'{literal(cursor, item["kind"])}, {literal(cursor, item["features_json"])})',
                    'ON DUPLICATE KEY UPDATE sha256=VALUES(sha256);',
                ])
                template_count += 1

            sql.extend([
                '',
                'COMMIT;',
                'SET SESSION time_zone = @lsb_zona_anterior;',
                'SET @lsb_perfil = NULL, @lsb_importar = NULL, @lsb_zona_anterior = NULL;',
                f'-- Total de señas guardadas {class_count}. Total de ejemplos {sample_count}.',
                f'-- Imágenes de preentrenamiento incluidas {template_count}.',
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

    print(f'Base exportada a database/schema.sql con {len(profiles)} perfiles, '
          f'{class_count} señas y {sample_count} ejemplos.')
    print(f'Se incluyeron {template_count} imágenes y sus archivos ZIP.')


if __name__ == '__main__':
    export()
