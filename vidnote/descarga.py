import re
from pathlib import Path


def limpiar_titulo(titulo, descripcion="", largo=90):
    """Redes como Facebook ponen la publicacion entera (y contadores) como titulo: lo dejamos corto y legible."""
    t = re.sub(r"^\s*[\d.,]+\s*[KMkm]?\s*views?\s*[·•]\s*[\d.,]+\s*[KMkm]?\s*reactions?\s*\|\s*", "", titulo or "")
    generico = re.fullmatch(r"\s*(video|reel|photo|post)\s+by\s+.*", t, re.I) or not t.strip()
    if generico and descripcion.strip():
        t = descripcion
    t = re.sub(r"\s+", " ", t.split("\n")[0] if "\n" in t.strip() else t).strip()
    t = re.sub(r"#\w+", "", t).strip(" |-–—·") or "Video sin título"
    if len(t) > largo:
        t = t[:largo].rsplit(" ", 1)[0].rstrip(" ,;:.|-–—") + "…"
    return t


def descargar_audio(url, carpeta, cookies_navegador="", avance=None):
    """Descarga solo el audio del enlace con yt-dlp. Devuelve (ruta_audio, metadatos)."""
    import time

    import yt_dlp

    ultimo = [0.0]

    def hook(d):
        if not avance or d.get("status") != "downloading" or time.time() - ultimo[0] < 0.5:
            return
        ultimo[0] = time.time()
        hecho = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        mb = hecho / 1_048_576
        if total:
            avance(f"Descargando {int(hecho * 100 / total)}% ({mb:.1f} de {total / 1_048_576:.1f} MB)")
        else:
            avance(f"Descargando… ({mb:.1f} MB)")

    opciones = {
        "progress_hooks": [hook],
        "format": "bestaudio[abr<=96]/worstaudio/worst",  # para voz basta poca calidad: descarga menos
        "outtmpl": str(Path(carpeta) / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "no_color": True,
        "noprogress": True,
    }
    if cookies_navegador:
        # Ayuda con videos que piden sesion (ej. Instagram): chrome, firefox, edge...
        opciones["cookiesfrombrowser"] = (cookies_navegador,)
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=True)
        ruta = Path(ydl.prepare_filename(info))
    meta = {
        "titulo": limpiar_titulo(info.get("title") or "", info.get("description") or ""),
        "descripcion": (info.get("description") or "").strip()[:3000],
        "autor": info.get("uploader") or info.get("channel") or "",
        "duracion": info.get("duration") or 0,
        "plataforma": info.get("extractor_key") or "",
        "url": url,
    }
    return ruta, meta
