"""Asigna categoria por palabras clave. Las listas viven en categorias.json y las editas tu."""
import json
import re

from . import config
from .notas import sin_tildes

SIN_CATEGORIA = "Sin categoría"


def cargar():
    return json.loads(config.recurso("categorias.json").read_text(encoding="utf-8"))


def puntuar(texto, titulo="", catalogo=None):
    catalogo = catalogo or cargar()
    base = sin_tildes(f"{titulo} {titulo} {texto}")  # el titulo pesa doble
    res = {}
    for cat, palabras in catalogo.items():
        pts = 0
        for p in palabras:
            patron = r"\b" + re.escape(sin_tildes(p))
            pts += len(re.findall(patron, base))
        if pts:
            res[cat] = pts
    return res


def clasificar(texto, titulo="", minimo=2):
    """Devuelve (categoria_principal, etiquetas_secundarias)."""
    res = puntuar(texto, titulo)
    if not res:
        return SIN_CATEGORIA, []
    orden = sorted(res.items(), key=lambda x: -x[1])
    if orden[0][1] < minimo:
        return SIN_CATEGORIA, []
    principal = orden[0][0]
    otras = [c for c, p in orden[1:] if p >= max(minimo, orden[0][1] * 0.4)]
    return principal, otras[:3]
