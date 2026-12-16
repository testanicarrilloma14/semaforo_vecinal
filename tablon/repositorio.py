"""
Capa de acceso a datos (patrón Repositorio).

Las vistas y servicios nunca hablan directamente con Firestore: llaman a estos
métodos. Así tenemos dos implementaciones intercambiables:

- RepositorioFirestore: el de verdad, contra Cloud Firestore.
- RepositorioMemoria: guarda todo en diccionarios de Python. Lo usan los tests
  (no necesitan internet ni claves) y el modo demo.

Estructura en Firestore (ver README):
    tematicas/{tematicaId}
    hilos/{hiloId}
    hilos/{hiloId}/respuestas/{respuestaId}   <- subcolección
    hilos/{hiloId}/apoyos/{vecinoId}          <- subcolección (un doc por vecino)
"""
import copy
import uuid
from datetime import datetime, timezone

from django.conf import settings

from .constantes import ESTADOS, TEMATICAS_INICIALES


def ahora():
    """Fecha y hora actual en UTC (Firestore guarda las fechas en UTC)."""
    return datetime.now(timezone.utc)


class RepositorioFirestore:
    def __init__(self):
        from .firebase_cliente import obtener_firestore

        self.db = obtener_firestore()

    # ----- temáticas -----
    def listar_tematicas(self):
        docs = self.db.collection("tematicas").order_by("orden").stream()
        return [{"id": d.id, **d.to_dict()} for d in docs]

    def obtener_tematica(self, tematica_id):
        doc = self.db.collection("tematicas").document(tematica_id).get()
        return {"id": doc.id, **doc.to_dict()} if doc.exists else None

    def sembrar_tematicas(self):
        """Crea las 6 temáticas iniciales (si ya existen, las actualiza)."""
        lote = self.db.batch()
        for t in TEMATICAS_INICIALES:
            datos = {k: v for k, v in t.items() if k != "id"}
            lote.set(self.db.collection("tematicas").document(t["id"]), datos)
        lote.commit()

    # ----- hilos -----
    def nuevo_id_hilo(self):
        # Pedimos el ID antes de guardar porque lo necesitamos para la ruta de Storage.
        return self.db.collection("hilos").document().id

    def crear_hilo(self, hilo_id, datos):
        self.db.collection("hilos").document(hilo_id).set(datos)

    def obtener_hilo(self, hilo_id):
        doc = self.db.collection("hilos").document(hilo_id).get()
        return {"id": doc.id, **doc.to_dict()} if doc.exists else None

    def listar_hilos(self, tematica_id=None, estado=None, tipo=None):
        """Filtros de igualdad en Firestore; el orden y el texto se aplican en Python
        (así no hace falta crear un índice compuesto por cada combinación)."""
        from google.cloud.firestore_v1.base_query import FieldFilter

        consulta = self.db.collection("hilos")
        if tematica_id:
            consulta = consulta.where(filter=FieldFilter("tematica_id", "==", tematica_id))
        if estado:
            consulta = consulta.where(filter=FieldFilter("estado", "==", estado))
        if tipo:
            consulta = consulta.where(filter=FieldFilter("tipo", "==", tipo))
        return [{"id": d.id, **d.to_dict()} for d in consulta.stream()]

    def contar_por_estado(self):
        """Usa consultas de agregación count(): Firestore cuenta sin descargar los documentos."""
        from google.cloud.firestore_v1.base_query import FieldFilter

        hilos = self.db.collection("hilos")
        conteo = {}
        for estado in ESTADOS:
            resultado = hilos.where(filter=FieldFilter("estado", "==", estado)).count().get()
            conteo[estado] = int(resultado[0][0].value)
        conteo["total"] = sum(conteo.values())
        return conteo

    # ----- respuestas (subcolección) -----
    def agregar_respuesta(self, hilo_id, respuesta, cambios_hilo):
        """Guarda la respuesta y actualiza el hilo en un único lote atómico:
        o se guardan las dos cosas o ninguna."""
        from firebase_admin import firestore

        ref_hilo = self.db.collection("hilos").document(hilo_id)
        ref_resp = ref_hilo.collection("respuestas").document()
        lote = self.db.batch()
        lote.set(ref_resp, respuesta)
        lote.update(ref_hilo, {**cambios_hilo, "total_respuestas": firestore.Increment(1)})
        lote.commit()
        return ref_resp.id

    # ----- apoyos "A mí también me pasa" (subcolección) -----
    def alternar_apoyo(self, hilo_id, vecino_id):
        """Pone o quita el apoyo de un vecino dentro de una TRANSACCIÓN.

        Cada apoyo es un documento hilos/{id}/apoyos/{vecinoId}: como el ID del
        documento es el del vecino, es imposible apoyar dos veces. La transacción
        evita que dos clics simultáneos dejen el contador descuadrado.
        Devuelve (apoyado, total) o None si el hilo no existe.
        """
        from firebase_admin import firestore

        ref_hilo = self.db.collection("hilos").document(hilo_id)
        ref_apoyo = ref_hilo.collection("apoyos").document(vecino_id)

        @firestore.transactional
        def _alternar(tx):
            hilo = ref_hilo.get(transaction=tx)
            if not hilo.exists:
                return None
            total = hilo.to_dict().get("apoyos", 0)
            if ref_apoyo.get(transaction=tx).exists:
                tx.delete(ref_apoyo)
                apoyado, total = False, max(0, total - 1)
            else:
                tx.set(ref_apoyo, {"creado_en": ahora()})
                apoyado, total = True, total + 1
            tx.update(ref_hilo, {"apoyos": total})
            return apoyado, total

        return _alternar(self.db.transaction())

    def ha_apoyado(self, hilo_id, vecino_id):
        ref = self.db.collection("hilos").document(hilo_id).collection("apoyos").document(vecino_id)
        return ref.get().exists

    def listar_respuestas(self, hilo_id):
        docs = (
            self.db.collection("hilos").document(hilo_id)
            .collection("respuestas").order_by("creada_en").stream()
        )
        return [{"id": d.id, **d.to_dict()} for d in docs]


