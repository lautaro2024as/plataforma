from django.urls import path

from . import views

app_name = "clientes"

urlpatterns = [
    path("autenticacion/", views.autenticacion, name="auth"),
    path("login/", views.login_view, name="login"),
    path("registro/usuario/", views.register_user, name="registro_usuario"),
    path("registro/desarrollador/", views.register_developer, name="registro_desarrollador"),
    path("logout/", views.logout_view, name="logout"),
    path("perfil/", views.perfil, name="perfil"),
    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/<int:pedido_id>/", views.pedido_detalle, name="pedido_detalle"),
    path("carrito/", views.carrito, name="carrito"),
    path("biblioteca/", views.biblioteca, name="biblioteca"),
    path("carrito/agregar/<int:game_id>/", views.carrito_agregar, name="carrito_agregar"),
    path("carrito/eliminar/<int:index>/", views.carrito_eliminar, name="carrito_eliminar"),
    path("carrito/checkout/", views.checkout, name="checkout"),
    path("mercadopago/retorno/", views.mercadopago_return, name="mercadopago_return"),
    path("mercadopago/webhook/", views.mercadopago_webhook, name="mercadopago_webhook"),
    path("biblioteca/clave/<int:game_id>/", views.generar_clave, name="generar_clave"),
    path("biblioteca/descargar/<int:game_id>/", views.descargar_juego, name="descargar_juego"),
]
