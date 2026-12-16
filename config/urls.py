from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve

handler404 = "tablon.views.no_encontrado"

urlpatterns = [
    path("", include("tablon.urls")),
]

# En modo demo ("memoria") los adjuntos se guardan en disco y los sirve Django,
# también en la web publicada. Con Firebase los sirve Storage y esto no se usa.
if settings.TABLON_BACKEND == "memoria":
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
