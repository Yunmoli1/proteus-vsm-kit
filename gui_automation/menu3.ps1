param([long]$hwnd, [int]$mx, [int]$my, [int]$ix, [int]$iy, [int]$jx, [int]$jy, [int]$waitMs = 1200)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class MC3 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, UIntPtr e);
  public static void Raise(IntPtr h) {
    ShowWindow(h, 3);
    SetWindowPos(h, (IntPtr)(-1), 0,0,0,0, 0x0001|0x0002);
    BringWindowToTop(h);
    keybd_event(0x12,0,0,UIntPtr.Zero); keybd_event(0x12,0,2,UIntPtr.Zero);
    SetForegroundWindow(h);
  }
  public static void Move(int x, int y) { SetCursorPos(x, y); System.Threading.Thread.Sleep(150); }
  public static void Click(int x, int y) {
    SetCursorPos(x, y);
    System.Threading.Thread.Sleep(150);
    mouse_event(0x0002, 0,0,0, UIntPtr.Zero);
    System.Threading.Thread.Sleep(80);
    mouse_event(0x0004, 0,0,0, UIntPtr.Zero);
  }
}
"@
[void][MC3]::SetProcessDPIAware()
$h = [IntPtr]$hwnd
[MC3]::Raise($h)
Start-Sleep -Milliseconds 400
[MC3]::Click($mx, $my)
Start-Sleep -Milliseconds 700
[MC3]::Click($ix, $iy)
Start-Sleep -Milliseconds 900
if ($jx -ne 0) { [MC3]::Click($jx, $jy); Start-Sleep -Milliseconds $waitMs }
$fg = [MC3]::GetForegroundWindow().ToInt64()
Write-Output ("menu3 fg=" + $fg + " chain=" + $mx + "," + $my + " -> " + $ix + "," + $iy + " -> " + $jx + "," + $jy)
