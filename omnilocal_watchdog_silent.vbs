' Silent launcher for OmniLocal Watchdog (prevents console window flash)
Option Explicit
Dim fso, sh, repoRoot, watchdog
Set fso = CreateObject("Scripting.FileSystemObject")
repoRoot = fso.GetParentFolderName(WScript.ScriptFullName)
watchdog = fso.BuildPath(repoRoot, "omnilocal_watchdog.ps1")
Set sh = CreateObject("WScript.Shell")
sh.Run "powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & watchdog & """", 0, False
