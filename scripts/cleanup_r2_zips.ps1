# Remove downloaded official-archive zips after checksum verification + manifest
# recording. All files are re-downloadable from data.binance.vision; sha256 per
# file is recorded in evidence/acquisition_manifest.json. Frees ~2.8 GB.
$target = 'D:\SigForge\data\r2_l1_official\zips'
$full = [System.IO.Path]::GetFullPath($target)
if ($full.StartsWith('D:\SigForge\data\r2_l1_official\') -and (Test-Path -LiteralPath $full)) {
    $count = (Get-ChildItem -LiteralPath $full -Recurse -File | Measure-Object).Count
    Remove-Item -LiteralPath $full -Recurse -Force
    Write-Output "removed zips dir ($count files)"
} else {
    Write-Output "SKIP"
}
$d = Get-PSDrive D
Write-Output ("D free GB: " + [math]::Round($d.Free / 1GB, 1))
