"""
Conexión única con Firebase usando el SDK de administración (firebase-admin).

El SDK de administración se ejecuta en el servidor (Django) con una cuenta de
servicio, por eso puede leer y escribir aunque las reglas de seguridad bloqueen
a los clientes web. Las reglas protegen el acceso directo desde fuera.
"""
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

_app = None


def obtener_app():
    """Inicializa Firebase la primera vez y reutiliza la misma app después."""
    global _app
    if _app is not None:
        return _app

    import firebase_admin
    from firebase_admin import credentials

    ruta = Path(settings.FIREBASE_CREDENTIALS)
    if not ruta.exists():
        raise ImproperlyConfigured(
            f"No encuentro el JSON de la cuenta de servicio en '{ruta}'. "
            "Descárgalo en Firebase > Configuración del proyecto > Cuentas de servicio, "
            "guárdalo en la carpeta claves/ y revisa FIREBASE_CREDENTIALS en tu .env. "
            "Para probar sin Firebase pon TABLON_BACKEND=memoria."
        )
    if not settings.FIREBASE_STORAGE_BUCKET:
        raise ImproperlyConfigured(
            "Falta FIREBASE_STORAGE_BUCKET en el .env (p. ej. mi-proyecto.firebasestorage.app)."
        )

    credencial = credentials.Certificate(str(ruta))
    _app = firebase_admin.initialize_app(credencial, {"storageBucket": settings.FIREBASE_STORAGE_BUCKET})
    return _app


def obtener_firestore():
    from firebase_admin import firestore

    return firestore.client(app=obtener_app())


def obtener_bucket():
    from firebase_admin import storage

    return storage.bucket(app=obtener_app())
