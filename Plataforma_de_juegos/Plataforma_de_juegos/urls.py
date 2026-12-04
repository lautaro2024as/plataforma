from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("administrador.urls")),
    path("usuarios/", include("clientes.urls")),
    path("desarrolladores/", include("desarrollador.urls")),
    path("dios/", include("dios.urls")),
]

