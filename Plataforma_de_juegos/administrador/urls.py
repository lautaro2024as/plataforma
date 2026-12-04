from django.urls import path

from . import frontend_views, views

app_name = "administrador"

urlpatterns = [
    path("", frontend_views.storefront, name="catalogo"),
    path("panel/", frontend_views.admin_panel, name="panel"),
    path("juegos/<int:game_id>/", frontend_views.detalle_juego, name="detalle"),
    path("contacto/", frontend_views.soporte, name="contacto"),
    path("soporte/", frontend_views.soporte, name="soporte"),
    path("gracias/", frontend_views.gracias, name="gracias"),
    path("politica-privacidad/", frontend_views.politica_privacidad, name="politica_privacidad"),
    path("terminos-condiciones/", frontend_views.terminos_condiciones, name="terminos_condiciones"),
    path("listar-mensajes/", frontend_views.listar_mensajes, name="listar_mensajes"),
    path("moderacion/<int:user_id>/strike/", views.add_strike, name="strike"),
    path("moderacion/<int:user_id>/ban/", views.toggle_ban, name="ban"),
    path("moderacion/<int:user_id>/eliminar/", views.delete_user, name="eliminar_usuario"),
    path("juegos/<int:game_id>/aprobar/", frontend_views.aprobar_juego, name="aprobar_juego"),
    path("juegos/<int:game_id>/retirar/", frontend_views.retirar_juego, name="retirar_juego"),
    path("juegos/<int:game_id>/eliminar/", views.delete_game, name="eliminar_juego"),
]
