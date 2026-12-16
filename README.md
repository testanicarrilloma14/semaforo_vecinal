# Semáforo Vecinal: tablón ciudadano multimedia

*Proyecto 2 de Vibe Coding "Ciudad Viva".*

Tablón vecinal hecho con **Django 5 + Cloud Firestore + Firebase Storage**. Sirve para publicar anuncios, quejas o noticias del barrio con fotos, vídeos, audios y documentos, y para seguir cada caso: **Abierto → En progreso → Solucionado**.

## 1. Puesta en marcha

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # y rellena los valores
```

### Probar sin Firebase (modo demo)

El `.env.example` ya trae `TABLON_BACKEND=memoria`, así que basta con copiarlo y arrancar el servidor:

```bash
python manage.py runserver
```

Arranca con 5 hilos de ejemplo. Los datos están en memoria y los archivos se guardan en `media_demo/`, así que todo se borra al reiniciar el servidor.

### Conectar con Firebase

1. En la [consola de Firebase](https://console.firebase.google.com) crea un proyecto y activa **Firestore Database** y **Storage**.
2. Ve a *Configuración del proyecto → Cuentas de servicio → Generar nueva clave privada*. Guarda el JSON como `claves/firebase-adminsdk.json`.
3. En el `.env` cambia a `TABLON_BACKEND=firestore` y rellena `FIREBASE_STORAGE_BUCKET` (lo encontrarás en Storage, sin el `gs://`).
4. Publica las reglas de seguridad: `firebase deploy --only firestore:rules,storage` (necesitas `npm i -g firebase-tools` y `firebase login`).
5. Crea las temáticas: `python manage.py sembrar_tematicas`. Si se te olvida, se crean solas la primera vez que se abre la portada.
6. Si quieres datos de ejemplo para la presentación: `python manage.py cargar_demo`.

### Publicar la web en Render (gratis)

