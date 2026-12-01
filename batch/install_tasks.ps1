# Cai lich chay batch TMS QA vao Windows Task Scheduler (idempotent: chay lai se ghi de).
#   18:00 hang ngay -> "TMS_QA_Batch_Evening"   (khung 18:00-22:00)
#   04:00 hang ngay -> "TMS_QA_Batch_Morning"   (khung 04:00-06:00)
# Chay: powershell -ExecutionPolicy Bypass -File install_tasks.ps1
# Chi chay khi ban dang dang nhap Windows (khong can luu mat khau Windows). May co the o che do sleep: task se danh thuc may.

$ErrorActionPreference = "Stop"
$batchDir = $PSScriptRoot
$rootDir   = Split-Path $batchDir -Parent
$runner   = Join-Path $batchDir "run_batch.py"

# Dung dung Python dang chay script (KHONG dung WindowsApps\pythonw.exe - do chi la loi tat cua Microsoft Store).
# pythonw.exe = cung thu muc voi python.exe, khong bat cua so console.
$exe = (& python.exe -c "import sys; print(sys.executable)").Trim()
if (-not $exe -or -not (Test-Path $exe)) { throw "Khong xac dinh duoc Python dang dung" }
if ($exe -like "*\WindowsApps\*") { throw "python.exe dang tro toi loi tat Microsoft Store ($exe). Hay chay lai voi Python that." }
$py = Join-Path (Split-Path $exe -Parent) "pythonw.exe"
if (-not (Test-Path $py)) { throw "Khong tim thay pythonw.exe canh $exe" }
Write-Host "Dung Python: $py"

function Register-Batch($name, $at, $slot) {
    $action    = New-ScheduledTaskAction -Execute $py -Argument ('"{0}" --slot {1}' -f $runner, $slot) -WorkingDirectory $rootDir
    $trigger   = New-ScheduledTaskTrigger -Daily -At $at
    $settings  = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                   -ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
        -Description "TMS QA batch (chi doc) - $slot" -Force | Out-Null
    Write-Host "Da dang ky: $name luc $at"
}

Register-Batch "TMS_QA_Batch_Evening" "18:00" "evening"
Register-Batch "TMS_QA_Batch_Morning" "04:00" "morning"

# Quet y/n upload Drive: moi 5 phut chay "--watch" (thoat ngay neu khong co loi de nghi dang cho; batch cung tu bat watcher khi gui loi de nghi)
$wAction   = New-ScheduledTaskAction -Execute $py -Argument ('"{0}" --watch' -f $runner) -WorkingDirectory $rootDir
$wTrigger  = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$wSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
                -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$wPrincipal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "TMS_QA_PublishWatch" -Action $wAction -Trigger $wTrigger -Settings $wSettings -Principal $wPrincipal `
    -Description "TMS QA: quet y/n de upload Drive + ghi Sheet" -Force | Out-Null
Write-Host "Da dang ky: TMS_QA_PublishWatch (moi 5 phut)"
Get-ScheduledTask -TaskName "TMS_QA_*" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime | Format-Table -AutoSize
