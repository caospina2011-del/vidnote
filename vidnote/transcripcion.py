"""Audio -> texto con faster-whisper, local y sin costo.

Por defecto usa el procesador (seguro en cualquier equipo). La tarjeta de video NVIDIA es opcional: la elige el
usuario en Ajustes. Si falla, se usa el procesador y queda anotado en ESTADO para avisarlo.
"""
import glob
import os
import site

_cache = {}
ESTADO = {"usando": None, "aviso": ""}   # usando: "cuda" | "cpu" | None (aun no se ha transcrito)
_forzar_cpu = False                       # se activa si la tarjeta falla durante esta sesion


def liberar():
    """Suelta los modelos (y la memoria de la tarjeta) antes de cerrar el programa."""
    import gc
    _cache.clear()
    gc.collect()


def reiniciar_estado():
    """Se llama al cambiar el dispositivo en Ajustes: vuelve a intentar la tarjeta."""
    global _forzar_cpu
    _forzar_cpu = False
    ESTADO.update(usando=None, aviso="")


_dlls_vistas = set()


def _preparar_dll():
    """En Windows, las librerias NVIDIA instaladas con pip (vidnote --instalar-gpu) quedan en site-packages/nvidia/*/bin."""
    if os.name != "nt":
        return
    carpetas = list(site.getsitepackages()) + [site.getusersitepackages()]
    for base in carpetas:
        for d in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
            if d in _dlls_vistas:
                continue
            _dlls_vistas.add(d)
            try:
                os.add_dll_directory(d)
            except OSError:
                pass
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


_preparar_dll()


def hay_tarjeta_nvidia():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def diagnostico(dispositivo="auto"):
    """Para la pantalla de Ajustes."""
    # con "cpu" no se consulta la tarjeta para nada
    return {"tarjeta_nvidia": hay_tarjeta_nvidia() if dispositivo == "cuda" else None, "usando": ESTADO["usando"], "aviso": ESTADO["aviso"],
            "elegido": dispositivo}


def _modelo(nombre, dispositivo, avisar=None):
    from faster_whisper import WhisperModel

    clave = (nombre, dispositivo)
    if clave not in _cache:
        if avisar:
            avisar("Cargando el modelo de voz (la primera vez se descarga, puede tardar)…")
        _cache[clave] = WhisperModel(nombre, device=dispositivo, compute_type="int8")
    return _cache[clave]


def _correr(ruta_audio, modelo, idioma, dispositivo, progreso=None, avisar=None):
    m = _modelo(modelo, dispositivo, avisar)
    if avisar:
        avisar("Detectando el idioma y empezando a transcribir…")
    segmentos, info = m.transcribe(
        str(ruta_audio),
        language=None if idioma in ("auto", "", None) else idioma,
        vad_filter=True,
    )
    partes = []
    total = getattr(info, "duration", 0) or 0
    for s in segmentos:  # aqui ocurre el trabajo de verdad
        partes.append(s.text.strip())
        if progreso and total:
            progreso(min(s.end / total, 1.0), total)
    return " ".join(partes).strip(), info.language


def transcribir(ruta_audio, modelo="small", idioma="auto", dispositivo="auto", progreso=None, avisar=None):
    """Devuelve (texto, idioma_detectado).

    dispositivo: "cpu" (por defecto) = siempre procesador, sin tocar la tarjeta.  "cuda" = tarjeta NVIDIA, solo si
    el usuario la eligio en Ajustes; si falla, usa el procesador y avisa.
    """
    global _forzar_cpu
    if dispositivo != "cuda":  # por seguridad, solo se usa la tarjeta si el usuario la eligio a proposito
        ESTADO.update(usando="cpu", aviso="")
        return _correr(ruta_audio, modelo, idioma, "cpu", progreso, avisar)
    _preparar_dll()  # por si las librerias NVIDIA se instalaron con el programa ya abierto
    if not hay_tarjeta_nvidia():
        ESTADO.update(usando="cpu", aviso="No se encontró una tarjeta NVIDIA compatible: se usa el procesador (más lento).")
        return _correr(ruta_audio, modelo, idioma, "cpu", progreso, avisar)
    try:
        r = _correr(ruta_audio, modelo, idioma, "cuda", progreso, avisar)
        ESTADO.update(usando="cuda", aviso="")
        return r
    except Exception as e:  # falta una libreria CUDA, poca memoria de video, etc.
        motivo = str(e).splitlines()[0][:160]
        ESTADO.update(usando="cpu", aviso=f"Tu tarjeta NVIDIA no está lista ({motivo}). Se usó el procesador. "
                                          "Ejecuta «vidnote --instalar-gpu» o deja «Procesador» en Ajustes.")
        _cache.pop((modelo, "cuda"), None)  # el modelo quedo a medias: la proxima vez se vuelve a intentar con la tarjeta
        return _correr(ruta_audio, modelo, idioma, "cpu", progreso, avisar)


def probar_gpu():
    """Prueba real: transcribe 3 s de audio de prueba con el modelo tiny en la tarjeta. Devuelve (ok, mensaje)."""
    import math
    import struct
    import tempfile
    import time
    import wave
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
    except Exception as e:
        return False, f"No se pudo cargar ctranslate2: {e}"
    if n < 1:
        return False, ("No se detecta ninguna tarjeta NVIDIA (o falta el controlador). "
                       "Instala/actualiza el controlador de NVIDIA o deja «Procesador» en Ajustes.")
    ruta = os.path.join(tempfile.gettempdir(), "cuaderno_prueba_gpu.wav")
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 220 * i / 16000))) for i in range(48000)))
    t0 = time.time()
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel("tiny", device="cuda", compute_type="int8")
        segs, _ = m.transcribe(ruta, vad_filter=False)
        list(segs)  # aqui se usan cuBLAS/cuDNN de verdad
    except Exception as e:
        faltan = "cublas" in str(e).lower() or "cudnn" in str(e).lower() or "dll" in str(e).lower()
        extra = " Ejecuta «vidnote --instalar-gpu» y reinicia." if faltan else ""
        return False, f"La tarjeta se detecta, pero falló al usarla: {str(e).splitlines()[0][:200]}.{extra}"
    finally:
        try:
            os.remove(ruta)
        except OSError:
            pass
    return True, f"Tarjeta NVIDIA lista ({n} detectada). Prueba completada en {time.time() - t0:.1f} s."
