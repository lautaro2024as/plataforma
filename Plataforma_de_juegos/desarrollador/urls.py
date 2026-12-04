from django.urls import path

from . import frontend_views

app_name = "desarrollador"

urlpatterns = [
    path("panel/", frontend_views.panel, name="panel"),
    path("publicar/", frontend_views.publicar_juego, name="publicar"),
    path("juego/<int:game_id>/precio/", frontend_views.editar_precio, name="editar_precio"),
]
