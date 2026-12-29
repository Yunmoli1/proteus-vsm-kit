param([int]$procId = 0)
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class W4 {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr p, EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr h);
  public static List<string> Rows = new List<string>();
  public static uint Want = 0;
  public static bool Cb(IntPtr h, IntPtr l) {
    uint pid; GetWindowThreadProcessId(h, out pid);
    if (pid != Want) return true;
    if (!IsWindowVisible(h)) return true;
    var t = new StringBuilder(512); GetWindowTextW(h, t, 512);
    var c = new StringBuilder(256); GetClassNameW(h, c, 256);
    Rows.Add(h.ToInt64() + "|" + c.ToString() + "|" + t.ToString());
    return true;
  }
  public static List<string> Kids = new List<string>();
  public static bool CbK(IntPtr h, IntPtr l) {
    var t = new StringBuilder(512); GetWindowTextW(h, t, 512);
    var c = new StringBuilder(256); GetClassNameW(h, c, 256);
    Kids.Add(h.ToInt64() + "|" + c.ToString() + "|ctl=" + GetDlgCtrlID(h) + "|" + t.ToString());
    return true;
  }
}
"@
[W4]::Want = [uint32]$procId
[W4]::Rows.Clear()
[W4]::EnumWindows([W4+EnumProc]{ param($h,$l) [W4]::Cb($h,$l) }, [IntPtr]::Zero) | Out-Null
[W4]::Rows | ForEach-Object { "TOP " + $_ }
foreach ($row in [W4]::Rows) {
  $h = [long](($row -split "\|")[0])
  [W4]::Kids.Clear()
  [W4]::EnumChildWindows([IntPtr]$h, [W4+EnumProc]{ param($a,$b) [W4]::CbK($a,$b) }, [IntPtr]::Zero) | Out-Null
  "  kids of $h :"
  [W4]::Kids | ForEach-Object { "    " + $_ }
}