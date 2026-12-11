"""Pipeline completo: enlace -> audio -> transcripcion -> notas -> cuaderno."""
import shutil
import tempfile
from pathlib import Path

from . import categorias, config, cuaderno, ia, notas


def procesar(url, cfg=None, avance=print):
    cfg = cfg or config.cargar()
    carpeta = config.carpeta_cuaderno(cfg)
    carpeta.mkdir(parents=True, exist_ok=True)
    trabajo = Path(tempfile.mkdtemp(dir=config.carpeta_trabajo()))
    try:
        avance("Descargando audio…")
        from .descarga import descargar_audio
        audio, meta = descargar_audio(url, trabajo, cfg.get("cookies_navegador", ""), avance)

        avance("Preparando la transcripción…")
        from .transcripcion import transcribir
        import time
        t0 = time.time()

        def progreso(frac, total):
            m = int(total // 60)
            avance(f"Transcribiendo {int(frac * 100)}% (video de {m} min, van {int((time.time() - t0) // 60)} min)")

        texto, idioma = transcribir(audio, cfg["modelo_whisper"], cfg["idioma"], cfg.get("dispositivo", "cpu"), progreso, avance)
        if not texto:
            raise RuntimeError("No se detectó voz en el video (¿es solo música?).")
        ruta = desde_texto(texto, idioma, meta, cfg, avance)
        if cfg.get("guardar_audio"):
            _guardar_audio(audio, ruta)
        return ruta
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)


def _guardar_audio(audio, ruta_nota):
    """Opcional: deja el audio junto a la nota, con el mismo nombre (al borrar o mover la nota, lo acompana)."""
    import re
    try:
        destino = ruta_nota.with_suffix(Path(audio).suffix)
        shutil.copy2(audio, destino)
        txt = ruta_nota.read_text(encoding="utf-8")
        txt = re.sub(r"^(- \*\*Fuente:\*\*.*)$", lambda m: m.group(1) + f"\n- **Audio guardado:** {destino.name}", txt, count=1, flags=re.M)
        ruta_nota.write_text(txt, encoding="utf-8")
    except Exception:
        pass  # la nota ya esta lista; el audio es un extra


def desde_texto(texto, idioma, meta, cfg=None, avance=print):
    """Todo lo que ocurre despues de tener la transcripcion (tambien sirve para texto pegado a mano)."""
    cfg = cfg or config.cargar()
    carpeta = config.carpeta_cuaderno(cfg)
    carpeta.mkdir(parents=True, exist_ok=True)

    avance("Organizando notas…")
    analisis = notas.analizar(texto, idioma, cfg.get("resumen_frases_max", 10))
    kw_texto = " ".join(k for k, _ in analisis["palabras_clave"])
    categoria, etiquetas = categorias.clasificar(kw_texto + " " + " ".join(analisis["resumen"]) + " " + meta.get("descripcion", "")[:1500] + " " + texto[:3000],
                                                 meta.get("titulo", ""))

    modo = cfg["ia"].get("modo", "ninguna")
    ia_texto = None
    if modo == "api":
        avance("Pidiendo notas a la IA configurada…")
        try:
            bruto = ia.llamar_api(cfg, texto, meta.get("titulo", ""), meta.get("descripcion", ""))
            nuevo_titulo, ia_texto = ia.separar_titulo(bruto)
            if nuevo_titulo and cfg["ia"].get("renombrar", True):
                meta = dict(meta, titulo_original=meta.get("titulo", ""), titulo=nuevo_titulo)
        except Exception as e:  # la nota se guarda igual, sin IA
            ia_texto = f"_(La IA no respondió: {e})_"

    contenido = cuaderno.construir_nota(meta, categoria, etiquetas, analisis, texto, idioma, ia_texto)
    ruta = cuaderno.guardar(carpeta, meta, categoria, contenido)
    cuaderno.registrar(carpeta, meta, categoria, etiquetas, analisis["palabras_clave"], ruta)
    avance("Listo.")
    return ruta
