<?php
declare(strict_types=1);

return [
    'host' => getenv('TRADUCTOR_DB_HOST') ?: '127.0.0.1',
    'name' => getenv('TRADUCTOR_DB_NAME') ?: 'traductor_senas',
    'user' => getenv('TRADUCTOR_DB_USER') ?: 'root',
    'password' => getenv('TRADUCTOR_DB_PASSWORD') ?: '',
];