Se publica en [Render](https://render.com) en lugar de PythonAnywhere por dos motivos: la cuenta gratuita de PythonAnywhere solo admite una web, y además limita las conexiones a internet a una lista de sitios permitidos y no admite gRPC, que es lo que usa Firestore. Render se conecta directamente al repositorio de GitHub y vuelve a publicar la web en cada `git push`.

1. En Render: **New → Web Service** y elige el repositorio de GitHub.
2. Configuración:
   - **Language:** Python 3 (la versión la fija el archivo `.python-version`)
   - **Build Command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - **Start Command:** `gunicorn config.wsgi:application --workers 1 --timeout 120`
   - **Instance Type:** Free
3. **Environment Variables:**
   - `DJANGO_SECRET_KEY` = una clave larga y aleatoria
   - `DJANGO_DEBUG` = `false`
   - `TABLON_BACKEND` = `memoria` (demo) o `firestore` (Firebase real)
   - Con Firebase, además: `FIREBASE_STORAGE_BUCKET` = tu bucket y `FIREBASE_CREDENTIALS` = `/etc/secrets/firebase-adminsdk.json`
4. Con Firebase, en **Secret Files** sube el JSON de la cuenta de servicio con el nombre `firebase-adminsdk.json`. Así la clave nunca pasa por GitHub.

Hay que tener en cuenta que el plan gratuito "duerme" la web tras 15 minutos sin visitas y tarda alrededor de un minuto en despertar. En modo `memoria`, al dormirse se borran los datos y vuelven los hilos de ejemplo. Con Firebase, los datos se conservan.

### Pruebas

```bash
python manage.py test
```

Hay 59 pruebas. Usan el backend en memoria, así que funcionan sin internet y sin claves.

## 2. Estructura

```
ciudad_viva/
├── config/                 settings.py (lee el .env), urls.py
├── tablon/
│   ├── constantes.py       tipos, estados, temáticas, formatos y límites (un único sitio)
│   ├── firebase_cliente.py inicialización de firebase-admin
│   ├── repositorio.py      acceso a Firestore (y versión en memoria para tests/demo)
│   ├── almacen.py          subida a Firebase Storage (y versión local)
│   ├── servicios.py        lógica: crear, responder, cambiar estado, filtrar
│   ├── forms.py            validación de campos y archivos (15 MB, extensiones, firma)
│   ├── views.py, urls.py
│   ├── templates/tablon/   base, lista, crear, detalle y parciales
│   ├── static/tablon/      CSS, JS y tipografías propias (sin Google Fonts)
│   ├── management/commands sembrar_tematicas, cargar_demo
│   └── tests/              formularios, servicios, vistas y seguridad
│       └── vendor/leaflet/ librería del mapa, incluida en el proyecto (sin CDN)
├── firebase/               firestore.rules, storage.rules, firestore.indexes.json
├── firebase.json
├── .env.example            plantilla (el .env real NO se sube)
├── .python-version         versión de Python para Render
└── .gitignore              excluye .env y claves/
```

### Datos en Firestore

```
tematicas/{tematicaId}                 nombre, icono, color, orden
hilos/{hiloId}
  ├── titulo, tipo, estado, barrio, autor, descripcion, resumen_solucion
  ├── ubicacion: {lat, lng} | null      punto en el mapa (opcional)
  ├── apoyos                            contador de "A mí también me pasa"
  ├── tematica_id, tematica_nombre, tematica_icono, tematica_color
  ├── adjuntos: [{nombre_original, tipo_media, tamano_bytes, url_publica, ruta_storage}]
  ├── total_respuestas, creado_en, actualizado_en
  ├── respuestas/{respuestaId}         autor, mensaje, es_cambio_estado,
  │                                    estado_resultante, adjuntos, creada_en
  └── apoyos/{vecinoId}                creado_en (un documento por vecino)
Storage: hilos/{hiloId}/{uuid}_{nombreArchivo}
```

Algunas decisiones de diseño:

- **Desnormalización.** Cada hilo guarda una copia del nombre, el icono y el color de su temática. Así la portada no tiene que hacer una consulta extra por cada hilo, que es la forma habitual de trabajar en NoSQL.
- **Escrituras atómicas.** Cada respuesta o cambio de estado se guarda en un *batch* que crea el documento en `respuestas` y actualiza `estado`, `total_respuestas` (con `Increment`) y `actualizado_en`. Se guardan las tres cosas o ninguna.
- **Filtros sin índices compuestos.** Temática, estado y tipo se filtran en Firestore. El orden y la búsqueda de texto se hacen en Python, porque Firestore no tiene búsqueda de texto libre. La búsqueda ignora tildes y mayúsculas.
- **Apoyos sin duplicados.** El ID de cada documento de `apoyos` es el del vecino, así que nadie puede apoyar dos veces el mismo hilo. Poner o quitar un apoyo se hace en una **transacción** de Firestore, para que dos clics simultáneos no descuadren el contador.
- **Contadores.** Se calculan con consultas de agregación `count()`, que no descargan los documentos.
- **Archivos fuera de Firestore.** Firestore admite 1 MB por documento, así que en Firestore solo van los metadatos y la `url_publica`. La URL lleva un *token de descarga*, igual que `getDownloadURL()` del SDK web.

## 3. Relación con la rúbrica

| Bloque | Dónde está |
|---|---|
| 1. Modelado NoSQL (20) | `repositorio.py`, `servicios.py`, sección anterior |
| 2. Multimedia en Storage (25) | `forms.py` (extensiones, 15 MB, máx. 10 archivos, firma del archivo), `almacen.py`, `parciales/adjuntos.html` (`<img>` en modal, `<video controls>`, `<audio controls>`, tarjeta de documento) |
| 3. Flujo y filtros (20) | `servicios.cambiar_estado` (máquina de estados con evento automático), `filtrar_hilos`, `lista.html`; además apoyos, duplicados y mapa (sección 4) |
| 4. Interfaz (15) | `estilos.css` (mobile-first), `app.js` (vista previa con arrastrar y soltar, progreso, mensajes) |
| 5. Seguridad (10) | `.gitignore`, `.env.example`, `firebase/*.rules` sin `if true` (hay un test que lo comprueba) |
| 6. Pruebas y Vibe Coding (10) | `tablon/tests/` (59 pruebas), comentarios en español en todo el código, sección 6 |

## 4. Funciones añadidas

### "A mí también me pasa" (apoyos)
En vez de abrir otro hilo sobre la misma farola, el vecino apoya el que ya existe. En las quejas el botón dice "A mí también me pasa" y en los anuncios y noticias, "Me interesa". Si se vuelve a pulsar, el apoyo se quita. El número de apoyos aparece en cada hilo y se puede ordenar por "Más apoyados" para ver qué es lo más urgente. Un hilo solucionado ya no admite apoyos nuevos.

Sin inicio de sesión, el vecino se identifica con una cookie anónima **firmada** por Django: no se puede falsificar, pero quien borre las cookies podría volver a apoyar. Con Firebase Authentication se usaría el `uid` del usuario, y las reglas de `apoyos` ya están escritas para ese caso.

### Aviso de posibles duplicados
Mientras el vecino escribe el título y el barrio, la app busca hilos abiertos o en progreso parecidos y pregunta "¿Es alguno de estos?". Desde ese mismo aviso puede apoyar el hilo existente o descartarlo con "No es el mío". La comparación ignora tildes, mayúsculas, plurales y palabras comunes (`servicios.palabras_clave`), y la puntuación es sencilla y explicable: las palabras del título que coinciden, más puntos extra por mismo barrio y misma temática (`servicios.buscar_similares`). Para no consultar en cada tecla, espera 0,6 segundos a que el vecino deje de escribir.

### Mapa de incidencias (Leaflet + OpenStreetMap)
- **Al publicar**, el vecino marca el punto tocando el mapa, con "Usar mi ubicación" (GPS del móvil) o con "Marcar el centro del mapa" (accesible con teclado). El punto se puede arrastrar para ajustarlo y quitar si no se quiere.
- **En la portada**, el botón "Lista / Mapa" muestra los hilos filtrados como puntos con el color del semáforo; al pulsar uno se abre su hilo. La vista elegida queda en la URL (`?vista=mapa`), así que se puede compartir.
- **En el detalle**, un mapa pequeño con el punto y un enlace "Abrir en OpenStreetMap".
- Leaflet va incluido en el proyecto y los mapas de OpenStreetMap son gratuitos: no hace falta ninguna clave. El centro inicial se configura en el `.env` con `TABLON_MAPA_CENTRO` y `TABLON_MAPA_ZOOM`.
- La rueda del ratón no mueve el mapa mientras bajas por la página; solo cuando el mapa tiene el foco.

## 5. Mejoras de UX/UI que no pedía el enunciado

**Accesibilidad**
- El estado nunca se indica solo con color: el semáforo siempre va acompañado de texto (Abierto, En progreso, Solucionado). Así lo entienden también las personas daltónicas.
- Los colores de las temáticas y los estados tienen un contraste de al menos 4,5:1 (WCAG AA). El foco del teclado se marca en amarillo con borde oscuro, así que se ve sobre cualquier fondo.
- Hay enlace "Saltar al contenido", etiquetas en todos los campos y avisos con `aria-live` para los lectores de pantalla. El visor de fotos usa `<dialog>`: se cierra con Esc y devuelve el foco donde estaba.
- Los botones y zonas táctiles miden al menos 44 px. Se respetan `prefers-reduced-motion` y el modo oscuro.
- Tipografía Atkinson Hyperlegible, diseñada para personas con baja visión.

**Subida de archivos**
- Antes de enviar se comprueban el tamaño y el formato de cada archivo. Los que no valen se marcan con el motivo y no se suben.
- Se puede quitar un archivo de la selección y se ignoran los duplicados.
- Barra de progreso real durante la subida. El botón se desactiva para evitar publicaciones dobles. Si se corta la conexión, los archivos siguen seleccionados.
- Antes de subir se comprueban también los campos obligatorios, para que un título vacío no te obligue a volver a elegir un vídeo de 15 MB.
- Se avisa si intentas salir de la página con un formulario a medias.

**Privacidad (RGPD)**
- Se eliminan los metadatos EXIF de las fotos, incluida la **ubicación GPS** de quien hizo la foto. Las fotos se giran según su orientación para que no salgan tumbadas.
- Un aviso recuerda que no se vean caras ni matrículas.
- Las tipografías se sirven desde el propio servidor, sin Google Fonts.

**Flujo y navegación**
- Los contadores también funcionan como filtros: al pulsar "Abiertos" se filtra por ese estado.
- Los filtros se aplican nada más cambiarlos, quedan en la URL (se pueden compartir) y aparecen como "chips" que se quitan de uno en uno. Se puede ordenar por más recientes, última actividad, más respuestas o más antiguos.
- El estado se ve como un semáforo con pasos. "Marcar como solucionado" exige explicar la solución, que luego aparece destacada arriba del hilo. "Reabrir" pide el motivo.
- Si dos vecinos cambian el estado a la vez, el segundo recibe un mensaje claro en lugar de un error.
- Las pantallas vacías y los resultados sin coincidencias invitan a publicar. Si Firebase falla, una página explica qué revisar.
- El nombre del vecino se recuerda entre publicaciones. Los textos largos tienen contador de caracteres y las fechas aparecen como "hace 3 h", con la fecha completa al pasar el ratón.
- En el móvil hay un botón "Publicar" fijo, los filtros se pliegan y el estado del hilo aparece junto al título con un enlace a su panel.
- Todo funciona también sin JavaScript (mejora progresiva) y existe una versión para imprimir los hilos.

## 6. Bitácora de Vibe Coding

1. **Fase 1 (modelo).** Definir las colecciones y el repositorio. Probarlo primero con la versión en memoria para no depender de la red.
2. **Fase 2 (archivos).** Validación en `forms.py` y subida a Storage con ruta `hilos/{id}/{uuid}_{nombre}` y borrado si falla a mitad.
3. **Fase 3 (flujo).** Máquina de estados en `constantes.TRANSICIONES` con eventos automáticos.
4. **Fase 4 (interfaz).** Plantillas, CSS mobile-first y JS de vista previa y progreso.
5. **Fase 5 (seguridad y pruebas).** Reglas sin `if true`, `.gitignore` y suite de tests.
6. **Fase 6 (mejoras).** Apoyos con transacción, aviso de duplicados y mapa. Se cambió el nombre a Semáforo Vecinal porque todo el diseño gira en torno al semáforo de estados.

**Error real depurado.** Al enviar con barra de progreso (XHR), el navegador seguía la redirección dentro de la propia petición. Eso "gastaba" el mensaje de "Hilo publicado" y el vecino no lo veía. Solución: si la petición viene de JavaScript, la vista devuelve `{"redireccion": url}` en JSON y es el navegador quien navega. Lo cubre el test `test_envio_con_javascript_devuelve_json_y_conserva_el_mensaje`.

**Segundo error real.** Después de publicar una respuesta, la página no se recargaba: la URL nueva solo se diferenciaba en el `#respuestas-fin`, y cambiar solo el ancla no recarga. Solución: si la ruta es la misma, se fuerza `location.reload()`.

**Cuarto error real (al probarlo en mi ordenador).** El mapa mostraba "Access blocked" en vez de las calles. Causa: Django envía por defecto `Referrer-Policy: same-origin`, y OpenStreetMap bloquea las peticiones de mapas que no indican desde qué web se hacen. Solución: `SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"` en `settings.py` y la opción `referrerPolicy` en el `L.tileLayer` de `app.js`.

**Quinto paso: publicación.** Para publicar con `DEBUG=False` hizo falta añadir WhiteNoise (Django ya no sirve el CSS ni el JS por sí mismo), gunicorn, `CSRF_TRUSTED_ORIGINS` y `SECURE_PROXY_SSL_HEADER`; sin estos dos últimos, los formularios dan error 403 detrás del HTTPS de Render.

**Tercer ajuste.** En el móvil, poner el panel de estado antes del texto escondía el título del hilo. Se volvió a poner el título primero, con una etiqueta de estado que lleva al panel.
