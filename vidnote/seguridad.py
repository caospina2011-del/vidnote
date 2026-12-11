"""PIN y sesiones. El PIN se guarda con sal (scrypt) y cada dispositivo recibe una clave de sesion aleatoria."""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time

from . import config

MIN_PIN, MAX_PIN = 6, 64
VIDA_SESION = 60 * 60 * 24 * 30          # 30 dias
_COMUNES = {"123456", "1234567", "12345678", "123456789", "1234567890", "654321", "987654321", "111111", "000000",
            "121212", "123123", "112233", "696969", "654321", "abcdef", "abc123", "qwerty", "qwerty123", "password",
            "contraseña", "iloveyou", "admin123", "vidnote", "letmein", "2580", "159753", "147258369"}
_lock = threading.Lock()
_ARCHIVO = config.DATOS / "sesiones.json"


# ---------- PIN ----------
def validar_pin(pin):
    """Devuelve un mensaje de error, o '' si el PIN es aceptable."""
    if not MIN_PIN <= len(pin) <= MAX_PIN:
        return f"El PIN debe tener entre {MIN_PIN} y {MAX_PIN} caracteres."
    if len(set(pin)) == 1:
        return "El PIN no puede ser un solo carácter repetido."
    if pin.lower() in _COMUNES:
        return "Ese PIN es de los más usados y se adivina enseguida. Elige otro."
    if pin.isdigit():
        d = [int(c) for c in pin]
        pasos = {b - a for a, b in zip(d, d[1:])}
        if pasos <= {1} or pasos <= {-1}:
            return "El PIN no puede ser una secuencia (123456, 987654…). Elige otro."
    return ""


def hashear_pin(pin):
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(pin.encode(), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def verificar_pin(pin, guardado):
    """True si coincide. Acepta PIN guardado en texto plano (version anterior) para poder migrarlo."""
    if not pin or not guardado:
        return False
    if guardado.startswith("scrypt$"):
        try:
            _, sal, esperado = guardado.split("$")
            h = hashlib.scrypt(pin.encode(), salt=base64.b64decode(sal), n=2 ** 14, r=8, p=1, dklen=32)
            return hmac.compare_digest(h, base64.b64decode(esperado))
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(pin.encode(), guardado.encode())


def es_plano(guardado):
    return bool(guardado) and not guardado.startswith("scrypt$")


# ---------- sesiones (una por dispositivo) ----------
def _leer():
    try:
        return json.loads(_ARCHIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _escribir(d):
    try:
        _ARCHIVO.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def _huella(token):
    return hashlib.sha256(token.encode()).hexdigest()


def nueva_sesion():
    token = secrets.token_urlsafe(32)
    with _lock:
        d = {k: v for k, v in _leer().items() if v > time.time()}
        d[_huella(token)] = time.time() + VIDA_SESION
        _escribir(d)
    return token


def sesion_valida(token):
    if not token:
        return False
    with _lock:
        return _leer().get(_huella(token), 0) > time.time()


def cerrar_sesion(token):
    with _lock:
        d = _leer()
        if d.pop(_huella(token or ""), None) is not None:
            _escribir(d)


def cerrar_todas():
    with _lock:
        _escribir({})


# ---------- freno a los intentos ----------
_FALLOS = {}      # ip -> [fallos seguidos, bloqueado_hasta, ultimo_bloqueo_seg]
_GLOBAL = []      # marcas de tiempo de fallos recientes (cualquier origen)
_GLOBAL_BLOQ = [0.0]


def espera_restante(ip):
    """Segundos que faltan para poder volver a intentar (0 si se puede)."""
    ahora = time.time()
    r = max(0, int(_GLOBAL_BLOQ[0] - ahora))
    f = _FALLOS.get(ip)
    if f:
        r = max(r, int(f[1] - ahora))
    return max(0, r)


def registrar_fallo(ip):
    ahora = time.time()
    f = _FALLOS.setdefault(ip, [0, 0.0, 30])
    f[0] += 1
    if f[0] >= 5:                      # cada 5 fallos: bloqueo que se duplica (1 min, 2, 4... hasta 1 hora)
        f[2] = min(3600, f[2] * 2)
        f[1] = ahora + f[2]
        f[0] = 0
    _GLOBAL[:] = [t for t in _GLOBAL if ahora - t < 600] + [ahora]
    if len(_GLOBAL) >= 25:             # muchos fallos desde cualquier lugar: pausa general de 5 minutos
        _GLOBAL_BLOQ[0] = ahora + 300
        _GLOBAL.clear()


def registrar_acierto(ip):
    _FALLOS.pop(ip, None)
