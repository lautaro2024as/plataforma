from django.urls import path

from . import frontend_views, views

app_name = "dios"

urlpatterns = [
    path("", frontend_views.dashboard, name="dashboard"),
    path("consultas/", frontend_views.consultas, name="consultas"),
    path("consultas/<int:consulta_id>/leida/", frontend_views.marcar_consulta_leida, name="marcar_consulta_leida"),
    path("admins/crear/", views.crear_admin, name="crear_admin"),
    path("admins/<int:user_id>/permisos/", views.editar_permisos_admin, name="editar_permisos"),
    path("admins/<int:user_id>/desactivar/", views.desactivar_admin, name="desactivar_admin"),
    path("keys/generar/", views.generar_clave, name="generar_clave"),
]
