"""Datos disponibles en todas las plantillas (y que el JS lee del HTML)."""
import json

from django.conf import settings

from .constantes import EXTENSIONES_POR_TIPO, MAXIMO_ARCHIVOS, TAMANO_MAXIMO_BYTES


def tablon(request):
    return {
        "config_subida_json": json.dumps({
            "maxBytes": TAMANO_MAXIMO_BYTES,
            "maxArchivos": MAXIMO_ARCHIVOS,
            "extensiones": EXTENSIONES_POR_TIPO,
        }),
        "mapa_config_json": json.dumps({
            "centro": settings.TABLON_MAPA_CENTRO,
            "zoom": settings.TABLON_MAPA_ZOOM,
            "teselas": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            "atribucion": '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        }),
        "segundos_refresco": settings.TABLON_SEGUNDOS_REFRESCO,
        "modo_demo": settings.TABLON_BACKEND == "memoria",
    }
