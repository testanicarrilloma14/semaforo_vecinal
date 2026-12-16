"""
Formularios y validación de archivos (primera barrera de seguridad).

Orden de defensa en profundidad:
1. JavaScript avisa en el navegador (comodidad, se puede saltar).
2. forms.py lo comprueba en el servidor (obligatorio, aquí).
3. storage.rules / firestore.rules bloquean accesos directos a Firebase.
"""
import os

from django import forms
from django.core.exceptions import ValidationError
from django.template.defaultfilters import filesizeformat

from .constantes import (
    ESTADOS, ESTADO_SOLUCIONADO, EXTENSIONES_PERMITIDAS, LIMITES, MAXIMO_ARCHIVOS,
    TAMANO_MAXIMO_BYTES, TIPOS, tipo_media_de,
)


class EntradaArchivosMultiples(forms.ClearableFileInput):
    """Input <input type="file" multiple> (Django lo exige declarar así)."""
    allow_multiple_selected = True


class CampoArchivosMultiples(forms.FileField):
    """Campo que devuelve una LISTA de archivos validados."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", EntradaArchivosMultiples(attrs={
            "accept": ",".join(EXTENSIONES_PERMITIDAS),
            "class": "dropzone__input",
        }))
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            return []
        archivos = data if isinstance(data, (list, tuple)) else [data]
        if len(archivos) > MAXIMO_ARCHIVOS:
            raise ValidationError(f"Puedes adjuntar como máximo {MAXIMO_ARCHIVOS} archivos a la vez.")
        errores = []
        for archivo in archivos:
            try:
                validar_archivo(archivo)
            except ValidationError as e:
                errores.extend(e.messages)
        if errores:
            raise ValidationError(errores)
        return list(archivos)


def _firma_correcta(archivo, ext):
    """Mira los primeros bytes para detectar archivos renombrados (p. ej. un .exe
    llamado foto.jpg). No es infalible, pero frena los casos más evidentes."""
    archivo.seek(0)
    cabecera = archivo.read(16)
    archivo.seek(0)
    if tipo_media_de(archivo.name) == "foto":
        try:
            from PIL import Image

            Image.open(archivo).verify()
            return True
        except Exception:
            return False
        finally:
            archivo.seek(0)
    if ext == ".pdf":
        return cabecera.startswith(b"%PDF")
    if ext == ".docx":
        return cabecera.startswith(b"PK")
    if ext == ".doc":
        return cabecera.startswith(b"\xd0\xcf\x11\xe0")
    return True  # audio, vídeo y txt: confiamos en extensión + reglas de Storage


def validar_archivo(archivo):
    nombre = os.path.basename(archivo.name)
    ext = os.path.splitext(nombre)[1].lower()
    if ext not in EXTENSIONES_PERMITIDAS:
        raise ValidationError(
            f"«{nombre}»: formato {ext or 'sin extensión'} no admitido. "
            f"Usa fotos, vídeos, audios o documentos ({', '.join(EXTENSIONES_PERMITIDAS)})."
        )
    if archivo.size == 0:
        raise ValidationError(f"«{nombre}» está vacío.")
    if archivo.size > TAMANO_MAXIMO_BYTES:
        raise ValidationError(
            f"«{nombre}» pesa {filesizeformat(archivo.size)}; el máximo es "
            f"{filesizeformat(TAMANO_MAXIMO_BYTES)}. Prueba a recortar el vídeo o reducir la foto."
        )
    if not _firma_correcta(archivo, ext):
        raise ValidationError(f"«{nombre}» no parece un archivo {ext} válido.")


def _texto(nombre, etiqueta, widget=forms.TextInput, ayuda="", **attrs):
    """Crea un CharField con los límites de constantes.LIMITES y maxlength en HTML."""
    minimo, maximo = LIMITES[nombre]
    return forms.CharField(
        label=etiqueta,
        min_length=minimo,
        max_length=maximo,
        help_text=ayuda,
        widget=widget(attrs={"maxlength": maximo, **attrs}),
        error_messages={
            "required": f"Escribe {etiqueta.lower()}.",
            "min_length": f"{etiqueta}: escribe al menos {minimo} caracteres.",
            "max_length": f"{etiqueta}: como máximo {maximo} caracteres.",
        },
    )


class HiloForm(forms.Form):
    titulo = _texto("titulo", "Título", ayuda="Resume el problema o el aviso en una frase.",
                    placeholder="Farola apagada en la esquina de Calle Mayor")
    tipo = forms.ChoiceField(label="Tipo", choices=list(TIPOS.items()), widget=forms.RadioSelect)
    tematica = forms.ChoiceField(label="Temática")
    barrio = _texto("barrio", "Barrio o zona", ayuda="Lo más concreto posible: calle, plaza, número.",
                    placeholder="Centro, Calle Mayor 12", autocomplete="off")
    autor = _texto("autor", "Tu nombre", ayuda="Se mostrará públicamente. Puede ser un alias.",
                   autocomplete="nickname", **{"data-recordar": "autor"})
    descripcion = _texto("descripcion", "Descripción", widget=forms.Textarea,
                         ayuda="Qué pasa, desde cuándo y a quién afecta.", rows=6)
    adjuntos = CampoArchivosMultiples(label="Fotos, vídeos, audios o documentos")
    # Punto en el mapa (opcional). Los rellena el JavaScript del selector de mapa.
    lat = forms.FloatField(required=False, min_value=-90, max_value=90, widget=forms.HiddenInput)
    lng = forms.FloatField(required=False, min_value=-180, max_value=180, widget=forms.HiddenInput)

    def __init__(self, *args, tematicas=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tematica"].choices = [("", "Elige una temática")] + [
            (t["id"], f'{t["icono"]} {t["nombre"]}') for t in tematicas
        ]


    def clean(self):
        datos = super().clean()
        # O vienen las dos coordenadas o ninguna.
        if (datos.get("lat") is None) != (datos.get("lng") is None):
            raise ValidationError("La ubicación del mapa está incompleta. Vuelve a marcar el punto o quítalo.")
        if "lat" in self.errors or "lng" in self.errors:
            raise ValidationError("La ubicación del mapa no es válida. Vuelve a marcar el punto.")
        return datos


class RespuestaForm(forms.Form):
    autor = _texto("autor", "Tu nombre", autocomplete="nickname", **{"data-recordar": "autor"})
    mensaje = _texto("mensaje", "Mensaje", widget=forms.Textarea, rows=4,
                     placeholder="Aporta información, una foto nueva o una actualización")
    adjuntos = CampoArchivosMultiples(label="Adjuntar archivos")


class CambioEstadoForm(forms.Form):
    nuevo_estado = forms.ChoiceField(choices=list(ESTADOS.items()), widget=forms.HiddenInput)
    autor = _texto("autor", "Tu nombre", autocomplete="nickname", **{"data-recordar": "autor"})
    nota = forms.CharField(label="Nota (opcional)", required=False, max_length=500,
                           widget=forms.Textarea(attrs={"rows": 2, "maxlength": 500}))
    resumen_solucion = forms.CharField(
        label="¿Cómo se ha solucionado?", required=False, max_length=LIMITES["resumen_solucion"][1],
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": LIMITES["resumen_solucion"][1]}),
    )

    def clean(self):
        datos = super().clean()
        if datos.get("nuevo_estado") == ESTADO_SOLUCIONADO:
            resumen = (datos.get("resumen_solucion") or "").strip()
            if len(resumen) < LIMITES["resumen_solucion"][0]:
                self.add_error("resumen_solucion", "Explica la solución en al menos 10 caracteres.")
        return datos


class FiltroForm(forms.Form):
    """Valida los parámetros GET de la portada (?tematica=&estado=&tipo=&q=&orden=)."""
    q = forms.CharField(required=False, max_length=100)
    vista = forms.ChoiceField(required=False, choices=[("lista", "Lista"), ("mapa", "Mapa")])
    tematica = forms.CharField(required=False, max_length=40)
    estado = forms.ChoiceField(required=False, choices=[("", "Todos")] + list(ESTADOS.items()))
    tipo = forms.ChoiceField(required=False, choices=[("", "Todos")] + list(TIPOS.items()))
    orden = forms.ChoiceField(required=False, choices=[
        ("recientes", "Más recientes"), ("apoyos", "Más apoyados"), ("actividad", "Última actividad"),
        ("respuestas", "Más respuestas"), ("antiguos", "Más antiguos"),
    ])
