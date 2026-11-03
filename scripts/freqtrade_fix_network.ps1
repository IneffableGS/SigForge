# Fix Freqtrade + CCXT DNS issues on Windows (aiodns) and refresh local FT config
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

Write-Host "[fix] uninstall aiodns/pycares (aiohttp falls back to system DNS)"
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
pip uninstall -y aiodns pycares 2>&1 | Out-Null
$ErrorActionPreference = $prevEap
Write-Host "  done (already removed is OK)"

Write-Host "[fix] copy bundled leverage tiers (skip flaky testnet API)"
python scripts/freqtrade_copy_leverage_tiers.py

Write-Host "[fix] regenerate sigforge_testnet.local.json from template + .env"
python scripts/freqtrade_sync_keys.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[fix] DNS probe testnet.binancefuture.com"
try {
    $r = Resolve-DnsName testnet.binancefuture.com -ErrorAction Stop | Select-Object -First 1
    Write-Host "  OK: $($r.Name) -> $($r.IPAddress)"
} catch {
    Write-Host "  WARN: DNS failed for testnet.binancefuture.com — check VPN/proxy/firewall"
    Write-Host "  $_"
}

Write-Host "[fix] validate futures testnet API keys"
python scripts/validate_testnet.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nFix keys at https://testnet.binancefuture.com/ then re-run this script."
    exit $LASTEXITCODE
}

Write-Host "`nRetry FT:"
Write-Host "  sf admin freqtrade-start --testnet"
