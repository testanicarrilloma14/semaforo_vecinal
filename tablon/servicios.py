"""
Lógica de negocio del tablón: crear hilos, responder, cambiar estado y filtrar.

Las vistas llaman a estas funciones; aquí no hay nada de HTML ni de peticiones
HTTP, por eso se pueden probar fácilmente en los tests.
"""
import io
import os
import re
import unicodedata
import uuid

from django.conf import settings
from django.core.files.base import ContentFile

from .almacen import obtener_almacen
from .constantes import (
    ACCIONES_ESTADO, ESTADO_ABIERTO, ESTADO_EN_PROGRESO, ESTADO_SOLUCIONADO, ESTADOS,
    MIME_POR_EXTENSION, TIPOS, TRANSICIONES, tipo_media_de,
)
from .repositorio import ahora, obtener_repositorio


class ErrorTablon(Exception):
    """Error de negocio con un mensaje pensado para mostrarse al vecino."""


# ---------------------------------------------------------------------------
# Temáticas
# ---------------------------------------------------------------------------
def obtener_tematicas():
    """Lista las temáticas. Si la colección está vacía (primer arranque), la siembra."""
    repo = obtener_repositorio()
    tematicas = repo.listar_tematicas()
    if not tematicas:
        repo.sembrar_tematicas()
        tematicas = repo.listar_tematicas()
    return tematicas


# ---------------------------------------------------------------------------
# Adjuntos
# ---------------------------------------------------------------------------
def nombre_seguro(nombre):
    """'Foto farola Nº3 (1).JPG' -> 'foto-farola-no3-1.jpg' (sin tildes ni espacios)."""
    base, ext = os.path.splitext(nombre)
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower() or "archivo"
    return f"{base[:60]}{ext.lower()}"


def limpiar_metadatos_foto(archivo):
    """Privacidad: vuelve a guardar la foto SIN metadatos EXIF.

    Las fotos de móvil suelen llevar la ubicación GPS exacta de quien las hizo
    (por ejemplo, su casa). En un tablón público eso es un riesgo, así que la
    quitamos. También giramos la imagen según su orientación EXIF para que no
    salga tumbada. Los GIF se dejan tal cual para no romper las animaciones.
    """
    from PIL import Image, ImageOps

    ext = os.path.splitext(archivo.name)[1].lower()
    formatos = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    if ext not in formatos:
        return archivo
    try:
        archivo.seek(0)
        imagen = ImageOps.exif_transpose(Image.open(archivo))
        if formatos[ext] == "JPEG" and imagen.mode not in ("RGB", "L"):
            imagen = imagen.convert("RGB")
        salida = io.BytesIO()
        opciones = {"quality": 88, "optimize": True} if formatos[ext] == "JPEG" else {}
        imagen.save(salida, format=formatos[ext], **opciones)
        return ContentFile(salida.getvalue(), name=archivo.name)
    except Exception:
        # Si algo falla, subimos el original antes que perder la foto del vecino.
        archivo.seek(0)
        return archivo


def subir_adjuntos(hilo_id, archivos):
    """Sube cada archivo a hilos/{hiloId}/{uuid}_{nombre} y devuelve sus metadatos.

    Si uno falla a mitad, borramos los que ya se subieron para no dejar
    archivos huérfanos en Storage.
    """
    almacen = obtener_almacen()
    subidos = []
    try:
        for archivo in archivos:
            nombre_original = os.path.basename(archivo.name)
            tipo_media = tipo_media_de(nombre_original)
            ext = os.path.splitext(nombre_original)[1].lower()
            if tipo_media == "foto" and settings.TABLON_LIMPIAR_EXIF:
                archivo = limpiar_metadatos_foto(archivo)
            ruta = f"hilos/{hilo_id}/{uuid.uuid4()}_{nombre_seguro(nombre_original)}"
            url = almacen.subir(archivo, ruta, MIME_POR_EXTENSION.get(ext, "application/octet-stream"))
            subidos.append({
                "nombre_original": nombre_original,
                "tipo_media": tipo_media,
                "tamano_bytes": archivo.size,
                "url_publica": url,
                "ruta_storage": ruta,
            })
    except Exception as error:
        for adjunto in subidos:
            try:
                almacen.borrar(adjunto["ruta_storage"])
            except Exception:
                pass
        raise ErrorTablon(
            "No se pudieron subir los archivos a Firebase Storage. "
            "Comprueba tu conexión e inténtalo de nuevo."
        ) from error
    return subidos


