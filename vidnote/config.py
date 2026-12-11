import json
import os
import sys
from pathlib import Path

PAQUETE = Path(__file__).resolve().parent
RECURSOS = PAQUETE / "datos"      # valores de fábrica que vienen con el programa (solo lectura)
RAIZ = PAQUETE.parent
# True si se ejecuta desde una carpeta descargada (git clone / zip); False si se instaló con pipx.
DESDE_CODIGO = (RAIZ / "vidnote.py").exists()


def _carpeta_datos():
    env = os.environ.get("VIDNOTE_DATOS")
    if env:
        base = Path(env)
    elif DESDE_CODIGO:
        base = RAIZ
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Vidnote"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Vidnote"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "vidnote"
    base.mkdir(parents=True, exist_ok=True)
    return base


DATOS = _carpeta_datos()          # lo personal: ajustes, cola, registro, categorías y prompt editados


def recurso(nombre):
    """Archivo editable: la copia personal si existe; si no, la de fábrica."""
    p = DATOS / nombre
    return p if p.exists() else RECURSOS / nombre


def cargar():
    """Lee datos/config.json y, si existe, lo completa con config.local.json (personal, no se sube a GitHub)."""
    cfg = json.loads((RECURSOS / "config.json").read_text(encoding="utf-8"))
    local = DATOS / "config.local.json"
    if local.exists():
        extra = json.loads(local.read_text(encoding="utf-8"))
        for k, v in extra.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def carpeta_cuaderno(cfg):
    p = Path(cfg["carpeta_cuaderno"])
    if p.is_absolute():
        return p
    if DESDE_CODIGO:
        return RAIZ / p
    # Instalado con pipx: las notas van a una carpeta fácil de encontrar
    return Path.home() / ("Vidnote" if str(p) == "cuaderno" else p)


def carpeta_trabajo():
    p = DATOS / "trabajo"
    p.mkdir(exist_ok=True)
    return p


def guardar_local(cambios):
    """Guarda ajustes en config.local.json (se mezcla con lo que ya haya)."""
    local = DATOS / "config.local.json"
    actual = json.loads(local.read_text(encoding="utf-8")) if local.exists() else {}
    for k, v in cambios.items():
        if isinstance(v, dict) and isinstance(actual.get(k), dict):
            actual[k].update(v)
        else:
            actual[k] = v
    local.write_text(json.dumps(actual, ensure_ascii=False, indent=2), encoding="utf-8")
