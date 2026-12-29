param([int]$x0=500,[int]$y0=400,[int]$x1=1700,[int]$y1=560,[string]$out='')
Add-Type -AssemblyName System.Drawing
$b = New-Object System.Drawing.Bitmap 2560,1600
$g = [System.Drawing.Graphics]::FromImage($b)
$g.CopyFromScreen(0,0,0,0,(New-Object System.Drawing.Size 2560,1600)); $g.Dispose()
if ($out -ne '') { $b.Save($out,[System.Drawing.Imaging.ImageFormat]::Png) }
# find horizontal runs of near-white pixels: candidate text box interiors
for ($y = $y0; $y -le $y1; $y += 2) {
  $runStart = -1
  for ($x = $x0; $x -le $x1; $x++) {
    $c = $b.GetPixel($x,$y)
    $isWhite = ($c.R -gt 245 -and $c.G -gt 245 -and $c.B -gt 245)
    if ($isWhite -and $runStart -lt 0) { $runStart = $x }
    elseif (-not $isWhite -and $runStart -ge 0) {
      $len = $x - $runStart
      if ($len -gt 300) { Write-Output ("y=$y run $runStart..$($x-1) len=$len") }
      $runStart = -1
    }
  }
  if ($runStart -ge 0) { $len = $x1 - $runStart; if ($len -gt 300) { Write-Output ("y=$y run $runStart..$x1 len=$len") } }
}
$b.Dispose()
'END'