# ---------------------------------------------------------------------------
# Hilos
# ---------------------------------------------------------------------------
def crear_hilo(datos, archivos=()):
    """Crea un hilo nuevo. Siempre nace en estado 'abierto' (RF-04)."""
    repo = obtener_repositorio()
    tematica = repo.obtener_tematica(datos["tematica"])
    if tematica is None:
        raise ErrorTablon("La temática elegida no existe.")
    if datos["tipo"] not in TIPOS:
        raise ErrorTablon("El tipo de publicación no es válido.")

    hilo_id = repo.nuevo_id_hilo()
    adjuntos = subir_adjuntos(hilo_id, archivos)
    momento = ahora()
    repo.crear_hilo(hilo_id, {
        "titulo": datos["titulo"].strip(),
        "tipo": datos["tipo"],
        "estado": ESTADO_ABIERTO,
        "barrio": datos["barrio"].strip(),
        "autor": datos["autor"].strip(),
        "descripcion": datos["descripcion"].strip(),
        "resumen_solucion": "",
        # Desnormalizamos la temática: copiamos nombre, icono y color dentro del
        # hilo para pintar la lista sin hacer una consulta extra por cada hilo.
        "tematica_id": tematica["id"],
        "tematica_nombre": tematica["nombre"],
        "tematica_icono": tematica["icono"],
        "tematica_color": tematica["color"],
        "adjuntos": adjuntos,
        # Punto del mapa donde está la incidencia (opcional): {"lat": .., "lng": ..}
        "ubicacion": ubicacion_de(datos),
        "apoyos": 0,
        "total_respuestas": 0,
        "creado_en": momento,
        "actualizado_en": momento,
    })
    return hilo_id


def ubicacion_de(datos):
    """Devuelve {"lat", "lng"} redondeados a 6 decimales (~10 cm) o None."""
    lat, lng = datos.get("lat"), datos.get("lng")
    if lat is None or lng is None:
        return None
    return {"lat": round(float(lat), 6), "lng": round(float(lng), 6)}


def obtener_hilo_o_none(hilo_id):
    return obtener_repositorio().obtener_hilo(hilo_id)


def responder(hilo_id, autor, mensaje, archivos=()):
    """Añade una respuesta normal (texto + adjuntos) a la subcolección respuestas."""
    repo = obtener_repositorio()
    hilo = repo.obtener_hilo(hilo_id)
    if hilo is None:
        raise ErrorTablon("Ese hilo ya no existe.")
    adjuntos = subir_adjuntos(hilo_id, archivos)
    momento = ahora()
    return repo.agregar_respuesta(
        hilo_id,
        {
            "autor": autor.strip(),
            "mensaje": mensaje.strip(),
            "es_cambio_estado": False,
            "estado_resultante": hilo["estado"],
            "adjuntos": adjuntos,
            "creada_en": momento,
        },
        {"actualizado_en": momento},
    )


def acciones_disponibles(estado_actual):
    """[(estado_destino, texto_boton), ...] para pintar los botones del detalle."""
    return [(destino, ACCIONES_ESTADO[destino]) for destino in TRANSICIONES.get(estado_actual, [])]


