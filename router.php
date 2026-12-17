<?php
declare(strict_types=1);

// El servidor integrado de PHP no lee las reglas de Apache de .htaccess.
if (PHP_SAPI !== 'cli-server') {
    http_response_code(404);
    exit;
}

$path = rawurldecode(explode('?', $_SERVER['REQUEST_URI'], 2)[0]);
$path = str_replace('\\', '/', $path);
if (preg_match('~(?:^|/)(?:\.git|database)(?:/|$)|\.sql(?:/|$)~i', $path)) {
    http_response_code(403);
    exit;
}
return false;
