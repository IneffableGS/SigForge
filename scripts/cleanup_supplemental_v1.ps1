# Remove the first supplemental sampling attempt (poor month/symbol spread)
# before re-running with the corrected month-major round-robin ordering.
$targets = @(
    'D:\SigForge\data\r2_supplemental\supplemental_l1.db',
    'D:\SigForge\data\r2_supplemental\evidence\supplemental_manifest.json'
)
foreach ($t in $targets) {
    $full = [System.IO.Path]::GetFullPath($t)
    if ($full.StartsWith('D:\SigForge\data\r2_supplemental\') -and (Test-Path -LiteralPath $full)) {
        Remove-Item -LiteralPath $full -Force
        Write-Output "removed $full"
    }
}
