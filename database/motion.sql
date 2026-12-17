CREATE TABLE IF NOT EXISTS sign_motions (
    profile_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    label VARCHAR(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
    recording_no TINYINT UNSIGNED NOT NULL,
    trajectory_json LONGTEXT NOT NULL,
    PRIMARY KEY (profile_id, label, recording_no),
    CONSTRAINT motion_class_fk FOREIGN KEY (profile_id, label)
        REFERENCES sign_classes (profile_id, label) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
