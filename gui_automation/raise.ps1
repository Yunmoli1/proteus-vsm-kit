param([long]$hwnd)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class R9 {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int left, top, right, bottom; }
  public static void Go(IntPtr h) {
    ShowWindow(h, 3);              // maximize
    SetWindowPos(h, (IntPtr)(-1), 0,0,0,0, 0x0001|0x0002); // TOPMOST
    BringWindowToTop(h);
    keybd_event(0x12,0,0,UIntPtr.Zero); keybd_event(0x12,0,2,UIntPtr.Zero);
    SetForegroundWindow(h);
  }
}
"@
[void][R9]::SetProcessDPIAware()
$h = [IntPtr]$hwnd
for ($i=0; $i -lt 6; $i++) {
  [R9]::Go($h)
  Start-Sleep -Milliseconds 250
  if ([R9]::GetForegroundWindow() -eq $h) { break }
}
$r = New-Object R9+RECT
[void][R9]::GetWindowRect($h, [ref]$r)
Write-Output ("fg=" + [R9]::GetForegroundWindow().ToInt64() + " want=" + $hwnd + " rect=" + $r.left + "," + $r.top + "," + ($r.right-$r.left) + "x" + ($r.bottom-$r.top) + " tries=" + ($i+1))
