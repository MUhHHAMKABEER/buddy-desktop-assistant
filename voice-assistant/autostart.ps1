# Start Buddy the moment you sign in to Windows. Run with -Remove to turn that off.
# A sign-in task, because Windows starts the programs in the Startup folder minutes later when it is busy.
param([switch]$Remove)
$name = 'Buddy'
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Buddy.lnk'
if ($Remove) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
    if (Test-Path $link) { Remove-Item $link }
    Write-Host "Buddy no longer starts with Windows."
    return
}
$exe = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$me = "$env:USERDOMAIN\$env:USERNAME"
try {
    $action = New-ScheduledTaskAction -Execute $exe -Argument 'buddy.py' -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $me
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Priority 4
    $who = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $who -Force -ErrorAction Stop | Out-Null
    Write-Host "Buddy starts as soon as you sign in (task '$name')."
} catch {
    Write-Host "Windows did not allow the sign-in task: $($_.Exception.Message)"
    Write-Host "Using the Startup folder instead."
}
# kept as well: if the task ever fails he still comes up, and a second Buddy closes itself
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = $exe
$s.Arguments = 'buddy.py'
$s.WorkingDirectory = $PSScriptRoot
$s.Description = 'Buddy desktop assistant'
$s.Save()
