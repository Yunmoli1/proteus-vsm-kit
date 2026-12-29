param([long]$hwnd, [int]$x, [int]$y, [int]$n = 3, [string]$out = "C:/Temp/wz.png", [int]$ctrl = 1)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class WZ {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int X, int Y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, int d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[void][WZ]::SetProcessDPIAware()
$h=[IntPtr]$hwnd
[void][WZ]::ShowWindow($h,9)
[void][WZ]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0001 -bor 0x0002)
[WZ]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [WZ]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
[void][WZ]::SetForegroundWindow($h)
Start-Sleep -Milliseconds 500
[void][WZ]::SetCursorPos($x,$y)
Start-Sleep -Milliseconds 200
if ($ctrl -ne 0) { [WZ]::keybd_event(0x11,0,0,[UIntPtr]::Zero); Start-Sleep -Milliseconds 80 }
$dir = if ($n -gt 0) { 120 } else { -120 }
for ($i=0; $i -lt [Math]::Abs($n); $i++) {
  [WZ]::mouse_event(0x0800, 0, 0, [int]$dir, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 120
}
if ($ctrl -ne 0) { [WZ]::keybd_event(0x11,0,2,[UIntPtr]::Zero) }
Start-Sleep -Milliseconds 900
$r = New-Object WZ+RECT; [void][WZ]::GetWindowRect($h,[ref]$r)
$w = $r.R-$r.L; $hh = $r.B-$r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("saved " + $out + " " + $w + "x" + $hh)