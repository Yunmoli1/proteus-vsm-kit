param([string]$H, [string]$Out, [string]$Mode = "print")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W2 {
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern IntPtr GetWindowDC(IntPtr h);
 [DllImport("gdi32.dll")] public static extern bool BitBlt(IntPtr d,int x,int y,int w,int h,IntPtr s,int sx,int sy,int rop);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, int flags);
 public struct RECT { public int L; public int T; public int R; public int B; }
}
"@
[W2]::SetProcessDPIAware() | Out-Null
$h = New-Object System.IntPtr([int64]$H)
"hType=" + $h.GetType().FullName
$r = New-Object W2+RECT
[W2]::GetWindowRect($h,[ref]$r) | Out-Null
$ww = $r.R - $r.L; $hh = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $ww, $hh
$g = [System.Drawing.Graphics]::FromImage($bmp)
$dc = $g.GetHdc()
if ($Mode -eq "print") { [W2]::PrintWindow($h, $dc, 0) | Out-Null } else { [W2]::BitBlt($dc,0,0,$ww,$hh,([W2]::GetWindowDC($h)),0,0,0x00CC0020) | Out-Null }
$g.ReleaseHdc($dc); $g.Dispose()
$bmp.Save($Out,[System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"out=$Out rect=" + $r.L + "," + $r.T + "," + $r.R + "," + $r.B + " size=" + $ww + "x" + $hh