class RepositorioMemoria:
    """Misma interfaz que RepositorioFirestore, pero en memoria (tests y demo)."""

    def __init__(self):
        self.tematicas = {}
        self.hilos = {}
        self.respuestas = {}  # hilo_id -> lista de respuestas
        self.apoyos = {}      # hilo_id -> conjunto de vecino_id

    def listar_tematicas(self):
        return sorted((copy.deepcopy(t) for t in self.tematicas.values()), key=lambda t: t["orden"])

    def obtener_tematica(self, tematica_id):
        t = self.tematicas.get(tematica_id)
        return copy.deepcopy(t) if t else None

    def sembrar_tematicas(self):
        for t in TEMATICAS_INICIALES:
            self.tematicas[t["id"]] = dict(t)

    def nuevo_id_hilo(self):
        return uuid.uuid4().hex[:20]

    def crear_hilo(self, hilo_id, datos):
        self.hilos[hilo_id] = {"id": hilo_id, **copy.deepcopy(datos)}
        self.respuestas[hilo_id] = []

    def obtener_hilo(self, hilo_id):
        h = self.hilos.get(hilo_id)
        return copy.deepcopy(h) if h else None

    def listar_hilos(self, tematica_id=None, estado=None, tipo=None):
        resultado = []
        for h in self.hilos.values():
            if tematica_id and h["tematica_id"] != tematica_id:
                continue
            if estado and h["estado"] != estado:
                continue
            if tipo and h["tipo"] != tipo:
                continue
            resultado.append(copy.deepcopy(h))
        return resultado

    def contar_por_estado(self):
        conteo = {e: 0 for e in ESTADOS}
        for h in self.hilos.values():
            conteo[h["estado"]] += 1
        conteo["total"] = sum(conteo.values())
        return conteo

    def agregar_respuesta(self, hilo_id, respuesta, cambios_hilo):
        resp_id = uuid.uuid4().hex[:20]
        self.respuestas[hilo_id].append({"id": resp_id, **copy.deepcopy(respuesta)})
        self.hilos[hilo_id].update(cambios_hilo)
        self.hilos[hilo_id]["total_respuestas"] = self.hilos[hilo_id].get("total_respuestas", 0) + 1
        return resp_id

    def alternar_apoyo(self, hilo_id, vecino_id):
        if hilo_id not in self.hilos:
            return None
        apoyos = self.apoyos.setdefault(hilo_id, set())
        if vecino_id in apoyos:
            apoyos.discard(vecino_id)
            apoyado = False
        else:
            apoyos.add(vecino_id)
            apoyado = True
        self.hilos[hilo_id]["apoyos"] = len(apoyos)
        return apoyado, len(apoyos)

    def ha_apoyado(self, hilo_id, vecino_id):
        return vecino_id in self.apoyos.get(hilo_id, set())

    def listar_respuestas(self, hilo_id):
        return sorted(copy.deepcopy(self.respuestas.get(hilo_id, [])), key=lambda r: r["creada_en"])


_repositorio = None


def obtener_repositorio():
    """Devuelve siempre la misma instancia (se crea la primera vez)."""
    global _repositorio
    if _repositorio is None:
        if settings.TABLON_BACKEND == "memoria":
            _repositorio = RepositorioMemoria()
        else:
            _repositorio = RepositorioFirestore()
    return _repositorio


def reiniciar_repositorio():
    """Solo para tests: olvida la instancia actual para empezar de cero."""
    global _repositorio
    _repositorio = None
