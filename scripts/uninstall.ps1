# Remove the daily task and the Desktop shortcut on Windows. Your data folder is left untouched.
Unregister-ScheduledTask -TaskName "money-dashboard daily" -Confirm:$false -ErrorAction SilentlyContinue
$lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Money.lnk"
if (Test-Path $lnk) { Move-Item $lnk $env:TEMP -Force }
Write-Host "Removed the daily task and the Money shortcut. Your data\ folder is still there."
