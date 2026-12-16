"""Validación de archivos y campos en forms.py (bloque 2 de la rúbrica)."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.datastructures import MultiValueDict

from tablon.constantes import TAMANO_MAXIMO_BYTES
from tablon.forms import CambioEstadoForm, HiloForm
from tablon import servicios

from .base import DATOS_HILO, TestTablon, foto_png, pdf, video_mp4


class ValidacionArchivosTests(TestTablon):
    def formulario(self, *archivos):
        return HiloForm(
            data=DATOS_HILO,
            files=MultiValueDict({"adjuntos": list(archivos)}),
            tematicas=servicios.obtener_tematicas(),
        )

    def test_acepta_foto_video_audio_y_documento(self):
        audio = SimpleUploadedFile("vecinos.m4a", b"audio", content_type="audio/mp4")
        form = self.formulario(foto_png(), video_mp4(), audio, pdf())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(len(form.cleaned_data["adjuntos"]), 4)

    def test_rechaza_extension_no_permitida(self):
        form = self.formulario(SimpleUploadedFile("virus.exe", b"MZ...", content_type="application/octet-stream"))
        self.assertFalse(form.is_valid())
        self.assertIn("no admitido", str(form.errors["adjuntos"]))

    def test_rechaza_archivo_de_mas_de_15_mb(self):
        grande = video_mp4("grande.mp4", tamano=TAMANO_MAXIMO_BYTES + 1)
        form = self.formulario(grande)
        self.assertFalse(form.is_valid())
        self.assertIn("el máximo es", str(form.errors["adjuntos"]))

    def test_acepta_archivo_de_15_mb_exactos(self):
        form = self.formulario(video_mp4("justo.mp4", tamano=TAMANO_MAXIMO_BYTES))
        self.assertTrue(form.is_valid(), form.errors)

    def test_rechaza_archivo_renombrado(self):
        # Un texto llamado .jpg no es una foto.
        falsa = SimpleUploadedFile("foto.jpg", b"esto no es una imagen", content_type="image/jpeg")
        form = self.formulario(falsa)
        self.assertFalse(form.is_valid())
        self.assertIn("no parece", str(form.errors["adjuntos"]))

    def test_rechaza_pdf_falso(self):
        form = self.formulario(SimpleUploadedFile("acta.pdf", b"hola", content_type="application/pdf"))
        self.assertFalse(form.is_valid())

    def test_rechaza_mas_de_10_archivos(self):
        form = self.formulario(*[pdf(f"doc{i}.pdf") for i in range(11)])
        self.assertFalse(form.is_valid())
        self.assertIn("como máximo 10", str(form.errors["adjuntos"]))

    def test_rechaza_archivo_vacio(self):
        form = self.formulario(SimpleUploadedFile("vacio.txt", b"", content_type="text/plain"))
        self.assertFalse(form.is_valid())

    def test_los_adjuntos_son_opcionales(self):
        form = HiloForm(data=DATOS_HILO, tematicas=servicios.obtener_tematicas())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["adjuntos"], [])


class ValidacionCamposTests(TestTablon):
    def test_titulo_demasiado_corto(self):
        form = HiloForm(data={**DATOS_HILO, "titulo": "Ay"}, tematicas=servicios.obtener_tematicas())
        self.assertFalse(form.is_valid())
        self.assertIn("titulo", form.errors)

    def test_tematica_inexistente(self):
        form = HiloForm(data={**DATOS_HILO, "tematica": "deportes"}, tematicas=servicios.obtener_tematicas())
        self.assertFalse(form.is_valid())

    def test_solucionar_exige_resumen(self):
        form = CambioEstadoForm(data={"nuevo_estado": "solucionado", "autor": "Luis", "resumen_solucion": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("resumen_solucion", form.errors)
