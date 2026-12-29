param([long]$hwnd,[int]$mx,[int]$my,[string]$out)
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class MO {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, int d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[MO]::SetProcessDPIAware() | Out-Null
$h = [IntPtr]$hwnd
[MO]::ShowWindow($h,3) | Out-Null
[MO]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[MO]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[MO]::SetForegroundWindow($h) | Out-Null
[MO]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 700
[MO]::SetCursorPos($mx,$my) | Out-Null
Start-Sleep -Milliseconds 150
[MO]::mouse_event(0x0002,0,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 60
[MO]::mouse_event(0x0004,0,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 1200
Add-Type -AssemblyName System.Drawing
$r = New-Object MO+RECT
[MO]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.R - $r.L
$ht = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap($w, $ht)
$gg = [System.Drawing.Graphics]::FromImage($bmp)
$gg.CopyFromScreen($r.L, $r.T, 0, 0, $bmp.Size)
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$gg.Dispose(); $bmp.Dispose()
Write-Output ("shot " + $out + " " + $w + "x" + $ht)
