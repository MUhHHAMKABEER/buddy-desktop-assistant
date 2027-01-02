# Lists what can be clicked in the active window and on the taskbar, one JSON line per request (read by agent.py),
# and the tabs of your browsers (read by tabs.py).
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, WindowsBase
Add-Type -Namespace B -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow(); [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowLongW(System.IntPtr h, int i); [DllImport("user32.dll")] public static extern System.IntPtr FindWindow(string c, string w);'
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
# Browser tabs. "tabs 123 456": the tabs of these windows; "pick <id>": shows a tab, without the mouse; "site 123": the
# address of the tab in front, up to the first slash. Names and ids only, nothing inside the pages.
$D = [Windows.Automation.TreeScope]::Descendants
$T = [Windows.Automation.ControlType]
function Is-A($property, $value) { New-Object Windows.Automation.PropertyCondition ($property, $value) }
$isTab = Is-A $A::ControlTypeProperty $T::TabItem
$strips = @{}; $known = @{}
function Get-Strip($h) {
  $strip = $strips[$h]
  if ($strip) { try { [void]$strip.Current.ProcessId } catch { $strip = $null } }
  if (-not $strip) {
    $w = $A::FromHandle([IntPtr][int64]$h)
    $strip = $w.FindFirst($D, (Is-A $A::ClassNameProperty 'TabContainer'))
    if (-not $strip) { $strip = $w.FindFirst($D, (Is-A $A::ControlTypeProperty $T::Tab)) }
    $strips[$h] = $strip
  }
  $strip
}
function Get-Tabs($h) {
  $strip = Get-Strip $h
  if (-not $strip) { return }
  foreach ($t in $strip.FindAll($D, $isTab)) {
    try {
      $id = ($t.GetRuntimeId() -join '.')
      $on = $t.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected
      $known[$id] = $t
      [pscustomobject]@{ id = $id; name = "$($t.Current.Name)"; on = $on; hwnd = [int64]$h }
    } catch { }
  }
}
function Get-Site($h) {
  $e = $A::FromHandle([IntPtr][int64]$h).FindFirst($D, (Is-A $A::ClassNameProperty 'OmniboxViewViews'))
  if (-not $e) { return '' }
  $v = [string]$e.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
  if ($v -match '\s') { return '' }
  ($v -replace '^[a-z]+://', '') -replace '[/?#].*$', ''
}
# Showing him a job (showme.py). "at x y": what is there; "focus": which box has the keyboard; "page 123": the address in front;
# "seek <base64>": everything of one kind in a window with this name or id, and when there is none, all of that kind by name.
$up = [Windows.Automation.TreeWalker]::ControlViewWalker
$press = $types | Where-Object { $_ -ne 'Pane' -and $_ -ne 'Document' }
function Get-Kind($e) {
  $type = $e.Current.ControlType.ProgrammaticName -replace 'ControlType\.', ''
  if ($type -eq 'Pane') {          # older programs report their buttons and boxes as panes
    $class = $e.Current.ClassName
    if ($class -match 'EDIT') { 'Edit' } elseif ($class -match 'BUTTON') { 'Button' } elseif ($class -match 'COMBOBOX') { 'ComboBox' }
    elseif ($class -match 'LISTBOX|SysListView|SysTreeView') { 'ListItem' } else { 'Pane' }
  } else { $type }
}
$write = 'Edit','Document','ComboBox','ListItem','DataItem','TreeItem','Button','SplitButton','MenuItem','TabItem','CheckBox','RadioButton','Hyperlink','List','Tree','DataGrid','Table'
function Get-Secret($e, $type) {     # true, false, or null when Windows can't say
  $c = $e.Current
  if ($c.IsPassword) { return $true }
  if ($c.ClassName -match 'EDIT' -and $c.NativeWindowHandle -and ([B.U]::GetWindowLongW([IntPtr]$c.NativeWindowHandle, -16) -band 0x20)) { return $true }
  if ($type -in $write) { return $false }
  $null
}
function Get-Id($c) { if ("$($c.AutomationId)" -match '^\d+$') { '' } else { "$($c.AutomationId)" } }      # bare numbers are new ones every time
function Get-One($e) { $c = $e.Current; $type = Get-Kind $e; @{ type = $type; name = "$($c.Name)"; id = (Get-Id $c); password = (Get-Secret $e $type) } }
function Get-At($x, $y) {
  $first = $A::FromPoint((New-Object Windows.Point ([double]$x, [double]$y)))
  $e = $first
  for ($i = 0; $i -lt 6 -and $e; $i++) {
    if ((Get-Kind $e) -in $press) { return Get-One $e }
    $e = $up.GetParent($e)
  }
  Get-One $first
}
function Get-Found($want) {
  $w = $A::FromHandle([IntPtr][int64]$want.hwnd)
  $type = $T::"$($want.type)"
  $kind = New-Object Windows.Automation.OrCondition ((Is-A $A::ControlTypeProperty $type), (Is-A $A::ControlTypeProperty $T::Pane))
  $found = @()
  if ($want.name) { $found = @($w.FindAll($D, (New-Object Windows.Automation.AndCondition ($kind, (Is-A $A::NameProperty $want.name))))) }
  if (-not $found.Count -and $want.id) { $found = @($w.FindAll($D, (New-Object Windows.Automation.AndCondition ($kind, (Is-A $A::AutomationIdProperty $want.id))))) }
  if (-not $found.Count) { $found = @($w.FindAll($D, $kind) | Select-Object -First 250) }
  $found = @($found | Where-Object { (Get-Kind $_) -eq $want.type })
  $all = $w.Current.BoundingRectangle
  foreach ($e in $found) {
    try {
      $c = $e.Current
      if ($c.IsOffscreen -and $found.Count -lt 4) { try { $e.GetCurrentPattern([Windows.Automation.ScrollItemPattern]::Pattern).ScrollIntoView(); Start-Sleep -Milliseconds 250; $c = $e.Current } catch { } }
      $r = $c.BoundingRectangle
      if ($c.IsOffscreen -or $r.IsEmpty -or $r.Width -lt 3 -or $r.Height -lt 3) { continue }
      $mx = $r.X + $r.Width / 2; $my = $r.Y + $r.Height / 2
      @{ name = "$($c.Name)"; id = (Get-Id $c); x = [int]$mx; y = [int]$my; rx = ($mx - $all.X) / [Math]::Max(1, $all.Width); ry = ($my - $all.Y) / [Math]::Max(1, $all.Height) }
    } catch { }
  }
}
function Get-Page($h) {
  $e = $A::FromHandle([IntPtr][int64]$h).FindFirst($D, (Is-A $A::ClassNameProperty 'OmniboxViewViews'))
  if (-not $e) { return '' }
  $v = [string]$e.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
  if ($v -match '\s') { '' } else { $v }
}
while ($null -ne ($line = [Console]::In.ReadLine())) {
  if ($line) {
    $out = @{ tabs = @() }
    try {
      $word, $rest = $line -split ' '
      $rest = @($rest)                       # one id stays a list of one
      if ($word -eq 'tabs') { $out.tabs = @($rest | ForEach-Object { Get-Tabs $_ }) }
      elseif ($word -eq 'site') { $out.site = Get-Site $rest[0] }
      elseif ($word -eq 'at') { $out.item = Get-At $rest[0] $rest[1] }
      elseif ($word -eq 'focus') { $out.item = Get-One $A::FocusedElement }
      elseif ($word -eq 'page') { $out.page = Get-Page $rest[0] }
      elseif ($word -eq 'seek') { $out.found = @(Get-Found ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($rest[0])) | ConvertFrom-Json)) }
      elseif ($word -eq 'pick') {
        $known[$rest[0]].GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select(); $out.ok = $true
      }
    } catch { $out.error = "$_" }
    [Console]::Out.WriteLine((ConvertTo-Json $out -Compress -Depth 4)); [Console]::Out.Flush()
    continue
  }
  try {
    $h = [B.U]::GetForegroundWindow()
    $win = $A::FromHandle($h).Current
    $items = @(Get-Items $h 'window' 130) + @(Get-Items ([B.U]::FindWindow('Shell_TrayWnd', $null)) 'taskbar' 20)
    $out = @{ title = $win.Name; class = $win.ClassName; items = $items }
  } catch { $out = @{ title = ''; class = ''; items = @(); error = "$_" } }
  [Console]::Out.WriteLine((ConvertTo-Json $out -Compress -Depth 4)); [Console]::Out.Flush()
}
