from decimal import Decimal
from pathlib import Path
import zipfile

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from administrador.models import Juego, LicenciaCompra, PerfilUsuario
from .forms import PublicarJuegoForm, PrecioJuegoForm


def _dev_profile(user):
    try:
        profile = user.perfilusuario
    except PerfilUsuario.DoesNotExist:
        return None
    return profile if profile.rol == "desarrollador" and not profile.baneado else None


@login_required
def panel(request):
    profile = _dev_profile(request.user)
    if not profile:
        messages.error(request, "El panel está disponible únicamente para cuentas de desarrollador activas.")
        return redirect("administrador:catalogo")
    games = list(Juego.objects.filter(desarrollador=profile).order_by("-fecha_subida"))
    revenue = LicenciaCompra.objects.filter(juego__desarrollador=profile, origen="compra").aggregate(total=Sum("monto_pagado"))["total"] or Decimal("0.00")
    sales_count = LicenciaCompra.objects.filter(juego__desarrollador=profile, origen="compra").count()
    return render(request, "plataforma/desarrollador.html", {
        "games": games,
        "revenue": revenue * Decimal("0.85"),
        "sales_count": sales_count,
    })


@login_required
@require_POST
def publicar_juego(request):
    profile = _dev_profile(request.user)
    if not profile:
        messages.error(request, "Solo una cuenta desarrolladora activa puede publicar juegos.")
        return redirect("administrador:catalogo")
    form = PublicarJuegoForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("desarrollador:panel")
    uploaded = form.cleaned_data.get("archivo_exe")
    if uploaded:
        suffix = Path(uploaded.name).suffix.lower()
        if suffix != ".zip":
            messages.error(request, "La build debe ser un archivo .zip.")
            return redirect("desarrollador:panel")
        if uploaded.size > 600 * 1024 * 1024:
            messages.error(request, "La build supera el máximo de 600 MB.")
            return redirect("desarrollador:panel")
        if not zipfile.is_zipfile(uploaded):
            messages.error(request, "El archivo no parece ser un ZIP válido.")
            return redirect("desarrollador:panel")
        uploaded.seek(0)
    game = form.save(commit=False)
    game.desarrollador = profile
    game.estado = "cuarentena"
    if game.precio_original is None:
        game.precio_original = game.precio
    game.save()
    messages.success(request, f'"{game.titulo}" quedó enviado a revisión. No aparecerá en la tienda hasta ser aprobado.')
    return redirect("desarrollador:panel")


@login_required
@require_POST
def editar_precio(request, game_id):
    profile = _dev_profile(request.user)
    if not profile:
        return redirect("administrador:catalogo")
    game = get_object_or_404(Juego, pk=game_id, desarrollador=profile)
    form = PrecioJuegoForm(request.POST, instance=game)
    if form.is_valid():
        form.save()
        messages.success(request, f'Precio de "{game.titulo}" actualizado.')
    else:
        messages.error(request, "Ingresá un precio válido.")
    return redirect("desarrollador:panel")
