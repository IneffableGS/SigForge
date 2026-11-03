# Read-only health check of the SigForge scheduled tasks (OI-41).
#
# On 2026-10-28 every task action was rewritten to "conhost.exe --headless -NoProfile ..."
# (powershell.exe dropped): the tasks kept "running" for six days while nothing started.
# This check fails loudly on that and similar breakage:
#   * the action executable cannot be resolved;
#   * a conhost --headless action has no program as its first argument;
#   * the last run result is a launch failure (0x80070002 file not found, 0x80070003 path not found);
#   * the last run is older than twice the trigger's repetition interval.
# Changes nothing. Exit code 0 = all healthy, 1 = at least one problem.
#
# Usage: powershell -ExecutionPolicy Bypass -File scripts\ops\check_scheduled_tasks.ps1

$LaunchFailures = @{ 2147942402 = "0x80070002 file not found"; 2147942403 = "0x80070003 path not found" }
$problems = 0
$tasks = Get-ScheduledTask | Where-Object { $_.TaskName -like "SigForge*" } | Sort-Object TaskName
foreach ($t in $tasks) {
    $issues = @()
    $info = $t | Get-ScheduledTaskInfo
    foreach ($a in $t.Actions) {
        if (-not (Get-Command $a.Execute -ErrorAction SilentlyContinue)) {
            $issues += "executable not found: $($a.Execute)"
        }
        if ($a.Execute -match "conhost(\.exe)?$" -and $a.Arguments -match "^--headless\s+(\S+)") {
            $first = $Matches[1]
            if ($first.StartsWith("-") -or -not (Get-Command $first -ErrorAction SilentlyContinue)) {
                $issues += "conhost --headless has no program to start (first argument: '$first')"
            }
        }
    }
    if ($LaunchFailures.ContainsKey([int64]$info.LastTaskResult)) {
        $issues += "last run failed to launch: $($LaunchFailures[[int64]$info.LastTaskResult])"
    }
    $interval = ($t.Triggers | ForEach-Object { $_.Repetition.Interval } | Where-Object { $_ } | Select-Object -First 1)
    if ($t.State -ne "Disabled" -and $interval -and $info.LastRunTime.Year -gt 2000) {
        $limit = [System.Xml.XmlConvert]::ToTimeSpan($interval).TotalMinutes * 2
        $age = ((Get-Date) - $info.LastRunTime).TotalMinutes
        if ($age -gt $limit) { $issues += ("last run {0:N0} min ago (repeats every {1})" -f $age, $interval) }
    }
    if ($issues) {
        $problems++
        Write-Host ("FAIL {0}: {1}" -f $t.TaskName, ($issues -join "; ")) -ForegroundColor Red
    } else {
        Write-Host ("ok   {0} (last {1:yyyy-MM-dd HH:mm}, 0x{2:X})" -f $t.TaskName, $info.LastRunTime, $info.LastTaskResult)
    }
}
Write-Host ("{0} task(s), {1} with problems" -f @($tasks).Count, $problems)
exit ([int]($problems -gt 0))
