param([long]$hwnd,[int]$x0=14,[int]$x1=40,[int]$y0=80,[int]$y1=700,[int]$dy=18,[int]$dx=12,[int]$wait=520)
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class G {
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
[G]::SetProcessDPIAware() | Out-Null
[G]::ShowWindow([IntPtr]$hwnd, 3) | Out-Null
[G]::SetWindowPos([IntPtr]$hwnd, [IntPtr](-1), 0,0,0,0, 0x0003) | Out-Null
[G]::keybd_event(0x12, 0, 1, [UIntPtr]::Zero); [G]::keybd_event(0x12, 0, 3, [UIntPtr]::Zero)
[G]::BringWindowToTop([IntPtr]$hwnd) | Out-Null
[G]::SetForegroundWindow([IntPtr]$hwnd) | Out-Null
Start-Sleep -Milliseconds 500
$res = New-Object System.Collections.ArrayList
for ($y = $y0; $y -le $y1; $y += $dy) {
  for ($x = $x0; $x -le $x1; $x += $dx) {
    [G]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds $wait
    $cb = [G+EnumProc]{
      param($h, $p)
      $sb = New-Object System.Text.StringBuilder 512
      [G]::GetClassNameW($h, $sb, 512) | Out-Null
      if ($sb.ToString() -eq "tooltips_class32") {
        $tb = New-Object System.Text.StringBuilder 512
        [G]::GetWindowTextW($h, $tb, 512) | Out-Null
        if ($tb.Length -gt 0) { $script:res.Add(($script:cx.ToString() + "," + $script:cy.ToString() + "|" + $tb.ToString())) | Out-Null }
      }
      return $true
    }
    $script:cx = $x; $script:cy = $y
    [G]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null
  }
}
$res | Sort-Object -Unique | ForEach-Object { Write-Output $_ }
