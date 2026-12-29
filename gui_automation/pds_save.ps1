
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class K2 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint f);
  public struct RECT { public int L,T,R,B; }
}
"@
[K2]::SetProcessDPIAware() | Out-Null
$h = [IntPtr]2425434
[K2]::ShowWindow($h,9) | Out-Null
[K2]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[K2]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[K2]::SetForegroundWindow($h) | Out-Null
[K2]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 500
# Ctrl+S
[K2]::keybd_event(0x11,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 80
[K2]::keybd_event(0x53,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 80
[K2]::keybd_event(0x53,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 80
[K2]::keybd_event(0x11,0,2,[UIntPtr]::Zero)
Start-Sleep -Seconds 3
[K2]::SetWindowPos($h,[IntPtr](-2),0,0,0,0,0x0003) | Out-Null
$r = New-Object K2+RECT
[K2]::GetWindowRect($h,[ref]$r) | Out-Null
Write-Output ("rect=" + $r.L + "," + $r.T + "," + $r.R + "," + $r.B)
$w = $r.R - $r.L; $ht = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $w,$ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L,$r.T,0,0,(New-Object System.Drawing.Size $w,$ht))
$bmp.Save("C:\Temp\bus1.png",[System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output "saved C:\Temp\bus1.png"
