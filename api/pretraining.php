<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    header('Allow: GET');
    http_response_code(405);
    echo '{"error":"Usa GET."}';
    exit;
}

try {
    $config = require __DIR__ . '/config.php';
    $db = new PDO(
        "mysql:host={$config['host']};dbname={$config['name']};charset=utf8mb4",
        $config['user'], $config['password'],
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]
    );
    // Las plantillas son compartidas. Nunca se consultan perfiles ni el ZIP.
    $rows = $db->query('SELECT label, kind, features_json FROM pretraining_signs ORDER BY label, sha256');
    $classes = $motion = [];
    foreach ($rows as $row) {
        $label = $row['label'];
        if ($row['kind'] === 'motion') {
            $motion[$label] = $label;
            continue;
        }
        $classes[$label]['label'] = $label;
        $classes[$label]['samples'][] = json_decode($row['features_json'], true, 512, JSON_THROW_ON_ERROR);
    }
    echo json_encode(['classes' => array_values($classes), 'motion' => array_values($motion)], JSON_THROW_ON_ERROR);
} catch (Throwable $error) {
    http_response_code(503);
    echo '{"error":"No se pudo cargar el preentrenamiento."}';
}