def cambiar_estado(hilo_id, nuevo_estado, autor, nota="", resumen_solucion=""):
    """Avanza, soluciona o reabre el hilo y deja un evento automático (RF-04)."""
    repo = obtener_repositorio()
    hilo = repo.obtener_hilo(hilo_id)
    if hilo is None:
        raise ErrorTablon("Ese hilo ya no existe.")
    if nuevo_estado not in ESTADOS:
        raise ErrorTablon("Estado desconocido.")
    if nuevo_estado not in TRANSICIONES[hilo["estado"]]:
        # Pasa si dos vecinos pulsan a la vez: el segundo ve un estado ya cambiado.
        raise ErrorTablon(
            f"El hilo está «{ESTADOS[hilo['estado']]}» y no puede pasar a «{ESTADOS[nuevo_estado]}». "
            "Puede que otra persona lo haya cambiado hace un momento."
        )
    resumen_solucion = (resumen_solucion or "").strip()
    if nuevo_estado == ESTADO_SOLUCIONADO and len(resumen_solucion) < 10:
        raise ErrorTablon("Para marcarlo como solucionado, explica en al menos 10 caracteres cómo se resolvió.")

    textos = {
        ESTADO_EN_PROGRESO: "ha pasado el hilo a En progreso.",
        ESTADO_SOLUCIONADO: "ha marcado el hilo como Solucionado.",
        ESTADO_ABIERTO: "ha reabierto el hilo.",
    }
    mensaje = textos[nuevo_estado]
    if nuevo_estado == ESTADO_SOLUCIONADO:
        mensaje += f" Solución: {resumen_solucion}"
    elif nota.strip():
        mensaje += f" Nota: {nota.strip()}"

    cambios = {"estado": nuevo_estado, "actualizado_en": ahora()}
    if nuevo_estado == ESTADO_SOLUCIONADO:
        cambios["resumen_solucion"] = resumen_solucion
    elif nuevo_estado == ESTADO_ABIERTO:
        cambios["resumen_solucion"] = ""  # la solución anterior queda en el historial

    return repo.agregar_respuesta(
        hilo_id,
        {
            "autor": autor.strip(),
            "mensaje": mensaje,
            "es_cambio_estado": True,
            "estado_resultante": nuevo_estado,
            "adjuntos": [],
            "creada_en": cambios["actualizado_en"],
        },
        cambios,
    )


# ---------------------------------------------------------------------------
# Apoyos: "A mí también me pasa" / "Me interesa"
# ---------------------------------------------------------------------------
def texto_apoyo(tipo):
    """Las quejas se 'sufren'; los anuncios y noticias 'interesan'."""
    return "A mí también me pasa" if tipo == "queja" else "Me interesa"


def alternar_apoyo(hilo_id, vecino_id):
    """Pone o quita el apoyo del vecino. Devuelve (apoyado, total)."""
    repo = obtener_repositorio()
    hilo = repo.obtener_hilo(hilo_id)
    if hilo is None:
        raise ErrorTablon("Ese hilo ya no existe.")
    if hilo["estado"] == ESTADO_SOLUCIONADO and not repo.ha_apoyado(hilo_id, vecino_id):
        raise ErrorTablon("Este hilo ya está solucionado. Si el problema ha vuelto, reábrelo.")
    return repo.alternar_apoyo(hilo_id, vecino_id)


def ha_apoyado(hilo_id, vecino_id):
    return bool(vecino_id) and obtener_repositorio().ha_apoyado(hilo_id, vecino_id)


# ---------------------------------------------------------------------------
# Posibles duplicados: "¿Es alguno de estos?"
# ---------------------------------------------------------------------------
PALABRAS_VACIAS = {
    "the", "con", "del", "las", "los", "una", "uno", "unos", "unas", "por", "para", "que",
    "esta", "este", "esto", "hay", "muy", "sin", "sus", "desde", "hace", "calle", "barrio",
    "junto", "frente", "entre", "sobre", "como", "pero", "mas", "todo", "toda", "todos",
}


