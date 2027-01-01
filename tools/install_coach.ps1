param(
    [string]$Destination = (Join-Path $env:LOCALAPPDATA 'MaaSVWB-Coach'),
    [switch]$NoLaunch
)
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dest = [IO.Path]::GetFullPath($Destination)
if (-not (Test-Path -LiteralPath (Join-Path $source 'MaaSVWB.exe'))) {
    throw 'Open this installer from the extracted Win64 distribution.'
}
if ($dest -eq $source -or $dest.StartsWith($source+'\',[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose a destination outside the application source.'
}
if ((Test-Path -LiteralPath $dest) -and (Get-ChildItem -Force -LiteralPath $dest | Select-Object -First 1)) {
    $dest = Join-Path $dest ('build-' + (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
}
New-Item -ItemType Directory -Force -Path $dest | Out-Null
& robocopy.exe $source $dest /E /XJ /NFL /NDL /NJH /NJS /R:1 /W:1 /XD __pycache__ .git debug
if ($LASTEXITCODE -gt 7) { throw "robocopy failed $LASTEXITCODE" }
Push-Location $dest
try {
    & .\.venv\Scripts\python.exe -X utf8 tools/run_android.py --self-check
    if ($LASTEXITCODE -ne 0) { throw 'Runtime check failed' }
    Write-Host "Installed at $dest"
    if (!$NoLaunch) {
        $desktop = [Environment]::GetFolderPath('DesktopDirectory')
        $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop 'MaaSVWB-Coach.lnk'))
        $link.TargetPath = (Join-Path $dest 'MaaSVWB.exe')
        $link.WorkingDirectory = $dest
        $link.Save()
        Start-Process -FilePath $link.TargetPath -WorkingDirectory $dest -WindowStyle Normal
    }
} finally { Pop-Location }
exit 0
