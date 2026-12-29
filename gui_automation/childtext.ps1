param([long]$hwnd)
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class CT {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EnumProc cb, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern int GetDlgCtrlID(IntPtr h);
  public static List<string> Rows = new List<string>();
  public static bool Cb(IntPtr h, IntPtr l) {
    StringBuilder t = new StringBuilder(512); GetWindowTextW(h, t, 512);
    StringBuilder c = new StringBuilder(256); GetClassNameW(h, c, 256);
    Rows.Add(h.ToString() + "|" + c.ToString() + "|" + GetDlgCtrlID(h) + "|" + t.ToString());
    return true;
  }
}
"@
[CT]::Rows.Clear()
[CT]::EnumChildWindows([IntPtr]$hwnd, [CT+EnumProc]{ param($h,$l) [CT]::Cb($h,$l) }, [IntPtr]::Zero) | Out-Null
[CT]::Rows | ForEach-Object { $_ }