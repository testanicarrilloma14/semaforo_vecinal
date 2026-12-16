"""Filtros de plantilla propios: {% load tablon_extras %}"""
from datetime import datetime, timezone

from django import template
from django.template.defaultfilters import filesizeformat

from ..constantes import ESTADOS, TIPOS

register = template.Library()


@register.filter
def nombre_estado(clave):
    return ESTADOS.get(clave, clave)


@register.filter
def nombre_tipo(clave):
    return TIPOS.get(clave, clave)


@register.filter
def tamano(bytes_):
    """15728640 -> '15,0 MB'"""
    return filesizeformat(bytes_ or 0)


@register.filter
def hace(fecha):
    """Fecha relativa legible: 'hace 5 min', 'hace 3 h', 'hace 2 días'."""
    if not isinstance(fecha, datetime):
        return ""
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    segundos = int((datetime.now(timezone.utc) - fecha).total_seconds())
    if segundos < 60:
        return "ahora mismo"
    minutos = segundos // 60
    if minutos < 60:
        return f"hace {minutos} min"
    horas = minutos // 60
    if horas < 24:
        return f"hace {horas} h"
    dias = horas // 24
    if dias < 30:
        return f"hace {dias} día{'s' if dias != 1 else ''}"
    meses = dias // 30
    if meses < 12:
        return f"hace {meses} mes{'es' if meses != 1 else ''}"
    return f"hace {dias // 365} año{'s' if dias // 365 != 1 else ''}"


@register.filter
def por_tipo(adjuntos, tipo):
    """Filtra la lista de adjuntos por tipo_media ('foto', 'video'...)."""
    return [a for a in (adjuntos or []) if a.get("tipo_media") == tipo]


@register.filter
def indice_paso(estado):
    """Posición del estado en el semáforo: abierto=0, en_progreso=1, solucionado=2."""
    return list(ESTADOS).index(estado) if estado in ESTADOS else 0


@register.filter
def extension(nombre):
    return nombre.rsplit(".", 1)[-1].upper() if "." in (nombre or "") else "ARCHIVO"
