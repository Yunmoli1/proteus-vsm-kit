param([long]$dlg,[long]$edit,[string]$text,[long]$button)
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class SD {
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageW(IntPtr h, uint m, IntPtr w, string l);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
}
"@
[SD]::SendMessageW([IntPtr]$edit, 0x000C, [IntPtr]::Zero, $text) | Out-Null
Start-Sleep -Milliseconds 400
[SD]::SendMessage([IntPtr]$button, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null
Start-Sleep -Milliseconds 800
Write-Output "sent"
