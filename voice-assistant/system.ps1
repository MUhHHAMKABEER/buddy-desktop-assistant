# Tells Buddy what is playing, the volume and the brightness; changes them when asked. One JSON line per request.
# Requests: "" (read), "vol 30", "bright 60", "pause", "play", "seek 95" (seconds from the start), "mute", "unmute", "art" (the picture of the song). Nothing leaves this PC.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type @'
using System; using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IVol { int a(); int b(); int c(); int d(); int SetScalar(float v, Guid g); int e(); int GetScalar(out float v);
  int f(); int g(); int h(); int i(); int SetMute([MarshalAs(UnmanagedType.Bool)] bool m, Guid g); int GetMute(out bool m); }
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDev { int Activate(ref Guid id, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o);
  int OpenPropertyStore(int access, out IntPtr store); int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id); }
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IEnum { int EnumAudioEndpoints(int flow, int states, out IDevs l); int GetDefaultAudioEndpoint(int flow, int role, out IDev d); }
[Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDevs { int GetCount(out int n); int Item(int i, out IDev d); }
[Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface ISessions { int a(); int b(); int GetSessionEnumerator(out ISessionList l); }
[Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface ISessionList { int GetCount(out int n); int GetSession(int i, out ISession s); }
[Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface ISession { int GetState(out int s); int b(); int c(); int d(); int e(); int f(); int g(); int h(); int i(); int j(); int k(); int GetProcessId(out uint pid); }
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Enumr { }
public static class Vol {
  static IVol Ep() { IDev d; ((IEnum)(new Enumr())).GetDefaultAudioEndpoint(0, 1, out d); var id = typeof(IVol).GUID; object o; d.Activate(ref id, 23, IntPtr.Zero, out o); return (IVol)o; }
  public static string Id() { IDev d; ((IEnum)(new Enumr())).GetDefaultAudioEndpoint(0, 1, out d); string id; d.GetId(out id); return id; }
  // programs with the microphone open at this moment
  public static uint[] Mic() {
    var found = new System.Collections.Generic.List<uint>();
    IDevs all; ((IEnum)(new Enumr())).EnumAudioEndpoints(1, 1, out all); int many; all.GetCount(out many);      // every microphone, also a headset's
    for (int m = 0; m < many; m++) {
      IDev d; all.Item(m, out d); var id = typeof(ISessions).GUID; object o; d.Activate(ref id, 23, IntPtr.Zero, out o); if (o == null) continue;
      ISessionList l; ((ISessions)o).GetSessionEnumerator(out l); int n; l.GetCount(out n);
      for (int x = 0; x < n; x++) { ISession s; l.GetSession(x, out s); int st; s.GetState(out st); uint pid; s.GetProcessId(out pid); if (st == 1 && !found.Contains(pid)) found.Add(pid); }
    }
    return found.ToArray();
  }
  public static int Get() { float v; Ep().GetScalar(out v); return (int)Math.Round(v * 100); }
  public static bool Muted() { bool m; Ep().GetMute(out m); return m; }
  public static void Mute(bool m) { Ep().SetMute(m, Guid.Empty); }
  public static void Set(int p) { Ep().SetScalar(Math.Max(0, Math.Min(100, p)) / 100f, Guid.Empty); }
}
'@
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Read-Art($ref) {             # the cover as Windows has it, in base64
  if (-not $ref) { return $null }
  $st = Wait-Op ($ref.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime])
  $open = [System.IO.WindowsRuntimeStreamExtensions].GetMethod('AsStreamForRead', [type[]]@([Windows.Storage.Streams.IInputStream, Windows.Storage.Streams, ContentType = WindowsRuntime]))
  $in = $open.Invoke($null, @($st)); $ms = New-Object System.IO.MemoryStream
  try { $in.CopyTo($ms) } finally { $in.Dispose() }
  if ($ms.Length -gt 0 -and $ms.Length -lt 6000000) { [Convert]::ToBase64String($ms.ToArray()) }
}
function Wait-Op($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); [void]$t.Wait(1500); $t.Result }
$mgr = $null
try {
  $mt = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
  $pt = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime]
  $mgr = Wait-Op ($mt::RequestAsync()) $mt
} catch { }
$net = $null; $online = $null
try {
  $ni = [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
} catch { }
$n = 0; $bright = $null; $lastId = ''; $output = $null
while ($null -ne ($line = [Console]::In.ReadLine())) {
  $out = @{}
  try {
    if ($line -eq 'pause' -and $mgr) { $s = $mgr.GetCurrentSession(); if ($s) { [void]$s.TryPauseAsync() } }
    if ($line -eq 'play' -and $mgr) { $s = $mgr.GetCurrentSession(); if ($s) { [void]$s.TryPlayAsync() } }
    if ($line -match '^seek (\d+)$' -and $mgr) { $s = $mgr.GetCurrentSession(); if ($s) { [void]$s.TryChangePlaybackPositionAsync([long]$Matches[1] * 10000000) } }
    if ($line -eq 'mute' -or $line -eq 'unmute') { [Vol]::Mute($line -eq 'mute') }
    if ($line -match '^vol (\d+)$') { [Vol]::Set([int]$Matches[1]) }
    if ($line -match '^bright (\d+)$') {
      $m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods
      Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{ Timeout = [uint32]1; Brightness = [byte][int]$Matches[1] } | Out-Null
      $n = 0
    }
  } catch { $out.error = $_.Exception.Message }
  try { $out.volume = [Vol]::Get(); $out.muted = [Vol]::Muted() } catch { }
  try {
    $id = [Vol]::Id()
    if ($id -ne $lastId) {          # the name Windows shows for the speakers or headphones in use
      $lastId = $id
      $key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render\' + ($id -split '\.')[-1] + '\Properties'
      $output = [string](Get-ItemProperty -LiteralPath $key).'{a45c254e-df1c-4efd-8020-67d146a850e0},2'
    }
    $out.output = $output
  } catch { }
  try { $out.mic = @([Vol]::Mic()) } catch { }
  if ($n % 4 -eq 0) { try { $bright = [int](Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness } catch { } }
  if ($n % 6 -eq 0) {               # Wi-Fi bars (0 to 5), 9 for a cable, -1 for no connection
    try {
      $c = $ni::GetInternetConnectionProfile()
      $netName = if ($c) { [string]$c.ProfileName }
      $online = [bool]$c -and [int]$c.GetNetworkConnectivityLevel() -eq 3
      $net = if (-not $c) { -1 } elseif ($c.IsWlanConnectionProfile) { [int]$c.GetSignalBars() } else { 9 }
    } catch { }
  }
  $out.net = $net; $out.online = $online; $out.netname = $netName
  $n++; $out.brightness = $bright
  try {
    $s = if ($mgr) { $mgr.GetCurrentSession() }
    $others = @(if ($mgr) { $mgr.GetSessions() })
    if ($others.Count -gt 1) {      # several things play: the names of all of them
      $out.playingall = @($others | Where-Object { [string]$_.GetPlaybackInfo().PlaybackStatus -eq 'Playing' } | ForEach-Object { [string](Wait-Op ($_.TryGetMediaPropertiesAsync()) $pt).Title })
    }
    if ($s) {
      $p = Wait-Op ($s.TryGetMediaPropertiesAsync()) $pt
      $tl = $s.GetTimelineProperties(); $info = $s.GetPlaybackInfo(); $playing = [string]$info.PlaybackStatus -eq 'Playing'
      $out.canseek = [bool]$info.Controls.IsPlaybackPositionEnabled; $out.cannext = [bool]$info.Controls.IsNextEnabled; $out.canprevious = [bool]$info.Controls.IsPreviousEnabled
      $pos = $tl.Position.TotalSeconds
      if ($playing -and $tl.LastUpdatedTime.Year -gt 2000) { $pos += ([DateTimeOffset]::Now - $tl.LastUpdatedTime).TotalSeconds }
      $out.title = $p.Title; $out.artist = $p.Artist; $out.playing = $playing; $out.position = [math]::Round($pos, 2); $out.length = $tl.EndTime.TotalSeconds
      if ($line -eq 'art') { try { $out.art = Read-Art $p.Thumbnail } catch { $out.arterror = $_.Exception.Message } }
    }
  } catch { }
  [Console]::Out.WriteLine(($out | ConvertTo-Json -Compress)); [Console]::Out.Flush()
}
