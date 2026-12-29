param([long]$hwnd, [int]$x, [int]$y, [int]$op = 0)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class FC1 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
}
"@
[void][FC1]::SetProcessDPIAware()
$h = [IntPtr]$hwnd
[FC1]::BringWindowToTop($h) | Out-Null
$ft = [FC1]::GetWindowThreadProcessId([FC1]::GetForegroundWindow(), [IntPtr]::Zero)
$mt = [FC1]::GetCurrentThreadId()
[FC1]::AttachThreadInput($ft, $mt, $true) | Out-Null
[FC1]::SetForegroundWindow($h) | Out-Null
[FC1]::AttachThreadInput($ft, $mt, $false) | Out-Null
Start-Sleep -Milliseconds 250
[FC1]::SetCursorPos($x, $y) | Out-Null
Start-Sleep -Milliseconds 150
[FC1]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 80
[FC1]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 400
Write-Output ("fclick fg=" + [FC1]::GetForegroundWindow().ToInt64() + " want=" + $hwnd + " at=" + $x + "," + $y)
