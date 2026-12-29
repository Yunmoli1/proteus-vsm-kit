param([long]$hwnd, [int]$x, [int]$y, [string]$op = "click")
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class M4 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, UIntPtr extra);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int x, y; }
  public static void Raise(IntPtr h) {
    SetWindowPos(h, (IntPtr)(-1), 0,0,0,0, 0x0001|0x0002);
    keybd_event(0x12, 0, 0, UIntPtr.Zero);
    keybd_event(0x12, 0, 2, UIntPtr.Zero);
    SetForegroundWindow(h);
    SetWindowPos(h, (IntPtr)(-2), 0,0,0,0, 0x0001|0x0002);
  }
}
"@
[void][M4]::SetProcessDPIAware()
$h = [IntPtr]$hwnd
[M4]::Raise($h)
Start-Sleep -Milliseconds 500
[void][M4]::SetCursorPos($x, $y)
Start-Sleep -Milliseconds 150
if ($op -eq "click" -or $op -eq "dclick" -or $op -eq "rclick") {
  $down = 0x0002; if ($op -eq "rclick") { $down = 0x0008 }
  $up = 0x0004; if ($op -eq "rclick") { $up = 0x0010 }
  [M4]::mouse_event($down, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 70
  [M4]::mouse_event($up, 0, 0, 0, [UIntPtr]::Zero)
  if ($op -eq "dclick") {
    Start-Sleep -Milliseconds 90
    [M4]::mouse_event($down, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 70
    [M4]::mouse_event($up, 0, 0, 0, [UIntPtr]::Zero)
  }
}
$p = New-Object M4+POINT
[void][M4]::GetCursorPos([ref]$p)
Write-Output ("op=" + $op + " want=" + $x + "," + $y + " got=" + $p.x + "," + $p.y + " fg=" + [M4]::GetForegroundWindow().ToInt64() + " target=" + $hwnd)
