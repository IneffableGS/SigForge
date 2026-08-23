# Remove the failed partial snapshot (no manifest was written) to free S:.
$target = 'S:\sigforge\r2_l1\snapshot'
$full = [System.IO.Path]::GetFullPath($target)
if (
    $full.StartsWith('S:\sigforge\r2_l1\') -and
    (Test-Path -LiteralPath $full) -and
    -not (Test-Path -LiteralPath (Join-Path $full 'manifest.json'))
) {
    Remove-Item -LiteralPath $full -Recurse -Force
    Write-Output "removed partial snapshot"
} else {
    Write-Output "SKIP: missing or manifest present"
}
$s = Get-PSDrive S
Write-Output ("S free GB: " + [math]::Round($s.Free / 1GB, 1))
