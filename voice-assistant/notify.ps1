# Passes new Windows notifications of the chosen apps on to Buddy, one line of base64 JSON each. Reads only; changes and stores nothing.
param([string]$Apps = 'whatsapp', [int]$Every = 2500)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.UI.Notifications.Management.UserNotificationListener, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.UI.Notifications.UserNotification, Windows.UI.Notifications, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($operation, [type]$kind) {
    $task = $asTask.MakeGenericMethod($kind).Invoke($null, @($operation))
    [void]$task.Wait(10000)
    $task.Result
}
$listener = [Windows.UI.Notifications.Management.UserNotificationListener]::Current
$access = Wait-For $listener.RequestAccessAsync() ([Windows.UI.Notifications.Management.UserNotificationListenerAccessStatus])
[Console]::Out.WriteLine("READY $access")
[Console]::Out.Flush()
if ("$access" -ne 'Allowed') { exit 1 }

$seen = New-Object 'System.Collections.Generic.HashSet[uint32]'
$first = $true
while ($true) {
    $all = Wait-For $listener.GetNotificationsAsync([Windows.UI.Notifications.NotificationKinds]::Toast) ([System.Collections.Generic.IReadOnlyList[Windows.UI.Notifications.UserNotification]])
    foreach ($n in $all) {
        if (-not $seen.Add($n.Id) -or $first) { continue }          # what was there before Buddy started is old news
        try {
            $app = "$($n.AppInfo.AppUserModelId)"                   # the app itself, not what a web page calls itself
            if ($app -notmatch $Apps) { continue }
            $binding = $n.Notification.Visual.GetBinding([Windows.UI.Notifications.KnownNotificationBindings]::ToastGeneric)
            $texts = @(if ($binding) { $binding.GetTextElements() | ForEach-Object { $_.Text } })
            $json = ConvertTo-Json @{ app = $app; texts = $texts } -Compress
            [Console]::Out.WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json)))
            [Console]::Out.Flush()
        } catch { }
    }
    $first = $false
    Start-Sleep -Milliseconds $Every
}
