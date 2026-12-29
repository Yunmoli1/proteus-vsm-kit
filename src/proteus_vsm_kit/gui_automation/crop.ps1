param(
  [int]$x,
  [int]$y,
  [int]$w,
  [int]$h,
  [double]$scale = 2.0,
  [string]$out,
  [int]$grid = 50,
  [switch]$noscreen,
  [string]$ScreenPath = ""
)
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
if (-not $noscreen) {
  $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $full = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
  $g0 = [System.Drawing.Graphics]::FromImage($full)
  $g0.CopyFromScreen(0, 0, 0, 0, (New-Object System.Drawing.Size $bounds.Width, $bounds.Height))
  $g0.Dispose()
} else {
  if (-not $ScreenPath) { throw "When -noscreen is set, pass -ScreenPath <png path>" }
  $full = [System.Drawing.Bitmap]::FromFile($ScreenPath)
}
$cw = [int]($w * $scale); $ch = [int]($h * $scale)
$bmp = New-Object System.Drawing.Bitmap $cw, $ch
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
$g.DrawImage($full, (New-Object System.Drawing.Rectangle 0, 0, $cw, $ch), (New-Object System.Drawing.Rectangle $x, $y, $w, $h), [System.Drawing.GraphicsUnit]::Pixel)
$pen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(120, 255, 0, 0)), 1
$font = New-Object System.Drawing.Font("Consolas", 9, [System.Drawing.FontStyle]::Bold)
$brush = [System.Drawing.Brushes]::Red
for ($sx = [Math]::Ceiling($x / $grid) * $grid; $sx -lt $x + $w; $sx += $grid) {
  $px = [int](($sx - $x) * $scale); $g.DrawLine($pen, $px, 0, $px, $ch); $g.DrawString("$sx", $font, $brush, ($px + 1), 1)
}
for ($sy = [Math]::Ceiling($y / $grid) * $grid; $sy -lt $y + $h; $sy += $grid) {
  $py = [int](($sy - $y) * $scale); $g.DrawLine($pen, 0, $py, $cw, $py); $g.DrawString("$sy", $font, $brush, 1, ($py + 1))
}
$g.Dispose(); $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); $full.Dispose()
"saved $out region=$x,$y,$w x $h scale=$scale"
