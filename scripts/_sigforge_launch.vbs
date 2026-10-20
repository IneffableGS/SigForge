' Run the sf CLI (sigforge.cli.main) via pythonw with no console window (Task Scheduler safe).
' Usage: wscript.exe //Nologo _sigforge_launch.vbs admin fill-ingest
' Prerequisite: scripts\_ensure_pythonw_path.ps1 (writes .pythonw_path)

Option Explicit

Dim fso, shell, scriptsDir, repoRoot, pathFile, stream, pythonw, cmd, i, arg

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptsDir = fso.GetParentFolderName(WScript.ScriptFullName)
repoRoot = fso.GetParentFolderName(scriptsDir)
pathFile = scriptsDir & "\.pythonw_path"

If Not fso.FileExists(pathFile) Then
    WScript.Echo "Missing scripts\.pythonw_path — run scripts\_ensure_pythonw_path.ps1 once."
    WScript.Quit 1
End If

Set stream = fso.OpenTextFile(pathFile, 1)
pythonw = Trim(stream.ReadAll())
stream.Close

If Len(pythonw) = 0 Or Not fso.FileExists(pythonw) Then
    WScript.Echo "Invalid pythonw path in scripts\.pythonw_path — re-run _ensure_pythonw_path.ps1"
    WScript.Quit 1
End If

Dim pythonExe
pythonExe = ""
If LCase(Right(pythonw, 11)) = "pythonw.exe" Then
    pythonExe = Left(pythonw, Len(pythonw) - 11) & "python.exe"
End If
If Len(pythonExe) > 0 And fso.FileExists(pythonExe) Then
    pythonw = pythonExe
End If

If WScript.Arguments.Count = 0 Then
    WScript.Echo "Usage: wscript //Nologo _sigforge_launch.vbs <sf-args...>"
    WScript.Quit 1
End If

cmd = """" & pythonw & """ -m sigforge.cli.main"
For i = 0 To WScript.Arguments.Count - 1
    arg = WScript.Arguments(i)
    cmd = cmd & " """ & Replace(arg, """", """""") & """"
Next

shell.CurrentDirectory = repoRoot
shell.Run cmd, 0, True
