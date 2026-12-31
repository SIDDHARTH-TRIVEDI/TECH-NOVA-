# Run this once if your installation is older than the four validators. It keeps every block and record, adds three
# validators, and adds test ETH for MetaMask. Running it again is safe.
Set-Location (Split-Path $PSScriptRoot -Parent)
$nodes = 'besu', 'besu-2', 'besu-3', 'besu-4'
$steps = @(
    @('build'), # first, so that nothing is touched when a download fails
    @('up', '-d', '--wait', 'besu'),
    @('run', '--rm', '--no-deps', 'besu-init', 'test-eth'),
    (@('stop') + $nodes),
    @('run', '--rm', '--no-deps', 'besu-init', 'copy-blocks'),
    @('up', '-d', '--wait'),
    @('logs', '--no-log-prefix', '--tail', '1', 'besu-validators')
)
foreach ($step in $steps) {
    docker compose @step
    if ($LASTEXITCODE -ne 0) { Write-Host "Stopped at: docker compose $($step -join ' ')"; exit 1 }
}
