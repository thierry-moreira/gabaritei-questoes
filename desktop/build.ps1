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

function Remove-BackendDevelopmentFiles {
    param([Parameter(Mandatory = $true)][string]$Backend)

    $arquivosAntes = Get-ChildItem -LiteralPath $Backend -Recurse -File
    $bytesAntes = ($arquivosAntes | Measure-Object Length -Sum).Sum

    # Testes, documentação, exemplos e caches não são necessários em runtime.
    # Arquivos de licença são preservados propositalmente.
    $nomesDiretorios = @('__tests__', 'tests', 'test', 'docs', 'examples', '__pycache__')
    $diretorios = Get-ChildItem -LiteralPath $Backend -Recurse -Directory |
        Where-Object { $nomesDiretorios -contains $_.Name } |
        Sort-Object { $_.FullName.Length } -Descending
    foreach ($diretorio in $diretorios) {
        Remove-Item -LiteralPath $diretorio.FullName -Recurse -Force
    }

    $padraoArquivos = '\.test\.js$|\.pyc$|\.map$|^\.env($|\.)|^package-lock\.json$|^jest\.config\.js$|^\.pre-commit-config\.yaml$|\.sql$|\.pdf$'
    $arquivos = Get-ChildItem -LiteralPath $Backend -Recurse -File |
        Where-Object { $_.Name -match $padraoArquivos }
    foreach ($arquivo in $arquivos) {
        Remove-Item -LiteralPath $arquivo.FullName -Force
    }

    # Screenshots usados somente no README/documentação, nunca pela aplicação.
    $excluirExatos = @(
        (Join-Path $Backend '_internal\static\index.png'),
        (Join-Path $Backend '_internal\static\imagens')
    )
    foreach ($caminho in $excluirExatos) {
        if (Test-Path -LiteralPath $caminho) {
            Remove-Item -LiteralPath $caminho -Recurse -Force
        }
    }

    $obrigatorios = @(
        '_internal\templates\base_aluno.html',
        '_internal\static\js\vendor\purify.min.js',
        '_internal\static\js\sanitizacao.js',
        '_internal\static\js\eventos.js',
        '_internal\static\js\katex_utils.js',
        '_internal\static\icone.webp',
        '_internal\static\logo.webp'
    )
    foreach ($relativo in $obrigatorios) {
        if (-not (Test-Path -LiteralPath (Join-Path $Backend $relativo))) {
            throw "Asset obrigatório ausente no backend: $relativo"
        }
    }

    $restantes = Get-ChildItem -LiteralPath $Backend -Recurse -File |
        Where-Object { $_.Name -match $padraoArquivos }
    if ($restantes) {
        throw "Arquivos proibidos ainda presentes no pacote: $($restantes.FullName -join ', ')"
    }

    $arquivosDepois = Get-ChildItem -LiteralPath $Backend -Recurse -File
    $bytesDepois = ($arquivosDepois | Measure-Object Length -Sum).Sum
    $removidos = $arquivosAntes.Count - $arquivosDepois.Count
    $economiaKb = [math]::Round(($bytesAntes - $bytesDepois) / 1KB, 1)
    Write-Host "==> Limpeza do backend: $removidos arquivos removidos ($economiaKb KB)."
}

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
Remove-BackendDevelopmentFiles -Backend (Join-Path $raiz 'dist_backend\GabariteiAluno')

# --- 2. Instalador NSIS ---
Write-Host '==> [electron-builder] gerando o instalador NSIS (2-5 min)...'
Push-Location (Join-Path $raiz 'desktop')
npm run dist
Pop-Location

# Intermediários do PyInstaller não são necessários para executar nem distribuir
# o app. dist_backend/ é preservado para inspeção e para novas execuções do builder.
if (Test-Path -LiteralPath (Join-Path $raiz 'build_backend')) {
    Remove-Item -LiteralPath (Join-Path $raiz 'build_backend') -Recurse -Force
}
if (Test-Path -LiteralPath (Join-Path $raiz 'GabariteiAluno.spec')) {
    Remove-Item -LiteralPath (Join-Path $raiz 'GabariteiAluno.spec') -Force
}

Write-Host ''
Write-Host '==> PRONTO: desktop\dist\Gabaritei.exe (+ win-unpacked portatil)'
