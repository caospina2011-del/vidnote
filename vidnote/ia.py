"""Paso OPCIONAL de IA. Por defecto esta apagado (modo "ninguna") y no cuesta nada.

Modo "api": llama a cualquier servicio compatible con la API de OpenAI
(OpenAI, Gemini, OpenRouter, Groq, o un modelo local gratis con Ollama / LM Studio).
La clave se guarda en config.local.json (no se sube a GitHub) o en la variable de entorno VIDNOTE_API_KEY.
OJO: con una IA de tercero, la transcripcion sale de tu computador hacia ese servicio.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from . import config

PRESETS = {
    "Gemini (Google)": {"url": "https://generativelanguage.googleapis.com/v1beta/openai", "modelo": "gemini-2.5-flash"},
    "OpenAI (ChatGPT)": {"url": "https://api.openai.com/v1", "modelo": "gpt-4o-mini"},
    "Claude (Anthropic)": {"url": "https://api.anthropic.com/v1", "modelo": "claude-haiku-5-5"},
    "OpenRouter (muchos modelos)": {"url": "https://openrouter.ai/api/v1", "modelo": ""},
    "Groq": {"url": "https://api.groq.com/openai/v1", "modelo": "llama-3.3-70b-versatile"},
    "Mistral": {"url": "https://api.mistral.ai/v1", "modelo": "mistral-large-latest"},
    "DeepSeek": {"url": "https://api.deepseek.com/v1", "modelo": ""},
    "xAI (Grok)": {"url": "https://api.x.ai/v1", "modelo": ""},
    "Together AI": {"url": "https://api.together.xyz/v1", "modelo": ""},
    "Fireworks AI": {"url": "https://api.fireworks.ai/inference/v1", "modelo": ""},
    "Cerebras": {"url": "https://api.cerebras.ai/v1", "modelo": ""},
    "SambaNova": {"url": "https://api.sambanova.ai/v1", "modelo": ""},
    "NVIDIA NIM": {"url": "https://integrate.api.nvidia.com/v1", "modelo": ""},
    "DeepInfra": {"url": "https://api.deepinfra.com/v1/openai", "modelo": ""},
    "Hugging Face": {"url": "https://router.huggingface.co/v1", "modelo": ""},
    "Ollama (en tu PC, gratis)": {"url": "http://localhost:11434/v1", "modelo": ""},
    "LM Studio (en tu PC, gratis)": {"url": "http://localhost:1234/v1", "modelo": ""},
    "Otro (escribir la dirección)": {"url": "", "modelo": ""},
}

# Orden neutral: alfabético, y «Otro» al final
PRESETS = dict(sorted(PRESETS.items(), key=lambda kv: (kv[0].startswith("Otro"), kv[0].lower())))


def modelo_por_defecto(url):
    """Modelo de respaldo si el servicio no entrega su lista: el del preset que coincide con la direccion."""
    u = str(url or "").rstrip("/")
    for p in PRESETS.values():
        if p["url"] and p["url"].rstrip("/") == u:
            return p["modelo"]
    return ""


IDIOMAS_NOTAS = {"video": "Igual que el video", "español": "Español", "inglés": "Inglés", "portugués": "Portugués",
                 "francés": "Francés", "alemán": "Alemán", "italiano": "Italiano"}


def instruccion_idioma(cfg):
    """Linea extra para el prompt segun el idioma elegido para las notas (vacia = el del video)."""
    i = cfg["ia"].get("idioma_notas", "video")
    if i in IDIOMAS_NOTAS and i != "video":
        return f"\n\nIDIOMA (tiene prioridad sobre cualquier otra indicación): escribe TODAS las notas, el título y los encabezados en {i}, aunque el video esté en otro idioma. No traduzcas nombres propios ni cifras."
    return ""


def ruta_prompt(cfg):
    """Donde se guarda tu versión del prompt."""
    return config.DATOS / cfg["ia"].get("archivo_prompt", "prompt_ia.txt")


def prompt(cfg):
    r = config.recurso(cfg["ia"].get("archivo_prompt", "prompt_ia.txt"))
    return r.read_text(encoding="utf-8").strip() if r.exists() else ""


def _clave(cfg):
    return cfg["ia"].get("clave") or os.environ.get("VIDNOTE_API_KEY", "")


def _pedir(cfg, mensajes, max_tokens=None, espera=300):
    ia = cfg["ia"]
    if not str(ia.get("url", "")).startswith(("http://", "https://")):
        raise ValueError("Falta la dirección (URL) del servicio de IA.")
    datos = {"model": ia["modelo"], "messages": mensajes}
    if max_tokens:
        datos["max_tokens"] = max_tokens
    req = urllib.request.Request(ia["url"].rstrip("/") + "/chat/completions",
                                 data=json.dumps(datos).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    clave = _clave(cfg)
    if clave:
        req.add_header("Authorization", f"Bearer {clave}")
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            resp = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:300]
        if clave:
            cuerpo = cuerpo.replace(clave, "***")
        raise RuntimeError(f"El servicio respondió {e.code}: {cuerpo}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo conectar: {e.reason}") from None
    try:
        eleccion = resp["choices"][0]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("El servicio respondió, pero sin ninguna respuesta de la IA.") from None
    texto = (eleccion.get("message") or {}).get("content")
    if isinstance(texto, list):  # algunos servicios devuelven el texto por partes
        texto = "".join(p.get("text", "") for p in texto if isinstance(p, dict))
    return (texto or "").strip()


def llamar_api(cfg, transcripcion, titulo="", descripcion=""):
    """Envia la transcripcion (con el titulo y la descripcion del video, si los hay) y devuelve el texto de la IA."""
    partes = []
    if titulo:
        partes.append(f"Título original del video: {titulo}")
    if descripcion:
        partes.append(f"Descripción del video:\n{descripcion[:2000]}")
    partes.append(f"Transcripción:\n{transcripcion}")
    r = _pedir(cfg, [{"role": "system", "content": prompt(cfg) + instruccion_idioma(cfg)}, {"role": "user", "content": "\n\n".join(partes)}])
    if not r:
        raise RuntimeError("La IA no devolvió texto. Prueba con otro modelo en Ajustes.")
    return r


_RE_TITULO = re.compile(r"^[\s*#>_`]*(?:t[íi]tulo|title)\s*[:：]\s*(.+?)\s*$", re.I)


def separar_titulo(texto):
    """Si la IA empezo con 'TÍTULO: ...', devuelve (titulo_limpio, resto). Si no, (None, texto)."""
    lineas = (texto or "").strip().splitlines()
    while lineas and not lineas[0].strip():
        lineas.pop(0)
    if lineas:
        m = _RE_TITULO.match(lineas[0])
        if m:
            t = re.sub(r"[*_`#\"“”]", "", m.group(1)).strip()
            t = re.sub(r"\s+", " ", t)[:90].strip()
            return (t or None), "\n".join(lineas[1:]).strip()
    return None, (texto or "").strip()


def probar(cfg):
    """Prueba corta de conexion: devuelve (ok, mensaje)."""
    t0 = time.time()
    try:
        r = _pedir(cfg, [{"role": "user", "content": "Responde solo con la palabra OK."}], max_tokens=300, espera=60)
        corta = re.sub(r"\s+", " ", r)[:60]
        if not corta:
            return True, f"Conectó en {time.time() - t0:.1f} s. El modelo gastó la prueba pensando y no escribió texto; es normal en modelos que razonan."
        return True, f"Conectó en {time.time() - t0:.1f} s. Respuesta: {corta}"
    except Exception as e:
        return False, str(e)


_NO_CHAT = re.compile(r"embed|imagen|veo|tts|whisper|audio|transcribe|moderation|dall-e|image|aqa|realtime|rerank|guard|"
                      r"search|computer-use|robotics|live|learnlm|gemma-?\d*n?-?it?$", re.I)


def _listar_gemini(clave):
    """Lista nativa de Google: trae solo los modelos que sirven para generar texto."""
    ids, token = [], ""
    for _ in range(5):
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200" + (f"&pageToken={token}" if token else "")
        req = urllib.request.Request(url, headers={"x-goog-api-key": clave})
        with urllib.request.urlopen(req, timeout=30) as r:
            datos = json.loads(r.read().decode("utf-8"))
        for m in datos.get("models", []):
            n = str(m.get("name", "")).removeprefix("models/")
            if "generateContent" in (m.get("supportedGenerationMethods") or []) and n.startswith("gemini") and not _NO_CHAT.search(n) and n not in ids:
                ids.append(n)
        token = datos.get("nextPageToken", "")
        if not token:
            break
    return sorted(ids)


def listar_modelos(cfg):
    """Pide al servicio su lista de modelos (GET /models) y deja solo los de chat. Devuelve una lista de nombres."""
    ia = cfg["ia"]
    if not str(ia.get("url", "")).startswith(("http://", "https://")):
        raise ValueError("Falta la dirección (URL) del servicio de IA.")
    clave = _clave(cfg)
    if "generativelanguage.googleapis.com" in ia["url"]:
        try:
            lista = _listar_gemini(clave)
            if lista:
                return lista
        except Exception:
            pass  # si falla, se intenta con la lista compatible con OpenAI
    req = urllib.request.Request(ia["url"].rstrip("/") + "/models")
    if clave:
        req.add_header("Authorization", f"Bearer {clave}")
        if "api.anthropic.com" in ia["url"]:
            req.add_header("x-api-key", clave)
            req.add_header("anthropic-version", "2023-06-01")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:200]
        if clave:
            cuerpo = cuerpo.replace(clave, "***")
        raise RuntimeError(f"El servicio respondió {e.code}: {cuerpo}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"No se pudo conectar: {e.reason}") from None
    filas = datos.get("data") if isinstance(datos, dict) else datos
    ids = []
    for m in filas or []:
        n = m.get("id") if isinstance(m, dict) else m
        if isinstance(n, str):
            n = n.removeprefix("models/")
            if n and not _NO_CHAT.search(n) and n not in ids:
                ids.append(n)
    return sorted(ids)


def _version(nombre):
    return tuple(int(x) for x in re.findall(r"\d+", nombre)[:3]) or (0,)


def elegir_modelo(ids, actual=""):
    """Conserva el modelo actual si existe; si no, escoge uno razonable (rapido y economico, el mas nuevo)."""
    if not ids:
        return actual
    if actual in ids:
        return actual
    baratos = [i for i in ids if re.search(r"(?:^|[-_/.:])(?:mini|flash|haiku|small|8b)(?:$|[-_/.:])", i, re.I) and not re.search(r"lite|preview|exp", i, re.I)]
    pool = baratos or ids
    return max(pool, key=lambda n: (_version(n), n))
