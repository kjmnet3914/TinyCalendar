$WshShell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "TinyCalendar.lnk"
$lnk = $WshShell.CreateShortcut($lnkPath)
$lnk.TargetPath = "C:\Users\user\AppData\Local\Programs\Python\Python313\pythonw.exe"
$lnk.Arguments = "d:\0_proj\code26\TinyCanlender\main.py"
$lnk.WorkingDirectory = "d:\0_proj\code26\TinyCanlender"
$lnk.Description = "TinyCalendar"
$lnk.Save()
Write-Host "바로가기 생성: $lnkPath"
