param([string]$Kw="8255", [int]$Stay=1)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class PS {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EnumProc cb, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, string l);
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  public struct RECT { public int L,T,R,B; }
}
"@
[PS]::SetProcessDPIAware() | Out-Null
$c1 = New-Object System.Text.StringBuilder 300
$c2 = New-Object System.Text.StringBuilder 300
$dlg = [int64]0
$cb = [PS+EnumProc]{ param($h,$l)
  [void][PS]::GetClassNameW($h,$c1,300); [void][PS]::GetWindowTextW($h,$c2,300)
  if (($c2.ToString() -eq 'Pick Devices') -and [PS]::IsWindowVisible($h)) { $script:dlg = [int64]$h }
  return $true }
[void][PS]::EnumWindows($cb,[IntPtr]::Zero)
if ($dlg -eq 0) { Write-Output "NO_DIALOG"; return }
$edit=0
$cb2 = [PS+EnumProc]{ param($hh,$l)
  [void][PS]::GetClassNameW($hh,$c1,300)
  if ($c1.ToString() -eq 'Edit') { $script:edit = [int64]$hh }
  return $true }
[void][PS]::EnumChildWindows([IntPtr]([long]$dlg), $cb2, [IntPtr]::Zero)
Write-Output ("dlg=" + $dlg + " edit=" + $edit)
if ($edit -ne 0) { [void][PS]::SendMessageW([IntPtr]([long]$edit), 0x000C, [IntPtr]::Zero, $Kw); Start-Sleep -Milliseconds 1200 }
Write-Output "SET"