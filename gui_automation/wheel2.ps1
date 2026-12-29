param([long]$hwnd, [int]$x, [int]$y, [int]$n, [string]$out = "", [int]$ctrl = 0, [int]$shift = 0)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W3 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, int d, UIntPtr e);
  public static void Raise(IntPtr h) {
    ShowWindow(h, 3);
    SetWindowPos(h, (IntPtr)(-1), 0,0,0,0, 0x0001|0x0002);
    BringWindowToTop(h);
    keybd_event(0x12,0,0,UIntPtr.Zero); keybd_event(0x12,0,2,UIntPtr.Zero);
    SetForegroundWindow(h);
  }
}
"@
[void][W3]::SetProcessDPIAware()
$h = [IntPtr]$hwnd
[W3]::Raise($h)
Start-Sleep -Milliseconds 350
[void][W3]::SetCursorPos($x, $y)
Start-Sleep -Milliseconds 200
if ($ctrl -eq 1) { [W3]::keybd_event([byte]0x11, [byte]0, [uint32]0, [UIntPtr]::Zero) }
if ($shift -eq 1) { [W3]::keybd_event([byte]0x10, [byte]0, [uint32]0, [UIntPtr]::Zero) }
Start-Sleep -Milliseconds 120
$delta = 120
for ($i = 0; $i -lt [Math]::Abs($n); $i++) {
  $d = if ($n -gt 0) { $delta } else { -$delta }
  [W3]::mouse_event([uint32]0x0800, 0, 0, $d, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 90
}
if ($shift -eq 1) { [W3]::keybd_event([byte]0x10, [byte]0, [uint32]2, [UIntPtr]::Zero) }
if ($ctrl -eq 1) { [W3]::keybd_event([byte]0x11, [byte]0, [uint32]2, [UIntPtr]::Zero) }
Start-Sleep -Milliseconds 350
Write-Output ("wheel n=" + $n + " ctrl=" + $ctrl + " shift=" + $shift + " fg=" + [W3]::GetForegroundWindow().ToInt64())
