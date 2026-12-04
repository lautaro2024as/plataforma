from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from administrador.models import ConsultaSoporte, Juego, LicenciaCompra, PerfilUsuario
from .authz import dios_required
from .models import AdministradorEspecial, DiosCuenta

PERMISSION_FIELDS = (
    ("puede_strike_usuario", "Strikes a usuarios"),
    ("puede_ban_usuario", "Bloquear usuarios"),
    ("puede_eliminar_usuario", "Eliminar usuarios"),
    ("puede_strike_desarrollador", "Strikes a desarrolladores"),
    ("puede_ban_desarrollador", "Bloquear desarrolladores"),
    ("puede_eliminar_desarrollador", "Eliminar desarrolladores"),
    ("puede_eliminar_juegos", "Retirar juegos"),
    ("puede_generar_claves", "Generar claves"),
)


@dios_required
def dashboard(request):
    admins = list(AdministradorEspecial.objects.select_related("usuario", "creado_por").all().order_by("usuario__username"))
    admin_rows = []
    for admin in admins:
        admin_rows.append({
            "admin": admin,
            "permissions": [{"field": field, "label": label, "value": getattr(admin, field)} for field, label in PERMISSION_FIELDS],
        })
    users = list(PerfilUsuario.objects.select_related("usuario").filter(rol__in=["jugador", "desarrollador"]).order_by("usuario__username"))
    games = list(Juego.objects.select_related("desarrollador__usuario").all().order_by("-fecha_subida"))
    revenue = LicenciaCompra.objects.filter(origen="compra").aggregate(total=Sum("monto_pagado"))["total"] or Decimal("0.00")
    return render(request, "dios/dashboard.html", {
        "dios_cuenta": DiosCuenta.objects.filter(usuario=request.user).first(),
        "admins_rows": admin_rows,
        "admins": admins,
        "usuarios": users,
        "juegos": games,
        "revenue": revenue,
        "permission_fields": PERMISSION_FIELDS,
    })


@dios_required
def consultas(request):
    support_requests = ConsultaSoporte.objects.select_related("usuario").all()
    return render(
        request,
        "dios/consultas.html",
        {"consultas": support_requests},
    )


@dios_required
@require_POST
def marcar_consulta_leida(request, consulta_id):
    consulta = get_object_or_404(ConsultaSoporte, pk=consulta_id)
    if not consulta.leida:
        consulta.leida = True
        consulta.save(update_fields=["leida"])
        messages.success(request, f"La consulta #{consulta.pk} quedó marcada como leída.")
    return redirect("dios:consultas")
