"""Icono junto al reloj (bandeja del sistema): Abrir / Ver registro / Reiniciar / Salir.
Si pystray o Pillow no estan, el programa sigue funcionando igual, solo que sin icono."""
import os
import subprocess
import sys
import webbrowser

from . import sistema


def _icono():
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (64, 64), (7, 7, 13, 255))
    d = ImageDraw.Draw(im)
    d.polygon([(0, 0), (50, 0), (64, 14), (64, 64), (14, 64), (0, 50)], outline=(0, 240, 255, 255), width=4)
    d.rectangle([20, 18, 44, 24], fill=(255, 43, 214, 255))
    d.rectangle([20, 30, 44, 36], fill=(0, 240, 255, 255))
    d.rectangle([20, 42, 36, 48], fill=(0, 240, 255, 255))
    return im


def _abrir_archivo(ruta):
    if os.name == "nt":
        os.startfile(ruta)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(ruta)])
    else:
        subprocess.Popen(["xdg-open", str(ruta)])


def disponible():
    try:
        import PIL  # noqa
        import pystray  # noqa
        return True
    except Exception:
        return False


def correr(url, al_salir=None):
    """Bloquea en el hilo principal hasta que el usuario elige Salir."""
    import pystray
    from pystray import Menu, MenuItem as It

    def salir(icon, _):
        icon.stop()
        sistema.cerrar_limpio()
        os._exit(0)

    menu = Menu(
        It("Abrir cuaderno", lambda i, _: webbrowser.open(url), default=True),
        It("Ver registro", lambda i, _: _abrir_archivo(sistema.REGISTRO) if sistema.REGISTRO.exists() else None),
        It("Reiniciar", lambda i, _: sistema.reiniciar()),
        It("Salir", salir),
    )
    pystray.Icon("cuaderno", _icono(), "Vidnote", menu).run()
