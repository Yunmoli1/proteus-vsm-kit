param([int]$x,[int]$y)
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class MV1 { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y); [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p); [StructLayout(LayoutKind.Sequential)] public struct POINT { public int x,y; } }
"@
[void][MV1]::SetProcessDPIAware()
[void][MV1]::SetCursorPos($x,$y)
$p = New-Object MV1+POINT
[void][MV1]::GetCursorPos([ref]$p)
Write-Output ("at " + $p.x + "," + $p.y)
