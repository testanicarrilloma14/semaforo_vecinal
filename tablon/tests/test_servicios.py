"""Modelado NoSQL, ciclo de vida del hilo y filtros (bloques 1, 2 y 3)."""
import re

from PIL import Image

from tablon import servicios
from tablon.almacen import obtener_almacen
from tablon.repositorio import obtener_repositorio

from .base import TestTablon, foto_jpg_con_gps, foto_png, pdf


class TematicasTests(TestTablon):
    def test_se_siembran_las_seis_tematicas_en_orden(self):
        nombres = [t["nombre"] for t in servicios.obtener_tematicas()]
        self.assertEqual(len(nombres), 6)
        self.assertEqual(nombres[0], "Obras e Infraestructura")
        self.assertEqual(nombres[-1], "Avisos y Noticias")


class CrearHiloTests(TestTablon):
    def test_el_hilo_nace_abierto_y_con_tematica_desnormalizada(self):
        hilo = obtener_repositorio().obtener_hilo(self.crear_hilo())
        self.assertEqual(hilo["estado"], "abierto")
        self.assertEqual(hilo["total_respuestas"], 0)
        self.assertEqual(hilo["tematica_nombre"], "Obras e Infraestructura")
        self.assertTrue(hilo["tematica_color"].startswith("#"))
        for campo in ("creado_en", "actualizado_en", "resumen_solucion", "adjuntos"):
            self.assertIn(campo, hilo)

    def test_metadatos_y_ruta_de_storage_de_los_adjuntos(self):
        hilo_id = self.crear_hilo([foto_png("Foto Bache Nº1.png"), pdf()])
        adjuntos = obtener_repositorio().obtener_hilo(hilo_id)["adjuntos"]
        self.assertEqual([a["tipo_media"] for a in adjuntos], ["foto", "documento"])
        foto = adjuntos[0]
        self.assertEqual(foto["nombre_original"], "Foto Bache Nº1.png")
        # hilos/{hiloId}/{uuid}_{nombreArchivo}
        self.assertRegex(foto["ruta_storage"], rf"^hilos/{hilo_id}/[0-9a-f-]{{36}}_foto-bache-no1\.png$")
        self.assertGreater(foto["tamano_bytes"], 0)
        self.assertTrue(foto["url_publica"])
        self.assertTrue(obtener_almacen().fs.exists(foto["ruta_storage"]))

    def test_las_fotos_se_suben_sin_datos_gps(self):
        hilo_id = self.crear_hilo([foto_jpg_con_gps()])
        ruta = obtener_repositorio().obtener_hilo(hilo_id)["adjuntos"][0]["ruta_storage"]
        with obtener_almacen().fs.open(ruta) as f:
            exif = Image.open(f).getexif()
        self.assertNotIn(0x8825, exif)  # sin GPSInfo
        self.assertNotIn(0x010F, exif)  # sin marca del móvil

    def test_tematica_inexistente_lanza_error(self):
        with self.assertRaises(servicios.ErrorTablon):
            self.crear_hilo(tematica="no-existe")


