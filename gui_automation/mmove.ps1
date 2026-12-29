param([int]$dx=0,[int]$dy=0,[int]$n=1)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Runtime.InteropServices;
public class MM {
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, int e);
  [DllImport("user32.dll")] public static extern bool GetCursorPos(out Point p);
}
"@
[MM]::SetProcessDPIAware() | Out-Null
$p = New-Object System.Drawing.Point
[MM]::GetCursorPos([ref]$p) | Out-Null
Write-Output ("before=" + $p.X + "," + $p.Y)
for($i=0;$i -lt $n;$i++){ [MM]::mouse_event(0x0001, $dx, $dy, 0, 0); Start-Sleep -Milliseconds 60 }
[MM]::GetCursorPos([ref]$p) | Out-Null
Write-Output ("after=" + $p.X + "," + $p.Y)
