"""Guarda las notas como archivos Markdown y mantiene un indice por categoria."""
import json
import re
import secrets
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
            e["estado"] = d.get("estado") if d.get("estado") in ESTADOS else "por_leer"
            e["favorito"] = bool(d.get("favorito"))
            e["mis_etiquetas"] = list(d.get("mis_etiquetas") or [])
            e["n_comentarios"] = len(d.get("comentarios") or [])
            e.pop("comentarios", None)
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


# ---------- papelera: borrar no es definitivo ----------
PAPELERA = ".papelera"
DIAS_PAPELERA = 30
_RE_PID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")


def eliminar(carpeta, archivo):
    """Manda la nota (y su audio, si lo hay) a la papelera. Devuelve el id para poder deshacer."""
    with _lock:
        datos = leer_indice(carpeta)
        d = _buscar(datos, archivo)
        ruta = carpeta / archivo
        pid = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        dest = carpeta / PAPELERA / pid
        dest.mkdir(parents=True)
        for extra in ruta.parent.glob(ruta.stem + ".*"):
            shutil.move(str(extra), str(dest / extra.name))
        (dest / "entrada.json").write_text(json.dumps({"entrada": d, "borrado": datetime.now().isoformat(timespec="seconds")},
                                                      ensure_ascii=False), encoding="utf-8")
        datos.remove(d)
        _guardar_indice(carpeta, datos)
        try:
            ruta.parent.rmdir()
        except OSError:
            pass
        _cache.clear()
        return pid


