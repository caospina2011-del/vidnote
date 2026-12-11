"""Interfaz web del cuaderno. Corre en tu PC y se abre desde cualquier equipo de tu red local."""
import ipaddress
import io
import json
import logging
import os
import queue
import re
import socket
import threading
import time
import traceback
import uuid
import zipfile
from pathlib import Path

import markdown
from flask import Flask, Response, abort, jsonify, make_response, request, send_file

from . import categorias, config, cuaderno, ia, pipeline, seguridad, sistema, transcripcion
from .notas import sin_tildes

app = Flask(__name__)
app.json.sort_keys = False  # respeta el orden pensado de las listas (servicios, idiomas)
AQUI = Path(__file__).resolve().parent
TRABAJOS = {}
MODELOS = ["tiny", "base", "small", "medium", "large-v3"]
ETAPAS = (("Descargando", 5), ("Preparando", 18), ("Transcribiendo", 45), ("Organizando", 85), ("Pidiendo", 92), ("Listo", 100))


# ---------- seguridad basica ----------
_IP_CACHE = {"t": 0, "hosts": set()}


def _hosts_permitidos():
    """Nombres con los que se puede abrir el cuaderno (evita ataques de 'DNS rebinding')."""
    if time.time() - _IP_CACHE["t"] > 60:
        hs = {"127.0.0.1", "localhost", "::1"}
        hs.add(_ip_local())
        try:
            nombre = socket.gethostname().lower()
            hs.update({nombre, nombre + ".local"})
            hs.update(socket.gethostbyname_ex(socket.gethostname())[2])
        except OSError:
            pass
        _IP_CACHE.update(t=time.time(), hosts=hs)
    return _IP_CACHE["hosts"]


def _host_sin_puerto(h):
    h = (h or "").lower()
    if h.startswith("["):
        return h[1:h.find("]")]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _host_valido(h):
    """Nombres de la propia maquina, cualquier direccion IP escrita tal cual (LAN, Tailscale) y los nombres *.ts.net de Tailscale.
    Un ataque de 'DNS rebinding' llega con un nombre de dominio ajeno, nunca con una IP, asi que eso queda bloqueado."""
    if h in _hosts_permitidos() or h.endswith(".ts.net"):
        return True
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return False


@app.before_request
def _proteger():
    if not _host_valido(_host_sin_puerto(request.host)):
        abort(400)
    cfg = config.cargar()
    pin = str(cfg.get("pin") or "")
    if request.method != "GET" and request.headers.get("X-Cuaderno") != "1" and request.path != "/entrar":
        abort(403)  # evita que otra pagina abierta en tu navegador mande acciones al cuaderno
    if pin and request.path != "/entrar" and not seguridad.sesion_valida(request.cookies.get("cv_sesion")):
        if request.path.startswith("/api/"):
            abort(401)
        return Response(_LOGIN, mimetype="text/html")


