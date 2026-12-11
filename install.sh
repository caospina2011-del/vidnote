#!/usr/bin/env bash
# Instalador de Vidnote (Mac / Linux). Uso:
#   curl -fsSL https://raw.githubusercontent.com/caospina2011-del/vidnote/main/install.sh | bash
# Volver a ejecutar la misma linea actualiza el programa.
set -e
ZIP="https://github.com/caospina2011-del/vidnote/archive/refs/heads/main.zip"

echo; echo "== Vidnote: instalacion =="

if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Necesitas Python 3.10 o superior."
  echo "Mac: brew install python   |   Ubuntu/Debian: sudo apt install python3 python3-venv"
  exit 1
fi

if ! command -v pipx >/dev/null; then
  echo "Preparando pipx..."
  if command -v brew >/dev/null; then
    brew install pipx
  elif ! python3 -m pip install --user --quiet pipx 2>/dev/null; then
    echo "No pude instalar pipx. En Ubuntu/Debian: sudo apt install pipx"
    exit 1
  fi
  python3 -m pipx ensurepath >/dev/null 2>&1 || true
  export PATH="$HOME/.local/bin:$PATH"
fi

echo "Instalando el cuaderno (descarga las librerias, puede tardar unos minutos)..."
pipx install --force "$ZIP"

export PATH="$HOME/.local/bin:$PATH"
vidnote --acceso-directo || true
echo; echo "Listo. Abriendo el cuaderno..."
echo "La proxima vez escribe en la terminal:  vidnote"
vidnote
