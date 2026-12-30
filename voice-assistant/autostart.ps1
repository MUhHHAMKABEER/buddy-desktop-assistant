# Start Buddy when you sign in to Windows. Run with -Remove to turn that off.
param([switch]$Remove)
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Buddy.lnk'
if ($Remove) {
    if (Test-Path $link) { Remove-Item $link }
    Write-Host "Buddy no longer starts with Windows."
    return
}
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$s.Arguments = 'buddy.py'
$s.WorkingDirectory = $PSScriptRoot
$s.Description = 'Buddy desktop assistant'
$s.Save()
Write-Host "Buddy will start with Windows: $link -> $($s.TargetPath) $($s.Arguments)"
