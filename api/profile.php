<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

const MAX_LABELS = 39; // 27 letras, LL y los números del 0 al 10.

function respond(int $status, array $body): never
{
    http_response_code($status);
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE);
    exit;
}

function validNumberList(mixed $values, int $length): bool
{
    if (!is_array($values) || count($values) !== $length) {
        return false;
    }
    foreach ($values as $value) {
        if ((!is_int($value) && !is_float($value)) || !is_finite((float) $value)) {
            return false;
        }
    }
    return true;
}

function validSign(string $label): bool
{
    return preg_match('/\A(?:[A-ZÑ]|LL|[0-9]|10)\z/u', $label) === 1;
}

function validMotions(string $label, mixed $motions): bool
{
    if ($motions === []) return true;
    if (!in_array($label, ['LL', 'J', 'Ñ', 'Z', '10'], true) ||
        !is_array($motions) || !array_is_list($motions) || count($motions) > 20) return false;
    foreach ($motions as $trace) {
        if (!is_array($trace) || !array_is_list($trace) || count($trace) !== 16) return false;
        foreach ($trace as $row) {
            if (!validNumberList($row, 65) || !array_is_list($row) || min($row) < -12 || max($row) > 12) return false;
        }
    }
    return true;
}

function validProfile(mixed $profile): bool
{
    if (!is_array($profile) || !isset($profile['classes']) || !is_array($profile['classes']) || count($profile['classes']) > MAX_LABELS) {
        return false;
    }

    $classLabels = [];
    foreach ($profile['classes'] as $class) {
        if (!is_array($class) || !isset($class['label'], $class['samples']) ||
            !is_string($class['label']) || !validSign($class['label']) ||
            !validMotions($class['label'], $class['motions'] ?? []) ||
            !is_array($class['samples']) || count($class['samples']) > 180 || in_array($class['label'], $classLabels, true)) {
            return false;
        }
        $classLabels[] = $class['label'];
        foreach ($class['samples'] as $sample) {
            if (!validNumberList($sample, 131)) {
                return false;
            }
        }
    }

    $model = $profile['model'] ?? null;
    if ($model === null) {
        return true;
    }
    if (!is_array($model) || !isset($model['labels']) || !is_array($model['labels']) ||
        count($model['labels']) < 2 || count($model['labels']) > MAX_LABELS) {
        return false;
    }
    foreach ($model['labels'] as $label) {
        if (!is_string($label) || !in_array($label, $classLabels, true)) {
            return false;
        }
    }
    if (count(array_unique($model['labels'])) !== count($model['labels'])) {
        return false;
    }

    $labelCount = count($model['labels']);
    return validNumberList($model['inputWeights'] ?? null, 32 * 131) &&
        validNumberList($model['hiddenBiases'] ?? null, 32) &&
        validNumberList($model['outputWeights'] ?? null, $labelCount * 32) &&
        validNumberList($model['outputBiases'] ?? null, $labelCount);
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if (!in_array($method, ['GET', 'PUT'], true)) {
    header('Allow: GET, PUT');
    respond(405, ['error' => 'Método no permitido.']);
}

$profileId = $_GET['id'] ?? '';
if (!is_string($profileId) || !preg_match('/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i', $profileId)) {
    respond(400, ['error' => 'Identificador de perfil inválido.']);
}

try {
    $config = require __DIR__ . '/config.php';
    $dsn = sprintf('mysql:host=%s;dbname=%s;charset=utf8mb4', $config['host'], $config['name']);
    $pdo = new PDO($dsn, $config['user'], $config['password'], [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES => false,
    ]);

    if ($method === 'GET') {
        $statement = $pdo->prepare('SELECT model_json FROM sign_profiles WHERE id = :id');
        $statement->execute(['id' => $profileId]);
        $row = $statement->fetch();
        if (!$row) {
            respond(200, ['profile' => null]);
        }
        $classesStatement = $pdo->prepare(
            'SELECT label, samples_json FROM sign_classes WHERE profile_id = :id ORDER BY class_order'
        );
        $classesStatement->execute(['id' => $profileId]);
        $motionQuery = $pdo->prepare('SELECT label, trajectory_json FROM sign_motions WHERE profile_id = :id ORDER BY label, recording_no');
        $motionQuery->execute(['id' => $profileId]);
        $motions = [];
        foreach ($motionQuery as $recording) {
            $motions[$recording['label']][] = json_decode($recording['trajectory_json'], true, 512, JSON_THROW_ON_ERROR);
        }
        $classes = [];
        foreach ($classesStatement as $class) {
            $label = mb_strtoupper(trim($class['label']), 'UTF-8');
            if (validSign($label)) {
                $classes[] = ['label' => $label, 'samples' => json_decode($class['samples_json'], true),
                    'motions' => $motions[$label] ?? []];
            }
        }
        $model = $row['model_json'] === null ? null : json_decode($row['model_json'], true);
        if ($model !== null) {
            $model['labels'] = array_map(static fn (string $label): string => mb_strtoupper(trim($label), 'UTF-8'), $model['labels']);
            if (array_diff($model['labels'], array_column($classes, 'label'))) {
                $model = null;
            }
        }
        respond(200, ['profile' => [
            'classes' => $classes,
            'model' => $model,
        ]]);
    }

    $raw = file_get_contents('php://input');
    if ($raw === false || strlen($raw) > 32 * 1024 * 1024) {
        respond(413, ['error' => 'El perfil supera el tamaño permitido.']);
    }
    $profile = json_decode($raw, true);
    if (json_last_error() !== JSON_ERROR_NONE || !validProfile($profile)) {
        respond(422, ['error' => 'Revisa los ejemplos. Solo se admiten letras de la A a la Z, Ñ, LL y números del 0 al 10.']);
    }

    $pdo->beginTransaction();
    $profileStatement = $pdo->prepare(
        'INSERT INTO sign_profiles (id, model_json) VALUES (:id, :model) '
        . 'ON DUPLICATE KEY UPDATE model_json = VALUES(model_json), updated_at = CURRENT_TIMESTAMP'
    );
    $profileStatement->execute([
        'id' => $profileId,
        'model' => ($profile['model'] ?? null) === null
            ? null
            : json_encode($profile['model'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
    ]);

    // Keep earlier, out-of-scope signs and their unique class_order slots intact.
    $existing = $pdo->prepare('SELECT label, class_order FROM sign_classes WHERE profile_id = :id FOR UPDATE');
    $existing->execute(['id' => $profileId]);
    $reserved = [];
    $deleteStatement = $pdo->prepare('DELETE FROM sign_classes WHERE profile_id = :id AND label = :label');
    foreach ($existing->fetchAll() as $class) {
        if (validSign(mb_strtoupper(trim($class['label']), 'UTF-8'))) {
            $deleteStatement->execute(['id' => $profileId, 'label' => $class['label']]);
        } else {
            $reserved[$class['class_order']] = true;
        }
    }
    $classStatement = $pdo->prepare(
        'INSERT INTO sign_classes (profile_id, label, class_order, samples_json) '
        . 'VALUES (:id, :label, :class_order, :samples)'
    );
    $insertMotion = $pdo->prepare('INSERT INTO sign_motions (profile_id, label, recording_no, trajectory_json) VALUES (?, ?, ?, ?)');
    $order = 0;
    foreach ($profile['classes'] as $class) {
        while (isset($reserved[$order])) {
            $order++;
        }
        $classStatement->execute([
            'id' => $profileId,
            'label' => $class['label'],
            'class_order' => $order++,
            'samples' => json_encode($class['samples'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
        ]);
        foreach ($class['motions'] ?? [] as $index => $trace) {
            $insertMotion->execute([$profileId, $class['label'], $index, json_encode($trace, JSON_THROW_ON_ERROR)]);
        }
    }
    $pdo->commit();
    respond(200, ['saved' => true]);
} catch (PDOException $error) {
    if (isset($pdo) && $pdo->inTransaction()) {
        $pdo->rollBack();
    }
    error_log('MySQL del traductor: ' . $error->getMessage());
    respond(503, ['error' => 'No se pudo acceder a MySQL. Verifica que el servidor esté iniciado y la base traductor_senas creada.']);
} catch (Throwable $error) {
    error_log('API del traductor: ' . $error->getMessage());
    respond(500, ['error' => 'No se pudo procesar el perfil.']);
}
