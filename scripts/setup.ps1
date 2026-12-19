# Set up money-dashboard on Windows: your private data folder, a daily refresh (Task Scheduler)
# and a "Money" shortcut on the Desktop. Safe to run again; it never overwrites your data.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 [-Hour 7] [-Minute 0]
param([int]$Hour = 7, [int]$Minute = 0)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $py) { Write-Host "Python 3.9+ not found. Install it from python.org (tick 'Add to PATH')."; exit 1 }
$pyw = Join-Path (Split-Path $py) "pythonw.exe"
if (-not (Test-Path $pyw)) { $pyw = $py }

New-Item -ItemType Directory -Force -Path data, logs | Out-Null
if (-not (Test-Path data\holdings.json)) { Copy-Item examples\holdings.example.json data\holdings.json; Write-Host "Created data\holdings.json (sample values: replace them)." }
if (-not (Test-Path data\plan.json)) { Copy-Item examples\plan.example.json data\plan.json; Write-Host "Created data\plan.json (sample values: replace them)." }
if (-not (Test-Path .private-patterns)) { Copy-Item scripts\private-patterns.example .private-patterns }

if (Test-Path .git) {
  # Git for Windows runs hooks with its bundled bash.
  Set-Content -Encoding ascii .git\hooks\pre-commit "#!/bin/bash`nexec `"`$(git rev-parse --show-toplevel)/scripts/check-private.sh`"`n"
  Set-Content -Encoding ascii .git\hooks\commit-msg "#!/bin/bash`nexec `"`$(git rev-parse --show-toplevel)/scripts/check-private.sh`" --msg `"`$1`"`n"
  Write-Host "Installed the privacy commit checks."
}

$action = New-ScheduledTaskAction -Execute $pyw -Argument "`"$Root\tracker.py`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($Hour).AddMinutes($Minute))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "money-dashboard daily" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host ("Daily refresh at {0:D2}:{1:D2} (runs later if the PC was off)." -f $Hour, $Minute)

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Money.lnk"))
$lnk.TargetPath = $pyw
$lnk.Arguments = "`"$Root\tracker.py`" --no-notify --open"
$lnk.WorkingDirectory = $Root
$lnk.Description = "Refresh prices and open your money dashboard"
$lnk.Save()
Write-Host "Added a Money shortcut to your Desktop."

& $py tracker.py --no-notify | Out-Null
Write-Host "First refresh done. Double-click Money on your Desktop."
