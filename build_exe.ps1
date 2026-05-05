param()

$ErrorActionPreference = "Stop"
$envName = "laciudadquesomos"

conda run -n $envName pyinstaller --clean --noconfirm LACIUDADQUESOMOS.spec

Write-Host ""
Write-Host "Build listo en dist\\LACIUDADQUESOMOS\\ o dist\\LACIUDADQUESOMOS.exe segun PyInstaller."
