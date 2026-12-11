"""Cosas del sistema: registro en archivo, reinicio y arranque automatico con el equipo."""
import logging
import os
import socket
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import DATOS, DESDE_CODIGO, RAIZ

REGISTRO = DATOS / "cuaderno.log"
CARPETA = RAIZ if DESDE_CODIGO else DATOS  # desde donde se lanza el programa
NOMBRE = "Vidnote"


def configurar_registro(redirigir=False):
    """Registro en cuaderno.log. Con redirigir=True (modo segundo plano) print() y errores tambien caen ahi."""
    h = RotatingFileHandler(REGISTRO, maxBytes=500_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    raiz = logging.getLogger()
    raiz.addHandler(h)
    raiz.setLevel(logging.INFO)
    if redirigir or sys.stdout is None or sys.stderr is None:
        class _A:
            def __init__(s, nivel):
                s.nivel, s.b = nivel, ""
            def write(s, t):
                s.b += t
                while "\n" in s.b:
                    l, s.b = s.b.split("\n", 1)
                    if l.strip():
                        logging.log(s.nivel, l)
                return len(t)
            def flush(s):
                pass
            def isatty(s):
                return False
        sys.stdout, sys.stderr = _A(logging.INFO), _A(logging.ERROR)


def ultimas_lineas(n=200):
    if not REGISTRO.exists():
        return ""
    return "\n".join(REGISTRO.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])


def ya_corriendo(puerto):
    try:
        with socket.create_connection(("127.0.0.1", int(puerto)), timeout=0.6):
            return True
    except OSError:
        return False


def _ejecutable_silencioso():
    exe = Path(sys.executable)
    if os.name == "nt":
        w = exe.with_name("pythonw.exe")
        return str(w if w.exists() else exe)
    return str(exe)


def comando(*extra):
    return [_ejecutable_silencioso(), "-m", "vidnote", "--web", "--bandeja", *extra]


def lanzar_nuevo(*extra):
    """Arranca otra copia del programa, separada de esta."""
    kw = {"cwd": str(CARPETA), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen(comando(*extra), **kw)


def cerrar_limpio(espera_max=180):
    """Espera a que termine el video en curso (para no cortar la tarjeta de video a medias) y libera los modelos."""
    from . import transcripcion, web
    web.PARANDO = True
    t0 = time.time()
    while web.hay_trabajo_activo() and time.time() - t0 < espera_max:
        time.sleep(1)
    transcripcion.liberar()


def reiniciar():
    cerrar_limpio()
    lanzar_nuevo("--reinicio", "--silencioso")
    time.sleep(0.4)
    os._exit(0)


# ---------- arranque automatico con el equipo ----------
def _linea(*extra):
    return " ".join(f'"{c}"' for c in comando(*extra))


def autoinicio_activo():
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                winreg.QueryValueEx(k, NOMBRE)
            return True
        if sys.platform == "darwin":
            return _plist().exists()
        return _desktop().exists()
    except OSError:
        return False


def _plist():
    return Path.home() / "Library/LaunchAgents/com.vidnote.plist"


def _desktop():
    return Path.home() / ".config/autostart/vidnote.desktop"


def poner_autoinicio(activar):
    """Activa o quita que el cuaderno arranque (oculto, en la bandeja) al encender el equipo."""
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as k:
            if activar:
                winreg.SetValueEx(k, NOMBRE, 0, winreg.REG_SZ, _linea("--silencioso"))
            else:
                try:
                    winreg.DeleteValue(k, NOMBRE)
                except FileNotFoundError:
                    pass
    elif sys.platform == "darwin":
        p = _plist()
        if activar:
            args = "".join(f"<string>{c}</string>" for c in comando("--silencioso"))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
                         '<key>Label</key><string>com.vidnote</string>'
                         f'<key>ProgramArguments</key><array>{args}</array>'
                         f'<key>WorkingDirectory</key><string>{CARPETA}</string>'
                         '<key>RunAtLoad</key><true/></dict></plist>', encoding="utf-8")
        elif p.exists():
            p.unlink()
    else:
        p = _desktop()
        if activar:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"[Desktop Entry]\nType=Application\nName=Vidnote\nExec={_linea('--silencioso')}\n"
                         f"Path={CARPETA}\n", encoding="utf-8")
        elif p.exists():
            p.unlink()
