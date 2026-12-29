param([long]$hwnd,[string]$path)
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class SAV {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern int GetClassNameW(IntPtr h, System.Text.StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  public static List<IntPtr> Dlg = new List<IntPtr>();
  public static bool Cb(IntPtr h, IntPtr p) {
    uint pid; GetWindowThreadProcessId(h, out pid);
    var sb = new System.Text.StringBuilder(64); GetClassNameW(h, sb, 64);
    if (sb.ToString() == "#32770" && IsWindowVisible(h) && (uint)p == pid) Dlg.Add(h);
    return true;
  }
  public static List<IntPtr> Find(uint pid) {
    Dlg.Clear(); EnumWindows(Cb, (IntPtr)pid); return new List<IntPtr>(Dlg);
  }
}
"@
[SAV]::SetProcessDPIAware() | Out-Null
$h = [IntPtr]$hwnd
[SAV]::ShowWindow($h,9) | Out-Null
[SAV]::SetWindowPos($h,[IntPtr](-1),0,0,0,0,0x0003) | Out-Null
[SAV]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
[SAV]::SetForegroundWindow($h) | Out-Null
[SAV]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 400
[SAV]::keybd_event(0x11,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 90
[SAV]::keybd_event(0x53,0,0,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 90
[SAV]::keybd_event(0x53,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 90
[SAV]::keybd_event(0x11,0,2,[UIntPtr]::Zero)
Start-Sleep -Milliseconds 2500
$procId = (Get-Process -Id (Get-Process PDS | Select-Object -First 1).Id).Id
Get-Process PDS | ForEach-Object { $script:procId = $_.Id }
$dlgs = [SAV]::Find([uint32]$procId)
Write-Output ("dialogs=" + $dlgs.Count)
foreach ($d in $dlgs) {
  [SAV]::PostMessage($d, 0x0100, [IntPtr]13, [IntPtr]0) | Out-Null
  [SAV]::PostMessage($d, 0x0101, [IntPtr]13, [IntPtr]0) | Out-Null
  Start-Sleep -Milliseconds 700
}
Start-Sleep -Milliseconds 2500
$dlgs2 = [SAV]::Find([uint32]$procId)
foreach ($d in $dlgs2) {
  [SAV]::PostMessage($d, 0x0100, [IntPtr]13, [IntPtr]0) | Out-Null
  [SAV]::PostMessage($d, 0x0101, [IntPtr]13, [IntPtr]0) | Out-Null
  Start-Sleep -Milliseconds 700
}
Start-Sleep -Seconds 2
if (Test-Path $path) { Write-Output ("size=" + (Get-Item $path).Length + " mtime=" + (Get-Item $path).LastWriteTime) }
Write-Output ("dialogs_after=" + ([SAV]::Find([uint32]$procId)).Count)
