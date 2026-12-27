Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
folder = fs.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = folder
On Error Resume Next
shell.Run "pythonw.exe """ & folder & "\run.py""", 0, False
If Err.Number <> 0 Then
    MsgBox "Could not start Python. Use Start Nodra.bat to see the error.", 16, "Nodra"
End If
