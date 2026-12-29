param([long]$hwnd,[int]$y,[int]$x0,[int]$x1,[int]$step=22,[int]$wait=650)
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class T {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h,IntPtr a,int x,int y,int cx,int cy,uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out RECT r);
  [DllImport("user32.dll")] public static extern int GetWindowTextW(IntPtr h,StringBuilder s,int n);
  [DllImport("user32.dll")] public static extern int GetClassNameW(IntPtr h,StringBuilder s,int n);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk,byte sc,uint f,UIntPtr e);
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
}
"@
[T]::SetProcessDPIAware() | Out-Null
$r = New-Object T+RECT
[T]::GetWindowRect([IntPtr]$hwnd, [ref]$r) | Out-Null
[T]::ShowWindow([IntPtr]$hwnd, 3) | Out-Null
[T]::SetWindowPos([IntPtr]$hwnd, [IntPtr](-1), 0,0,0,0, 0x0003) | Out-Null
[T]::keybd_event(0x12, 0, 1, [UIntPtr]::Zero); [T]::keybd_event(0x12, 0, 3, [UIntPtr]::Zero)
[T]::BringWindowToTop([IntPtr]$hwnd) | Out-Null
[T]::SetForegroundWindow([IntPtr]$hwnd) | Out-Null
Start-Sleep -Milliseconds 400
[T]::GetWindowRect([IntPtr]$hwnd, [ref]$r) | Out-Null
Write-Output ("rect=" + $r.L + "," + $r.T + "," + ($r.R - $r.L) + "x" + ($r.B - $r.T))
$found = New-Object System.Collections.ArrayList
for ($x = $x0; $x -le $x1; $x += $step) {
  [T]::SetCursorPos($x, $y) | Out-Null
  Start-Sleep -Milliseconds $wait
  $cb = [T+EnumProc]{
    param($h, $p)
    $sb = New-Object System.Text.StringBuilder 512
    [T]::GetClassNameW($h, $sb, 512) | Out-Null
    $cls = $sb.ToString()
    if ($cls -eq "tooltips_class32") {
      $tb = New-Object System.Text.StringBuilder 512
      [T]::GetWindowTextW($h, $tb, 512) | Out-Null
      $txt = $tb.ToString()
      if ($txt.Length -gt 0) { $script:found.Add("$x|$txt") | Out-Null }
    }
    return $true
  }
  [T]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null
}
$found | ForEach-Object { Write-Output $_ }
