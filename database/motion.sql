CREATE TABLE IF NOT EXISTS movimientos_senas (
    id_perfil CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    etiqueta VARCHAR(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
    numero_grabacion TINYINT UNSIGNED NOT NULL,
    trayectoria_json LONGTEXT NOT NULL,
    PRIMARY KEY (id_perfil, etiqueta, numero_grabacion),
    CONSTRAINT fk_movimientos_senas FOREIGN KEY (id_perfil, etiqueta)
        REFERENCES senas (id_perfil, etiqueta) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
