
param([int]$hwnd=0, [string]$outdir="C:/Temp/fr", [int]$count=6, [int]$ms=1200, [int]$key=0, [int]$delayAfterKey=800)
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class K4 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int X, int Y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[K4]::SetProcessDPIAware() | Out-Null
New-Item -ItemType Directory -Force -Path $outdir | Out-Null
$h=[IntPtr]$hwnd
[K4]::ShowWindow($h,3) | Out-Null
[K4]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[K4]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[K4]::SetForegroundWindow($h) | Out-Null
[K4]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 400
if ($key -ne 0) {
  [K4]::keybd_event([byte]$key,0,0,[UIntPtr]::Zero)
  Start-Sleep -Milliseconds 60
  [K4]::keybd_event([byte]$key,0,2,[UIntPtr]::Zero)
  Start-Sleep -Milliseconds $delayAfterKey
  Write-Output ("sent vk " + $key)
}
[K4]::SetWindowPos($h,[IntPtr](-2),0,0,0,0,0x0003) | Out-Null
$rr = New-Object K4+RECT
[K4]::GetWindowRect($h,[ref]$rr) | Out-Null
$w=$rr.R-$rr.L; $ht=$rr.B-$rr.T
Write-Output ("rect=" + $rr.L + "," + $rr.T + "," + $w + "x" + $ht)
for ($i=0; $i -lt $count; $i++) {
  $bmp = New-Object System.Drawing.Bitmap $w,$ht
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($rr.L,$rr.T,0,0,(New-Object System.Drawing.Size $w,$ht))
  $p = Join-Path $outdir ("f" + $i + ".png")
  $bmp.Save($p,[System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
  Write-Output ("saved " + $p)
  if ($i -lt ($count-1)) { Start-Sleep -Milliseconds $ms }
}
