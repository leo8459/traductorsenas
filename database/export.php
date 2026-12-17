<?php
declare(strict_types=1);

// Esta herramienta solo se ejecuta desde la terminal.
if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}

$config = require __DIR__ . '/../api/config.php';
$db = new PDO(
    "mysql:host={$config['host']};dbname={$config['name']};charset=utf8mb4",
    $config['user'],
    $config['password'],
    [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC]
);
$db->exec("SET SESSION time_zone = '+00:00'");
$db->exec('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ');
$db->beginTransaction();
$profiles = $db->query('SELECT id, model_json, updated_at FROM sign_profiles ORDER BY id')->fetchAll();
if (!$profiles) {
    throw new RuntimeException('No hay perfiles para exportar. Se conserva el archivo anterior.');
}

$sql = [
    '-- Copia privada del traductor de señas. Contiene identificadores y coordenadas de las manos.',
    '-- Generada en UTC el ' . gmdate('Y-m-d H:i:s') . ' con database/export.php.',
    '-- Se restauran únicamente los perfiles ausentes. Los existentes se conservan completos.',
    'SET NAMES utf8mb4;',
    'CREATE DATABASE IF NOT EXISTS `traductor_senas` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;',
    'USE `traductor_senas`;',
    '',
];
foreach (['sign_profiles', 'sign_classes', 'sign_motions', 'pretraining_archive', 'pretraining_signs'] as $table) {
    $ddl = $db->query("SHOW CREATE TABLE `$table`")->fetchColumn(1);
    $sql[] = preg_replace('/^CREATE TABLE /', 'CREATE TABLE IF NOT EXISTS ', $ddl) . ';';
    $sql[] = '';
}

$sql[] = 'SET @lsb_zona_anterior = @@SESSION.time_zone;';
$sql[] = "SET SESSION time_zone = '+00:00';";
$sql[] = 'START TRANSACTION;';
$signs = $db->prepare('SELECT label, class_order, samples_json FROM sign_classes WHERE profile_id = ? ORDER BY class_order');
$motions = $db->prepare('SELECT label, recording_no, trajectory_json FROM sign_motions WHERE profile_id = ? ORDER BY label, recording_no');
$classCount = $sampleCount = 0;
foreach ($profiles as $profile) {
    $model = $profile['model_json'] === null ? 'NULL' : $db->quote($profile['model_json']);
    $date = $db->quote($profile['updated_at']);
    $sql[] = '';
    $sql[] = 'SET @lsb_perfil = ' . $db->quote($profile['id']) . ';';
    $sql[] = 'SET @lsb_importar = NOT EXISTS (SELECT 1 FROM `sign_profiles` WHERE `id` = @lsb_perfil);';
    $sql[] = 'INSERT INTO `sign_profiles` (`id`, `model_json`, `updated_at`)';
    $sql[] = "SELECT @lsb_perfil, $model, $date WHERE @lsb_importar;";

    $signs->execute([$profile['id']]);
    foreach ($signs as $sign) {
        $label = $db->quote($sign['label']);
        $order = (int) $sign['class_order'];
        $count = count(json_decode($sign['samples_json'], true, 512, JSON_THROW_ON_ERROR));
        // Una muestra por línea, sin cambiar la precisión de las coordenadas.
        $samples = str_replace('],[', "],',\n    '[", $db->quote($sign['samples_json']));
        $sql[] = '';
        $sql[] = "-- Seña $label con $count ejemplos.";
        $sql[] = 'INSERT INTO `sign_classes` (`profile_id`, `label`, `class_order`, `samples_json`)';
        $sql[] = "SELECT @lsb_perfil, $label, $order, CONCAT(\n    $samples\n) WHERE @lsb_importar;";
        $classCount++;
        $sampleCount += $count;
    }
    $motions->execute([$profile['id']]);
    foreach ($motions as $motion) {
        $label = $db->quote($motion['label']);
        $number = (int) $motion['recording_no'];
        $trace = $db->quote($motion['trajectory_json']);
        $sql[] = 'INSERT INTO sign_motions (profile_id, label, recording_no, trajectory_json)';
        $sql[] = "SELECT @lsb_perfil, $label, $number, $trace WHERE @lsb_importar;";
    }
}
$sql[] = '';
$sql[] = '-- Archivo de preentrenamiento en partes para respetar max_allowed_packet.';
$parts = $db->query('SELECT * FROM pretraining_archive ORDER BY sha256, part_no');
foreach ($parts as $part) {
    $hash = $db->quote($part['sha256']);
    $number = (int) $part['part_no'];
    $filename = $db->quote($part['filename']);
    $data = base64_encode($part['data']);
    $sql[] = "INSERT INTO pretraining_archive (sha256, part_no, filename, data)";
    $sql[] = "VALUES ($hash, $number, $filename, FROM_BASE64('$data'))";
    $sql[] = 'ON DUPLICATE KEY UPDATE sha256 = VALUES(sha256);';
}
$templates = $db->query('SELECT * FROM pretraining_signs ORDER BY sha256, label');
$templateCount = 0;
foreach ($templates as $row) {
    $hash = $db->quote($row['sha256']);
    $label = $db->quote($row['label']);
    $kind = $db->quote($row['kind']);
    $features = $row['features_json'] === null ? 'NULL' : $db->quote($row['features_json']);
    $sql[] = 'INSERT INTO pretraining_signs (sha256, label, kind, features_json)';
    $sql[] = "VALUES ($hash, $label, $kind, $features)";
    $sql[] = 'ON DUPLICATE KEY UPDATE sha256 = VALUES(sha256);';
    $templateCount++;
}
$db->commit();
$sql[] = '';
$sql[] = 'COMMIT;';
$sql[] = 'SET SESSION time_zone = @lsb_zona_anterior;';
$sql[] = 'SET @lsb_perfil = NULL, @lsb_importar = NULL, @lsb_zona_anterior = NULL;';
$sql[] = "-- Total de señas guardadas $classCount. Total de ejemplos $sampleCount.";

$contents = implode("\n", $sql) . "\n";
$path = __DIR__ . '/schema.sql';
$temp = tempnam(__DIR__, 'lsb');
try {
    if (file_put_contents($temp, $contents) !== strlen($contents) || !rename($temp, $path)) {
        throw new RuntimeException('No se pudo actualizar database/schema.sql.');
    }
} finally {
    if (is_file($temp)) {
        unlink($temp);
    }
}
printf("database/schema.sql actualizado con %d perfiles, %d señas y %d ejemplos.\n", count($profiles), $classCount, $sampleCount);
printf("Se incluyeron %d imágenes de preentrenamiento y sus archivos ZIP.\n", $templateCount);
