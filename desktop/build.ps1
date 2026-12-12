# ============================================================
# Build completo do app desktop do Gabaritei Questoes
#   1. Backend PyInstaller -> dist_backend/GabariteiAluno
#   2. Instalador NSIS -> desktop/dist/Gabaritei.exe
# Uso:  powershell -ExecutionPolicy Bypass -File desktop\build.ps1
# ============================================================
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot -Parent
Set-Location $raiz
Write-Host "==> Build do app desktop (raiz: $raiz)"

# --- 1. Backend PyInstaller ---
if (-not (Test-Path (Join-Path $raiz 'venv\Scripts\pyinstaller.exe'))) {
    Write-Host '==> [pyinstaller] instalando...'
    & (Join-Path $raiz 'venv\Scripts\pip.exe') install pyinstaller
}
Write-Host '==> [pyinstaller] empacotando o backend Flask (1-3 min)...'

# Python 3.15 (PEP 793): extensoes compiladas para a ABI estavel "abi3t"
# (ex.: cryptography/hazmat/bindings/_rust.pyd) carregam python3t.dll, que
# fica em <base>\abi3t-compat e NAO e copiado automaticamente pelo
# PyInstaller. Sem ele o backend morre no import com
# "ImportError: DLL load failed while importing _rust".
$pyBase = & (Join-Path $raiz 'venv\Scripts\python.exe') -c "import sys; print(sys.base_prefix)"
$python3t = Join-Path $pyBase 'abi3t-compat\python3t.dll'
$pyiArgs = @(
    '--noconfirm', '--clean', '--name', 'GabariteiAluno',
    '--distpath', 'dist_backend', '--workpath', 'build_backend',
    '--add-data', 'templates;templates',
    '--add-data', 'static;static'
)
if (Test-Path $python3t) {
    $pyiArgs += @('--add-binary', "$python3t;.")
} else {
    throw "python3t.dll nao encontrado em $python3t - necessario para extensoes abi3t (cryptography) no Python 3.15."
}
& (Join-Path $raiz 'venv\Scripts\pyinstaller.exe') @pyiArgs app.py
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller falhou (exit $LASTEXITCODE)."
}
$python3tEmpacotado = Join-Path $raiz 'dist_backend\GabariteiAluno\_internal\python3t.dll'
if (-not (Test-Path $python3tEmpacotado)) {
    throw "python3t.dll nao foi empacotado em $python3tEmpacotado - o backend nao vai importar cryptography/_rust."
}

# --- 2. Instalador NSIS ---
Write-Host '==> [electron-builder] gerando o instalador NSIS (2-5 min)...'
Push-Location (Join-Path $raiz 'desktop')
npm run dist
Pop-Location

Write-Host ''
Write-Host '==> PRONTO: desktop\dist\Gabaritei.exe (+ win-unpacked portatil)'
