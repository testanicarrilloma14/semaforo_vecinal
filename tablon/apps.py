from django.apps import AppConfig
from django.conf import settings


class TablonConfig(AppConfig):
    name = "tablon"
    verbose_name = "Tablón ciudadano"

    def ready(self):
        # Modo demo (TABLON_BACKEND=memoria): arrancamos con hilos de ejemplo
        # para poder enseñar la app sin tener Firebase configurado todavía.
        if settings.TABLON_BACKEND == "memoria" and not settings.EJECUTANDO_TESTS:
            from .demo import cargar_datos_demo

            cargar_datos_demo()
