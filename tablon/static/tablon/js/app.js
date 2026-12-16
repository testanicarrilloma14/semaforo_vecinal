/* ==========================================================================
   Semáforo Vecinal · JavaScript
   Todo es "mejora progresiva": sin JavaScript la app sigue funcionando
   (formularios normales). Con JavaScript añadimos comodidad:
   1. Vista previa con arrastrar y soltar + validación antes de subir.
   2. Barra de progreso real mientras se suben los archivos.
   3. Visor de fotos ampliadas.
   4. Contadores que se actualizan solos.
   5. Detalles: recordar el nombre, contador de caracteres, aviso al salir...
   6. Apoyos, aviso de duplicados y mapas (Leaflet).
   ========================================================================== */
(function () {
  "use strict";

  const CFG = JSON.parse(document.getElementById("config-subida").textContent);
  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

  function tamanoLegible(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + " KB";
    return (bytes / 1024 / 1024).toFixed(1).replace(".", ",") + " MB";
  }

  function tipoMedia(nombre) {
    const n = nombre.toLowerCase();
    for (const [tipo, exts] of Object.entries(CFG.extensiones)) {
      if (exts.some((e) => n.endsWith(e))) return tipo;
    }
    return null;
  }

  // localStorage puede fallar (modo privado, cookies bloqueadas): siempre con try/catch.
  const memoria = {
    leer(clave) { try { return localStorage.getItem("cv_" + clave); } catch (e) { return null; } },
    guardar(clave, valor) { try { localStorage.setItem("cv_" + clave, valor); } catch (e) { /* sin memoria */ } },
  };

  /* ---------- Mensajes: botón cerrar ---------- */
  document.addEventListener("click", (e) => {
    const boton = e.target.closest("[data-cerrar-mensaje]");
    if (boton) boton.closest(".mensaje").remove();
  });

  /* ---------- Recordar el nombre del vecino entre publicaciones ---------- */
  $$("[data-recordar]").forEach((campo) => {
    const clave = campo.dataset.recordar;
    if (!campo.value) campo.value = memoria.leer(clave) || "";
    campo.addEventListener("change", () => memoria.guardar(clave, campo.value.trim()));
  });

  /* ---------- Contador de caracteres en los textos largos ---------- */
  $$("textarea[maxlength]").forEach((area) => {
    const max = Number(area.getAttribute("maxlength"));
    const aviso = document.createElement("span");
    aviso.className = "contador-caracteres";
    aviso.setAttribute("aria-live", "polite");
    area.insertAdjacentElement("afterend", aviso);
    const pintar = () => {
      const quedan = max - area.value.length;
      aviso.textContent = `${area.value.length} / ${max}`;
      aviso.classList.toggle("cerca", quedan < max * 0.1);
      // Solo anunciamos al lector de pantalla cuando queda poco.
      aviso.setAttribute("aria-live", quedan < max * 0.1 ? "polite" : "off");
    };
    area.addEventListener("input", pintar);
    pintar();
  });

  /* ---------- Filtros: se aplican al cambiar, sin pulsar botón ---------- */
  const filtros = $("[data-filtros]");
  if (filtros) {
    filtros.classList.add("js");
    // Móvil: plegamos el panel si no hay filtros activos. Escritorio: siempre abierto.
    const plegable = $("[data-plegable-movil]", filtros);
    const escritorio = window.matchMedia("(min-width: 60rem)");
    const ajustar = () => {
      if (escritorio.matches) plegable.open = true;
      else if (!$(".filtros__num", filtros)) plegable.open = false;
    };
    ajustar();
    escritorio.addEventListener("change", ajustar);
    plegable.querySelector("summary").addEventListener("click", (e) => { if (escritorio.matches) e.preventDefault(); });
    $$("select", filtros).forEach((s) => s.addEventListener("change", () => filtros.requestSubmit()));
    // La búsqueda se envía con Enter o al salir del campo (evento "change").
    const buscador = $("input[type=search]", filtros);
    buscador.addEventListener("change", () => filtros.requestSubmit());
    // Quitamos de la URL los parámetros vacíos para que quede limpia al compartirla.
    filtros.addEventListener("submit", (e) => {
      e.preventDefault();
      const datos = new URLSearchParams(new FormData(filtros));
      for (const [k, v] of Array.from(datos.entries())) if (!v || (k === "orden" && v === "recientes") || (k === "vista" && v === "lista")) datos.delete(k);
      const qs = datos.toString();
      location.href = filtros.action + (qs ? "?" + qs : "");
    });
  }

  /* ---------- Zona de archivos: arrastrar, previsualizar y validar ---------- */
  function iniciarDropzone(zona) {
    const input = $("input[type=file]", zona);
    const lista = $("[data-previas]", zona);
    const estado = $("[data-dropzone-estado]", zona);
    if (!input || typeof DataTransfer === "undefined") return; // navegador antiguo: input normal
    zona.classList.add("js");
    let elegidos = []; // { file, error, url }

    function validar(f) {
      const tipo = tipoMedia(f.name);
      if (!tipo) return "Formato no admitido";
      if (f.size === 0) return "El archivo está vacío";
      if (f.size > CFG.maxBytes) return `Pesa ${tamanoLegible(f.size)}, el máximo son 15 MB`;
      return null;
    }

    // El <input> solo enviará los archivos válidos.
    function sincronizar() {
      const dt = new DataTransfer();
      elegidos.filter((a) => !a.error).forEach((a) => dt.items.add(a.file));
      input.files = dt.files;
      zona.closest("form")?.dispatchEvent(new Event("cambio-archivos", { bubbles: true }));
    }

    function anunciar() {
      const validos = elegidos.filter((a) => !a.error).length;
      const malos = elegidos.length - validos;
      estado.textContent = `${validos} archivo${validos === 1 ? "" : "s"} listo${validos === 1 ? "" : "s"} para subir` +
        (malos ? `. ${malos} no se subirá${malos === 1 ? "" : "n"} por error.` : ".");
    }

    function previa(item, indice) {
      const li = document.createElement("li");
      li.className = "previa" + (item.error ? " previa--error" : "");
      const medio = document.createElement("div");
      medio.className = "previa__medio";
      const tipo = tipoMedia(item.file.name);
      if (!item.error && tipo === "foto") {
        const img = document.createElement("img");
        img.src = item.url; img.alt = "";
        medio.append(img);
      } else if (!item.error && tipo === "video") {
        const v = document.createElement("video");
        v.src = item.url; v.muted = true; v.controls = true; v.preload = "metadata";
        medio.append(v);
      } else if (!item.error && tipo === "audio") {
        const a = document.createElement("audio");
        a.src = item.url; a.controls = true; a.preload = "metadata";
        medio.append(a);
      } else {
        const ext = document.createElement("span");
        ext.className = "previa__ext";
        ext.textContent = (item.file.name.split(".").pop() || "?").toUpperCase();
        medio.append(ext);
      }
      const info = document.createElement("div");
      info.className = "previa__info";
      const nombre = document.createElement("span");
      nombre.className = "previa__nombre";
      nombre.textContent = item.file.name;
      nombre.title = item.file.name;
      const detalle = document.createElement("span");
      detalle.className = item.error ? "previa__error" : "tenue";
      detalle.textContent = item.error ? "⚠ " + item.error : tamanoLegible(item.file.size);
      info.append(nombre, detalle);

      const quitar = document.createElement("button");
      quitar.type = "button";
      quitar.className = "previa__quitar";
      quitar.textContent = "×";
      quitar.setAttribute("aria-label", "Quitar " + item.file.name);
      quitar.addEventListener("click", () => {
        URL.revokeObjectURL(item.url);
        elegidos.splice(indice, 1);
        sincronizar(); pintar(); anunciar();
        input.focus();
      });
      li.append(medio, info, quitar);
      return li;
    }

    function pintar() {
      lista.replaceChildren(...elegidos.map(previa));
    }

    function anadir(ficheros) {
      for (const f of ficheros) {
        const repetido = elegidos.some((a) => a.file.name === f.name && a.file.size === f.size);
        if (repetido) continue;
        let error = validar(f);
        if (!error && elegidos.filter((a) => !a.error).length >= CFG.maxArchivos) {
          error = `Máximo ${CFG.maxArchivos} archivos por publicación`;
        }
        elegidos.push({ file: f, error, url: URL.createObjectURL(f) });
      }
      sincronizar(); pintar(); anunciar();
    }

    input.addEventListener("change", () => anadir(Array.from(input.files)));

    ["dragenter", "dragover"].forEach((ev) => zona.addEventListener(ev, (e) => {
      e.preventDefault(); zona.classList.add("encima");
    }));
    ["dragleave", "drop"].forEach((ev) => zona.addEventListener(ev, (e) => {
      if (ev === "dragleave" && zona.contains(e.relatedTarget)) return;
      zona.classList.remove("encima");
    }));
    zona.addEventListener("drop", (e) => {
      e.preventDefault();
      anadir(Array.from(e.dataTransfer.files));
    });
  }
  $$("[data-dropzone]").forEach(iniciarDropzone);

  // Evita que soltar un archivo fuera de la zona abra el archivo en el navegador.
  ["dragover", "drop"].forEach((ev) => window.addEventListener(ev, (e) => {
    if (!e.target.closest || !e.target.closest("[data-dropzone]")) e.preventDefault();
  }));

  /* ---------- Aviso si sales con un formulario a medias ---------- */
  let hayCambios = false;
  let saliendoBien = false;
  $$("[data-avisar-salida]").forEach((form) => {
    form.addEventListener("input", () => { hayCambios = true; });
    form.addEventListener("cambio-archivos", () => { hayCambios = true; });
  });
  window.addEventListener("beforeunload", (e) => {
    if (hayCambios && !saliendoBien) { e.preventDefault(); e.returnValue = ""; }
  });

  /* ---------- Envío con barra de progreso ---------- */
  function marcarError(campo, texto) {
    const contenedor = campo.closest(".campo, .grupo") || campo.parentElement;
    contenedor.classList.add("campo--error");
    let p = contenedor.querySelector(".error-js");
    if (!p) {
      p = document.createElement("p");
      p.className = "campo__errores error-js";
      contenedor.append(p);
    }
    p.textContent = texto;
    campo.setAttribute("aria-invalid", "true");
  }

  function limpiarErrores(form) {
    $$(".error-js", form).forEach((p) => p.remove());
    $$("[aria-invalid]", form).forEach((c) => c.removeAttribute("aria-invalid"));
  }

  // Comprobamos lo básico ANTES de subir: así no se pierden los archivos
  // elegidos por un campo obligatorio vacío.
  function validarAntes(form) {
    limpiarErrores(form);
    let primero = null;
    $$("input, textarea, select", form).forEach((c) => {
      if (c.type === "file" || c.type === "hidden" || c.checkValidity()) return;
      const etiqueta = form.querySelector(`label[for="${c.id}"]`)?.textContent.trim() || "Este campo";
      let texto = "Completa este campo.";
      if (c.validity.valueMissing) texto = c.type === "radio" ? "Elige una opción." : `Escribe ${etiqueta.toLowerCase()}.`;
      else if (c.validity.tooShort) texto = `Escribe al menos ${c.minLength} caracteres.`;
      if (c.type === "radio" && primero && primero.name === c.name) return;
      marcarError(c, texto);
      primero = primero || c;
    });
    if (primero) primero.focus();
    return !primero;
  }

  $$("form[data-subida]").forEach((form) => {
    // En cuanto el vecino corrige un campo, quitamos su aviso de error.
    ["input", "change"].forEach((ev) => form.addEventListener(ev, (e) => {
      const campo = e.target;
      if (!campo.matches || !campo.matches("input, textarea, select") || !campo.checkValidity()) return;
      const contenedor = campo.closest(".campo, .grupo");
      if (!contenedor) return;
      contenedor.querySelector(".error-js")?.remove();
      contenedor.classList.remove("campo--error");
      $$("[aria-invalid]", contenedor).forEach((c) => c.removeAttribute("aria-invalid"));
    }));

    form.addEventListener("submit", (e) => {
      if (!validarAntes(form)) { e.preventDefault(); return; }
      if (typeof FormData === "undefined") return; // envío normal

      e.preventDefault();
      const boton = $("button[type=submit]", form);
      const textoOriginal = boton.textContent;
      const barra = $("[data-progreso]", form);
      const relleno = $("[data-progreso-relleno]", form);
      const texto = $("[data-progreso-texto]", form);
      const hayArchivos = $$("input[type=file]", form).some((i) => i.files.length);

      boton.disabled = true;
      boton.textContent = boton.dataset.textoEnviando || "Enviando…";
      if (hayArchivos) { barra.hidden = false; texto.textContent = "Subiendo archivos…"; }

      const xhr = new XMLHttpRequest();
      const destino = form.getAttribute("action") || location.pathname;
      xhr.open("POST", destino);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      xhr.upload.addEventListener("progress", (ev) => {
        if (!ev.lengthComputable || !hayArchivos) return;
        const pct = Math.round((ev.loaded / ev.total) * 100);
        relleno.style.width = pct + "%";
        texto.textContent = pct < 100 ? `Subiendo archivos… ${pct} %` : "Guardando en el tablón…";
      });
      xhr.addEventListener("load", () => {
        saliendoBien = true;
        // Éxito: el servidor responde {"redireccion": "/hilos/..."}.
        if ((xhr.getResponseHeader("Content-Type") || "").includes("application/json")) {
          const url = new URL(JSON.parse(xhr.responseText).redireccion, location.href);
          if (url.pathname === location.pathname && url.search === location.search) {
            // Misma página (respuesta publicada): cambiar solo el #ancla no recarga, así que forzamos la recarga.
            history.replaceState(null, "", url.href);
            location.reload();
          } else {
            location.href = url.href;
          }
          return;
        }
        // Errores de validación: el servidor devuelve la página con los avisos.
        document.open(); document.write(xhr.responseText); document.close();
      });
      xhr.addEventListener("error", () => {
        boton.disabled = false;
        boton.textContent = textoOriginal;
        barra.hidden = false;
        relleno.style.width = "0";
        texto.textContent = "No se pudo enviar. Comprueba tu conexión y vuelve a pulsar el botón; tus archivos siguen seleccionados.";
      });
      xhr.send(new FormData(form));
    });
  });

  /* ---------- Visor de fotos (modal) ---------- */
  const visor = $("#visor");
  if (visor && typeof visor.showModal === "function") {
    let origen = null;
    document.addEventListener("click", (e) => {
      const mini = e.target.closest("[data-ampliar]");
      if (!mini) return;
      origen = mini;
      $(".visor__img", visor).src = mini.dataset.ampliar;
      $(".visor__img", visor).alt = mini.querySelector("img")?.alt || "";
      $(".visor__pie", visor).textContent = mini.dataset.pie || "";
      visor.showModal();
    });
    // Clic en el fondo oscuro = cerrar.
    visor.addEventListener("click", (e) => { if (e.target === visor) visor.close(); });
    visor.addEventListener("close", () => origen?.focus());
  } else {
    // Sin <dialog>: abrimos la foto en otra pestaña.
    document.addEventListener("click", (e) => {
      const mini = e.target.closest("[data-ampliar]");
      if (mini) window.open(mini.dataset.ampliar, "_blank", "noopener");
    });
  }

  /* ---------- Acciones de estado: un solo panel abierto a la vez ---------- */
  $$(".accion").forEach((d) => d.addEventListener("toggle", () => {
    if (!d.open) return;
    $$(".accion").forEach((otro) => { if (otro !== d) otro.open = false; });
    $("textarea, input:not([type=hidden])", d)?.focus();
  }));


  /* =======================================================================
     APOYOS: "A mí también me pasa" / "Me interesa"
     ======================================================================= */
  // Envía el apoyo sin recargar la página. Devuelve {apoyado, total} o lanza error.
  async function enviarApoyo(url, csrf) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" },
      credentials: "same-origin",
    });
    const datos = await r.json();
    if (!r.ok) throw new Error(datos.error || "No se pudo guardar tu apoyo.");
    return datos;
  }

  $$("[data-apoyo]").forEach((form) => {
    const boton = $("button", form);
    if (!boton) return;
    const ayuda = $("[data-apoyo-ayuda]", form);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      boton.disabled = true;
      try {
        const { apoyado, total } = await enviarApoyo(form.action, form.csrfmiddlewaretoken.value);
        boton.setAttribute("aria-pressed", String(apoyado));
        $("[data-apoyo-total]", form).textContent = total;
        ayuda.textContent = apoyado
          ? "Gracias, tu apoyo cuenta. Pulsa otra vez para quitarlo."
          : "Has quitado tu apoyo.";
      } catch (error) {
        ayuda.textContent = error.message;
      } finally {
        boton.disabled = false;
      }
    });
  });

  /* =======================================================================
     POSIBLES DUPLICADOS: "¿Es alguno de estos?"
     ======================================================================= */
  const panelSimilares = $("[data-similares]");
  if (panelSimilares && window.fetch) {
    const form = panelSimilares.closest("form");
    const titulo = $("#id_titulo", form);
    const barrio = $("#id_barrio", form);
    const csrf = form.csrfmiddlewaretoken.value;
    const descartados = new Set(); // hilos que el vecino ha dicho que no son el suyo
    let espera = null;
    let ultimaConsulta = "";

    function tematicaElegida() {
      return form.querySelector("input[name=tematica]:checked")?.value || "";
    }

    function pintarSimilares(lista) {
      lista = lista.filter((h) => !descartados.has(h.id));
      panelSimilares.replaceChildren();
      if (!lista.length) { panelSimilares.hidden = true; return; }
      panelSimilares.hidden = false;

      const cabecera = document.createElement("p");
      cabecera.className = "similares__titulo";
      cabecera.textContent = lista.length === 1
        ? "¿Es este? Ya hay un hilo parecido abierto:"
        : `¿Es alguno de estos? Hay ${lista.length} hilos parecidos abiertos:`;
      const explicacion = document.createElement("p");
      explicacion.className = "similares__ayuda";
      explicacion.textContent = "Si es el mismo problema, apóyalo en lugar de publicar otro: así gana prioridad y no se dispersa la información.";
      const ul = document.createElement("ul");
      ul.className = "similares__lista";

      lista.forEach((h) => {
        const li = document.createElement("li");
        li.className = "similar";
        const enlace = document.createElement("a");
        enlace.href = h.url; enlace.target = "_blank"; enlace.rel = "noopener";
        enlace.className = "similar__titulo";
        enlace.textContent = h.titulo;
        const meta = document.createElement("span");
        meta.className = "similar__meta";
        meta.textContent = `${h.estado_nombre} · 📍 ${h.barrio} · 👍 ${h.apoyos} · 💬 ${h.respuestas}`;

        const acciones = document.createElement("span");
        acciones.className = "similar__acciones";
        const apoyar = document.createElement("button");
        apoyar.type = "button";
        apoyar.className = "boton boton--secundario boton--peque";
        apoyar.textContent = h.apoyado ? "Ya lo apoyas ✓" : `👍 ${h.texto_apoyo}`;
        apoyar.disabled = h.apoyado;
        apoyar.addEventListener("click", async () => {
          apoyar.disabled = true;
          try {
            const r = await enviarApoyo(h.url_apoyar, csrf);
            apoyar.textContent = "Apoyado ✓";
            meta.textContent = `${h.estado_nombre} · 📍 ${h.barrio} · 👍 ${r.total} · 💬 ${h.respuestas}`;
            explicacion.textContent = "¡Hecho! Tu apoyo ya cuenta. Si no tienes nada nuevo que añadir, no hace falta publicar.";
          } catch (e) {
            apoyar.disabled = false;
            explicacion.textContent = e.message;
          }
        });
        const noEs = document.createElement("button");
        noEs.type = "button";
        noEs.className = "boton boton--texto boton--peque";
        noEs.textContent = "No es el mío";
        noEs.addEventListener("click", () => {
          descartados.add(h.id);
          li.remove();
          if (!ul.children.length) panelSimilares.hidden = true;
          titulo.focus();
        });
        acciones.append(apoyar, noEs);
        li.append(enlace, meta, acciones);
        ul.append(li);
      });
      panelSimilares.append(cabecera, explicacion, ul);
    }

    async function consultar() {
      const texto = titulo.value.trim();
      if (texto.length < 6) { panelSimilares.hidden = true; return; }
      const params = new URLSearchParams({ titulo: texto, barrio: barrio.value.trim(), tematica: tematicaElegida() });
      if (params.toString() === ultimaConsulta) return;
      ultimaConsulta = params.toString();
      try {
        const r = await fetch(panelSimilares.dataset.url + "?" + params, { headers: { Accept: "application/json" } });
        if (r.ok) pintarSimilares((await r.json()).similares);
      } catch (e) { /* si falla, simplemente no mostramos sugerencias */ }
    }

    // Esperamos a que el vecino deje de escribir 0,6 s para no consultar en cada tecla.
    const programar = () => { clearTimeout(espera); espera = setTimeout(consultar, 600); };
    [titulo, barrio].forEach((c) => c.addEventListener("input", programar));
    form.addEventListener("change", (e) => { if (e.target.name === "tematica") programar(); });
  }

  /* =======================================================================
     MAPAS (Leaflet + OpenStreetMap)
     ======================================================================= */
  const CFG_MAPA = JSON.parse(document.getElementById("config-mapa").textContent);
  const COLOR_ESTADO = { abierto: "#FF5A43", en_progreso: "#FFB000", solucionado: "#2FD47A" };

  function crearMapa(id, centro, zoom) {
    const mapa = L.map(id, { scrollWheelZoom: false }); // la rueda no "secuestra" el scroll de la página
    // OpenStreetMap exige saber desde qué web se piden los mapas (cabecera Referer).
    // Django, por privacidad, no la envía por defecto ("same-origin"), así que la activamos aquí.
    L.tileLayer(CFG_MAPA.teselas, {
      maxZoom: 19,
      attribution: CFG_MAPA.atribucion,
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(mapa);
    mapa.setView(centro || CFG_MAPA.centro, zoom || CFG_MAPA.zoom);
    mapa.on("focus", () => mapa.scrollWheelZoom.enable());
    mapa.on("blur", () => mapa.scrollWheelZoom.disable());
    return mapa;
  }

  function puntoEstado(lat, lng, estado) {
    return L.circleMarker([lat, lng], {
      radius: 10, weight: 3, color: "#1E2A35", fillColor: COLOR_ESTADO[estado] || "#888", fillOpacity: 1,
    });
  }

  const hayLeaflet = typeof window.L !== "undefined";

  // ---- Portada: alternar Lista / Mapa ----
  const vistas = $("[data-vistas]");
  if (vistas && hayLeaflet) {
    vistas.hidden = false;
    const contenedorMapa = $("[data-mapa-portada]");
    const contenedorLista = $("[data-vista-lista]");
    const campoVista = $("[data-campo-vista]");
    const datos = JSON.parse(document.getElementById("datos-mapa").textContent);
    let mapa = null;

    function mostrar(vista) {
      const esMapa = vista === "mapa";
      contenedorMapa.hidden = !esMapa;
      contenedorLista.hidden = esMapa;
      $$("[data-vista]", vistas).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.vista === vista)));
      if (campoVista) campoVista.value = vista;
      // Guardamos la vista en la URL para poder compartir el enlace al mapa.
      const url = new URL(location.href);
      if (esMapa) url.searchParams.set("vista", "mapa"); else url.searchParams.delete("vista");
      history.replaceState(null, "", url);

      if (esMapa && !mapa) {
        mapa = crearMapa("mapa-portada");
        const puntos = datos.map((h) => {
          const enlace = document.createElement("a");
          enlace.href = h.url;
          enlace.textContent = h.titulo;
          const popup = document.createElement("div");
          popup.append(enlace, document.createElement("br"), `${h.estado_nombre} · ${h.barrio}`);
          return puntoEstado(h.lat, h.lng, h.estado).bindPopup(popup).addTo(mapa);
        });
        if (puntos.length) mapa.fitBounds(L.featureGroup(puntos).getBounds().pad(0.2), { maxZoom: 16 });
      }
      if (esMapa) setTimeout(() => mapa.invalidateSize(), 0);
    }
    $$("[data-vista]", vistas).forEach((b) => b.addEventListener("click", () => mostrar(b.dataset.vista)));
    if (vistas.dataset.inicial === "mapa") mostrar("mapa");
  }

  // ---- Publicar: marcar el punto ----
  const selector = $("[data-selector-mapa]");
  if (selector && hayLeaflet) {
    selector.hidden = false;
    const lat = $("input[name=lat]", selector);
    const lng = $("input[name=lng]", selector);
    const estado = $("[data-estado-mapa]", selector);
    const quitar = $("[data-quitar-punto]", selector);
    const yaMarcado = lat.value && lng.value;
    const mapa = crearMapa("mapa-selector", yaMarcado ? [Number(lat.value), Number(lng.value)] : null, yaMarcado ? 17 : null);
    let marcador = null;

    function marcar(latlng, texto) {
      if (marcador) marcador.setLatLng(latlng);
      else {
        marcador = L.marker(latlng, {
          draggable: true, keyboard: true, title: "Punto de la incidencia (se puede arrastrar)",
          icon: L.divIcon({ className: "chincheta", html: "<span></span>", iconSize: [28, 28], iconAnchor: [14, 28] }),
        }).addTo(mapa);
        marcador.on("dragend", () => marcar(marcador.getLatLng(), "Punto movido."));
      }
      lat.value = latlng.lat.toFixed(6);
      lng.value = latlng.lng.toFixed(6);
      quitar.hidden = false;
      estado.textContent = (texto || "Punto marcado.") + " Puedes arrastrarlo para ajustarlo.";
      form_cambiado();
    }
    function form_cambiado() { selector.closest("form").dispatchEvent(new Event("input", { bubbles: true })); }

    if (yaMarcado) marcar(L.latLng(Number(lat.value), Number(lng.value)), "Punto recuperado.");
    mapa.on("click", (e) => marcar(e.latlng));
    $("[data-marcar-centro]", selector).addEventListener("click", () => marcar(mapa.getCenter(), "Punto marcado en el centro del mapa."));
    quitar.addEventListener("click", () => {
      if (marcador) { mapa.removeLayer(marcador); marcador = null; }
      lat.value = ""; lng.value = "";
      quitar.hidden = true;
      estado.textContent = "Punto quitado. El hilo se publicará sin ubicación en el mapa.";
    });

    const botonGeo = $("[data-mi-ubicacion]", selector);
    if (!navigator.geolocation) botonGeo.hidden = true;
    botonGeo.addEventListener("click", () => {
      estado.textContent = "Buscando tu ubicación…";
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const punto = L.latLng(pos.coords.latitude, pos.coords.longitude);
          mapa.setView(punto, 18);
          marcar(punto, "Punto marcado en tu ubicación actual.");
        },
        () => { estado.textContent = "No se pudo obtener tu ubicación. Toca el mapa para marcar el punto."; },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });
  }

  // ---- Detalle: mapa pequeño con el punto ----
  const datosHilo = document.getElementById("datos-hilo-mapa");
  if (datosHilo && hayLeaflet) {
    const h = JSON.parse(datosHilo.textContent);
    const mapa = crearMapa("mapa-detalle", [h.lat, h.lng], 17);
    puntoEstado(h.lat, h.lng, h.estado).addTo(mapa).bindTooltip(h.estado_nombre);
  }

  /* ---------- Contadores en tiempo real ---------- */
  const contadores = $("[data-contadores]");
  if (contadores && window.fetch) {
    const segundos = Number(contadores.dataset.segundos) || 20;
    const nota = $("[data-contadores-nota]");
    async function refrescar() {
      if (document.hidden) return; // no gastamos lecturas de Firestore con la pestaña oculta
      try {
        const r = await fetch(contadores.dataset.url, { headers: { Accept: "application/json" } });
        if (!r.ok) throw new Error(r.status);
        const datos = await r.json();
        $$("[data-contador]", contadores).forEach((el) => {
          const nuevo = String(datos[el.dataset.contador] ?? el.textContent);
          if (el.textContent !== nuevo) {
            el.textContent = nuevo;
            el.classList.remove("cambio"); void el.offsetWidth; el.classList.add("cambio");
          }
        });
        const hora = new Date().toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
        nota.textContent = `Actualizado a las ${hora}. Se actualiza solo cada ${segundos} segundos.`;
      } catch (e) {
        nota.textContent = "No se pudieron actualizar los contadores. Lo volvemos a intentar en unos segundos.";
      }
    }
    setInterval(refrescar, segundos * 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refrescar(); });
  }
})();
