from datetime import date
from decimal import Decimal
import smtplib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.mail import BadHeaderError, EmailMessage, send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from administrador.forms import ContactoForm
from administrador.models import (
    ConsultaSoporte,
    Juego,
    LicenciaCompra,
    MensajeContacto,
    PerfilUsuario,
)
from dios.authz import has_admin_permission, is_admin_especial, is_dios


def _profile(request):
    if not request.user.is_authenticated:
        return None
    try:
        return request.user.perfilusuario
    except PerfilUsuario.DoesNotExist:
        return None


def _is_adult(profile):
    if not profile or not profile.fecha_nacimiento:
        return False
    today = date.today()
    age = today.year - profile.fecha_nacimiento.year - ((today.month, today.day) < (profile.fecha_nacimiento.month, profile.fecha_nacimiento.day))
    return age >= 18


def storefront(request):
    profile = _profile(request)
    games = Juego.objects.filter(estado="publicado").select_related("desarrollador__usuario").order_by("-fecha_subida")
    if not is_dios(request.user) and not _is_adult(profile):
        games = games.filter(etiqueta_mas_18=False)
    categories = list(games.values_list("categoria", flat=True).distinct().order_by("categoria"))
    return render(request, "plataforma/catalogo.html", {
        "juegos": list(games),
        "categorias": categories,
        "perfil": profile,
        "es_dios": is_dios(request.user),
    })


def detalle_juego(request, game_id):
    game = get_object_or_404(Juego.objects.select_related("desarrollador__usuario"), pk=game_id, estado="publicado")
    profile = _profile(request)
    if game.etiqueta_mas_18 and not (is_dios(request.user) or _is_adult(profile)):
        messages.warning(request, "Este título está restringido a cuentas mayores de 18 años.")
        return redirect("administrador:catalogo")
    download_available = bool(
        game.archivo_exe
        and game.archivo_exe.storage.exists(game.archivo_exe.name)
    )
    return render(
        request,
        "plataforma/detalle.html",
        {"game": game, "perfil": profile, "download_available": download_available},
    )


def _can_admin(user):
    return is_dios(user) or is_admin_especial(user)


@login_required
def admin_panel(request):
    if not _can_admin(request.user):
        return HttpResponseForbidden("No tenés permisos para acceder al panel de administración.")

    profiles = list(PerfilUsuario.objects.select_related("usuario").filter(rol__in=["jugador", "desarrollador"]).order_by("usuario__username"))
    rows = []
    for profile in profiles:
        role = profile.rol
        rows.append({
            "usuario": profile.usuario,
            "usuario_id": profile.usuario_id,
            "rol": profile.rol,
            "get_rol_display": profile.get_rol_display(),
            "baneado": profile.baneado,
            "strikes": profile.strikes,
            "can_strike": is_dios(request.user) or has_admin_permission(request.user, "strike_desarrollador" if role == "desarrollador" else "strike_usuario"),
            "can_ban": is_dios(request.user) or has_admin_permission(request.user, "ban_desarrollador" if role == "desarrollador" else "ban_usuario"),
            "can_delete": is_dios(request.user) or has_admin_permission(request.user, "eliminar_desarrollador" if role == "desarrollador" else "eliminar_usuario"),
        })

    games = list(Juego.objects.select_related("desarrollador__usuario").all().order_by("-fecha_subida"))
    revenue = LicenciaCompra.objects.filter(origen="compra").aggregate(total=Sum("monto_pagado"))["total"] or Decimal("0.00")
    metrics = {
        "Juegos publicados": Juego.objects.filter(estado="publicado").count(),
        "Cuentas": User.objects.filter(is_superuser=False).count(),
        "Desarrolladores": PerfilUsuario.objects.filter(rol="desarrollador").count(),
        "Ingresos brutos": f"US$ {revenue:.2f}",
    }
    return render(request, "plataforma/admin.html", {
        "users": rows,
        "games": games,
        "metrics": metrics,
        "can_delete_games": is_dios(request.user) or has_admin_permission(request.user, "eliminar_juegos"),
    })