@app.after_request
def _cabeceras(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return r


_LOGIN = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Vidnote</title><body style="font-family:system-ui;display:grid;place-items:center;min-height:90vh;background:#0f1720;color:#eee">
<form id=f style="text-align:center"><h2>Vidnote</h2>
<input name=pin type=password placeholder="PIN" autocomplete="current-password" autofocus style="padding:.6rem;font-size:1rem">
<button style="padding:.6rem 1rem;font-size:1rem">Entrar</button><p id=m style="color:#f88;min-height:1.4em"></p></form>
<script>f.onsubmit=async e=>{e.preventDefault();m.textContent="";
const r=await fetch('/entrar',{method:'POST',headers:{'X-Cuaderno':'1','Content-Type':'application/json'},body:JSON.stringify({pin:f.pin.value})});
if(r.ok)return location.reload();
if(r.status==429){const s=+r.headers.get('Retry-After')||60;m.textContent='Demasiados intentos. Espera '+(s>=120?Math.ceil(s/60)+' minutos':s+' segundos')+'.'}
else m.textContent='PIN incorrecto.';f.pin.value=''}</script></body>"""


@app.route("/entrar", methods=["POST"])
def entrar():
    guardado = str(config.cargar().get("pin") or "")
    ip = request.remote_addr or "?"
    espera = seguridad.espera_restante(ip)
    if espera:
        r = make_response("espera", 429)
        r.headers["Retry-After"] = str(espera)
        return r
    pin = str((request.json or {}).get("pin") or "")
    if request.headers.get("X-Cuaderno") != "1" or not seguridad.verificar_pin(pin, guardado):
        seguridad.registrar_fallo(ip)
        abort(403)
    seguridad.registrar_acierto(ip)
    if seguridad.es_plano(guardado):  # PIN de una version anterior: se guarda cifrado desde ahora
        config.guardar_local({"pin": seguridad.hashear_pin(pin)})
    r = make_response("ok")
    _poner_cookie(r, seguridad.nueva_sesion())
    return r


def _poner_cookie(resp, token):
    resp.set_cookie("cv_sesion", token, httponly=True, samesite="Strict", secure=request.is_secure,
                    max_age=seguridad.VIDA_SESION)


@app.route("/salir", methods=["POST"])
def salir():
    seguridad.cerrar_sesion(request.cookies.get("cv_sesion"))
    r = make_response("ok")
    r.delete_cookie("cv_sesion")
    return r


@app.route("/api/sesion/cerrar-todas", methods=["POST"])
def api_cerrar_todas():
    seguridad.cerrar_todas()
    r = make_response(jsonify(ok=True))
    r.delete_cookie("cv_sesion")
    return r


# ---------- utilidades ----------
def _carpeta():
    return config.carpeta_cuaderno(config.cargar())


def _ruta_nota(archivo):
    base = _carpeta().resolve()
    ruta = (base / archivo).resolve()
    if base not in ruta.parents or ruta.suffix != ".md" or not ruta.exists():
        abort(404)
    return ruta


def render_md(texto):
    """Markdown a HTML. Todo el HTML escrito a mano se escapa (los titulos vienen de internet)."""
    A, B = "\x00ABRE\x00", "\x00CIERRA\x00"
    texto = re.sub(r"<details><summary>Transcripción completa</summary>", A, texto)
    texto = texto.replace("</details>", B)
    texto = texto.replace("&", "&amp;").replace("<", "&lt;")
    html = markdown.markdown(texto, extensions=["extra", "sane_lists"])
    html = html.replace(A, "<details><summary>Transcripción completa</summary>").replace(B, "</details>")
    html = re.sub(r'href="\s*(javascript|data|vbscript):', 'href="#', html, flags=re.I)
    # sin imagenes remotas: al abrir una nota no se contacta a nadie (ni se revela tu IP)
    html = re.sub(r'<img[^>]*?alt="([^"]*)"[^>]*>', r"[imagen: \1]", html)
    html = re.sub(r"<img[^>]*>", "", html)
    return html


def _ip_local():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def _ip_tailscale():
    """IP de Tailscale de este equipo (100.64.0.0/10), o '' si no esta activo."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("100.100.100.100", 1))
        ip = s.getsockname()[0]
        s.close()
        if ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10"):
            return ip
    except (OSError, ValueError):
        pass
    return ""


def _mensaje_error(e):
    m = re.sub(r"\x1b\[[0-9;]*m|\[[0-9;]*m", "", str(e))
    m = re.sub(r"\s+", " ", m).replace("ERROR: ", "").strip()
    bajo = m.lower()
    if "unsupported url" in bajo:
        return ("Este enlace no es de un sitio que el descargador entienda (por ejemplo Threads). "
                "Abre la publicación y copia el enlace directo del video, si lo tiene.")
    if "no video found" in bajo and "facebook" in bajo:
        return ("Facebook no muestra video en ese enlace sin iniciar sesión, o la publicación no es un video. "
                "Prueba en Ajustes → «Sesión de navegador» (con Facebook abierto en ese navegador).")
    if any(x in bajo for x in ("login", "log in", "cookies", "sign in", "rate-limit", "private", "empty media")):
        pista = " Prueba en Ajustes → «Sesión de navegador» (con tu sesión iniciada en ese navegador)."
    elif "unable to connect" in bajo or "getaddrinfo" in bajo or "urlopen" in bajo:
        pista = " Revisa la conexión a internet."
    elif "no se detectó voz" in bajo:
        pista = ""
    else:
        pista = " Si el enlace es válido, actualiza yt-dlp: pip install -U yt-dlp"
    return "No se pudo: " + m[:200] + ("…" if len(m) > 200 else "") + pista


_ESTADO_COLA = config.DATOS / "estado.json"
_guardar_lock = threading.Lock()
_FILA = queue.Queue()  # un video a la vez, en el orden en que llegaron


def _guardar_cola():
    """Guarda los trabajos para no perderlos si el programa se cierra o se reinicia."""
    with _guardar_lock:
        try:
            _ESTADO_COLA.write_text(json.dumps(list(TRABAJOS.values()), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def _recuperar_cola():
    try:
        antiguos = json.loads(_ESTADO_COLA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for t in antiguos:
        if not isinstance(t, dict) or not isinstance(t.get("url"), str) or not t.get("id"):
            continue
        t.setdefault("t", time.time())
        if not (t.get("ok") or t.get("error")):  # estaba pendiente o a medias: se vuelve a intentar
            t.update(estado="En cola (retomado)", pct=0)
            TRABAJOS[t["id"]] = t
            _FILA.put(t["id"])
        else:
            TRABAJOS[t["id"]] = t


def _correr(id_):
    t = TRABAJOS.get(id_)
    if not t:
        return

    def avance(m):
        t["estado"] = m
        pct = None
        mm = re.match(r"Descargando (\d+)%", m)
        if mm:
            pct = 3 + int(mm.group(1)) * 0.17          # descarga: 3 % a 20 %
        elif m.startswith(("Cargando", "Detectando")):
            pct = 20
        else:
            mt = re.match(r"Transcribiendo (\d+)%", m)
            if mt:
                pct = 20 + int(mt.group(1)) * 0.6      # transcripcion: 20 % a 80 %
            else:
                for pref, p in ETAPAS:
                    if m.startswith(pref):
                        pct = p
        if pct is not None:
            t["pct"] = pct
        if not re.match(r"(Descargando|Transcribiendo) \d+%", m):
            _guardar_cola()

    t["estado"], t["pct"] = "Iniciando…", 5
    try:
        ruta = pipeline.procesar(t["url"], config.cargar(), avance=avance)
        t.update(estado="Listo", ok=True, pct=100, archivo=str(ruta.relative_to(_carpeta())).replace("\\", "/"),
                 aviso=transcripcion.ESTADO.get("aviso", ""))
    except Exception as e:
        traceback.print_exc()  # el detalle completo queda en cuaderno.log
        t.update(estado=_mensaje_error(e), error=True)
    _guardar_cola()


PARANDO = False


def hay_trabajo_activo():
    return any(not (t.get("ok") or t.get("error")) and t.get("pct", 0) > 0 and not t.get("estado", "").startswith("En cola")
               for t in TRABAJOS.values())


def _trabajador():
    while True:
        id_ = _FILA.get()
        while PARANDO:  # el programa se esta cerrando: este video queda en la cola y se retoma al volver a abrir
            time.sleep(1)
        try:
            _correr(id_)
        except Exception:
            traceback.print_exc()


def _arrancar_trabajador():
    threading.Thread(target=_trabajador, daemon=True).start()


# ---------- paginas ----------
@app.route("/")
def inicio():
    return send_file(AQUI / "static" / "app.html", mimetype="text/html")


# ---------- API: notas ----------
@app.route("/api/notas")
def api_notas():
    return jsonify(cuaderno.listar(_carpeta()))


@app.route("/api/nota")
def api_nota():
    ruta = _ruta_nota(request.args["archivo"])
    md = ruta.read_text(encoding="utf-8")
    d = next((x for x in cuaderno.listar(_carpeta()) if x["archivo"] == request.args["archivo"]), {})
    return jsonify(md=md, html=render_md(md), meta=d, comentarios=cuaderno.comentarios(_carpeta(), request.args["archivo"]))


@app.route("/api/nota", methods=["PUT"])
def api_guardar_nota():
    ruta = _ruta_nota(request.json["archivo"])
    md = request.json["md"]
    if not isinstance(md, str) or len(md) > 2_000_000:
        abort(400)
    ruta.write_text(md, encoding="utf-8")
    return jsonify(html=render_md(md))


@app.route("/api/nota", methods=["DELETE"])
def api_borrar_nota():
    _ruta_nota(request.args["archivo"])
    pid = cuaderno.eliminar(_carpeta(), request.args["archivo"])
    return jsonify(ok=True, id=pid)


@app.route("/api/papelera")
def api_papelera():
    return jsonify(cuaderno.listar_papelera(_carpeta()))


@app.route("/api/papelera/restaurar", methods=["POST"])
def api_restaurar():
    try:
        archivo = cuaderno.restaurar(_carpeta(), str((request.json or {}).get("id", "")))
    except KeyError:
        abort(404)
    return jsonify(ok=True, archivo=archivo)


@app.route("/api/papelera", methods=["DELETE"])
def api_vaciar_papelera():
    try:
        cuaderno.vaciar_papelera(_carpeta(), request.args.get("id"))
    except KeyError:
        abort(400)
    return jsonify(ok=True)


@app.route("/api/nota/meta", methods=["POST"])
def api_meta():
    d = request.json or {}
    _ruta_nota(d.get("archivo", ""))
    return jsonify(cuaderno.actualizar_meta(_carpeta(), d["archivo"], d))


@app.route("/api/nota/comentario", methods=["POST"])
def api_comentario():
    d = request.json or {}
    _ruta_nota(d.get("archivo", ""))
    if d.get("accion") not in ("agregar", "editar", "borrar"):
        abort(400)
    return jsonify(comentarios=cuaderno.comentar(_carpeta(), d["archivo"], d["accion"], d.get("id"), d.get("texto", "")))


@app.route("/api/unir", methods=["POST"])
def api_unir():
    d = request.json or {}
    archivos = d.get("archivos")
    titulo = str(d.get("titulo") or "").strip()[:200]
    cat = str(d.get("categoria") or "").strip()
    if not (isinstance(archivos, list) and 2 <= len(archivos) <= 30 and all(isinstance(a, str) for a in archivos)) \
            or not titulo or not cat or len(cat) > 60:
        abort(400)
    for a in archivos:
        _ruta_nota(a)
    try:
        nuevo = cuaderno.unir(_carpeta(), archivos, titulo, cat, bool(d.get("papelera", True)))
    except (KeyError, ValueError):
        abort(400)
    return jsonify(archivo=nuevo)


@app.route("/api/nota/categoria", methods=["POST"])
def api_categoria():
    _ruta_nota(request.json["archivo"])
    cat = (request.json.get("categoria") or "").strip()
    if not cat or len(cat) > 60:
        abort(400)
    nuevo = cuaderno.cambiar_categoria(_carpeta(), request.json["archivo"], cat)
    return jsonify(archivo=nuevo)


@app.route("/api/buscar")
def api_buscar():
    q = sin_tildes(request.args.get("q", "")).strip()
    if len(q) < 2:
        return jsonify([])
    carpeta = _carpeta()
    res = []
    for d in cuaderno.listar(carpeta):
        txt = (carpeta / d["archivo"]).read_text(encoding="utf-8")
        plano = sin_tildes(txt)
        i = plano.find(q)
        en_meta = q in sin_tildes(d["titulo"] + " " + " ".join(d["palabras"]) + " " + d["categoria"] + " " + " ".join(d["mis_etiquetas"]))
        coment = next((c["texto"] for c in cuaderno.comentarios(carpeta, d["archivo"]) if q in sin_tildes(c["texto"])), "") \
            if d["n_comentarios"] else ""
        if i < 0 and not en_meta and not coment:
            continue
        frag = ""
        if i >= 0:  # sin_tildes conserva el largo, asi que el indice sirve en el texto original
            frag = txt[max(0, i - 60): i + 120].replace("\n", " ")
        elif coment:
            frag = "💬 " + coment[:160]
        res.append({"archivo": d["archivo"], "fragmento": frag, "en_titulo": en_meta})
    return jsonify(res)


# ---------- API: enlaces y progreso ----------
@app.route("/api/enlaces", methods=["POST"])
def api_enlaces():
    """Pone enlaces en la cola. Los que ya estan guardados (o ya van en la cola) se devuelven aparte, salvo con forzar."""
    d = request.json or {}
    forzar = bool(d.get("forzar"))
    guardadas = cuaderno.notas_por_url(_carpeta())
    en_cola = {cuaderno.normalizar_url(t["url"]): t for t in TRABAJOS.values() if not t.get("error")}
    nuevos, repetidos, vistos = 0, [], set()
    for linea in (d.get("texto") or "").splitlines():
        url = linea.strip()
        if not url.startswith(("http://", "https://")):
            continue
        clave = cuaderno.normalizar_url(url)
        if not forzar:
            if clave in vistos:
                continue
            vistos.add(clave)
            previa = guardadas.get(clave)
            if previa:
                repetidos.append({"url": url, "titulo": previa["titulo"], "archivo": previa["archivo"], "donde": "cuaderno"})
                continue
            if clave in en_cola:
                repetidos.append({"url": url, "titulo": en_cola[clave].get("url"), "archivo": "", "donde": "cola"})
                continue
        id_ = uuid.uuid4().hex[:8]
        TRABAJOS[id_] = {"id": id_, "url": url, "estado": "En cola", "pct": 0, "t": time.time()}
        _FILA.put(id_)
        nuevos += 1
    _guardar_cola()
    return jsonify(nuevos=nuevos, repetidos=repetidos)


@app.route("/api/trabajos")
def api_trabajos():
    return jsonify(sorted(TRABAJOS.values(), key=lambda x: -x.get("t", 0)))


@app.route("/api/trabajos/<id_>", methods=["DELETE"])
def api_quitar_trabajo(id_):
    t = TRABAJOS.get(id_)
    if t and (t.get("ok") or t.get("error")):
        del TRABAJOS[id_]
        _guardar_cola()
    return jsonify(ok=True)


# ---------- API: categorias ----------
@app.route("/api/categorias")
def api_categorias():
    return jsonify(categorias.cargar())


@app.route("/api/categorias", methods=["PUT"])
def api_guardar_categorias():
    datos = request.json
    if not isinstance(datos, dict) or not all(
            isinstance(k, str) and k.strip() and isinstance(v, list) and all(isinstance(p, str) for p in v)
            for k, v in datos.items()):
        abort(400)
    limpio = {k.strip(): [p.strip() for p in v if p.strip()] for k, v in datos.items()}
    (config.DATOS / "categorias.json").write_text(json.dumps(limpio, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify(ok=True)


@app.route("/api/reclasificar", methods=["POST"])
def api_reclasificar():
    """Vuelve a asignar categoria a las notas que no se movieron a mano."""
    carpeta, cambios = _carpeta(), 0
    for d in cuaderno.listar(carpeta):
        if d.get("manual"):
            continue
        txt = (carpeta / d["archivo"]).read_text(encoding="utf-8")
        cat, etiquetas = categorias.clasificar(" ".join(d["palabras"]) + " " + d["extracto"] + " " + txt[:4000], d["titulo"])
        if cat != d["categoria"]:
            cuaderno.cambiar_categoria(carpeta, d["archivo"], cat, manual=False)
            cambios += 1
    return jsonify(cambios=cambios)


# ---------- API: ajustes ----------
@app.route("/api/ajustes")
def api_ajustes():
    c = config.cargar()
    i = c["ia"]
    return jsonify(modelo_whisper=c["modelo_whisper"], modelos=MODELOS, idioma=c["idioma"],
                   acceso=c.get("acceso", "solo_pc"), pin=bool(c.get("pin")), pin_min=seguridad.MIN_PIN, cifrado=request.is_secure, puerto=c.get("puerto", 5055),
                   ip=_ip_local(), ip_vpn=_ip_tailscale(), cookies_navegador=c.get("cookies_navegador", ""), guardar_audio=bool(c.get("guardar_audio", False)),
                   tema=c.get("tema", "cyber-lineas"), acento=c.get("acento", ""), fondo=c.get("fondo", ""), efectos=c.get("efectos", True),
                   dispositivo="cuda" if c.get("dispositivo") == "cuda" else "cpu", gpu=transcripcion.diagnostico(c.get("dispositivo", "cpu")),
                   ia={"modo": i.get("modo", "ninguna"), "url": i.get("url", ""), "modelo": i.get("modelo", ""),
                       "clave_guardada": bool(ia._clave(c)), "presets": ia.PRESETS,
                       "renombrar": bool(i.get("renombrar", True)),
                       "idioma_notas": i.get("idioma_notas", "video") if i.get("idioma_notas", "video") in ia.IDIOMAS_NOTAS else "video",
                       "idiomas_notas": ia.IDIOMAS_NOTAS})


@app.route("/api/ajustes", methods=["PUT"])
def api_guardar_ajustes():
    d, cambios = request.json or {}, {}
    actual = config.cargar()
    if d.get("modelo_whisper") in MODELOS:
        cambios["modelo_whisper"] = d["modelo_whisper"]
    if isinstance(d.get("idioma"), str) and re.fullmatch(r"auto|[a-z]{2,3}", d["idioma"]):
        cambios["idioma"] = d["idioma"]
    if d.get("tema") in ("cyber-lineas", "cyber", "oscuro", "claro"):
        cambios["tema"] = d["tema"]
    if isinstance(d.get("acento"), str) and re.fullmatch(r"|#[0-9a-fA-F]{6}", d["acento"]):
        cambios["acento"] = d["acento"]
    if isinstance(d.get("fondo"), str) and re.fullmatch(r"|#[0-9a-fA-F]{6}", d["fondo"]):
        cambios["fondo"] = d["fondo"]
    if isinstance(d.get("guardar_audio"), bool):
        cambios["guardar_audio"] = d["guardar_audio"]
    if isinstance(d.get("efectos"), bool):
        cambios["efectos"] = d["efectos"]
    if d.get("dispositivo") in ("cuda", "cpu"):
        cambios["dispositivo"] = d["dispositivo"]
        transcripcion.reiniciar_estado()
    if d.get("cookies_navegador") in ("", "chrome", "firefox", "edge", "safari", "brave"):
        cambios["cookies_navegador"] = d["cookies_navegador"]
    if isinstance(d.get("pin"), str):
        if d["pin"]:
            err = seguridad.validar_pin(d["pin"])
            if err:
                return jsonify(error=err), 400
            cambios["pin"] = seguridad.hashear_pin(d["pin"])
        else:
            cambios["pin"] = ""
    pin_final = cambios.get("pin", actual.get("pin", ""))
    if d.get("acceso") in ("red_local", "solo_pc"):
        cambios["acceso"] = d["acceso"]
    acceso_final = cambios.get("acceso", actual.get("acceso", "solo_pc"))
    if acceso_final == "red_local" and not pin_final:
        return jsonify(error="Para abrirlo desde otros equipos primero pon un PIN."), 400
    if isinstance(d.get("ia"), dict):
        n, i = {}, d["ia"]
        if i.get("modo") in ("ninguna", "api"):
            n["modo"] = i["modo"]
        if isinstance(i.get("renombrar"), bool):
            n["renombrar"] = i["renombrar"]
        if i.get("idioma_notas") in ia.IDIOMAS_NOTAS:
            n["idioma_notas"] = i["idioma_notas"]
        for k, lim in (("url", 300), ("modelo", 120), ("clave", 400)):
            if isinstance(i.get(k), str) and len(i[k]) <= lim:
                if k in ("clave", "modelo") and not i[k].strip():
                    continue  # vacio = conservar lo guardado
                if k == "url" and i[k] and not i[k].startswith(("http://", "https://")):
                    return jsonify(error="La dirección de la IA debe empezar por http:// o https://"), 400
                n[k] = i[k].strip()
        if i.get("borrar_clave"):
            n["clave"] = ""
        if "url" in n and n["url"].rstrip("/") != str(actual["ia"].get("url", "")).rstrip("/") and "modelo" not in n:
            n["modelo"] = ia.modelo_por_defecto(n["url"])  # otro servicio = otro modelo; el viejo ya no sirve
        cambios["ia"] = n
    config.guardar_local(cambios)
    cambio_acceso = "acceso" in cambios and cambios["acceso"] != actual.get("acceso", "solo_pc")
    if cambio_acceso:
        threading.Thread(target=sistema.reiniciar, daemon=True).start()  # la direccion de escucha se fija al arrancar
    resp = make_response(jsonify(ok=True, reinicia=cambio_acceso, espera=cambio_acceso and hay_trabajo_activo()))
    if "pin" in cambios:  # PIN nuevo o quitado: se cierran las sesiones abiertas en otros dispositivos
        seguridad.cerrar_todas()
        if cambios["pin"]:
            _poner_cookie(resp, seguridad.nueva_sesion())  # este dispositivo sigue dentro
        else:
            resp.delete_cookie("cv_sesion")
    return resp


@app.route("/api/ia/probar", methods=["POST"])
def api_ia_probar():
    """Carga la lista de modelos del servicio, elige uno si hace falta y prueba la conexion."""
    cfg = config.cargar()
    modelos, aviso = [], ""
    try:
        modelos = ia.listar_modelos(cfg)
    except Exception as e:
        aviso = str(e)
    actual = cfg["ia"].get("modelo", "")
    if modelos:
        elegido = ia.elegir_modelo(modelos, actual)
    else:
        elegido = actual or ia.modelo_por_defecto(cfg["ia"].get("url", ""))
    if elegido and elegido != actual:
        config.guardar_local({"ia": {"modelo": elegido}})
        cfg = config.cargar()
    if not elegido:
        return jsonify(ok=False, mensaje=aviso or "El servicio no entregó su lista de modelos.", modelos=[], modelo="")
    ok, msg = ia.probar(cfg)
    if aviso:
        msg = f"No se pudo leer la lista de modelos: {aviso[:200]}\n{msg}"
    elif not modelos and not ok:
        msg += "\nEl servicio no entregó su lista de modelos. Revisa que la clave y la dirección sean del mismo servicio."
    return jsonify(ok=ok, mensaje=msg, modelos=modelos, modelo=cfg["ia"].get("modelo", ""))


@app.route("/api/ia/modelos")
def api_ia_modelos():
    cfg = config.cargar()
    try:
        modelos = ia.listar_modelos(cfg)
    except Exception as e:
        return jsonify(modelos=[], modelo=cfg["ia"].get("modelo", ""), error=str(e))
    return jsonify(modelos=modelos, modelo=cfg["ia"].get("modelo", ""))


@app.route("/api/ia/prompt")
def api_ia_prompt():
    return jsonify(prompt=ia.prompt(config.cargar()))


@app.route("/api/ia/prompt", methods=["PUT"])
def api_ia_prompt_guardar():
    t = (request.json or {}).get("prompt")
    if not isinstance(t, str) or not t.strip() or len(t) > 20000:
        abort(400)
    ia.ruta_prompt(config.cargar()).write_text(t.strip() + "\n", encoding="utf-8")
    return jsonify(ok=True)


_RE_TRANSCRIPCION = re.compile(r"(<details><summary>Transcripción completa</summary>\s*)(.*?)(\s*</details>)", re.S)


@app.route("/api/nota/ia", methods=["POST"])
def api_nota_ia():
    """Genera (o rehace) la seccion '## Notas con IA' de una nota ya guardada."""
    cfg = config.cargar()
    if cfg["ia"].get("modo") != "api":
        return jsonify(error="Primero activa la IA por API en Ajustes."), 400
    ruta = _ruta_nota(request.json["archivo"])
    md = ruta.read_text(encoding="utf-8")
    m = _RE_TRANSCRIPCION.search(md)
    if not m:
        return jsonify(error="Esta nota no tiene transcripción."), 400
    h1 = re.search(r"^# (.+)$", md, re.M)
    titulo_actual = h1.group(1).strip() if h1 else ""
    desc = re.search(r"## Descripción del autor\n((?:>.*\n?)+)", md)
    descripcion = "\n".join(l.lstrip("> ").rstrip() for l in desc.group(1).splitlines()) if desc else ""
    try:
        bruto = ia.llamar_api(cfg, m.group(2), titulo_actual, descripcion)
    except Exception as e:
        return jsonify(error=str(e)), 502
    nuevo_titulo, texto = ia.separar_titulo(bruto)
    md = re.sub(r"## Notas con IA\n.*?(?=<details>)", "", md, flags=re.S)
    md = md.replace("<details><summary>Transcripción completa</summary>",
                    "## Notas con IA\n" + texto + "\n\n<details><summary>Transcripción completa</summary>", 1)
    if nuevo_titulo and cfg["ia"].get("renombrar", True) and h1 and nuevo_titulo != titulo_actual:
        if "**Título original:**" not in md:
            md = md.replace("- **Fuente:**", f"- **Título original:** {titulo_actual}\n- **Fuente:**", 1)
        md = md.replace(h1.group(0), "# " + nuevo_titulo, 1)
        cuaderno.cambiar_titulo(_carpeta(), request.json["archivo"], nuevo_titulo)
    ruta.write_text(md, encoding="utf-8")
    return jsonify(md=md, html=render_md(md))


# ---------- API: sistema ----------
@app.route("/api/sistema")
def api_sistema():
    return jsonify(autoinicio=sistema.autoinicio_activo(), bandeja=bandeja_activa)


@app.route("/api/sistema/autoinicio", methods=["PUT"])
def api_autoinicio():
    try:
        sistema.poner_autoinicio(bool((request.json or {}).get("activar")))
    except Exception as e:
        return jsonify(error=f"No se pudo cambiar: {e}"), 500
    return jsonify(autoinicio=sistema.autoinicio_activo())


@app.route("/api/sistema/reiniciar", methods=["POST"])
def api_reiniciar():
    threading.Thread(target=sistema.reiniciar, daemon=True).start()
    return jsonify(ok=True, espera=hay_trabajo_activo())


@app.route("/api/sistema/registro")
def api_registro():
    return Response(sistema.ultimas_lineas(200), mimetype="text/plain; charset=utf-8")


@app.route("/api/gpu/probar", methods=["POST"])
def api_gpu_probar():
    ok, msg = transcripcion.probar_gpu()
    return jsonify(ok=ok, mensaje=msg)


# ---------- API: exportar ----------
@app.route("/api/exportar")
def api_exportar():
    carpeta, formato = _carpeta(), request.args.get("formato", "zip")
    if formato == "md":
        partes = []
        for d in sorted(cuaderno.listar(carpeta), key=lambda x: (x["categoria"], x["fecha"])):
            partes.append(cuaderno.con_comentarios((carpeta / d["archivo"]).read_text(encoding="utf-8"),
                                                   cuaderno.comentarios(carpeta, d["archivo"])))
        r = Response("\n\n---\n\n".join(partes), mimetype="text/markdown")
        r.headers["Content-Disposition"] = "attachment; filename=cuaderno-completo.md"
        return r
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        coment = {d["archivo"]: d.get("comentarios") for d in cuaderno.leer_indice(carpeta) if d.get("comentarios")}
        for f in sorted(carpeta.rglob("*")):
            rel = f.relative_to(carpeta).as_posix()
            if f.is_file() and f.suffix in (".md", ".txt") and not any(p.startswith(".") for p in f.relative_to(carpeta).parts):
                if rel in coment:
                    z.writestr(rel, cuaderno.con_comentarios(f.read_text(encoding="utf-8"), coment[rel]))
                else:
                    z.write(f, rel)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="cuaderno.zip")


@app.route("/api/exportar/nota")
def api_exportar_nota():
    ruta = _ruta_nota(request.args["archivo"])
    r = Response(cuaderno.con_comentarios(ruta.read_text(encoding="utf-8"), cuaderno.comentarios(_carpeta(), request.args["archivo"])),
                 mimetype="text/markdown")
    r.headers["Content-Disposition"] = f'attachment; filename="{ruta.name}"'
    return r


bandeja_activa = False


def _servir(host, puerto, reintentos=20):
    """Arranca el servidor. Tras un reinicio el puerto puede tardar unos segundos en liberarse."""
    for i in range(reintentos):
        try:
            try:
                from waitress import serve
                serve(app, host=host, port=puerto, threads=8)
            except ImportError:
                app.run(host=host, port=puerto, debug=False, threaded=True)
            return
        except OSError as e:
            print(f"Puerto {puerto} ocupado, reintentando… ({e})")
            time.sleep(1)


def iniciar(puerto=None, abrir=True, bandeja=False, reinicio=False):
    global bandeja_activa
    import webbrowser
    cfg = config.cargar()
    puerto = puerto or int(cfg.get("puerto", 5055))
    url = f"http://127.0.0.1:{puerto}"
    if not reinicio and sistema.ya_corriendo(puerto):
        print("El cuaderno ya estaba abierto.")
        if abrir:
            webbrowser.open(url)
        return
    red = cfg.get("acceso", "solo_pc") == "red_local"
    if red and not cfg.get("pin"):
        print("AVISO: el acceso desde la red necesita un PIN. Se abrirá solo en este PC.")
        red = False
    print("\n  Vidnote")
    print(f"  En este PC:        {url}")
    if red:
        print(f"  Desde el celular:  http://{_ip_local()}:{puerto}   (misma red Wi-Fi, pide PIN)")
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    host = "0.0.0.0" if red else "127.0.0.1"
    _recuperar_cola()
    _arrancar_trabajador()
    if abrir:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    if bandeja:
        from . import bandeja as _b
        if _b.disponible():
            bandeja_activa = True
            hilo = threading.Thread(target=_servir, args=(host, puerto), daemon=True)
            hilo.start()
            try:
                _b.correr(url)
            except Exception as e:  # sin escritorio grafico, etc.: sigue sin icono
                print(f"No se pudo crear el icono ({e}); sigue en segundo plano.")
                bandeja_activa = False
                hilo.join()
            return
        print("Sin icono de bandeja (falta pystray/Pillow): sigue funcionando en segundo plano.")
    _servir(host, puerto)
