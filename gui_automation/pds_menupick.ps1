param([long]$hwnd, [string]$send = "%v", [int]$cx = 0, [int]$cy = 0, [string]$out = "C:/Temp/nb/pick.png", [int]$waitMs = 1400)
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class MP {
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
[void][MP]::SetProcessDPIAware()
$h=[IntPtr]$hwnd
[void][MP]::ShowWindow($h,3)
[void][MP]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0001 -bor 0x0002)
[MP]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [MP]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
[void][MP]::SetForegroundWindow($h)
Start-Sleep -Milliseconds 500
[System.Windows.Forms.SendKeys]::SendWait($send)
Start-Sleep -Milliseconds 700
if ($cx -ne 0 -or $cy -ne 0) {
  [void][MP]::SetCursorPos($cx,$cy)
  Start-Sleep -Milliseconds 200
  [MP]::mouse_event(0x0002,0,0,0,[UIntPtr]::Zero)
  Start-Sleep -Milliseconds 80
  [MP]::mouse_event(0x0004,0,0,0,[UIntPtr]::Zero)
}
Start-Sleep -Milliseconds $waitMs
$r = New-Object MP+RECT; [void][MP]::GetWindowRect($h,[ref]$r)
$w = $r.R-$r.L; $hh = $r.B-$r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("saved " + $out + " rect=" + $r.L + "," + $r.T + "," + $w + "x" + $hh)