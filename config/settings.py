"""
Configuración de Semáforo Vecinal (proyecto Ciudad Viva).

Idea clave del proyecto: ya NO usamos SQLite para los datos. Los hilos, temáticas
y respuestas viven en Cloud Firestore y los archivos en Firebase Storage.
Los secretos (clave de Django, ruta del JSON de cuenta de servicio, bucket)
se leen de un archivo .env que NUNCA se sube a Git.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Cargamos las variables del archivo .env (si existe) en os.environ.
load_dotenv(BASE_DIR / ".env")


def env_bool(nombre, por_defecto=False):
    """Convierte 'true', '1', 'si' del .env en un booleano de Python."""
    valor = os.getenv(nombre)
    if valor is None:
        return por_defecto
    return valor.strip().lower() in {"1", "true", "si", "sí", "yes", "on"}


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "solo-para-desarrollo-cambia-esto-en-el-env")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

# Publicación en Render: Render nos dice el dominio público (xxx.onrender.com)
# en esta variable, así no hay que escribirlo a mano.
RENDER_HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)

# Los formularios POST desde el dominio público deben ser de confianza para CSRF.
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1")]

# Render (y casi todos los servidores) recibe HTTPS y se lo pasa a Django por HTTP
# avisando con esta cabecera. Así Django sabe que la conexión original era segura.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "tablon",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise sirve el CSS, el JS y las tipografías en producción (con DEBUG=False
    # Django no sirve archivos estáticos por sí mismo).
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "tablon.context_processors.tablon",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Sin base de datos SQL: todo va a Firestore. Django funciona igual porque
# no usamos el ORM ni las apps auth/sessions/admin.
DATABASES = {}

# Los mensajes de feedback ("Hilo publicado") se guardan en una cookie firmada.
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

LANGUAGE_CODE = "es-es"
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"   # aquí los copia "collectstatic" al publicar

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Comprime los estáticos (gzip/brotli) para que la web cargue más rápido.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Solo se usa en modo "memoria" (demo sin Firebase): los archivos van a esta carpeta.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media_demo"

# Archivos > 2,5 MB se escriben en disco temporal en lugar de RAM.
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440

# ---------------------------------------------------------------------------
# Firebase
# ---------------------------------------------------------------------------
# "firestore" = Firebase real (lo normal). "memoria" = demo/tests sin conexión.
EJECUTANDO_TESTS = len(sys.argv) > 1 and sys.argv[1] == "test"
TABLON_BACKEND = "memoria" if EJECUTANDO_TESTS else os.getenv("TABLON_BACKEND", "firestore")

FIREBASE_CREDENTIALS = os.getenv("FIREBASE_CREDENTIALS", str(BASE_DIR / "claves" / "firebase-adminsdk.json"))
FIREBASE_STORAGE_BUCKET = os.getenv("FIREBASE_STORAGE_BUCKET", "")

# Privacidad: quitar metadatos EXIF (incluida la ubicación GPS) de las fotos.
TABLON_LIMPIAR_EXIF = env_bool("TABLON_LIMPIAR_EXIF", True)

# Segundos entre actualizaciones de los contadores de la portada.
TABLON_SEGUNDOS_REFRESCO = int(os.getenv("TABLON_SEGUNDOS_REFRESCO", "20"))

# Mapa: centro y zoom iniciales (por defecto, Madrid). Formato "lat,lng".
TABLON_MAPA_CENTRO = [float(x) for x in os.getenv("TABLON_MAPA_CENTRO", "40.4168,-3.7038").split(",")]
TABLON_MAPA_ZOOM = int(os.getenv("TABLON_MAPA_ZOOM", "13"))

# OpenStreetMap bloquea los mapas si el navegador no envía la cabecera Referer.
# Con este valor se envía solo el dominio (no la ruta completa) a otras webs.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
