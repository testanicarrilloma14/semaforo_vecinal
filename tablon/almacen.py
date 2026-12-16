"""
Subida de archivos binarios.

¿Por qué no guardamos las fotos dentro de Firestore? Porque cada documento de
Firestore admite como máximo 1 MB y está pensado para datos pequeños (texto,
números, fechas). Los archivos van a Firebase Storage y en Firestore solo
guardamos sus metadatos: nombre, tipo, tamaño, url_publica y ruta_storage.
"""
import uuid
from urllib.parse import quote

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class AlmacenFirebase:
    def __init__(self):
        from .firebase_cliente import obtener_bucket

        self.bucket = obtener_bucket()

    def subir(self, archivo, ruta, content_type):
        """Sube el archivo y devuelve su URL pública de descarga.

        Usamos un "token de descarga" de Firebase: es lo mismo que hace el SDK web
        con getDownloadURL(). Quien tenga la URL con el token puede verla, pero la
        ruta sin token sigue protegida por storage.rules.
        """
        token = str(uuid.uuid4())
        blob = self.bucket.blob(ruta)
        blob.metadata = {"firebaseStorageDownloadTokens": token}
        archivo.seek(0)
        blob.upload_from_file(archivo, content_type=content_type)
        return (
            f"https://firebasestorage.googleapis.com/v0/b/{self.bucket.name}/o/"
            f"{quote(ruta, safe='')}?alt=media&token={token}"
        )

    def borrar(self, ruta):
        blob = self.bucket.blob(ruta)
        if blob.exists():
            blob.delete()


class AlmacenLocal:
    """Modo demo/tests: guarda en la carpeta media_demo/ del proyecto."""

    def __init__(self):
        self.fs = FileSystemStorage(location=settings.MEDIA_ROOT, base_url=settings.MEDIA_URL)

    def subir(self, archivo, ruta, content_type):
        archivo.seek(0)
        guardado = self.fs.save(ruta, archivo)
        return self.fs.url(guardado)

    def borrar(self, ruta):
        if self.fs.exists(ruta):
            self.fs.delete(ruta)


_almacen = None


def obtener_almacen():
    global _almacen
    if _almacen is None:
        _almacen = AlmacenLocal() if settings.TABLON_BACKEND == "memoria" else AlmacenFirebase()
    return _almacen


def reiniciar_almacen():
    global _almacen
    _almacen = None
