param(
  [Parameter(Mandatory=$true)][string]$op,
  [int]$x = 0, [int]$y = 0,
  [string]$text = "",
  [int]$hwnd = 0,
  [int]$wait = 0
)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class Win32 {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, int e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int X, int Y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool ScreenToClient(IntPtr h, ref Point p);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref Point p);
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out Point p);
  [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Point p);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
  [DllImport("imm32.dll")] public static extern IntPtr ImmAssociateContext(IntPtr h, IntPtr ctx);
  [DllImport("user32.dll")] public static extern IntPtr GetFocus();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
}
"@
[Win32]::SetProcessDPIAware() | Out-Null
Write-Output ("metrics=" + [Win32]::GetSystemMetrics(0) + "x" + [Win32]::GetSystemMetrics(1))
$TOPMOST=[IntPtr](-1); $NOTOPMOST=[IntPtr](-2)
function Fg([int]$h) {
  if ($h -ne 0) {
    [Win32]::SetWindowPos([IntPtr]$h,$TOPMOST,0,0,0,0,0x0003) | Out-Null
    [Win32]::keybd_event(0x12,0,0,[UIntPtr]::Zero)
    [Win32]::SetForegroundWindow([IntPtr]$h) | Out-Null
    [Win32]::keybd_event(0x12,0,2,[UIntPtr]::Zero)
    Start-Sleep -Milliseconds 120
  }
}
function MsgClick([int]$h,[int]$sx,[int]$sy) {
  $p = New-Object System.Drawing.Point $sx,$sy
  [Win32]::ScreenToClient([IntPtr]$h,[ref]$p) | Out-Null
  $lp = [IntPtr](($p.Y -shl 16) -bor ($p.X -band 0xFFFF))
  [Win32]::PostMessage([IntPtr]$h,0x0200,[IntPtr]0,$lp) | Out-Null
  Start-Sleep -Milliseconds 30
  [Win32]::PostMessage([IntPtr]$h,0x0201,[IntPtr]1,$lp) | Out-Null
  Start-Sleep -Milliseconds 60
  [Win32]::PostMessage([IntPtr]$h,0x0202,[IntPtr]0,$lp) | Out-Null
  return "msgclick client=$($p.X),$($p.Y)"
}
switch ($op) {
  "top"      { Fg $hwnd; "topmost $hwnd" }
  "untop"    { [Win32]::SetWindowPos([IntPtr]$hwnd,$NOTOPMOST,0,0,0,0,0x0003) | Out-Null; "notopmost $hwnd" }
  "click"    { Fg $hwnd; [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 70
               [Win32]::mouse_event(0x0002,0,0,0,0); Start-Sleep -Milliseconds 50
               [Win32]::mouse_event(0x0004,0,0,0,0); "click $x,$y" }
  "clicknf"  { [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 70
               [Win32]::mouse_event(0x0002,0,0,0,0); Start-Sleep -Milliseconds 60
               [Win32]::mouse_event(0x0004,0,0,0,0); "clicknf $x,$y" }
  "click2"   { Fg $hwnd; [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 70
               [Win32]::mouse_event(0x0002,0,0,0,0); Start-Sleep -Milliseconds 50
               [Win32]::mouse_event(0x0004,0,0,0,0); Start-Sleep -Milliseconds 250
               [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 60
               [Win32]::mouse_event(0x0002,0,0,0,0); Start-Sleep -Milliseconds 50
               [Win32]::mouse_event(0x0004,0,0,0,0); "click2 $x,$y" }
  "dclick"   { Fg $hwnd; [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 70
               [Win32]::mouse_event(0x0002,0,0,0,0); [Win32]::mouse_event(0x0004,0,0,0,0); Start-Sleep -Milliseconds 80
               [Win32]::mouse_event(0x0002,0,0,0,0); [Win32]::mouse_event(0x0004,0,0,0,0); "dclick $x,$y" }
  "msgclick" { MsgClick $hwnd $x $y }
  "vclick"   { $lp = [IntPtr](($y -shl 16) -bor ($x -band 0xFFFF)); [Win32]::PostMessage([IntPtr]$hwnd,0x0200,[IntPtr]0,$lp)|Out-Null; Start-Sleep -Milliseconds 60; [Win32]::PostMessage([IntPtr]$hwnd,0x0201,[IntPtr]1,$lp)|Out-Null; Start-Sleep -Milliseconds 80; [Win32]::PostMessage([IntPtr]$hwnd,0x0202,[IntPtr]0,$lp)|Out-Null; "vclick hwnd=$hwnd at $x,$y" }
  "vmove"    { $lp = [IntPtr](($y -shl 16) -bor ($x -band 0xFFFF)); [Win32]::PostMessage([IntPtr]$hwnd,0x0200,[IntPtr]0,$lp)|Out-Null; "vmove $x,$y" }
  "vkey"     { [Win32]::PostMessage([IntPtr]$hwnd,0x0100,[IntPtr][int]$x,[IntPtr]1)|Out-Null; Start-Sleep -Milliseconds 50; [Win32]::PostMessage([IntPtr]$hwnd,0x0101,[IntPtr][int]$x,[IntPtr](0xC0000000))|Out-Null; "vkey $x" }
  "char"     { Fg $hwnd; [Win32]::PostMessage([IntPtr]$hwnd,0x0102,[IntPtr][int][char]$text, [IntPtr]1) | Out-Null; "char [$text]" }
  "chars"    { Fg $hwnd; foreach($ch in $text.ToCharArray()){ [Win32]::PostMessage([IntPtr]$hwnd,0x0102,[IntPtr][int]$ch,[IntPtr]1) | Out-Null; Start-Sleep -Milliseconds 40 }; "chars [$text]" }
  "kidlist"  { $sb=New-Object System.Text.StringBuilder; $kids=@(); [Win32]::EnumChildWindows([IntPtr]$hwnd, { param($h,$l) $script:kids += $h }, [IntPtr]::Zero) | Out-Null; "children=" + $script:kids.Count }
  "keys"     { Fg $hwnd; [System.Windows.Forms.SendKeys]::SendWait($text); "keys [$text]" }
  "rawtext"  { Fg $hwnd; foreach($ch in $text.ToCharArray()){ [System.Windows.Forms.SendKeys]::SendWait([string]$ch); Start-Sleep -Milliseconds 15 }; "rawtext [$text]" }
  "focus"    { Fg $hwnd; "focus $hwnd" }
  "noime"    { [Win32]::ImmAssociateContext([IntPtr]$hwnd,[IntPtr]::Zero) | Out-Null; "ime-off $hwnd" }
  "fgwin"    { "fg=$([Win32]::GetForegroundWindow())" }
  "drag"     { Fg $hwnd; [Win32]::SetCursorPos($x,$y)|Out-Null; Start-Sleep -Milliseconds 90;
               [Win32]::mouse_event(0x0002,0,0,0,0); Start-Sleep -Milliseconds 60;
               $pp = $text -split ','; $x2 = [int]$pp[0]; $y2 = [int]$pp[1]; $n = 24
               for($i=1; $i -le $n; $i++){ $xx = [int]($x + ($x2-$x)*$i/$n); $yy = [int]($y + ($y2-$y)*$i/$n); [Win32]::SetCursorPos($xx,$yy)|Out-Null; Start-Sleep -Milliseconds 20 }
               Start-Sleep -Milliseconds 120;
               [Win32]::mouse_event(0x0004,0,0,0,0); "drag $x,$y -> $x2,$y2" }
  "mm"       { [Win32]::mouse_event(0x0001, $x, $y, 0, 0); "mm $x,$y" }
  "move"     { [Win32]::SetCursorPos($x,$y)|Out-Null; "move $x,$y" }
  "wfp"      { $p=New-Object System.Drawing.Point $x,$y; $hh=[Win32]::WindowFromPoint($p); "wfp $x,$y -> " + $hh }
  "where"    { $p=New-Object System.Drawing.Point; [Win32]::GetCursorPos([ref]$p)|Out-Null; "cursor=$($p.X),$($p.Y) fg=$([Win32]::GetForegroundWindow())" }
}
if ($wait -gt 0) { Start-Sleep -Milliseconds $wait }