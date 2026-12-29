param([long]$hwnd, [int]$vk)
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class Fg2 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
}
"@
[Fg2]::BringWindowToTop([IntPtr]$hwnd) | Out-Null
[Fg2]::SetForegroundWindow([IntPtr]$hwnd) | Out-Null
Start-Sleep -Milliseconds 300
[Fg2]::PostMessage([IntPtr]$hwnd, 0x0100, [IntPtr]$vk, [IntPtr]0) | Out-Null
Start-Sleep -Milliseconds 120
[Fg2]::PostMessage([IntPtr]$hwnd, 0x0101, [IntPtr]$vk, [IntPtr]0) | Out-Null
Write-Output ("sent vk=$vk to $hwnd")