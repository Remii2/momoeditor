# momoeditor をアプリ (dist\momoeditor\momoeditor.exe) にまとめ、
# Inno Setup があればインストーラー (dist\momoeditor-setup-<版>.exe) も作ります。
#
# 使い方:  .\build.ps1
# 必要なもの:  pip install -r requirements.txt pyinstaller
#             (インストーラーも作るなら Inno Setup 6)

# PyInstaller は途中経過をエラー出力に書くので、終了コードで成功・失敗を判断する
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot

$python = if (Test-Path '.venv\Scripts\python.exe') { '.venv\Scripts\python.exe' } else { 'python' }
$version = & $python -c "import momoeditor; print(momoeditor.__version__)"
Write-Host "momoeditor $version をビルドします"

& $python -m PyInstaller --noconfirm --clean --windowed `
    --name momoeditor `
    --icon momoeditor\resources\icon.ico `
    --add-data "momoeditor\resources;momoeditor\resources" `
    --exclude-module tkinter `
    run_momoeditor.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller が失敗しました' }

$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($iscc) {
    & $iscc "/DMyAppVersion=$version" installer\momoeditor.iss
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup が失敗しました' }
    Write-Host "できました: dist\momoeditor-setup-$version.exe"
} else {
    Write-Host 'Inno Setup が見つからないので、インストーラーは作りませんでした。'
    Write-Host 'アプリ本体はできています: dist\momoeditor\momoeditor.exe'
}
