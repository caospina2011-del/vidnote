"""Guarda las notas como archivos Markdown y mantiene un indice por categoria."""
import json
import re
import shutil
import threading
from datetime import datetime
from urllib.parse import urlparse

from .notas import sin_tildes


def _slug(texto, largo=50):
    s = re.sub(r"[^a-z0-9]+", "-", sin_tildes(texto)).strip("-")
    return (s[:largo].strip("-")) or "video"


def formato_duracion(seg):
    seg = int(seg or 0)
    return f"{seg // 60}:{seg % 60:02d}" if seg else "?"


def construir_nota(meta, categoria, etiquetas, analisis, transcripcion, idioma, ia_texto=None):
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
    titulo = meta.get("titulo") or "Video sin título"
    L = [f"# {titulo}", ""]
    L.append(f"- **Fuente:** {meta.get('url', '')}")
    if meta.get("titulo_original") and meta["titulo_original"] != titulo:
        L.append(f"- **Título original:** {meta['titulo_original']}")
    if meta.get("autor"):
        L.append(f"- **Autor:** {meta['autor']}")
    if meta.get("plataforma"):
        L.append(f"- **Plataforma:** {meta['plataforma']}")
    L.append(f"- **Duración:** {formato_duracion(meta.get('duracion'))}  |  **Idioma:** {idioma}  |  **Guardado:** {ahora}")
    L.append(f"- **Categoría:** {categoria}" + (f"  (también: {', '.join(etiquetas)})" if etiquetas else ""))
    L.append("")
    if analisis["palabras_clave"]:
        L.append("## Temas clave")
        L.append(", ".join(f"`{k}`" for k, _ in analisis["palabras_clave"]))
        L.append("")
    if analisis["resumen"]:
        L.append("## Lo más importante")
        L += [f"- {f}" for f in analisis["resumen"]]
        L.append("")
    if analisis["cifras"]:
        L.append("## Datos y cifras mencionados")
        L += [f"- {f}" for f in analisis["cifras"]]
        L.append("")
    desc = (meta.get("descripcion") or "").strip()
    if desc and desc.lower() not in titulo.lower():
        L.append("## Descripción del autor")
        L += [f"> {linea}" if linea.strip() else ">" for linea in desc.splitlines()]
        L.append("")
    if ia_texto:
        L.append("## Notas con IA")
        L.append(ia_texto)
        L.append("")
    L.append("<details><summary>Transcripción completa</summary>")
    L.append("")
    L.append(transcripcion)
    L.append("")
    L.append("</details>")
    return "\n".join(L) + "\n"


def guardar(carpeta, meta, categoria, contenido):
    destino = carpeta / _slug(categoria, 30)
    destino.mkdir(parents=True, exist_ok=True)
    nombre = f"{datetime.now():%Y-%m-%d}-{_slug(meta.get('titulo') or meta.get('url', ''))}.md"
    ruta = destino / nombre
    n = 2
    while ruta.exists():
        ruta = destino / f"{ruta.stem.rsplit('-v', 1)[0]}-v{n}.md"
        n += 1
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


_lock = threading.RLock()
_cache = {}


def _ruta_indice(carpeta):
    return carpeta / ".indice.json"


def leer_indice(carpeta):
    r = _ruta_indice(carpeta)
    return json.loads(r.read_text(encoding="utf-8")) if r.exists() else []


def _guardar_indice(carpeta, datos):
    _ruta_indice(carpeta).write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    escribir_indice_md(carpeta, datos)


def registrar(carpeta, meta, categoria, etiquetas, palabras, ruta, manual=False):
    with _lock:
        datos = leer_indice(carpeta)
        datos.append({
            "titulo": meta.get("titulo") or "Video sin título",
            "url": meta.get("url", ""),
            "categoria": categoria,
            "etiquetas": etiquetas,
            "palabras": [k for k, _ in palabras][:6],
            "archivo": str(ruta.relative_to(carpeta)).replace("\\", "/"),
            "fecha": datetime.now().strftime("%Y-%m-%d"),
            "plataforma": meta.get("plataforma", ""),
            "autor": meta.get("autor", ""),
            "duracion": meta.get("duracion", 0),
            "manual": manual,
        })
        _guardar_indice(carpeta, datos)


def _dominio(url):
    h = (urlparse(url).netloc or "").lower().replace("www.", "")
    for clave, nombre in (("instagram", "Instagram"), ("youtube", "YouTube"), ("youtu.be", "YouTube"),
                          ("facebook", "Facebook"), ("fb.watch", "Facebook"), ("tiktok", "TikTok"),
                          ("twitter", "X"), ("x.com", "X")):
        if clave in h:
            return nombre
    return h or "Otra"


