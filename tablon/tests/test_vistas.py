"""Pruebas de extremo a extremo con el cliente de pruebas de Django."""
from pathlib import Path

from django.conf import settings
from django.urls import reverse

from tablon.repositorio import obtener_repositorio

from .base import DATOS_HILO, TestTablon, foto_png, pdf, video_mp4


class VistasTests(TestTablon):
    def test_portada_con_contadores_y_filtros(self):
        self.crear_hilo()
        r = self.client.get(reverse("tablon:lista"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Bache peligroso")
        self.assertContains(r, 'data-contador="abierto">1<')
        self.assertContains(r, "🚦 Tráfico y Movilidad")

    def test_portada_vacia_invita_a_publicar(self):
        r = self.client.get(reverse("tablon:lista"))
        self.assertContains(r, "Publicar el primer hilo")

    def test_filtro_por_url(self):
        self.crear_hilo()
        r = self.client.get(reverse("tablon:lista"), {"estado": "solucionado"})
        self.assertContains(r, "Ningún hilo coincide")
        self.assertContains(r, "Quitar todos")

    def test_publicar_hilo_con_adjuntos_redirige_al_detalle(self):
        datos = {**DATOS_HILO, "adjuntos": [foto_png(), video_mp4(), pdf()]}
        r = self.client.post(reverse("tablon:crear"), datos, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Hilo publicado con 3 archivos")
        self.assertContains(r, "<video controls")
        self.assertContains(r, "data-ampliar=")      # foto ampliable en modal
        self.assertContains(r, "Descargar")          # tarjeta de documento

    def test_envio_con_javascript_devuelve_json_y_conserva_el_mensaje(self):
        r = self.client.post(reverse("tablon:crear"), {**DATOS_HILO, "adjuntos": [foto_png()]},
                             headers={"x-requested-with": "XMLHttpRequest"})
        destino = r.json()["redireccion"]
        self.assertTrue(destino.startswith("/hilos/"))
        self.assertContains(self.client.get(destino), "Hilo publicado con 1 archivo")

    def test_publicar_con_errores_muestra_mensajes(self):
        r = self.client.post(reverse("tablon:crear"), {**DATOS_HILO, "titulo": "", "adjuntos": [
            video_mp4("enorme.mp4", tamano=15 * 1024 * 1024 + 1)]})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Revisa los campos marcados")
        self.assertContains(r, "el máximo es")
        self.assertEqual(obtener_repositorio().contar_por_estado()["total"], 0)

    def test_responder_con_audio(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        hilo_id = self.crear_hilo()
        audio = SimpleUploadedFile("ruido.mp3", b"ID3audio", content_type="audio/mpeg")
        r = self.client.post(reverse("tablon:responder", args=[hilo_id]),
                             {"autor": "Iñaki", "mensaje": "Grabé el ruido anoche", "adjuntos": [audio]})
        self.assertRedirects(r, reverse("tablon:detalle", args=[hilo_id]) + "#respuestas-fin",
                             fetch_redirect_response=False)
        r = self.client.get(reverse("tablon:detalle", args=[hilo_id]))
        self.assertContains(r, "<audio controls")
        self.assertContains(r, "Grabé el ruido anoche")

    def test_cambiar_estado_desde_el_detalle(self):
        hilo_id = self.crear_hilo()
        url = reverse("tablon:cambiar_estado", args=[hilo_id])
        self.client.post(url, {"nuevo_estado": "en_progreso", "autor": "Moderación"})
        r = self.client.post(url, {"nuevo_estado": "solucionado", "autor": "Moderación",
                                   "resumen_solucion": "Reparado por el servicio municipal."}, follow=True)
        self.assertContains(r, "marcado como solucionado")
        self.assertContains(r, "Reparado por el servicio municipal.")
        self.assertContains(r, 'aria-current="step"')

    def test_solucionar_sin_resumen_devuelve_error(self):
        hilo_id = self.crear_hilo()
        r = self.client.post(reverse("tablon:cambiar_estado", args=[hilo_id]),
                             {"nuevo_estado": "solucionado", "autor": "Luis"})
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "al menos 10 caracteres", status_code=400)

    def test_api_resumen(self):
        self.crear_hilo()
        r = self.client.get(reverse("tablon:api_resumen"))
        self.assertEqual(r.json(), {"abierto": 1, "en_progreso": 0, "solucionado": 0, "total": 1})

    def test_hilo_inexistente_da_404(self):
        r = self.client.get(reverse("tablon:detalle", args=["no-existe"]))
        self.assertEqual(r.status_code, 404)


class SeguridadTests(TestTablon):
    """Bloque 5 de la rúbrica: secretos fuera de Git y reglas sin 'if true'."""

    raiz = Path(settings.BASE_DIR)

    def test_env_y_claves_ignorados_por_git(self):
        gitignore = (self.raiz / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".env", gitignore)
        self.assertIn("claves/", gitignore)

    def test_reglas_sin_if_true(self):
        for nombre in ("firestore.rules", "storage.rules"):
            texto = (self.raiz / "firebase" / nombre).read_text(encoding="utf-8")
            codigo = "\n".join(l.split("//")[0] for l in texto.splitlines())  # sin comentarios
            self.assertNotRegex(codigo, r"if\s+true", f"{nombre} contiene 'if true'")

    def test_storage_rules_limita_15_mb(self):
        texto = (self.raiz / "firebase" / "storage.rules").read_text(encoding="utf-8")
        self.assertIn("15 * 1024 * 1024", texto)
