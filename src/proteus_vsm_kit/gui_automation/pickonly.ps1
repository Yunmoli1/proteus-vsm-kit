param([string]$Kw="8255A", [int]$Row=0)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class PO {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, string l);
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  public struct RECT { public int L,T,R,B; }
}
"@
[PO]::SetProcessDPIAware() | Out-Null
$c1 = New-Object System.Text.StringBuilder 300
$c2 = New-Object System.Text.StringBuilder 300
function Click([int]$x,[int]$y,[int]$wait=300) {
  [PO]::SetCursorPos($x,$y) | Out-Null
  Start-Sleep -Milliseconds 90
  [PO]::mouse_event(2,0,0,0,[IntPtr]::Zero); Start-Sleep -Milliseconds 70; [PO]::mouse_event(4,0,0,0,[IntPtr]::Zero)
  Start-Sleep -Milliseconds $wait
}
function TopList() {
  $lst = New-Object System.Collections.ArrayList
  $cb = [PO+EnumProc]{ param($h,$l)
    [void][PO]::GetClassNameW($h,$c1,300); [void][PO]::GetWindowTextW($h,$c2,300)
    $r = New-Object PO+RECT; [void][PO]::GetWindowRect($h,[ref]$r)
    if ([PO]::IsWindowVisible($h)) { [void]$lst.Add(@([int64]$h, $c1.ToString(), $c2.ToString(), $r.L, $r.T, $r.R, $r.B)) }
    return $true }
  [void][PO]::EnumWindows($cb,[IntPtr]::Zero)
  return $lst
}
function KidList([int64]$h) {
  $lst = New-Object System.Collections.ArrayList
  $cb = [PO+EnumProc]{ param($hh,$l)
    [void][PO]::GetClassNameW($hh,$c1,300); [void][PO]::GetWindowTextW($hh,$c2,300)
    $r = New-Object PO+RECT; [void][PO]::GetWindowRect($hh,[ref]$r)
    if ([PO]::IsWindowVisible($hh)) { [void]$lst.Add(@([int64]$hh, $c1.ToString(), $c2.ToString(), $r.L, $r.T, $r.R, $r.B)) }
    return $true }
  [void][PO]::EnumChildWindows([IntPtr]([long]$h), $cb, [IntPtr]::Zero)
  return $lst
}
$dlg = 0
foreach ($w in (TopList)) { if ($w[2] -eq 'Pick Devices') { $dlg = $w[0] } }
if ($dlg -eq 0) { Write-Output "NO_DIALOG"; return }
$editH=0; $okCx=0; $okCy=0; $listH=0; $listX=0; $listY=0
foreach ($k in (KidList $dlg)) {
  if ($k[1] -eq 'Edit') { $editH = $k[0] }
  if (($k[1] -eq 'Button') -and ($k[2] -match 'OK')) { $okCx = [int](($k[3]+$k[5])/2); $okCy = [int](($k[4]+$k[6])/2) }
  if ($k[1] -eq 'SysListView32') { $listH = $k[0]; $listX = $k[3]; $listY = $k[4] }
}
Write-Output ("dlg=" + $dlg + " edit=" + $editH + " ok=" + $okCx + "," + $okCy + " list=" + $listH + " @" + $listX + "," + $listY)
[void][PO]::SendMessageW([IntPtr]([long]$editH), 0x000C, [IntPtr]::Zero, $Kw)
Start-Sleep -Milliseconds 1500
Click ($listX + 80) ($listY + 20 + $Row * 23) 500
Click $okCx $okCy 1200
# now move mouse into canvas so the ghost attaches
[PO]::SetCursorPos(700, 600) | Out-Null
Start-Sleep -Milliseconds 600
Write-Output "PICKED"