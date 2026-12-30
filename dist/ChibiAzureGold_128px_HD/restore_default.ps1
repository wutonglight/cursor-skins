<#
.SYNOPSIS
    Restores Windows default system mouse cursors immediately.
#>
$ErrorActionPreference = 'Stop'

$CurReg = 'HKCU:\Control Panel\Cursors'
$AccReg = 'HKCU:\Software\Microsoft\Accessibility'
if (-not (Test-Path $AccReg)) { New-Item -Path $AccReg -Force | Out-Null }

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class CursorRestore2 {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, uint pvParam, uint fWinIni);
}
"@
[CursorRestore2]::SystemParametersInfo(0x2029, 0, [uint32]32, 0x03) | Out-Null

Set-ItemProperty -Path $CurReg -Name 'CursorBaseSize' -Value 32 -Type DWord
Set-ItemProperty -Path $AccReg -Name 'CursorSize' -Value 1 -Type DWord
Set-ItemProperty -Path $CurReg -Name '(Default)' -Value ''
Set-ItemProperty -Path $CurReg -Name 'Scheme Source' -Value 0 -Type DWord

$Keys = @(
    'Arrow','Help','AppStarting','Wait','Crosshair','IBeam','NWPen','No',
    'SizeNS','SizeWE','SizeNWSE','SizeNESW','SizeAll','UpArrow','Hand','Pin','Person'
)
foreach ($k in $Keys) {
    Set-ItemProperty -Path $CurReg -Name $k -Value ''
}

[CursorRestore2]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null

Write-Host ""
Write-Host "已恢复为 Windows 默认鼠标指针与标准大小（32px）！" -ForegroundColor Green
