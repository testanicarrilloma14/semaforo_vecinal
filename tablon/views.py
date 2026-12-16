"""
Vistas de Semáforo Vecinal. Cada vista: lee la petición -> llama a servicios.py ->
pinta una plantilla o redirige con un mensaje de feedback.
"""
import functools
import logging
import uuid

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ImproperlyConfigured
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from . import servicios
from .constantes import ESTADOS, ESTADO_SOLUCIONADO, TIPOS
from .forms import CambioEstadoForm, FiltroForm, HiloForm, RespuestaForm

registro = logging.getLogger(__name__)


def redirigir(request, url):
    """Si el formulario se envió con JavaScript (barra de progreso), devolvemos la
    URL de destino en JSON. Si siguiéramos la redirección dentro del XHR, el mensaje
    de "Hilo publicado" se consumiría en esa petición y el vecino no lo vería."""
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"redireccion": url})
    return redirect(url)


# ---------------------------------------------------------------------------
# Identificador anónimo del vecino (para no apoyar dos veces el mismo hilo)
# ---------------------------------------------------------------------------
COOKIE_VECINO = "vecino"
SAL_VECINO = "tablon.vecino"


def vecino_de(request):
    """ID anónimo guardado en una cookie FIRMADA (no se puede falsificar a mano).
    No identifica a la persona: solo a este navegador. Con Firebase Auth se
    usaría el uid del usuario."""
    return request.get_signed_cookie(COOKIE_VECINO, default=None, salt=SAL_VECINO)


def guardar_vecino(respuesta, vecino_id):
    respuesta.set_signed_cookie(
        COOKIE_VECINO, vecino_id, salt=SAL_VECINO, max_age=60 * 60 * 24 * 730,
        httponly=True, samesite="Lax", secure=not settings.DEBUG,
    )
    return respuesta


def hilo_para_mapa(h):
    """Datos mínimos de un hilo para pintarlo en el mapa (JSON)."""
    return {
        "id": h["id"], "titulo": h["titulo"], "estado": h["estado"],
        "estado_nombre": ESTADOS[h["estado"]], "barrio": h["barrio"],
        "lat": h["ubicacion"]["lat"], "lng": h["ubicacion"]["lng"],
        "url": reverse("tablon:detalle", args=[h["id"]]),
    }


def con_firebase(vista):
    """Si Firebase no está configurado o no responde, mostramos una página clara
    con qué revisar, en lugar de un error 500 incomprensible."""

    @functools.wraps(vista)
    def envoltura(request, *args, **kwargs):
        try:
            return vista(request, *args, **kwargs)
        except ImproperlyConfigured as error:
            return render(request, "tablon/error_firebase.html", {"detalle": str(error)}, status=503)
        except Http404:
            raise
        except servicios.ErrorTablon:
            raise
        except Exception as error:  # errores de red/permiso de Google Cloud
            if "google" not in type(error).__module__:
                raise
            registro.exception("Error al hablar con Firebase")
            return render(request, "tablon/error_firebase.html", {"detalle": str(error)}, status=503)

    return envoltura


@require_GET
@con_firebase
def lista_hilos(request):
    filtro = FiltroForm(request.GET)
    datos = filtro.cleaned_data if filtro.is_valid() else {}
    tematicas = servicios.obtener_tematicas()
    hilos = servicios.filtrar_hilos(
        tematica=datos.get("tematica", ""), estado=datos.get("estado", ""),
        tipo=datos.get("tipo", ""), q=datos.get("q", ""), orden=datos.get("orden") or "recientes",
    )
    # "Chips" de filtros activos para poder quitarlos de uno en uno.
    nombres_tematica = {t["id"]: f'{t["icono"]} {t["nombre"]}' for t in tematicas}
    activos = []
    if datos.get("q"):
        activos.append(("q", f'«{datos["q"]}»'))
    if datos.get("tematica") in nombres_tematica:
        activos.append(("tematica", nombres_tematica[datos["tematica"]]))
    if datos.get("estado"):
        activos.append(("estado", ESTADOS[datos["estado"]]))
    if datos.get("tipo"):
        activos.append(("tipo", TIPOS[datos["tipo"]]))

    return render(request, "tablon/lista.html", {
        "hilos": hilos,
        "tematicas": tematicas,
        "filtro": datos,
        "filtros_activos": activos,
        "contadores": servicios.resumen_contadores(),
        "ordenes": servicios.ORDENES,
        "vista": datos.get("vista") or "lista",
        "hilos_mapa": [hilo_para_mapa(h) for h in hilos if h.get("ubicacion")],
    })


@con_firebase
def crear_hilo(request):
    tematicas = servicios.obtener_tematicas()
    if request.method == "POST":
        form = HiloForm(request.POST, request.FILES, tematicas=tematicas)
        if form.is_valid():
            try:
                hilo_id = servicios.crear_hilo(form.cleaned_data, form.cleaned_data["adjuntos"])
            except servicios.ErrorTablon as error:
                messages.error(request, str(error))
            else:
                n = len(form.cleaned_data["adjuntos"])
                extra = f" con {n} archivo{'s' if n != 1 else ''}" if n else ""
                messages.success(request, f"Hilo publicado{extra}. Los vecinos ya pueden verlo y responder.")
                return redirigir(request, reverse("tablon:detalle", args=[hilo_id]))
        else:
            messages.error(request, "Revisa los campos marcados antes de publicar.")
    else:
        form = HiloForm(tematicas=tematicas, initial={
            "tematica": request.GET.get("tematica", ""), "tipo": "queja",
        })
    return render(request, "tablon/crear.html", {"form": form, "tematicas": tematicas})


