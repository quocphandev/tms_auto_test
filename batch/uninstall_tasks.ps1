# Go lich batch TMS QA khoi Task Scheduler.
# Chay: powershell -ExecutionPolicy Bypass -File uninstall_tasks.ps1
foreach ($n in "TMS_QA_Batch_Evening", "TMS_QA_Batch_Morning") {
    if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $n -Confirm:$false
        Write-Host "Da go: $n"
    } else {
        Write-Host "Khong co: $n"
    }
}
