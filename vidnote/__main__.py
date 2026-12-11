import argparse
import os
import subprocess
import sys

from . import config, pipeline


def _abrir_en_segundo_plano():
    """Arranca el cuaderno oculto (con icono junto al reloj) y devuelve el control a la terminal."""
    import webbrowser
    from . import sistema
    puerto = int(config.cargar().get("puerto", 5055))
    if sistema.ya_corriendo(puerto):
        print("El cuaderno ya estaba abierto. Abriendo el navegador...")
        webbrowser.open(f"http://127.0.0.1:{puerto}")
        return
    sistema.lanzar_nuevo()
    print("Vidnote abierto en segundo plano (icono junto al reloj).")


def _instalar_gpu():
    paquetes = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"]
    print("Instalando las librerías de NVIDIA (CUDA 12 y cuDNN 9), cerca de 1.2 GB. Puede tardar...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *paquetes])
    except (subprocess.CalledProcessError, OSError):
        print("\nNo se pudo con pip. Si instalaste con pipx, prueba:")
        print('  pipx inject vidnote nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"')
        sys.exit(1)
    print("\nListo. Ahora prueba la tarjeta con:  vidnote --gpu")
    print("y reinicia el cuaderno (icono junto al reloj › Reiniciar).")


def _acceso_directo():
    """Windows: crea «Vidnote» en el menú Inicio y en el Escritorio. Linux: entrada de menú."""
    from . import sistema
    exe = sistema._ejecutable_silencioso()
    if os.name == "nt":
        ps = (
            "$w=New-Object -ComObject WScript.Shell;"
            "$d=@([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('Desktop'));"
            "foreach($c in $d){$s=$w.CreateShortcut((Join-Path $c 'Vidnote.lnk'));"
            f"$s.TargetPath='{exe}';$s.Arguments='-m vidnote --web --bandeja';"
            f"$s.WorkingDirectory='{config.DATOS}';$s.Description='Vidnote';$s.Save()}}"
        )
        subprocess.check_call(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
        print("Acceso directo creado en el menú Inicio y en el Escritorio.")
    elif sys.platform != "darwin":
        d = config.Path.home() / ".local/share/applications"
        d.mkdir(parents=True, exist_ok=True)
        (d / "vidnote.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Vidnote\n"
            f'Exec="{exe}" -m vidnote --web --bandeja\nPath={config.DATOS}\nTerminal=false\n',
            encoding="utf-8")
        print("Entrada creada en el menú de aplicaciones.")
    else:
        print("En Mac abre el cuaderno escribiendo en la terminal:  vidnote")


def main():
    p = argparse.ArgumentParser(prog="vidnote", description="Convierte enlaces de video en notas organizadas.")
    p.add_argument("enlaces", nargs="*", help="uno o más enlaces de video (sin enlaces: abre el cuaderno)")
    p.add_argument("--web", action="store_true", help="abre la interfaz web local (con esta terminal ocupada)")
    p.add_argument("--bandeja", action="store_true", help="segundo plano con icono junto al reloj")
    p.add_argument("--silencioso", action="store_true", help="no abre el navegador al arrancar")
    p.add_argument("--reinicio", action="store_true", help="uso interno: arranque tras reiniciar")
    p.add_argument("--gpu", action="store_true", help="prueba la tarjeta NVIDIA y dice si funciona")
    p.add_argument("--instalar-gpu", action="store_true", help="instala las librerías de NVIDIA (opcional, ~1.2 GB)")
    p.add_argument("--quitar-pin", action="store_true", help="quita el PIN y vuelve al acceso solo desde este equipo")
    p.add_argument("--acceso-directo", action="store_true", help="crea el acceso directo del cuaderno")
    p.add_argument("--archivo", help="archivo de texto con un enlace por línea")
    a = p.parse_args()

    if a.instalar_gpu:
        _instalar_gpu()
        return
    if a.quitar_pin:
        from . import seguridad
        config.guardar_local({"pin": "", "acceso": "solo_pc"})
        seguridad.cerrar_todas()
        print("PIN quitado. El cuaderno quedó accesible solo desde este equipo. Reinícialo para aplicar el cambio.")
        return
    if a.acceso_directo:
        _acceso_directo()
        return
    if a.gpu:
        from .transcripcion import probar_gpu
        ok, msg = probar_gpu()
        print(("FUNCIONA: " if ok else "NO FUNCIONA: ") + msg)
        return
    if a.web:
        from . import sistema
        if a.bandeja or a.silencioso:
            sistema.configurar_registro(redirigir=a.bandeja)
        from .web import iniciar
        iniciar(abrir=not a.silencioso, bandeja=a.bandeja, reinicio=a.reinicio)
        return
    enlaces = list(a.enlaces)
    if a.archivo:
        enlaces += [l.strip() for l in open(a.archivo, encoding="utf-8") if l.strip() and not l.startswith("#")]
    if not enlaces:
        _abrir_en_segundo_plano()
        return
    cfg = config.cargar()
    for url in enlaces:
        print(f"\n== {url}")
        try:
            ruta = pipeline.procesar(url, cfg)
            print("Nota guardada en:", ruta)
        except Exception as e:
            print("No se pudo procesar:", e)


if __name__ == "__main__":
    main()
