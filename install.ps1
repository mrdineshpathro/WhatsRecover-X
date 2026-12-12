$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$venv = Join-Path $env:LOCALAPPDATA 'WA-RecoverX\venv'
$bin = Join-Path $venv 'Scripts'
if (!(Get-Command py -ErrorAction SilentlyContinue)) { throw 'Install Python 3.10+ with the Windows Python launcher first.' }
foreach ($pair in @(@('adb','Google.PlatformTools'),@('ffmpeg','Gyan.FFmpeg'),@('tesseract','UB-Mannheim.TesseractOCR'))) {
    if (!(Get-Command $pair[0] -ErrorAction SilentlyContinue)) {
        Write-Host "Missing optional dependency: $($pair[0])"
        if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Read-Host "Install $($pair[1]) via winget? [y/N]") -eq 'y') {
            winget install --exact --id $pair[1]
            if ($LASTEXITCODE) { Write-Warning 'Install failed. Check PATH or install manually.' }
        }
    }
}
if ((Read-Host "Install into $venv from this checkout and PyPI? [y/N]") -ne 'y') { exit 1 }
py -3 -m venv $venv
if ($LASTEXITCODE) { throw 'venv creation failed' }
& "$bin\python.exe" -m pip install --upgrade '.[gui]'
if ($LASTEXITCODE) { throw 'Installation failed' }
$path = [Environment]::GetEnvironmentVariable('Path','User')
if (($path -split ';') -notcontains $bin) { [Environment]::SetEnvironmentVariable('Path',"$path;$bin",'User') }
& "$bin\wa-recoverx.exe" doctor
Write-Host 'Open a new terminal and run wa-recoverx gui'
