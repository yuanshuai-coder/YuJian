$ErrorActionPreference = 'Stop'
$envPath = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
if (Test-Path -LiteralPath $envPath) {
    Write-Output '.env already exists.'
    return
}

$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $config = foreach ($name in 'MYSQL_PASSWORD', 'MYSQL_ROOT_PASSWORD', 'REDIS_PASSWORD', 'MINIO_ROOT_PASSWORD') {
        $bytes = New-Object byte[] 24
        $rng.GetBytes($bytes)
        $secret = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
        "$name=$secret"
    }
    $config += 'MINIO_ROOT_USER=house_admin'
    $stream = [System.IO.File]::Open($envPath, 'CreateNew', 'Write')
    try {
        $encoded = [System.Text.Encoding]::UTF8.GetBytes(($config -join "`n") + "`n")
        $stream.Write($encoded, 0, $encoded.Length)
    } finally {
        $stream.Dispose()
    }
    Write-Output 'Created .env with local credentials.'
} finally {
    $rng.Dispose()
}
