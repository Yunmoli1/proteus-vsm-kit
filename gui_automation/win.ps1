param([string]$proc = "PDS")
Add-Type @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class W2 {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
  public static List<string> Rows = new List<string>();
  public static int[] Pids = new int[0];
  public static bool Cb(IntPtr h, IntPtr l) {
    uint pid = 0; GetWindowThreadProcessId(h, out pid);
    foreach (int p in Pids) {
      if ((int)pid == p && IsWindowVisible(h)) {
        var sb = new StringBuilder(512); GetWindowTextW(h, sb, 512);
        var cn = new StringBuilder(256); GetClassNameW(h, cn, 256);
        RECT r; GetWindowRect(h, out r);
        Rows.Add("hwnd=" + h.ToInt64() + " pid=" + pid + " class=" + cn + " rect=" + r.L + "," + r.T + "," + r.R + "," + r.B + " title=[" + sb + "]");
      }
    }
    return true;
  }
}
"@
$targets = Get-Process -Name $proc -ErrorAction SilentlyContinue
if (-not $targets) { Write-Output "NO PROCESS $proc"; exit }
foreach ($p in $targets) { Write-Output ("PID " + $p.Id + "  title=" + $p.MainWindowTitle) }
[W2]::Pids = @($targets | ForEach-Object { [int]$_.Id })
[W2]::Rows.Clear()
[void][W2]::EnumWindows([W2+EnumProc]{ param($h,$l) [void][W2]::Cb($h,$l); return $true }, [IntPtr]::Zero)
foreach ($row in [W2]::Rows) { Write-Output $row }
