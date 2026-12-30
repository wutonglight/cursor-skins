<#
.SYNOPSIS
    Installs and immediately applies the Chibi Mint & Crimson HD (128px Bust-Up)
    animated cursor pack for the current Windows user (no Administrator required).
#>
$ErrorActionPreference = 'Stop'

$PackName   = 'ChibiMintCrimson_128px_HD'
$SchemeName = 'Chibi Mint Crimson HD (128px)'
$SrcDir     = Split-Path -Parent $MyInvocation.MyCommand.Path
$DstDir     = Join-Path $env:LOCALAPPDATA "Cursors\$PackName"

New-Item -ItemType Directory -Force -Path $DstDir | Out-Null
Copy-Item -Path (Join-Path $SrcDir '*.ani') -Destination $DstDir -Force

$Map = [ordered]@{
    'Arrow'       = '01_Normal.ani'
    'Help'        = '02_Help.ani'
    'AppStarting' = '03_Working.ani'
    'Wait'        = '04_Busy.ani'
    'Crosshair'   = '05_Precision.ani'
    'IBeam'       = '06_Text.ani'
    'NWPen'       = '07_Handwriting.ani'
    'No'          = '08_Unavailable.ani'
    'SizeNS'      = '09_ResizeNS.ani'
    'SizeWE'      = '10_ResizeEW.ani'
    'SizeNWSE'    = '11_ResizeNWSE.ani'
    'SizeNESW'    = '12_ResizeNESW.ani'
    'SizeAll'     = '13_Move.ani'
    'UpArrow'     = '14_Alternate.ani'
    'Hand'        = '15_Link.ani'
    'Pin'         = '16_Location.ani'
    'Person'      = '17_Person.ani'
}

$CurReg = 'HKCU:\Control Panel\Cursors'
$SchReg = 'HKCU:\Control Panel\Cursors\Schemes'
$AccReg = 'HKCU:\Software\Microsoft\Accessibility'
if (-not (Test-Path $SchReg)) { New-Item -Path $SchReg -Force | Out-Null }
if (-not (Test-Path $AccReg)) { New-Item -Path $AccReg -Force | Out-Null }

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class CursorRefresh {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, uint pvParam, uint fWinIni);
}
"@
[CursorRefresh]::SystemParametersInfo(0x2029, 0, [uint32]64, 0x03) | Out-Null

Set-ItemProperty -Path $CurReg -Name 'CursorBaseSize' -Value 64 -Type DWord
Set-ItemProperty -Path $AccReg -Name 'CursorSize' -Value 3 -Type DWord
Set-ItemProperty -Path $CurReg -Name '(Default)' -Value $SchemeName
Set-ItemProperty -Path $CurReg -Name 'Scheme Source' -Value 1 -Type DWord

foreach ($kv in $Map.GetEnumerator()) {
    $fullPath = Join-Path $DstDir $kv.Value
    Set-ItemProperty -Path $CurReg -Name $kv.Key -Value $fullPath -Type ExpandString
}

$SchemeOrder = @(
    'Arrow','Help','AppStarting','Wait','Crosshair','IBeam','NWPen','No',
    'SizeNS','SizeWE','SizeNWSE','SizeNESW','SizeAll','UpArrow','Hand'
)
$SchemeValue = ($SchemeOrder | ForEach-Object { Join-Path $DstDir $Map[$_] }) -join ','
Set-ItemProperty -Path $SchReg -Name $SchemeName -Value $SchemeValue -Type ExpandString

[CursorRefresh]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  已成功安装并启用：$SchemeName" -ForegroundColor Green
Write-Host "  文件目录：$DstDir" -ForegroundColor Gray
Write-Host "  提示：可在 Windows 设置 -> 辅助功能 -> 鼠标指针 中自由调大/调小！" -ForegroundColor White
Write-Host "  如需还原系统默认指针，双击【恢复默认指针.bat】即可。" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