@login_required
@require_POST
def aprobar_juego(request, game_id):
    if not _can_admin(request.user):
        return HttpResponseForbidden("Solo un administrador puede revisar envíos.")
    game = get_object_or_404(Juego, pk=game_id)
    if game.estado != "cuarentena":
        messages.info(request, "El juego ya no está en revisión.")
    else:
        game.estado = "publicado"
        game.save(update_fields=["estado"])
        messages.success(request, f'"{game.titulo}" fue aprobado y publicado.')
    return redirect("administrador:panel")


@login_required
@require_POST
def retirar_juego(request, game_id):
    if not (is_dios(request.user) or has_admin_permission(request.user, "eliminar_juegos")):
        return HttpResponseForbidden("No tenés permiso para retirar juegos del mercado.")
    game = get_object_or_404(Juego, pk=game_id)
    game.estado = "baneado"
    game.save(update_fields=["estado"])
    messages.warning(request, f'"{game.titulo}" fue retirado del mercado.')
    return redirect("administrador:panel")


@login_required(login_url="clientes:auth")
def soporte(request):
    if request.method == "POST":
        if request.POST.get("website", "").strip():
            messages.error(request, "No se pudo enviar el mensaje.")
            return redirect("administrador:contacto")
        form = ContactoForm(request.POST)
        if form.is_valid():
            category = form.cleaned_data["category"] or "Contacto general"
            reference = form.cleaned_data["reference"]
            subject = form.cleaned_data["subject"]
            with transaction.atomic():
                contact_message = form.save()
                ConsultaSoporte.objects.create(
                    usuario=request.user if request.user.is_authenticated else None,
                    remitente=contact_message.email,
                    categoria=category,
                    referencia=reference,
                    asunto=subject,
                    mensaje=contact_message.mensaje,
                )

            support_recipient = settings.ARG_GAMES_SUPPORT_EMAIL.strip()
            notification_sent = False
            if support_recipient:
                html_message = render_to_string(
                    "plataforma/email-template.html",
                    {
                        "contacto": contact_message,
                        "asunto": subject,
                        "categoria": category,
                        "referencia": reference,
                    },
                )
                notification = EmailMessage(
                    subject="Nueva consulta de contacto | ARG Games",
                    body=html_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[support_recipient],
                    reply_to=[contact_message.email],
                )
                notification.content_subtype = "html"
                try:
                    notification_sent = notification.send(fail_silently=False) > 0
                except (BadHeaderError, OSError, smtplib.SMTPException):
                    notification_sent = False

            send_mail(
                subject="Recibimos tu mensaje | ARG Games",
                message=(
                    f"Hola {contact_message.nombre},\n\n"
                    "Recibimos tu consulta y el equipo de ARG Games la revisará pronto.\n"
                    "Gracias por comunicarte con nosotros."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[contact_message.email],
                fail_silently=True,
            )
            messages.success(
                request,
                "Tu mensaje fue recibido. Gracias por comunicarte con ARG Games.",
            )
            if not notification_sent:
                messages.warning(
                    request,
                    "Guardamos tu mensaje, pero el aviso interno por correo no está disponible en este momento.",
                )
            return redirect("administrador:gracias")
    else:
        form = ContactoForm()
    return render(request, "plataforma/soporte.html", {"form": form})


def gracias(request):
    return render(request, "plataforma/gracias.html")


def politica_privacidad(request):
    return render(request, "plataforma/politica_privacidad.html")


def terminos_condiciones(request):
    return render(request, "plataforma/terminos_condiciones.html")


@login_required(login_url="clientes:auth")
def listar_mensajes(request):
    if not request.user.is_staff:
        return HttpResponseForbidden("Solo el personal autorizado puede ver los mensajes de contacto.")
    paginator = Paginator(MensajeContacto.objects.order_by("-fecha_envio", "-pk"), 5)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "plataforma/listar_mensajes.html",
        {"page_obj": page_obj},
    )
