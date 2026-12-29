param([long]$hwnd, [string]$send = "%v", [string]$out = "C:/Temp/nb/menu.png", [int]$waitMs = 900)
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class MN {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int X, int Y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[void][MN]::SetProcessDPIAware()
$h=[IntPtr]$hwnd
[void][MN]::ShowWindow($h,3)
[void][MN]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0001 -bor 0x0002)
[MN]::keybd_event(0x12,0,0,[UIntPtr]::Zero); [MN]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
[void][MN]::SetForegroundWindow($h)
Start-Sleep -Milliseconds 500
[System.Windows.Forms.SendKeys]::SendWait($send)
Start-Sleep -Milliseconds $waitMs
$fg = [MN]::GetForegroundWindow()
$r = New-Object MN+RECT; [void][MN]::GetWindowRect($h,[ref]$r)
$w = $r.R-$r.L; $hh = $r.B-$r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output ("saved " + $out + " fg=" + $fg + " target=" + $h)