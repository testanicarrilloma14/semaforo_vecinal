"""Pruebas de las mejoras: apoyos, aviso de duplicados y mapa."""
from django.urls import reverse

from tablon import servicios
from tablon.forms import HiloForm
from tablon.repositorio import obtener_repositorio

from .base import DATOS_HILO, TestTablon


class ApoyosTests(TestTablon):
    def setUp(self):
        super().setUp()
        self.hilo_id = self.crear_hilo()

    def total(self):
        return obtener_repositorio().obtener_hilo(self.hilo_id)["apoyos"]

    def test_el_hilo_nace_con_cero_apoyos(self):
        self.assertEqual(self.total(), 0)

    def test_apoyar_y_quitar_el_apoyo(self):
        self.assertEqual(servicios.alternar_apoyo(self.hilo_id, "vecino-a"), (True, 1))
        self.assertEqual(servicios.alternar_apoyo(self.hilo_id, "vecino-b"), (True, 2))
        self.assertEqual(servicios.alternar_apoyo(self.hilo_id, "vecino-a"), (False, 1))
        self.assertEqual(self.total(), 1)
        self.assertTrue(servicios.ha_apoyado(self.hilo_id, "vecino-b"))
        self.assertFalse(servicios.ha_apoyado(self.hilo_id, "vecino-a"))

    def test_no_se_puede_apoyar_un_hilo_solucionado(self):
        servicios.cambiar_estado(self.hilo_id, "solucionado", "Luis", resumen_solucion="Arreglado por el servicio municipal.")
        with self.assertRaises(servicios.ErrorTablon):
            servicios.alternar_apoyo(self.hilo_id, "vecino-a")

    def test_texto_segun_tipo(self):
        self.assertEqual(servicios.texto_apoyo("queja"), "A mí también me pasa")
        self.assertEqual(servicios.texto_apoyo("anuncio"), "Me interesa")

    def test_endpoint_con_javascript_usa_cookie_firmada(self):
        url = reverse("tablon:apoyar", args=[self.hilo_id])
        cabecera = {"x-requested-with": "XMLHttpRequest"}
        r = self.client.post(url, headers=cabecera)
        self.assertEqual(r.json(), {"apoyado": True, "total": 1})
        self.assertIn("vecino", r.cookies)
        # El mismo navegador (misma cookie) quita su apoyo al pulsar otra vez.
        r = self.client.post(url, headers=cabecera)
        self.assertEqual(r.json(), {"apoyado": False, "total": 0})

    def test_endpoint_sin_javascript_redirige(self):
        r = self.client.post(reverse("tablon:apoyar", args=[self.hilo_id]), follow=True)
        self.assertContains(r, "tu apoyo cuenta")
        self.assertContains(r, 'aria-pressed="true"')

    def test_ordenar_por_apoyos(self):
        otro = self.crear_hilo(titulo="Árbol caído en el parque")
        servicios.alternar_apoyo(otro, "vecino-a")
        self.assertEqual(servicios.filtrar_hilos(orden="apoyos")[0]["id"], otro)


class DuplicadosTests(TestTablon):
    def setUp(self):
        super().setUp()
        self.farola = self.crear_hilo(titulo="Farola apagada en Calle Mayor", barrio="Centro, Calle Mayor 12")
        self.ruido = self.crear_hilo(titulo="Ruidos de madrugada en el bar", tematica="seguridad",
                                     barrio="Calle Olmo", descripcion="Música alta hasta las 4 de la mañana.")

    def ids(self, titulo, barrio="", tematica=""):
        return [h["id"] for h in servicios.buscar_similares(titulo, barrio, tematica)]

    def test_encuentra_el_mismo_problema_aunque_este_en_plural_y_sin_tildes(self):
        self.assertEqual(self.ids("Farolas apagadas"), [self.farola])
        self.assertEqual(self.ids("ruido musica"), [self.ruido])

    def test_no_sugiere_hilos_sin_relacion(self):
        self.assertEqual(self.ids("Árbol caído en la rotonda"), [])

    def test_el_barrio_suma_puntos(self):
        # "farola" sola es 1 de 2 palabras (0.5); con el barrio sube por encima.
        resultado = servicios.buscar_similares("Farola rota", "Calle Mayor")
        self.assertEqual(resultado[0]["id"], self.farola)

    def test_no_sugiere_hilos_solucionados(self):
        servicios.cambiar_estado(self.farola, "solucionado", "Luis", resumen_solucion="Cambiada la bombilla el lunes.")
        self.assertEqual(self.ids("Farolas apagadas"), [])

    def test_palabras_clave(self):
        self.assertEqual(servicios.palabras_clave("Los contenedores de la calle están llenos"),
                         {"contenedor", "estan", "lleno"})

    def test_api_similares(self):
        r = self.client.get(reverse("tablon:api_similares"), {"titulo": "farola apagada"})
        datos = r.json()["similares"]
        self.assertEqual(datos[0]["id"], self.farola)
        self.assertEqual(datos[0]["texto_apoyo"], "A mí también me pasa")
        self.assertIn("/apoyar/", datos[0]["url_apoyar"])


class MapaTests(TestTablon):
    def formulario(self, **extra):
        return HiloForm(data={**DATOS_HILO, **extra}, tematicas=servicios.obtener_tematicas())

    def test_ubicacion_opcional(self):
        form = self.formulario()
        self.assertTrue(form.is_valid(), form.errors)
        hilo = obtener_repositorio().obtener_hilo(servicios.crear_hilo(form.cleaned_data))
        self.assertIsNone(hilo["ubicacion"])

    def test_guarda_la_ubicacion(self):
        form = self.formulario(lat="40.4155123456", lng="-3.70738")
        self.assertTrue(form.is_valid(), form.errors)
        hilo = obtener_repositorio().obtener_hilo(servicios.crear_hilo(form.cleaned_data))
        self.assertEqual(hilo["ubicacion"], {"lat": 40.415512, "lng": -3.70738})

    def test_ubicacion_incompleta_o_fuera_de_rango(self):
        self.assertFalse(self.formulario(lat="40.4").is_valid())
        self.assertFalse(self.formulario(lat="95", lng="3").is_valid())

    def test_portada_y_detalle_incluyen_datos_del_mapa(self):
        form = self.formulario(lat="40.4155", lng="-3.7073")
        form.is_valid()
        hilo_id = servicios.crear_hilo(form.cleaned_data)
        r = self.client.get(reverse("tablon:lista"), {"vista": "mapa"})
        self.assertContains(r, 'id="datos-mapa"')
        self.assertContains(r, '"lat": 40.4155')
        self.assertContains(r, 'data-inicial="mapa"')
        r = self.client.get(reverse("tablon:detalle", args=[hilo_id]))
        self.assertContains(r, 'id="datos-hilo-mapa"')
        self.assertContains(r, "openstreetmap.org/?mlat=40.415500")
