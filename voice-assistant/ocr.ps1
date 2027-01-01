# Reads the text in a picture with Windows' own reader: offline, nothing is saved. One picture (base64 PNG) per line in, one JSON line out.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$as = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) { $t = $as.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(20000) | Out-Null; $t.Result }
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$in = New-Object IO.StreamReader ([Console]::OpenStandardInput()), ([Text.Encoding]::ASCII), $false, 65536
while ($null -ne ($line = $in.ReadLine())) {
  $found = @(); $err = $null
  try {
    $stream = [IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream((New-Object IO.MemoryStream (, [Convert]::FromBase64String($line))))
    $dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    foreach ($l in $res.Lines) { foreach ($w in $l.Words) { $r = $w.BoundingRect; $found += , @($w.Text, [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height) } }
  } catch { $err = "$($_.Exception.Message)" }
  [Console]::Out.WriteLine((ConvertTo-Json @{ words = $found; error = $err } -Compress -Depth 4)); [Console]::Out.Flush()
}
