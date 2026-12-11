"""Organiza una transcripcion SIN IA: palabras clave (YAKE) + frases importantes + cifras."""
import math
import re
import unicodedata

_FIN = re.compile(r"(?<=[.!?…])\s+")

def sin_tildes(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# Palabras de relleno propias del habla; no sirven como "tema"
RELLENO = set(sin_tildes(w) for w in """
hoy quiero quieres hablar hablarles hablamos decir digo dijo dicen cosa cosas algo mucho mucha muchos muchas
vez veces bueno entonces pues ahora aqui alla asi tambien ademas luego despues antes siempre nunca todo todos
cada ciento mismo misma ver veo ves vamos vas voy hacer hace hacen puede pueden pueda debe deben tener tiene
tienen primero segundo tercero ultimo eso esto esos estos tipo forma manera parte lado dia dias mes meses ano anos
like just really kind thing things going gonna want today
tus tu sus necesitas vemos usa usas evita ayuda define entiende clase clave bien mejor puedes debes recuerda
sirve manten mantiene tienes otra otro mira miren
""".split())

# Frases que suelen abrir ideas importantes en un video
MARCADORES = tuple(sin_tildes(w) for w in (
    "primero", "segundo", "tercero", "cuarto", "por ultimo", "lo importante", "lo mas importante", "recuerda",
    "la clave", "clave", "ojo", "cuidado", "no olvides", "el secreto", "consejo", "en resumen", "en conclusion",
    "first", "second", "third", "finally", "remember", "key", "tip", "important"))




def dividir_oraciones(texto):
    texto = re.sub(r"\s+", " ", texto).strip()
    partes = [p.strip() for p in _FIN.split(texto) if p.strip()]
    # Si no hay puntuacion, corta en bloques de ~25 palabras
    if len(partes) <= 2 and len(texto.split()) > 60:
        pal = texto.split()
        partes = [" ".join(pal[i:i + 25]) for i in range(0, len(pal), 25)]
    return partes


def palabras_clave(texto, idioma="es", max_kw=12):
    import yake

    res = []
    for lan in (idioma, "en"):
        try:
            ext = yake.KeywordExtractor(lan=lan, n=1, top=max_kw * 5, dedupLim=0.7)
            res = ext.extract_keywords(texto)
            break
        except Exception:
            res = []
    res = sorted(res, key=lambda x: x[1])  # menor puntaje = mas relevante
    candidatos = []
    for kw, pts in res:
        palabras = sin_tildes(kw).split()
        if any(p in RELLENO for p in palabras) or any(len(p) < 3 for p in palabras):
            continue
        if sin_tildes(kw) in {c[0] for c in candidatos}:
            continue
        candidatos.append((sin_tildes(kw), pts, kw))
    out = []
    for norm, pts, kw in candidatos:
        # descarta una palabra suelta si ya esta dentro de una expresion elegida (y viceversa)
        if any(norm in sin_tildes(k) or sin_tildes(k) in norm for k, _ in out):
            continue
        out.append((kw, pts))
        if len(out) >= max_kw:
            break
    return out


def frases_importantes(oraciones, kws, n):
    """Puntua cada oracion segun cuantas palabras clave contiene; devuelve las mejores en su orden original."""
    if not oraciones:
        return []
    pesos = {sin_tildes(k): 1.0 / (p + 0.01) for k, p in kws}
    puntajes = []
    for i, o in enumerate(oraciones):
        norm = sin_tildes(o)
        total = sum(w for k, w in pesos.items() if k in norm)
        largo = max(len(o.split()), 1)
        if largo < 5:
            total *= 0.3
        if norm.startswith(MARCADORES) or any(m in norm[:60] for m in MARCADORES):
            total = total * 1.5 + 1.0
        puntajes.append((total / math.sqrt(largo), i))
    mejores = sorted(puntajes, reverse=True)[:n]
    return [oraciones[i] for _, i in sorted(mejores, key=lambda x: x[1])]


_CIFRA = re.compile(r"\d")


def datos_y_cifras(oraciones, maximo=8):
    return [o for o in oraciones if _CIFRA.search(o) and 4 <= len(o.split()) <= 45][:maximo]


def analizar(texto, idioma="es", frases_max=10):
    oraciones = dividir_oraciones(texto)
    kws = palabras_clave(texto, idioma)
    n = max(5, min(frases_max, round(len(oraciones) * 0.3)))
    return {
        "palabras_clave": kws,
        "resumen": frases_importantes(oraciones, kws, n),
        "cifras": datos_y_cifras(oraciones),
        "n_oraciones": len(oraciones),
    }
