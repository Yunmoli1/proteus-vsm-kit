param([long]$hwnd, [string]$outdir)
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class W5 {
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
[W5]::SetProcessDPIAware() | Out-Null
[W5]::ShowWindow([IntPtr]$hwnd, 3) | Out-Null
[W5]::SetWindowPos([IntPtr]$hwnd, [IntPtr](-1), 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null
[W5]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [W5]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
[W5]::SetForegroundWindow([IntPtr]$hwnd) | Out-Null
Start-Sleep -Milliseconds 700
$r = New-Object W5+RECT
[W5]::GetWindowRect([IntPtr]$hwnd, [ref]$r) | Out-Null
$w = $r.R - $r.L; $h = $r.B - $r.T
$ys = 700,726,752,778,804,830,856,882,908,934,960,986,1012,1038,1064,1090,1116,1142,1168,1194,1220,1246,1272,1298,1324,1350,1376
foreach ($y in $ys) {
  [W5]::SetCursorPos($r.L + 16, $r.T + $y) | Out-Null
  Start-Sleep -Milliseconds 900
  $bmp = New-Object System.Drawing.Bitmap($w, $h)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size($w, $h)))
  $g.Dispose()
  $rect = New-Object System.Drawing.Rectangle(0, [Math]::Max(0,$y-34), 420, 72)
  $crop = $bmp.Clone($rect, $bmp.PixelFormat)
  $crop.Save((Join-Path $outdir ("m_$y.png")), [System.Drawing.Imaging.ImageFormat]::Png)
  $crop.Dispose(); $bmp.Dispose()
}
"captured " + $ys.Count