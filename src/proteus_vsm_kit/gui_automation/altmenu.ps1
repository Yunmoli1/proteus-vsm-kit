param([long]$hwnd,[string]$out)
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class FM {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int L,T,R,B; }
}
"@
[FM]::SetProcessDPIAware() | Out-Null
$h = [IntPtr]$hwnd
[FM]::ShowWindow($h,3) | Out-Null
[FM]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[FM]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[FM]::SetForegroundWindow($h) | Out-Null
[FM]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 600
[FM]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[FM]::keybd_event(0x46,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 90
[FM]::keybd_event(0x46,0,2,[UIntPtr]::Zero)
[FM]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 1200
Add-Type -AssemblyName System.Drawing
$r = New-Object FM+RECT
[FM]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.R - $r.L
$ht = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap($w, $ht)
$gg = [System.Drawing.Graphics]::FromImage($bmp)
$gg.CopyFromScreen($r.L, $r.T, 0, 0, $bmp.Size)
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$gg.Dispose(); $bmp.Dispose()
Write-Output ("rect=" + $r.L + "," + $r.T + " size=" + $w + "x" + $ht)
