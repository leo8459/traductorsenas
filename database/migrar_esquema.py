"""Renombra el esquema MySQL al español y conserva sus datos."""
import json
import os

import pymysql


CAMBIOS_TABLAS = (
    ('sign_profiles', 'perfiles'),
    ('sign_classes', 'senas'),
    ('sign_motions', 'movimientos_senas'),
    ('pretraining_archive', 'archivos_preentrenamiento'),
    ('pretraining_signs', 'senas_precargadas'),
)
CAMBIOS_COLUMNAS = {
    'perfiles': (('id', 'id_perfil'), ('model_json', 'modelo_json'), ('updated_at', 'actualizado_en')),
    'senas': (('profile_id', 'id_perfil'), ('label', 'etiqueta'),
              ('class_order', 'orden'), ('samples_json', 'ejemplos_json')),
    'movimientos_senas': (('profile_id', 'id_perfil'), ('label', 'etiqueta'),
                          ('recording_no', 'numero_grabacion'), ('trajectory_json', 'trayectoria_json')),
    'archivos_preentrenamiento': (('sha256', 'huella_sha256'), ('part_no', 'numero_parte'),
                                  ('filename', 'nombre_archivo'), ('data', 'datos')),
    'senas_precargadas': (('sha256', 'huella_sha256'), ('label', 'etiqueta'),
                          ('kind', 'tipo'), ('features_json', 'rasgos_json')),
}
CLAVES_MODELO = {
    'labels': 'etiquetas',
    'inputWeights': 'pesos_entrada',
    'hiddenBiases': 'sesgos_ocultos',
    'outputWeights': 'pesos_salida',
    'outputBiases': 'sesgos_salida',
}


def conectar():
    return pymysql.connect(
        host=os.getenv('TRADUCTOR_DB_HOST', '127.0.0.1'),
        user=os.getenv('TRADUCTOR_DB_USER', 'root'),
        password=os.getenv('TRADUCTOR_DB_PASSWORD', ''),
        database=os.getenv('TRADUCTOR_DB_NAME', 'traductor_senas'),
        charset='utf8mb4', connect_timeout=5,
    )


def tablas_presentes(cursor):
    cursor.execute('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()')
    return {fila[0] for fila in cursor.fetchall()}


def columnas_presentes(cursor, tabla):
    cursor.execute('SELECT COLUMN_NAME FROM information_schema.COLUMNS '
                   'WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s', (tabla,))
    return {fila[0] for fila in cursor.fetchall()}


def migrar_tablas(cursor):
    presentes = tablas_presentes(cursor)
    antiguas = {anterior for anterior, _ in CAMBIOS_TABLAS}
    nuevas = {nueva for _, nueva in CAMBIOS_TABLAS}
    if nuevas <= presentes and not antiguas.intersection(presentes):
        return
    if not antiguas <= presentes or nuevas.intersection(presentes):
        raise RuntimeError('El esquema está incompleto o mezclado. No se cambió ninguna tabla.')

    cursor.execute('SELECT TABLE_NAME, CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS '
                   'WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_TYPE=%s', ('FOREIGN KEY',))
    claves = set(cursor.fetchall())
    if ('sign_motions', 'motion_class_fk') in claves:
        cursor.execute('ALTER TABLE sign_motions DROP FOREIGN KEY motion_class_fk')
    if ('sign_classes', 'sign_classes_profile_fk') in claves:
        cursor.execute('ALTER TABLE sign_classes DROP FOREIGN KEY sign_classes_profile_fk')
    cursor.execute('SHOW INDEX FROM sign_classes')
    indices = {fila[2] for fila in cursor.fetchall()}
    if 'sign_classes_profile_order' in indices:
        cursor.execute('ALTER TABLE sign_classes DROP INDEX sign_classes_profile_order')
    renombres = ', '.join(f'`{anterior}` TO `{nueva}`' for anterior, nueva in CAMBIOS_TABLAS)
    cursor.execute('RENAME TABLE ' + renombres)