def _contexto_detalle(request, hilo_id, form_respuesta=None, form_estado=None, estado_pedido=None):
    hilo = servicios.obtener_hilo_o_none(hilo_id)
    if hilo is None:
        raise Http404("Hilo no encontrado")
    return {
        "hilo": hilo,
        "apoyado": servicios.ha_apoyado(hilo_id, vecino_de(request)),
        "texto_apoyo": servicios.texto_apoyo(hilo["tipo"]),
        "hilo_mapa": hilo_para_mapa(hilo) if hilo.get("ubicacion") else None,
        "respuestas": servicios.obtener_repositorio().listar_respuestas(hilo_id),
        "acciones": servicios.acciones_disponibles(hilo["estado"]),
        "form_respuesta": form_respuesta or RespuestaForm(),
        "form_estado": form_estado,
        "estado_pedido": estado_pedido,
        "pasos": [(clave, nombre) for clave, nombre in ESTADOS.items()],
    }


@require_GET
@con_firebase
def detalle_hilo(request, hilo_id):
    return render(request, "tablon/detalle.html", _contexto_detalle(request, hilo_id))


@require_POST
@con_firebase
def responder(request, hilo_id):
    form = RespuestaForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            servicios.responder(hilo_id, form.cleaned_data["autor"], form.cleaned_data["mensaje"],
                                form.cleaned_data["adjuntos"])
        except servicios.ErrorTablon as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Respuesta publicada.")
            # Volvemos al final de la conversación para que se vea la respuesta recién publicada.
            return redirigir(request, reverse("tablon:detalle", args=[hilo_id]) + "#respuestas-fin")
    else:
        messages.error(request, "No se pudo publicar la respuesta: revisa los campos marcados.")
    return render(request, "tablon/detalle.html", _contexto_detalle(request, hilo_id, form_respuesta=form), status=400)


@require_POST
@con_firebase
def cambiar_estado(request, hilo_id):
    form = CambioEstadoForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            servicios.cambiar_estado(hilo_id, d["nuevo_estado"], d["autor"], d["nota"], d["resumen_solucion"])
        except servicios.ErrorTablon as error:
            messages.error(request, str(error))
        else:
            texto = {
                "en_progreso": "Hilo pasado a En progreso.",
                ESTADO_SOLUCIONADO: "Hilo marcado como solucionado. ¡Gracias por cerrarlo!",
                "abierto": "Hilo reabierto.",
            }[d["nuevo_estado"]]
            messages.success(request, texto)
        return redirect("tablon:detalle", hilo_id=hilo_id)
    messages.error(request, "No se pudo cambiar el estado: revisa los campos marcados.")
    return render(request, "tablon/detalle.html", _contexto_detalle(
        request, hilo_id, form_estado=form, estado_pedido=request.POST.get("nuevo_estado")), status=400)


@require_POST
@con_firebase
def apoyar(request, hilo_id):
    """Pone o quita el apoyo. Con JavaScript responde JSON; sin JS, redirige."""
    vecino_id = vecino_de(request) or uuid.uuid4().hex
    es_js = request.headers.get("x-requested-with") == "XMLHttpRequest"
    try:
        apoyado, total = servicios.alternar_apoyo(hilo_id, vecino_id)
    except servicios.ErrorTablon as error:
        if es_js:
            return JsonResponse({"error": str(error)}, status=400)
        messages.error(request, str(error))
        return redirect("tablon:detalle", hilo_id=hilo_id)

    if es_js:
        respuesta = JsonResponse({"apoyado": apoyado, "total": total})
    else:
        messages.success(request, "Gracias, tu apoyo cuenta." if apoyado else "Has quitado tu apoyo.")
        respuesta = redirect("tablon:detalle", hilo_id=hilo_id)
    return guardar_vecino(respuesta, vecino_id)


@require_GET
@con_firebase
def api_similares(request):
    """Hilos abiertos parecidos al que se está escribiendo (aviso de duplicados)."""
    titulo = request.GET.get("titulo", "")[:120]
    similares = servicios.buscar_similares(
        titulo, request.GET.get("barrio", "")[:80], request.GET.get("tematica", "")[:40])
    vecino_id = vecino_de(request)
    return JsonResponse({"similares": [{
        "id": h["id"], "titulo": h["titulo"], "barrio": h["barrio"],
        "estado": h["estado"], "estado_nombre": ESTADOS[h["estado"]],
        "tematica": f'{h["tematica_icono"]} {h["tematica_nombre"]}',
        "apoyos": h.get("apoyos", 0), "respuestas": h.get("total_respuestas", 0),
        "texto_apoyo": servicios.texto_apoyo(h["tipo"]),
        "apoyado": servicios.ha_apoyado(h["id"], vecino_id),
        "url": reverse("tablon:detalle", args=[h["id"]]),
        "url_apoyar": reverse("tablon:apoyar", args=[h["id"]]),
    } for h in similares]})


@require_GET
@con_firebase
def api_resumen(request):
    """JSON que consulta el JavaScript de la portada cada pocos segundos
    para mantener los contadores al día sin recargar la página."""
    return JsonResponse(servicios.resumen_contadores())


def no_encontrado(request, exception=None):
    return render(request, "tablon/404.html", status=404)
