param([long]$hwnd, [string]$outdir)
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class W3 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int t, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
}
"@
[W3]::SetProcessDPIAware() | Out-Null
[W3]::ShowWindow([IntPtr]$hwnd, 3) | Out-Null
[W3]::SetWindowPos([IntPtr]$hwnd, [IntPtr](-1), 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null
[W3]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [W3]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
[W3]::SetForegroundWindow([IntPtr]$hwnd) | Out-Null
Start-Sleep -Milliseconds 800
$r = New-Object W3+RECT
[W3]::GetWindowRect([IntPtr]$hwnd, [ref]$r) | Out-Null
$w = $r.R - $r.L; $h = $r.B - $r.T
foreach ($y in 300,332,360,390,420,450,480,510,540,570,600) {
  [W3]::SetCursorPos($r.L + 18, $r.T + $y) | Out-Null
  Start-Sleep -Milliseconds 750
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size($w, $h)))
  $g.Dispose()
  $rect = New-Object System.Drawing.Rectangle(6, [Math]::Max(0,$y-24), 360, 60)
  $crop = $bmp.Clone($rect, $bmp.PixelFormat)
  $crop.Save((Join-Path $outdir ("tip_$y.png")), [System.Drawing.Imaging.ImageFormat]::Png)
  $crop.Dispose(); $bmp.Dispose()
}
Write-Output "done rect=$($r.L),$($r.T),$($w)x$($h)"