def migrar_columnas(cursor):
    for tabla, cambios in CAMBIOS_COLUMNAS.items():
        presentes = columnas_presentes(cursor, tabla)
        for anterior, nueva in cambios:
            if anterior in presentes and nueva not in presentes:
                cursor.execute(f'ALTER TABLE `{tabla}` RENAME COLUMN `{anterior}` TO `{nueva}`')
                presentes.remove(anterior)
                presentes.add(nueva)
            elif nueva not in presentes:
                raise RuntimeError(f'No se encuentra la columna esperada `{tabla}`.`{anterior}`.')


def migrar_claves(cursor):
    cursor.execute('SELECT INDEX_NAME FROM information_schema.STATISTICS '
                   'WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s', ('senas',))
    indices = {fila[0] for fila in cursor.fetchall()}
    if 'senas_perfil_orden' not in indices:
        cursor.execute('ALTER TABLE senas ADD UNIQUE KEY senas_perfil_orden (id_perfil, orden)')

    cursor.execute('SELECT TABLE_NAME, CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS '
                   'WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_TYPE=%s', ('FOREIGN KEY',))
    claves = set(cursor.fetchall())
    if ('senas', 'fk_senas_perfil') not in claves:
        cursor.execute('ALTER TABLE senas ADD CONSTRAINT fk_senas_perfil '
                       'FOREIGN KEY (id_perfil) REFERENCES perfiles (id_perfil) ON DELETE CASCADE')
    if ('movimientos_senas', 'fk_movimientos_senas') not in claves:
        cursor.execute('ALTER TABLE movimientos_senas ADD CONSTRAINT fk_movimientos_senas '
                       'FOREIGN KEY (id_perfil, etiqueta) REFERENCES senas (id_perfil, etiqueta) ON DELETE CASCADE')


def migrar_tipos(cursor):
    cursor.execute("SHOW COLUMNS FROM senas_precargadas LIKE 'tipo'")
    tipo_columna = cursor.fetchone()[1]
    if "'static'" in tipo_columna or "'motion'" in tipo_columna:
        cursor.execute("ALTER TABLE senas_precargadas MODIFY tipo "
                       "ENUM('estatica','movimiento','static','motion') NOT NULL")
        cursor.execute("UPDATE senas_precargadas SET tipo=CASE tipo "
                       "WHEN 'static' THEN 'estatica' WHEN 'motion' THEN 'movimiento' ELSE tipo END")
        cursor.execute("ALTER TABLE senas_precargadas MODIFY tipo ENUM('estatica','movimiento') NOT NULL")
    elif "'estatica'" not in tipo_columna or "'movimiento'" not in tipo_columna:
        raise RuntimeError('Los tipos de seña precargada no coinciden con el esquema esperado.')


def traducir_modelos(cursor):
    cursor.execute('SELECT id_perfil, modelo_json FROM perfiles WHERE modelo_json IS NOT NULL')
    modelos = 0
    for id_perfil, texto_modelo in cursor.fetchall():
        modelo = json.loads(texto_modelo)
        cambio = False
        for ingles, espanol in CLAVES_MODELO.items():
            if ingles in modelo and espanol not in modelo:
                modelo[espanol] = modelo.pop(ingles)
                cambio = True
        if cambio:
            cursor.execute('UPDATE perfiles SET modelo_json=%s WHERE id_perfil=%s',
                           (json.dumps(modelo, separators=(',', ':'), allow_nan=False), id_perfil))
            modelos += 1
    return modelos


def contar(cursor, tabla):
    cursor.execute(f'SELECT COUNT(*) FROM `{tabla}`')
    return cursor.fetchone()[0]


def main():
    with conectar() as base, base.cursor() as cursor:
        migrar_tablas(cursor)
        migrar_columnas(cursor)
        migrar_tipos(cursor)
        migrar_claves(cursor)
        modelos = traducir_modelos(cursor)
        base.commit()
        resumen = {tabla: contar(cursor, tabla) for _, tabla in CAMBIOS_TABLAS}
    print('Esquema en español aplicado; los datos existentes se conservaron.')
    print('Perfiles: {perfiles}; señas: {senas}; movimientos: {movimientos_senas}; '
          'plantillas precargadas: {senas_precargadas}; partes ZIP: {archivos_preentrenamiento}.'.format(**resumen))
    print(f'Modelos personalizados traducidos: {modelos}.')


if __name__ == '__main__':
    main()
