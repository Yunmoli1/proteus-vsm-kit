param([long]$hwnd, [int]$vk = 39, [int]$n = 10, [string]$out = "C:/Temp/nb/pan.png")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class PK {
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
[void][PK]::SetProcessDPIAware()
$h=[IntPtr]$hwnd
[void][PK]::ShowWindow($h,3)
[void][PK]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0001 -bor 0x0002)
[PK]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [PK]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
[void][PK]::SetForegroundWindow($h)
Start-Sleep -Milliseconds 400
[void][PK]::SetCursorPos(900,600)
[PK]::mouse_event(0x0002,0,0,0,[UIntPtr]::Zero); [PK]::mouse_event(0x0004,0,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 250
for ($i=0; $i -lt $n; $i++) {
  [PK]::keybd_event([byte]$vk,0,0,[UIntPtr]::Zero); Start-Sleep -Milliseconds 40
  [PK]::keybd_event([byte]$vk,0,2,[UIntPtr]::Zero); Start-Sleep -Milliseconds 40
}
Start-Sleep -Milliseconds 700
$r = New-Object PK+RECT; [void][PK]::GetWindowRect($h,[ref]$r)
$w = $r.R-$r.L; $hh = $r.B-$r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("saved " + $out + " " + $w + "x" + $hh)