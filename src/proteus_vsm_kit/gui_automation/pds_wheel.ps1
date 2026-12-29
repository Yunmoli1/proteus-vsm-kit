
param([int]$hwnd=0, [int]$x=1200, [int]$y=700, [int]$n=-5, [string]$out="C:\Temp\wheel.png")
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class K3 {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, int d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int X, int Y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[K3]::SetProcessDPIAware() | Out-Null
$h=[IntPtr]$hwnd
[K3]::ShowWindow($h,9) | Out-Null
[K3]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[K3]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[K3]::SetForegroundWindow($h) | Out-Null
[K3]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 400
$rr = New-Object K3+RECT
[K3]::GetWindowRect($h,[ref]$rr) | Out-Null
$sx = $rr.L + $x; $sy = $rr.T + $y
[K3]::SetCursorPos($sx,$sy) | Out-Null
Start-Sleep -Milliseconds 200
# move mouse a bit over the point (should read as client (x,y))
if ($n -gt 0) { $d = 120 } else { $d = -120 }
$m = [Math]::Abs($n)
for ($i=0; $i -lt $m; $i++) {
  [K3]::mouse_event(0x0800, 0, 0, $d, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 90
}
Start-Sleep -Milliseconds 700
[K3]::SetWindowPos($h,[IntPtr](-2),0,0,0,0,0x0003) | Out-Null
[K3]::GetWindowRect($h,[ref]$rr) | Out-Null
$w = $rr.R-$rr.L; $ht = $rr.B-$rr.T
$bmp = New-Object System.Drawing.Bitmap $w,$ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($rr.L,$rr.T,0,0,(New-Object System.Drawing.Size $w,$ht))
$bmp.Save($out,[System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("wheel n=$n at screen $sx,$sy rect=" + $rr.L + "," + $rr.T + "," + $rr.R + "," + $rr.B + " -> " + $out)
