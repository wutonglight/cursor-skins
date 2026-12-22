<#
.SYNOPSIS
    Restores Windows default system mouse cursors immediately.
#>
$ErrorActionPreference = 'Stop'

$CurReg = 'HKCU:\Control Panel\Cursors'
Set-ItemProperty -Path $CurReg -Name '(Default)' -Value ''
Set-ItemProperty -Path $CurReg -Name 'Scheme Source' -Value 0 -Type DWord

$Keys = @(
    'Arrow','Help','AppStarting','Wait','Crosshair','IBeam','NWPen','No',
    'SizeNS','SizeWE','SizeNWSE','SizeNESW','SizeAll','UpArrow','Hand','Pin','Person'
)
foreach ($k in $Keys) {
    Set-ItemProperty -Path $CurReg -Name $k -Value ''
}

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class CursorRestore2 {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
}
"@
[CursorRestore2]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null

Write-Host ""
Write-Host "已恢复为 Windows 默认鼠标指针！" -ForegroundColor Green
