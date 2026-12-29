param([int]$X,[int]$Y,[int]$W,[int]$H,[string]$Path,[int]$Step=50,[double]$Scale=2.0)
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class K { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
[K]::SetProcessDPIAware() | Out-Null
$full = New-Object System.Drawing.Bitmap 2560,1600
$gf = [System.Drawing.Graphics]::FromImage($full)
$gf.CopyFromScreen(0,0,0,0,(New-Object System.Drawing.Size 2560,1600))
$gf.Dispose()
$ow = [int]($W*$Scale); $oh = [int]($H*$Scale)
$canvas = New-Object System.Drawing.Bitmap $ow,$oh
$g = [System.Drawing.Graphics]::FromImage($canvas)
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::NearestNeighbor
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::Half
$dr = New-Object System.Drawing.Rectangle 0,0,$ow,$oh
$sr = New-Object System.Drawing.Rectangle $X,$Y,$W,$H
$g.DrawImage($full, $dr, $sr, [System.Drawing.GraphicsUnit]::Pixel)
$pen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(70,0,120,255)), 1
$font = New-Object System.Drawing.Font 'Consolas', 10
$brush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(220,0,0,200))
for ($ix = 0; $ix -le $W; $ix += $Step) {
  $px = [int]($ix*$Scale)
  $g.DrawLine($pen, $px, 0, $px, $oh)
  $g.DrawString([string]($X+$ix), $font, $brush, ($px+2), 2)
}
for ($iy = 0; $iy -le $H; $iy += $Step) {
  $py = [int]($iy*$Scale)
  $g.DrawLine($pen, 0, $py, $ow, $py)
  $g.DrawString([string]($Y+$iy), $font, $brush, 2, ($py+1))
}
$g.Dispose(); $full.Dispose()
$canvas.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
Write-Output ("saved " + $Path + " " + $ow + "x" + $oh)
$canvas.Dispose()