def palabras_clave(texto):
    """'Farolas apagadas en la C/ Mayor' -> {'farola', 'apagada', 'mayor'}

    Quitamos tildes, palabras muy comunes y la 's' del plural, para que
    'farolas' y 'farola' cuenten como la misma palabra.
    """
    claves = set()
    for palabra in re.findall(r"[a-z0-9]+", normalizar(texto)):
        if len(palabra) < 3 or palabra in PALABRAS_VACIAS:
            continue
        if len(palabra) > 4 and palabra.endswith("es") and palabra[-3] not in "aeiou":
            palabra = palabra[:-2]          # "contenedores" -> "contenedor"
        elif len(palabra) > 3 and palabra.endswith("s"):
            palabra = palabra[:-1]          # "farolas" -> "farola"
        claves.add(palabra)
    return claves


def buscar_similares(titulo, barrio="", tematica="", limite=5):
    """Hilos abiertos o en progreso que se parecen al que se va a publicar.

    Puntuación sencilla y explicable:
      - proporción de palabras del título que aparecen en el título/descripción
        de otro hilo (0 a 1),
      - +0.5 si comparten alguna palabra del barrio,
      - +0.25 si son de la misma temática.
    Se muestran los que llegan a 0.5.
    """
    claves_titulo = palabras_clave(titulo)
    if not claves_titulo:
        return []
    claves_barrio = palabras_clave(barrio)
    repo = obtener_repositorio()
    candidatos = repo.listar_hilos(estado=ESTADO_ABIERTO) + repo.listar_hilos(estado=ESTADO_EN_PROGRESO)

    puntuados = []
    for h in candidatos:
        comunes = claves_titulo & palabras_clave(f'{h["titulo"]} {h["descripcion"]}')
        if not comunes:
            continue
        puntos = len(comunes) / len(claves_titulo)
        if claves_barrio and claves_barrio & palabras_clave(h["barrio"]):
            puntos += 0.5
        if tematica and h["tematica_id"] == tematica:
            puntos += 0.25
        if puntos >= 0.5:
            puntuados.append((puntos, h))

    puntuados.sort(key=lambda par: (par[0], par[1].get("apoyos", 0)), reverse=True)
    return [h for _, h in puntuados[:limite]]


# ---------------------------------------------------------------------------
# Búsqueda, filtros y resumen (RF-05)
# ---------------------------------------------------------------------------
def normalizar(texto):
    """Minúsculas y sin tildes: así 'camion' encuentra 'Camión'."""
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


ORDENES = {
    "recientes": "Más recientes",
    "apoyos": "Más apoyados",
    "actividad": "Última actividad",
    "respuestas": "Más respuestas",
    "antiguos": "Más antiguos",
}


def filtrar_hilos(tematica="", estado="", tipo="", q="", orden="recientes"):
    """Combina los filtros de Firestore con la búsqueda por texto en Python.

    Firestore no tiene búsqueda de texto libre, así que traemos los hilos ya
    filtrados por temática/estado/tipo y buscamos las palabras aquí. Cada
    palabra debe aparecer en el título, descripción, barrio o autor.
    """
    hilos = obtener_repositorio().listar_hilos(
        tematica_id=tematica or None, estado=estado or None, tipo=tipo or None
    )
    palabras = normalizar(q).split()
    if palabras:
        def coincide(h):
            pajar = normalizar(" ".join([h["titulo"], h["descripcion"], h["barrio"], h["autor"]]))
            return all(p in pajar for p in palabras)

        hilos = [h for h in hilos if coincide(h)]

    if orden == "antiguos":
        hilos.sort(key=lambda h: h["creado_en"])
    elif orden == "actividad":
        hilos.sort(key=lambda h: h["actualizado_en"], reverse=True)
    elif orden == "apoyos":
        hilos.sort(key=lambda h: (h.get("apoyos", 0), h["creado_en"]), reverse=True)
    elif orden == "respuestas":
        hilos.sort(key=lambda h: (h.get("total_respuestas", 0), h["creado_en"]), reverse=True)
    else:
        hilos.sort(key=lambda h: h["creado_en"], reverse=True)
    return hilos


def resumen_contadores():
    """{'total': n, 'abierto': n, 'en_progreso': n, 'solucionado': n}"""
    return obtener_repositorio().contar_por_estado()
