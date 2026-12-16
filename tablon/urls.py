from django.urls import path

from . import views

app_name = "tablon"

urlpatterns = [
    path("", views.lista_hilos, name="lista"),
    path("hilos/nuevo/", views.crear_hilo, name="crear"),
    path("hilos/<str:hilo_id>/", views.detalle_hilo, name="detalle"),
    path("hilos/<str:hilo_id>/responder/", views.responder, name="responder"),
    path("hilos/<str:hilo_id>/estado/", views.cambiar_estado, name="cambiar_estado"),
    path("hilos/<str:hilo_id>/apoyar/", views.apoyar, name="apoyar"),
    path("api/resumen/", views.api_resumen, name="api_resumen"),
    path("api/similares/", views.api_similares, name="api_similares"),
]
