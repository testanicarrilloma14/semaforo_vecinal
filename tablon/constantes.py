"""
Valores fijos del tablón: tipos, estados, temáticas y formatos permitidos.

Tenerlos en un único sitio evita "números mágicos" repartidos por el código:
forms.py, services.py, las plantillas y el JavaScript leen todos de aquí.
"""

# --- Tipos de publicación (RF-01) ------------------------------------------
TIPOS = {
    "anuncio": "Anuncio",
    "queja": "Queja / Incidencia",
    "noticia": "Noticia",
}

# --- Estados del hilo (RF-04) ----------------------------------------------
ESTADO_ABIERTO = "abierto"
ESTADO_EN_PROGRESO = "en_progreso"
ESTADO_SOLUCIONADO = "solucionado"

ESTADOS = {
    ESTADO_ABIERTO: "Abierto",
    ESTADO_EN_PROGRESO: "En progreso",
    ESTADO_SOLUCIONADO: "Solucionado",
}

# Máquina de estados: desde cada estado, a cuáles se puede pasar.
# (Se permite abierto -> solucionado por si el problema se arregla antes
#  de que nadie lo revise, p. ej. una farola que vuelve a encenderse.)
TRANSICIONES = {
    ESTADO_ABIERTO: [ESTADO_EN_PROGRESO, ESTADO_SOLUCIONADO],
    ESTADO_EN_PROGRESO: [ESTADO_SOLUCIONADO, ESTADO_ABIERTO],
    ESTADO_SOLUCIONADO: [ESTADO_ABIERTO],
}

# Texto del botón para cada transición (verbo que describe la acción).
ACCIONES_ESTADO = {
    ESTADO_EN_PROGRESO: "Pasar a En progreso",
    ESTADO_SOLUCIONADO: "Marcar como solucionado",
    ESTADO_ABIERTO: "Reabrir",
}

# --- Temáticas iniciales (colección "tematicas") ---------------------------
# Los colores tienen contraste >= 4.5:1 con texto blanco (WCAG AA).
TEMATICAS_INICIALES = [
    {"id": "obras", "nombre": "Obras e Infraestructura", "icono": "🛠️", "color": "#9A4A0B", "orden": 1},
    {"id": "limpieza", "nombre": "Limpieza y Medio Ambiente", "icono": "🧹", "color": "#2E6B3A", "orden": 2},
    {"id": "trafico", "nombre": "Tráfico y Movilidad", "icono": "🚦", "color": "#1E4E8C", "orden": 3},
    {"id": "cultura", "nombre": "Cultura y Ocio", "icono": "🎭", "color": "#7A2E86", "orden": 4},
    {"id": "seguridad", "nombre": "Seguridad y Convivencia", "icono": "🛡️", "color": "#A12828", "orden": 5},
    {"id": "avisos", "nombre": "Avisos y Noticias", "icono": "📢", "color": "#0E6470", "orden": 6},
]

# --- Archivos adjuntos (RF-02) ---------------------------------------------
TAMANO_MAXIMO_BYTES = 15 * 1024 * 1024  # 15 MB por archivo
MAXIMO_ARCHIVOS = 10                     # por publicación o respuesta

EXTENSIONES_POR_TIPO = {
    "foto": [".jpg", ".jpeg", ".png", ".webp", ".gif"],
    "video": [".mp4", ".webm", ".mov"],
    "audio": [".mp3", ".wav", ".ogg", ".m4a"],
    "documento": [".pdf", ".txt", ".doc", ".docx"],
}

# Tipo MIME que enviamos a Storage (las reglas de Storage comprueban este valor).
MIME_POR_EXTENSION = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif",
    ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4",
    ".pdf": "application/pdf", ".txt": "text/plain",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

EXTENSIONES_PERMITIDAS = sorted(ext for lista in EXTENSIONES_POR_TIPO.values() for ext in lista)

# Límites de texto (se repiten en el HTML con maxlength para avisar antes).
LIMITES = {
    "titulo": (5, 120),
    "barrio": (2, 80),
    "autor": (2, 60),
    "descripcion": (10, 3000),
    "mensaje": (2, 2000),
    "resumen_solucion": (10, 1000),
}


def tipo_media_de(nombre_archivo):
    """Devuelve 'foto', 'video', 'audio' o 'documento' según la extensión (o None)."""
    nombre = nombre_archivo.lower()
    for tipo, extensiones in EXTENSIONES_POR_TIPO.items():
        if any(nombre.endswith(ext) for ext in extensiones):
            return tipo
    return None