class CicloDeVidaTests(TestTablon):
    def setUp(self):
        super().setUp()
        self.hilo_id = self.crear_hilo()
        self.repo = obtener_repositorio()

    def test_responder_guarda_en_subcoleccion_y_suma_contador(self):
        servicios.responder(self.hilo_id, "Ana", "Yo también lo he visto", [foto_png()])
        respuestas = self.repo.listar_respuestas(self.hilo_id)
        self.assertEqual(len(respuestas), 1)
        self.assertFalse(respuestas[0]["es_cambio_estado"])
        self.assertEqual(respuestas[0]["adjuntos"][0]["tipo_media"], "foto")
        self.assertEqual(self.repo.obtener_hilo(self.hilo_id)["total_respuestas"], 1)

    def test_flujo_completo_abierto_en_progreso_solucionado_reabierto(self):
        servicios.cambiar_estado(self.hilo_id, "en_progreso", "Moderación", nota="Avisado al Ayuntamiento")
        self.assertEqual(self.repo.obtener_hilo(self.hilo_id)["estado"], "en_progreso")

        servicios.cambiar_estado(self.hilo_id, "solucionado", "Moderación", resumen_solucion="Bache asfaltado el lunes.")
        hilo = self.repo.obtener_hilo(self.hilo_id)
        self.assertEqual(hilo["estado"], "solucionado")
        self.assertEqual(hilo["resumen_solucion"], "Bache asfaltado el lunes.")

        servicios.cambiar_estado(self.hilo_id, "abierto", "Carmen", nota="Ha vuelto a hundirse")
        hilo = self.repo.obtener_hilo(self.hilo_id)
        self.assertEqual(hilo["estado"], "abierto")
        self.assertEqual(hilo["resumen_solucion"], "")

        # Cada cambio deja un evento automático en respuestas.
        eventos = self.repo.listar_respuestas(self.hilo_id)
        self.assertEqual([e["estado_resultante"] for e in eventos], ["en_progreso", "solucionado", "abierto"])
        self.assertTrue(all(e["es_cambio_estado"] for e in eventos))
        self.assertIn("Bache asfaltado", eventos[1]["mensaje"])
        self.assertEqual(hilo["total_respuestas"], 3)

    def test_solucionar_sin_resumen_falla(self):
        with self.assertRaises(servicios.ErrorTablon):
            servicios.cambiar_estado(self.hilo_id, "solucionado", "Luis", resumen_solucion="ok")

    def test_transicion_no_permitida(self):
        servicios.cambiar_estado(self.hilo_id, "solucionado", "Luis", resumen_solucion="Arreglado por el servicio municipal.")
        with self.assertRaises(servicios.ErrorTablon):
            servicios.cambiar_estado(self.hilo_id, "en_progreso", "Luis")

    def test_acciones_disponibles_segun_estado(self):
        self.assertEqual([d for d, _ in servicios.acciones_disponibles("abierto")], ["en_progreso", "solucionado"])
        self.assertEqual([d for d, _ in servicios.acciones_disponibles("solucionado")], ["abierto"])


class FiltrosTests(TestTablon):
    def setUp(self):
        super().setUp()
        self.a = self.crear_hilo(titulo="Farola apagada en Calle Mayor", tematica="obras", tipo="queja")
        self.b = self.crear_hilo(titulo="Concierto en el parque", tematica="cultura", tipo="anuncio",
                                 descripcion="Música gratis el sábado por la tarde.")
        self.c = self.crear_hilo(titulo="Camión de basura no pasa", tematica="limpieza", tipo="queja",
                                 barrio="Barrio de San Antón")
        servicios.cambiar_estado(self.c, "en_progreso", "Moderación")

    def ids(self, **filtros):
        return {h["id"] for h in servicios.filtrar_hilos(**filtros)}

    def test_filtros_combinados(self):
        self.assertEqual(self.ids(tipo="queja"), {self.a, self.c})
        self.assertEqual(self.ids(tipo="queja", estado="en_progreso"), {self.c})
        self.assertEqual(self.ids(tematica="cultura", tipo="queja"), set())

    def test_busqueda_sin_tildes_ni_mayusculas(self):
        self.assertEqual(self.ids(q="camion"), {self.c})
        self.assertEqual(self.ids(q="MÚSICA"), {self.b})
        self.assertEqual(self.ids(q="san anton"), {self.c})  # busca también en barrio

    def test_busqueda_con_varias_palabras(self):
        self.assertEqual(self.ids(q="farola mayor"), {self.a})
        self.assertEqual(self.ids(q="farola parque"), set())

    def test_contadores(self):
        self.assertEqual(servicios.resumen_contadores(),
                         {"abierto": 2, "en_progreso": 1, "solucionado": 0, "total": 3})

    def test_orden_por_respuestas(self):
        servicios.responder(self.b, "Ana", "¡Allí estaremos!")
        servicios.responder(self.b, "Pepe", "¿A qué hora?")
        self.assertEqual(servicios.filtrar_hilos(orden="respuestas")[0]["id"], self.b)

    def test_nombre_seguro(self):
        self.assertEqual(servicios.nombre_seguro("Foto farola Nº3 (1).JPG"), "foto-farola-no3-1.jpg")
        self.assertTrue(re.match(r"^[a-z0-9-]+\.pdf$", servicios.nombre_seguro("¿¿??.pdf")))
