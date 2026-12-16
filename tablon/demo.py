"""Datos de ejemplo. En modo memoria se cargan solos al arrancar runserver."""
from . import servicios

EJEMPLOS = [
    {
        "hilo": {"titulo": "Farola apagada en la esquina de Calle Mayor con Plaza del Sol", "tipo": "queja",
                 "tematica": "obras", "barrio": "Centro, Calle Mayor 12", "autor": "Lucía", "lat": 40.415512, "lng": -3.707380,
                 "descripcion": "Lleva cuatro noches sin funcionar y la esquina queda muy oscura. "
                                "Pasan muchos niños por la mañana temprano camino del colegio."},
        "apoyos": 4,
        "respuestas": [("Andrés", "Confirmo, anoche seguía apagada. Lo he comunicado al 010.")],
        "estados": [("en_progreso", "Moderación", "Aviso registrado en el Ayuntamiento con nº 2026/4471.", "")],
    },
    {
        "hilo": {"titulo": "Contenedor de vidrio desbordado junto al mercado", "tipo": "queja",
                 "tematica": "limpieza", "barrio": "San Antón, Mercado municipal", "autor": "Marta G.", "lat": 40.421420, "lng": -3.697950,
                 "descripcion": "El contenedor está lleno desde el fin de semana y hay botellas en el suelo."},
        "apoyos": 2,
        "respuestas": [],
        "estados": [("solucionado", "Moderación", "", "El servicio de limpieza lo vació el martes a las 8:00.")],
    },
    {
        "hilo": {"titulo": "Concierto gratuito de la banda municipal el sábado", "tipo": "anuncio",
                 "tematica": "cultura", "barrio": "Parque de la Ribera", "autor": "Asociación Vecinal Ribera", "lat": 40.404020, "lng": -3.718010,
                 "descripcion": "Sábado a las 19:00 en el templete del parque. Entrada libre, traed silla."},
        "apoyos": 6,
        "respuestas": [("Pepe", "¿Se suspende si llueve?"), ("Asociación Vecinal Ribera", "Si llueve se traslada al centro cívico.")],
        "estados": [],
    },
    {
        "hilo": {"titulo": "Corte de tráfico en la Avenida del Puerto por obras de asfaltado", "tipo": "noticia",
                 "tematica": "trafico", "barrio": "Avenida del Puerto", "autor": "Redacción barrio",
                 "descripcion": "Del 14 al 18 de diciembre, carril derecho cortado de 9:00 a 14:00. Los autobuses 4 y 7 se desvían."},
        "apoyos": 1,
        "respuestas": [],
        "estados": [],
    },
    {
        "hilo": {"titulo": "Ruidos de madrugada en el local de la calle Olmo", "tipo": "queja",
                 "tematica": "seguridad", "barrio": "Calle Olmo", "autor": "Vecina del 3º", "lat": 40.411030, "lng": -3.702210,
                 "descripcion": "Desde hace dos semanas hay música alta hasta las 4:00 los jueves y viernes."},
        "apoyos": 7,
        "respuestas": [("Íñigo", "Nos pasa lo mismo en el portal 5.")],
        "estados": [],
    },
]


def cargar_datos_demo():
    servicios.obtener_tematicas()
    for ejemplo in EJEMPLOS:
        hilo_id = servicios.crear_hilo(ejemplo["hilo"])
        for autor, mensaje in ejemplo["respuestas"]:
            servicios.responder(hilo_id, autor, mensaje)
        for n in range(ejemplo.get("apoyos", 0)):
            servicios.alternar_apoyo(hilo_id, f"vecino-demo-{n}")
        for estado, autor, nota, resumen in ejemplo["estados"]:
            servicios.cambiar_estado(hilo_id, estado, autor, nota, resumen)
    return len(EJEMPLOS)
