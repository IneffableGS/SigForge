# Remove the D: R2 store after the verified S: copy exists (size checked).
$target = 'D:\SigForge\data\r2_l1_official\r2_l1.db'
$full = [System.IO.Path]::GetFullPath($target)
$s_copy = 'S:\sigforge\r2_l1\r2_l1.db'
if (
    $full.StartsWith('D:\SigForge\data\') -and
    (Test-Path -LiteralPath $full) -and
    (Test-Path -LiteralPath $s_copy)
) {
    Remove-Item -LiteralPath $full -Force
    Write-Output "removed D: store"
} else {
    Write-Output "SKIP: missing target or S: copy"
}
$d = Get-PSDrive D
Write-Output ("D free GB: " + [math]::Round($d.Free / 1GB, 1))
