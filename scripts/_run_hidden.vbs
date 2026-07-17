' DEPRECATED: use _sigforge_launch.vbs (pythonw only, no PowerShell flash).
' Launch a PowerShell script with no visible window (for Task Scheduler).
' Usage: wscript.exe //Nologo _run_hidden.vbs "D:\path\script.ps1" "D:\working\dir"

If WScript.Arguments.Count < 1 Then WScript.Quit 1

scriptPath = WScript.Arguments(0)
workingDir = ""
If WScript.Arguments.Count >= 2 Then workingDir = WScript.Arguments(1)

cmd = "powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File """ & scriptPath & """"

Set shell = CreateObject("WScript.Shell")
If Len(workingDir) > 0 Then shell.CurrentDirectory = workingDir
shell.Run cmd, 0, True
