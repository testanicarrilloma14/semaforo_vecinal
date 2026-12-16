"""
Utilidades comunes para los tests.

Los tests usan el backend "memoria": no necesitan internet ni claves de Firebase,
así que se pueden ejecutar en cualquier ordenador con `python manage.py test`.
"""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from tablon.almacen import reiniciar_almacen
from tablon.repositorio import reiniciar_repositorio
from tablon import servicios


def foto_png(nombre="foto.png"):
    """Crea una imagen PNG real de 10x10 píxeles."""
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, format="PNG")
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")


def foto_jpg_con_gps(nombre="farola.jpg"):
    """JPEG con metadatos EXIF (incluye un bloque GPS) para probar que se eliminan."""
    from PIL import Image

    imagen = Image.new("RGB", (12, 12), "blue")
    exif = Image.Exif()
    exif[0x010F] = "MarcaMovil"          # Make
    exif[0x8825] = {2: (40.0, 25.0, 0.0)}  # GPSInfo: latitud
    buffer = io.BytesIO()
    imagen.save(buffer, format="JPEG", exif=exif.tobytes())
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/jpeg")


def video_mp4(nombre="video.mp4", tamano=2048):
    return SimpleUploadedFile(nombre, b"\x00" * tamano, content_type="video/mp4")


def pdf(nombre="acta.pdf"):
    return SimpleUploadedFile(nombre, b"%PDF-1.4\n%prueba\n", content_type="application/pdf")


DATOS_HILO = {
    "titulo": "Bache peligroso en la Avenida del Puerto",
    "tipo": "queja",
    "tematica": "obras",
    "barrio": "Puerto, frente al número 8",
    "autor": "Carmen",
    "descripcion": "Hay un bache de medio metro en el carril bici.",
}


class TestTablon(SimpleTestCase):
    """Cada test empieza con un tablón vacío y una carpeta de archivos temporal."""

    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        ajustes = override_settings(TABLON_BACKEND="memoria", MEDIA_ROOT=self.carpeta, TABLON_LIMPIAR_EXIF=True)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        self.addCleanup(shutil.rmtree, self.carpeta, ignore_errors=True)
        reiniciar_repositorio()
        reiniciar_almacen()
        self.addCleanup(reiniciar_repositorio)
        self.addCleanup(reiniciar_almacen)
        servicios.obtener_tematicas()  # siembra las 6 temáticas

    def crear_hilo(self, archivos=(), **cambios):
        return servicios.crear_hilo({**DATOS_HILO, **cambios}, list(archivos))