def _info_papelera(dest):
    try:
        return json.loads((dest / "entrada.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def listar_papelera(carpeta):
    base = carpeta / PAPELERA
    res = []
    if not base.exists():
        return res
    limite = datetime.now() - timedelta(days=DIAS_PAPELERA)
    for dest in sorted(base.iterdir(), reverse=True):
        info = _info_papelera(dest) if dest.is_dir() and _RE_PID.match(dest.name) else None
        if not info:
            continue
        try:
            borrado = datetime.fromisoformat(info["borrado"])
        except (KeyError, ValueError):
            borrado = datetime.now()
        if borrado < limite:  # pasaron 30 dias: se elimina para siempre
            shutil.rmtree(dest, ignore_errors=True)
            continue
        e = info["entrada"]
        res.append({"id": dest.name, "titulo": e.get("titulo", ""), "categoria": e.get("categoria", ""),
                    "borrado": info["borrado"], "dias": max(0, (borrado + timedelta(days=DIAS_PAPELERA) - datetime.now()).days)})
    return res


def restaurar(carpeta, pid):
    """Devuelve una nota de la papelera a su categoria. Devuelve la ruta relativa de la nota."""
    if not _RE_PID.match(pid):
        raise KeyError(pid)
    with _lock:
        dest = carpeta / PAPELERA / pid
        info = _info_papelera(dest)
        if not info:
            raise KeyError(pid)
        d = info["entrada"]
        original = Path(d["archivo"])
        carpeta_dest = carpeta / original.parent
        carpeta_dest.mkdir(parents=True, exist_ok=True)
        stem, n = original.stem, 2
        while (carpeta_dest / (stem + ".md")).exists():
            stem = f"{original.stem}-restaurada{n}"
            n += 1
        for f in dest.iterdir():
            if f.name != "entrada.json":
                shutil.move(str(f), str(carpeta_dest / (stem + f.suffix)))
        shutil.rmtree(dest, ignore_errors=True)
        d["archivo"] = (original.parent / (stem + ".md")).as_posix()
        datos = leer_indice(carpeta)
        datos.append(d)
        _guardar_indice(carpeta, datos)
        _cache.clear()
        return d["archivo"]


def vaciar_papelera(carpeta, pid=None):
    base = carpeta / PAPELERA
    if pid is not None:
        if not _RE_PID.match(pid):
            raise KeyError(pid)
        shutil.rmtree(base / pid, ignore_errors=True)
    elif base.exists():
        shutil.rmtree(base, ignore_errors=True)


# ---------- estado, favorito, etiquetas propias y comentarios ----------
ESTADOS = ("por_leer", "leyendo", "revisada")


def actualizar_meta(carpeta, archivo, cambios):
    """Cambia estado, favorito o etiquetas propias de una nota (valida cada valor)."""
    with _lock:
        datos = leer_indice(carpeta)
        d = _buscar(datos, archivo)
        if cambios.get("estado") in ESTADOS:
            d["estado"] = cambios["estado"]
        if isinstance(cambios.get("favorito"), bool):
            d["favorito"] = cambios["favorito"]
        if isinstance(cambios.get("mis_etiquetas"), list):
            vistos, limpias = set(), []
            for t in cambios["mis_etiquetas"]:
                t = re.sub(r"\s+", " ", str(t)).strip().lstrip("#")[:30]
                if t and t.lower() not in vistos:
                    vistos.add(t.lower())
                    limpias.append(t)
            d["mis_etiquetas"] = limpias[:20]
        _guardar_indice(carpeta, datos)
        return {"estado": d.get("estado") or "por_leer", "favorito": bool(d.get("favorito")), "mis_etiquetas": list(d.get("mis_etiquetas") or [])}


def comentarios(carpeta, archivo):
    with _lock:
        return list(_buscar(leer_indice(carpeta), archivo).get("comentarios") or [])


def comentar(carpeta, archivo, accion, id_=None, texto=""):
    """accion: 'agregar', 'editar' o 'borrar'. Devuelve la lista de comentarios de la nota."""
    texto = (texto or "").strip()[:2000]
    with _lock:
        datos = leer_indice(carpeta)
        d = _buscar(datos, archivo)
        lista = d.setdefault("comentarios", [])
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
        if accion == "agregar" and texto:
            lista.append({"id": secrets.token_hex(4), "texto": texto, "fecha": ahora})
        elif accion == "editar" and texto:
            for c in lista:
                if c["id"] == id_:
                    c["texto"], c["editado"] = texto, ahora
        elif accion == "borrar":
            d["comentarios"] = [c for c in lista if c["id"] != id_]
        _guardar_indice(carpeta, datos)
        return d["comentarios"]


def con_comentarios(texto, lista):
    """Texto de la nota con sus comentarios al final (para exportar)."""
    if not lista:
        return texto
    L = ["", "## Mis comentarios"]
    for c in lista:
        L.append(f"- _{c['fecha']}_ — " + c["texto"].replace("\n", " "))
    return texto.rstrip() + "\n" + "\n".join(L) + "\n"


# ---------- enlaces repetidos ----------
_PARAMS_UTILES = {"v", "story_fbid", "id", "fbid"}


def normalizar_url(url):
    """Misma forma para el mismo video aunque cambien los parametros de seguimiento."""
    p = urlparse((url or "").strip())
    host = p.netloc.lower()
    for pref in ("www.", "m.", "mobile."):
        if host.startswith(pref):
            host = host[len(pref):]
    path = p.path.rstrip("/")
    q = {k: v[0] for k, v in parse_qs(p.query).items() if k in _PARAMS_UTILES}
    if host == "youtu.be":
        host, q, path = "youtube.com", {"v": path.lstrip("/")}, "/watch"
    elif host.endswith("youtube.com") and path.startswith(("/shorts/", "/embed/", "/live/")):
        q, path = {"v": path.rsplit("/", 1)[1]}, "/watch"
    return host + path + ("?" + "&".join(f"{k}={q[k]}" for k in sorted(q)) if q else "")


def notas_por_url(carpeta):
    """Diccionario url normalizada -> {archivo, titulo} de lo que ya esta guardado."""
    res = {}
    for d in leer_indice(carpeta):
        if d.get("url"):
            res.setdefault(normalizar_url(d["url"]), {"archivo": d["archivo"], "titulo": d["titulo"]})
    return res


# ---------- unir notas ----------
def _partes_nota(txt):
    h1 = re.search(r"^# (.+)$", txt, re.M)
    url = re.search(r"^- \*\*Fuente:\*\* (.*)$", txt, re.M)
    claves = re.findall(r"`([^`]+)`", (re.search(r"## Temas clave\n(.+)", txt) or [None, ""])[1])
    m = re.search(r"## Lo más importante\n((?:- .*\n?)+)", txt)
    puntos = [l[2:].strip() for l in m.group(1).splitlines()] if m else []
    i = txt.find("\n## ")
    cuerpo = txt[i + 1:] if i >= 0 else ""
    cuerpo = re.sub(r"^(#{2,5}) ", r"#\1 ", cuerpo, flags=re.M)  # sus encabezados pasan a un nivel mas abajo
    return (h1.group(1).strip() if h1 else "Sin título"), (url.group(1).strip() if url else ""), claves, puntos, cuerpo


def unir(carpeta, archivos, titulo, categoria, a_papelera=True):
    """Crea una nota nueva con el contenido de varias. Devuelve la ruta relativa de la nueva."""
    if len(set(archivos)) < 2:
        raise ValueError("Elige al menos dos notas.")
    with _lock:
        datos = leer_indice(carpeta)
        entradas = [_buscar(datos, a) for a in archivos]
        partes = [_partes_nota((carpeta / a).read_text(encoding="utf-8")) for a in archivos]
        frec = {}
        for _, _, claves, _, _ in partes:
            for k in claves:
                frec[k] = frec.get(k, 0) + 1
        claves = [k for k, _ in sorted(frec.items(), key=lambda x: -x[1])][:10]
        urls = [u for _, u, _, _, _ in partes if u]
        plats = sorted({e.get("plataforma") or _dominio(e.get("url", "")) for e in entradas})
        total = sum(int(e.get("duracion") or 0) for e in entradas)
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
        L = [f"# {titulo}", ""]
        L.append(f"- **Fuente:** {urls[0] if urls else ''}")
        if len(urls) > 1:
            L.append("- **Otras fuentes:** " + ", ".join(urls[1:]))
        L.append(f"- **Plataforma:** {', '.join(plats)}")
        L.append(f"- **Duración:** {formato_duracion(total)}  |  **Unida de:** {len(archivos)} notas  |  **Guardado:** {ahora}")
        L.append(f"- **Categoría:** {categoria}")
        L.append("")
        if claves:
            L += ["## Temas clave", ", ".join(f"`{k}`" for k in claves), ""]
        resumen = [f"{p}" for _, _, _, pts, _ in partes for p in pts[:3]]
        if resumen:
            L += ["## Lo más importante"] + [f"- {p}" for p in resumen] + [""]
        L += ["## Notas unidas", ""]
        for t, u, _, _, cuerpo in partes:
            L += [f"### {t}", "", f"Fuente: {u}" if u else "", "", cuerpo.strip(), ""]
        ruta = guardar(carpeta, {"titulo": titulo, "url": urls[0] if urls else ""}, categoria, "\n".join(L) + "\n")
        registrar(carpeta, {"titulo": titulo, "url": urls[0] if urls else "", "plataforma": plats[0] if len(plats) == 1 else "Varias",
                            "duracion": total}, categoria, [], [(k, 1) for k in claves], ruta, manual=True)
        datos = leer_indice(carpeta)
        nueva = _buscar(datos, str(ruta.relative_to(carpeta)).replace("\\", "/"))
        estados = {e.get("estado") or "por_leer" for e in entradas}
        nueva["estado"] = "por_leer" if "por_leer" in estados else ("leyendo" if "leyendo" in estados else "revisada")
        nueva["favorito"] = any(e.get("favorito") for e in entradas)
        nueva["mis_etiquetas"] = sorted({t for e in entradas for t in (e.get("mis_etiquetas") or [])})[:20]
        nueva["comentarios"] = [dict(c, texto=f"[{e['titulo']}] {c['texto']}"[:2000])
                                for e in entradas for c in (e.get("comentarios") or [])]
        _guardar_indice(carpeta, datos)
        _cache.clear()
    if a_papelera:
        for a in archivos:
            try:
                eliminar(carpeta, a)
            except KeyError:
                pass
    return str(ruta.relative_to(carpeta)).replace("\\", "/")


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
