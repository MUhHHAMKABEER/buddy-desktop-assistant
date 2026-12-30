# Lists what can be clicked in the active window and on the taskbar, one JSON line per request (read by agent.py).
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, WindowsBase
Add-Type -Namespace B -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow(); [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern System.IntPtr FindWindow(string c, string w);'
[void][B.U]::SetProcessDPIAware()
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$A = [Windows.Automation.AutomationElement]
$types = 'Button','Edit','Hyperlink','ListItem','MenuItem','TabItem','CheckBox','RadioButton','ComboBox','TreeItem','Document','SplitButton','DataItem','Pane'
$cond = New-Object Windows.Automation.OrCondition ([Windows.Automation.Condition[]]($types | ForEach-Object {
  New-Object Windows.Automation.PropertyCondition ($A::ControlTypeProperty, [Windows.Automation.ControlType]::$_) }))
$cache = New-Object Windows.Automation.CacheRequest
foreach ($p in $A::NameProperty, $A::ControlTypeProperty, $A::BoundingRectangleProperty, $A::IsOffscreenProperty, $A::IsPasswordProperty, $A::ClassNameProperty) { $cache.Add($p) }
function Get-Items($handle, $where, $max) {
  if ($handle -eq [IntPtr]::Zero) { return }
  $scope = $cache.Activate()
  try { $found = $A::FromHandle($handle).FindAll([Windows.Automation.TreeScope]::Descendants, $cond) } finally { $scope.Dispose() }
  $n = 0
  foreach ($e in $found) {
    $c = $e.Cached; $r = $c.BoundingRectangle
    if ($c.IsOffscreen -or $r.IsEmpty -or $r.Width -lt 4 -or $r.Height -lt 4) { continue }
    $name = "$($c.Name)" -replace '\s+', ' '
    $type = $c.ControlType.ProgrammaticName -replace 'ControlType\.', ''
    if ($type -eq 'Pane') {          # older programs report their buttons and boxes as panes
      if ($c.ClassName -match 'EDIT') { $type = 'Edit' } elseif ($c.ClassName -match 'BUTTON') { $type = 'Button' }
      elseif ($c.ClassName -match 'COMBOBOX') { $type = 'ComboBox' } elseif ($c.ClassName -match 'LISTBOX|SysListView|SysTreeView') { $type = 'ListItem' }
      else { continue }
    }
    if (-not $name -and $type -notin 'Edit','Document','ComboBox') { continue }
    if ($name.Length -gt 60) { $name = $name.Substring(0, 60) }
    [pscustomobject]@{ type = $type; name = $name; where = $where; password = $c.IsPassword
                       x = [int]($r.X + $r.Width / 2); y = [int]($r.Y + $r.Height / 2) }
    if (++$n -ge $max) { break }
  }
}
while ($null -ne [Console]::In.ReadLine()) {
  try {
    $h = [B.U]::GetForegroundWindow()
    $win = $A::FromHandle($h).Current
    $items = @(Get-Items $h 'window' 130) + @(Get-Items ([B.U]::FindWindow('Shell_TrayWnd', $null)) 'taskbar' 20)
    $out = @{ title = $win.Name; class = $win.ClassName; items = $items }
  } catch { $out = @{ title = ''; class = ''; items = @(); error = "$_" } }
  [Console]::Out.WriteLine((ConvertTo-Json $out -Compress -Depth 4)); [Console]::Out.Flush()
}
