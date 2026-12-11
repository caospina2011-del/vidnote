# Instalador de Vidnote (Windows). Uso:
#   irm https://raw.githubusercontent.com/caospina2011-del/vidnote/main/install.ps1 | iex
# Volver a ejecutar la misma linea actualiza el programa.
$ErrorActionPreference = "Continue"
$Zip = "https://github.com/caospina2011-del/vidnote/archive/refs/heads/main.zip"

function Actualizar-Ruta {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Buscar-Python {
    foreach ($c in @("py -3", "python")) {
        $p = $c -split " "
        if (-not (Get-Command $p[0] -ErrorAction SilentlyContinue)) { continue }
        $resto = @($p | Select-Object -Skip 1)
        $ok = & $p[0] @resto -c "import sys; print(sys.version_info >= (3, 10))" 2>$null
        if ("$ok".Trim() -eq "True") { return $c }
    }
    return $null
}

function Py {
    $p = $PyCmd -split " "
    $resto = @($p | Select-Object -Skip 1)
    & $p[0] @resto @args
}

Write-Host ""
Write-Host "== Vidnote: instalacion ==" -ForegroundColor Cyan

$PyCmd = Buscar-Python
if (-not $PyCmd) {
    Write-Host "No encontre Python 3.10 o superior."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Voy a instalar Python 3.12 con winget (puede pedirte permiso)..."
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        Actualizar-Ruta
        $PyCmd = Buscar-Python
    }
    if (-not $PyCmd) {
        Write-Host "Instala Python desde https://www.python.org/downloads/ (marca 'Add Python to PATH'), cierra esta ventana y vuelve a pegar la linea." -ForegroundColor Yellow
        return
    }
}

Write-Host "Preparando pipx..."
Py -m pipx --version *> $null
if ($LASTEXITCODE -ne 0) {
    Py -m pip install --user --quiet pipx
    if ($LASTEXITCODE -ne 0) { Write-Host "No pude instalar pipx. Copia el error de arriba y mandalo." -ForegroundColor Red; return }
}
Py -m pipx ensurepath *> $null

Write-Host "Instalando el cuaderno (descarga las librerias, puede tardar unos minutos)..."
Py -m pipx install --force $Zip
if ($LASTEXITCODE -ne 0) { Write-Host "Fallo la instalacion. Copia el error de arriba y mandalo." -ForegroundColor Red; return }

$bin = (Py -m pipx environment --value PIPX_BIN_DIR | Select-Object -First 1).Trim()
$exe = Join-Path $bin "vidnote.exe"
& $exe --acceso-directo
Write-Host ""
Write-Host "Listo. Abriendo el cuaderno..." -ForegroundColor Green
Write-Host "La proxima vez usa el acceso directo 'Vidnote' (menu Inicio o Escritorio)."
& $exe