def resumen_md(ruta):
    """Lee de la nota (con cache) el titulo, un extracto y las palabras clave."""
    try:
        mt = ruta.stat().st_mtime
    except OSError:
        return {}
    c = _cache.get(ruta)
    if c and c[0] == mt:
        return c[1]
    txt = ruta.read_text(encoding="utf-8")
    m = re.search(r"^# (.+)$", txt, re.M)
    out = {"titulo": m.group(1).strip() if m else ruta.stem}
    m = re.search(r"## Lo más importante\n((?:- .*\n?)+)", txt)
    out["extracto"] = (m.group(1).splitlines()[0][2:].strip()[:240] if m else "")
    m = re.search(r"## Temas clave\n(.+)", txt)
    out["palabras"] = re.findall(r"`([^`]+)`", m.group(1)) if m else []
    _cache[ruta] = (mt, out)
    return out


def listar(carpeta):
    """Indice enriquecido con lo que dice cada nota (si el archivo ya no existe, se omite)."""
    res = []
    with _lock:
        for d in leer_indice(carpeta):
            ruta = carpeta / d["archivo"]
            if not ruta.exists():
                continue
            r = resumen_md(ruta)
            e = dict(d)
            e["titulo"] = r.get("titulo") or d["titulo"]
            e["extracto"] = r.get("extracto", "")
            e["palabras"] = r.get("palabras") or d.get("palabras", [])
            e["plataforma"] = d.get("plataforma") or _dominio(d.get("url", ""))
            e["autor"] = d.get("autor", "")
            e["mes"] = d["fecha"][:7]
            res.append(e)
    return res


def _buscar(datos, archivo):
    for d in datos:
        if d["archivo"] == archivo:
            return d
    raise KeyError(archivo)


def cambiar_categoria(carpeta, archivo, categoria, manual=True):
    """Mueve la nota a la carpeta de otra categoria y actualiza indice y encabezado."""
    with _lock:
        datos = leer_indice(carpeta)
        d = _buscar(datos, archivo)
        origen = carpeta / archivo
        if categoria == d["categoria"]:
            d["manual"] = manual or d.get("manual", False)
            _guardar_indice(carpeta, datos)
            return archivo
        destino_dir = carpeta / _slug(categoria, 30)
        destino_dir.mkdir(parents=True, exist_ok=True)
        destino = destino_dir / origen.name
        n = 2
        while destino.exists():
            destino = destino_dir / f"{origen.stem}-{n}{origen.suffix}"
            n += 1
        shutil.move(str(origen), str(destino))
        for extra in origen.parent.glob(origen.stem + ".*"):
            if extra.suffix != ".md":
                shutil.move(str(extra), str(destino.with_suffix(extra.suffix)))
        txt = destino.read_text(encoding="utf-8")
        txt = re.sub(r"^- \*\*Categoría:\*\*.*$", lambda m: f"- **Categoría:** {categoria}", txt, count=1, flags=re.M)
        destino.write_text(txt, encoding="utf-8")
        d["categoria"], d["manual"] = categoria, manual
        d["archivo"] = str(destino.relative_to(carpeta)).replace("\\", "/")
        _guardar_indice(carpeta, datos)
        try:
            origen.parent.rmdir()
        except OSError:
            pass
        return d["archivo"]


def eliminar(carpeta, archivo):
    with _lock:
        datos = leer_indice(carpeta)
        d = _buscar(datos, archivo)
        ruta = carpeta / archivo
        for extra in ruta.parent.glob(ruta.stem + ".*"):
            extra.unlink()
        datos.remove(d)
        _guardar_indice(carpeta, datos)
        try:
            ruta.parent.rmdir()
        except OSError:
            pass


def escribir_indice_md(carpeta, datos=None):
    datos = datos if datos is not None else leer_indice(carpeta)
    por_cat = {}
    for d in datos:
        por_cat.setdefault(d["categoria"], []).append(d)
    L = ["# Mi cuaderno de videos", "", f"{len(datos)} notas · actualizado {datetime.now():%Y-%m-%d %H:%M}", ""]
    for cat in sorted(por_cat):
        L.append(f"## {cat} ({len(por_cat[cat])})")
        for d in sorted(por_cat[cat], key=lambda x: x["fecha"], reverse=True):
            tags = " · ".join(d["palabras"][:4])
            L.append(f"- [{d['titulo']}]({d['archivo']}) — {d['fecha']}" + (f" — _{tags}_" if tags else ""))
        L.append("")
    (carpeta / "INDICE.md").write_text("\n".join(L), encoding="utf-8")


def cambiar_titulo(carpeta, archivo, titulo):
    """Actualiza el titulo de una nota en el indice (el archivo conserva su nombre)."""
    with _lock:
        datos = leer_indice(carpeta)
        for d in datos:
            if d.get("archivo") == archivo:
                d["titulo"] = titulo
        _guardar_indice(carpeta, datos)
    _cache.clear()
