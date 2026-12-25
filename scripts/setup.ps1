# Creates .env with random secrets. An existing .env is never changed.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$target = Join-Path $root '.env'
if (Test-Path $target) { Write-Host '.env already exists, so nothing was changed.'; exit 0 }

$generator = [Security.Cryptography.RandomNumberGenerator]::Create()
function New-Secret([int]$Size) {
    $bytes = New-Object byte[] $Size
    $generator.GetBytes($bytes)
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}
$text = [IO.File]::ReadAllText((Join-Path $root '.env.example'))
foreach ($item in @(@('POSTGRES_PASSWORD', 24), @('JWT_SECRET', 32), @('MASTER_KEY', 32), @('BESU_SIGNER_KEY', 32))) {
    $text = $text -replace "(?m)^$($item[0])=(?=\r?$)", "$($item[0])=$(New-Secret $item[1])"
}
[IO.File]::WriteAllText($target, $text, (New-Object Text.UTF8Encoding $false))
Write-Host 'Created .env with new random secrets. Keep a copy of MASTER_KEY: without it, stored evidence cannot be opened.'
