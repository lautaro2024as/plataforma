import json
import logging
import secrets
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from administrador.models import DetallePedido, Juego, LicenciaCompra, Pedido, PerfilUsuario
from dios.authz import get_admin_especial, is_dios
from .forms import PerfilUsuarioForm
from . import mercadopago
from .models import CarritoItem


EDITION_EXTRA = {"Estándar": Decimal("0.00"), "Deluxe": Decimal("12.00"), "Ultimate": Decimal("28.00")}
LEGAL_DOCUMENTS_VERSION = "1.1"
logger = logging.getLogger(__name__)


class CheckoutError(Exception):
    """Error de negocio que debe cancelar por completo el checkout."""


def _profile(user):
    try:
        return user.perfilusuario
    except PerfilUsuario.DoesNotExist:
        return None


def _banned(user):
    profile = _profile(user)
    return bool(profile and profile.baneado)


def _make_key(prefix="ARGGAMES"):
    while True:
        value = prefix + "-" + "-".join(secrets.token_hex(2).upper() for _ in range(3))
        if not LicenciaCompra.objects.filter(clave=value).exists():
            return value


def _unique_username(value):
    base = slugify(value)[:130] or "usuario"
    candidate = base
    counter = 2
    while User.objects.filter(username=candidate).exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


def _auth_redirect(tab, next_url=""):
    query = {"tab": tab}
    if next_url:
        query["next"] = next_url
    return redirect(f"{reverse('clientes:auth')}?{urlencode(query)}")


def _legal_acceptance_provided(request):
    if (
        request.POST.get("acepta_terminos") != "on"
        or request.POST.get("acepta_privacidad") != "on"
    ):
        messages.error(
            request,
            "Para crear una cuenta, debés aceptar los Términos y Condiciones y la Política de Privacidad.",
        )
        return False
    return True


def _price(game, edition):
    return game.precio + EDITION_EXTRA.get(edition, Decimal("0.00"))


def _game_has_download(game):
    return bool(
        game.archivo_exe
        and game.archivo_exe.storage.exists(game.archivo_exe.name)
    )


def _cart_quantities(cart_items):
    quantities = {}
    for item in cart_items:
        quantities[item.juego_id] = quantities.get(item.juego_id, 0) + item.cantidad
    return quantities


def _cart_context(profile):
    cart_items = []
    cart_total = Decimal("0.00")
    for item in CarritoItem.objects.filter(perfil=profile).select_related("juego"):
        if item.juego.estado != "publicado":
            continue
        price = _price(item.juego, item.edicion)
        line_total = price * item.cantidad
        cart_items.append({
            "id": item.pk, "index": item.pk, "game": item.juego,
            "edition": item.edicion, "quantity": item.cantidad,
            "price": price, "line_total": line_total,
        })
        cart_total += line_total
    return {"cart_items": cart_items, "cart_total": cart_total}


def autenticacion(request):
    if request.user.is_authenticated:
        if is_dios(request.user):
            return redirect("dios:dashboard")
        return redirect("administrador:catalogo")
    tab = request.GET.get("tab", "login")
    return render(request, "plataforma/auth.html", {
        "tab": tab,
        "developer_registration": tab == "regDev" or request.GET.get("role") == "desarrollador",
        "next_url": request.GET.get("next", ""),
    })


@login_required
def carrito(request):
    profile = _profile(request.user)
    if not profile and not is_dios(request.user):
        messages.error(request, "Tu cuenta no tiene un perfil ARG GAMES.")
        return redirect("clientes:auth")
    context = _cart_context(profile)
    mercadopago_token_present = bool(settings.MERCADOPAGO_ACCESS_TOKEN)
    context.update({
        "mercadopago_configured": bool(
            mercadopago_token_present
            and settings.MERCADOPAGO_WEBHOOK_SECRET
            and settings.MERCADOPAGO_PUBLIC_BASE_URL
        ),
        "mercadopago_token_present": mercadopago_token_present,
        "mercadopago_currency": settings.MERCADOPAGO_CURRENCY_ID,
        "demo_checkout_enabled": (
            settings.ARG_GAMES_DEMO_CHECKOUT_ENABLED
            and not mercadopago_token_present
        ),
        "requires_legal_reacceptance": (
            profile is not None
            and profile.version_legal_aceptada != LEGAL_DOCUMENTS_VERSION
        ),
    })
    return render(request, "plataforma/carrito.html", context)


@login_required
def biblioteca(request):
    profile = _profile(request.user)
    if not profile and not is_dios(request.user):
        messages.error(request, "Tu cuenta no tiene un perfil ARG GAMES.")
        return redirect("clientes:auth")
    licencias = list(
        LicenciaCompra.objects.filter(jugador=profile)
        .select_related("juego")
        .order_by("-fecha_compra")
    )
    for licencia in licencias:
        licencia.download_available = (
            licencia.juego.estado == "publicado"
            and _game_has_download(licencia.juego)
        )
    return render(request, "plataforma/biblioteca.html", {"licencias": licencias, "perfil": profile})


@require_POST
def login_view(request):
    email = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    next_url = request.POST.get("next", "").strip()
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        messages.error(request, "Correo o contraseña incorrectos.")
        return _auth_redirect("login", next_url)
    if _banned(user):
        messages.error(request, "Tu cuenta está baneada y no puede iniciar sesión.")
        return _auth_redirect("login", next_url)
    authenticated = authenticate(request, username=user.username, password=password)
    if authenticated is None:
        messages.error(request, "Correo o contraseña incorrectos.")
        return _auth_redirect("login", next_url)
    login(request, authenticated)
    request.session.set_expiry(60 * 60 * 24 * 14 if request.POST.get("remember_me") else 0)
    messages.success(request, f"Bienvenido a ARG GAMES, {authenticated.username}.")
    if is_dios(authenticated):
        return redirect("dios:dashboard")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect("administrador:catalogo")


@require_POST
def register_user(request):
    if request.POST.get("account_type") == "desarrollador":
        messages.error(request, "Usá el formulario de registro para desarrolladores.")
        return _auth_redirect("regDev")
    if not _legal_acceptance_provided(request):
        return _auth_redirect("regUser")
    name = request.POST.get("name", "").strip()
    email = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    birth = request.POST.get("fecha_nacimiento", "").strip()
    if not name or not email or not password:
        messages.error(request, "Completá nombre, correo y contraseña.")
        return _auth_redirect("regUser")
    if User.objects.filter(email__iexact=email).exists():
        messages.error(request, "Ese correo ya está registrado.")
        return _auth_redirect("regUser")
    birth_date = None
    if birth:
        try:
            birth_date = date.fromisoformat(birth)
            if birth_date > date.today():
                raise ValueError
        except ValueError:
            messages.error(request, "La fecha de nacimiento no es válida.")
            return _auth_redirect("regUser")
    candidate = User(username=_unique_username(name), email=email)
    try:
        validate_password(password, user=candidate)
    except ValidationError as exc:
        for error in exc.messages:
            messages.error(request, error)
        return _auth_redirect("regUser")
    with transaction.atomic():
        user = User.objects.create_user(username=candidate.username, email=email, password=password)
        PerfilUsuario.objects.create(
            usuario=user,
            rol="jugador",
            fecha_nacimiento=birth_date,
            fecha_aceptacion_legal=timezone.now(),
            version_legal_aceptada=LEGAL_DOCUMENTS_VERSION,
        )
    login(request, user)
    messages.success(request, f"Cuenta creada. Bienvenido, {user.username}.")
    return redirect("administrador:catalogo")


@require_POST
def register_developer(request):
    if not _legal_acceptance_provided(request):
        return _auth_redirect("regDev")
    studio = request.POST.get("studio", "").strip()
    email = request.POST.get("email", "").strip().lower()
    tax_id = request.POST.get("tax_id", "").strip()
    password = request.POST.get("password", "")
    if not studio or not email or not password:
        messages.error(request, "Completá estudio, correo y contraseña.")
        return _auth_redirect("regDev")
    if User.objects.filter(email__iexact=email).exists():
        messages.error(request, "Ese correo ya está registrado.")
        return _auth_redirect("regDev")
    candidate = User(username=_unique_username(studio), email=email)
    try:
        validate_password(password, user=candidate)
    except ValidationError as exc:
        for error in exc.messages:
            messages.error(request, error)
        return _auth_redirect("regDev")
    birth = request.POST.get("fecha_nacimiento", "").strip()
    if not birth:
        messages.error(request, "Indicá tu fecha de nacimiento.")
        return _auth_redirect("regDev")
    try:
        birth_date = date.fromisoformat(birth)
        if birth_date > date.today():
            raise ValueError
    except ValueError:
        messages.error(request, "La fecha de nacimiento no es válida.")
        return _auth_redirect("regDev")

    with transaction.atomic():
        user = User.objects.create_user(username=candidate.username, email=email, password=password)
        PerfilUsuario.objects.create(
            usuario=user,
            rol="desarrollador",
            nombre_estudio=studio,
            tax_id=tax_id,
            fecha_nacimiento=birth_date,
            fecha_aceptacion_legal=timezone.now(),
            version_legal_aceptada=LEGAL_DOCUMENTS_VERSION,
        )
    login(request, user)
    messages.success(request, f'Estudio "{studio}" registrado como desarrollador.')
    return redirect("administrador:catalogo")


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "Sesión cerrada correctamente.")
    return redirect("administrador:catalogo")


@login_required
@require_POST
def carrito_agregar(request, game_id):
    profile = _profile(request.user)
    if not profile or _banned(request.user):
        messages.error(request, "Tu cuenta no puede usar el carrito.")
        return redirect("clientes:auth")
    game = get_object_or_404(Juego, pk=game_id, estado="publicado")
    if not _game_has_download(game):
        messages.error(request, "Este juego todavía no tiene un archivo descargable.")
        return redirect("administrador:detalle", game_id=game.pk)
    edition = request.POST.get("edition", "Estándar")
    if edition not in EDITION_EXTRA:
        edition = "Estándar"
    item = CarritoItem.objects.filter(perfil=profile, juego=game, edicion=edition).first()
    desired_quantity = (item.cantidad if item else 0) + 1
    if desired_quantity > game.stock:
        messages.error(request, "No hay stock suficiente para agregar otra unidad.")
    elif item:
        item.cantidad = desired_quantity
        item.save(update_fields=["cantidad"])
        messages.success(request, f'"{game.titulo} ({edition})" se agregó al carrito.')
    else:
        CarritoItem.objects.create(perfil=profile, juego=game, edicion=edition, cantidad=1)
        messages.success(request, f'"{game.titulo} ({edition})" se agregó al carrito.')
    return redirect("clientes:carrito")


@login_required
@require_POST
def carrito_eliminar(request, index):
    profile = _profile(request.user)
    if not profile:
        return redirect("clientes:auth")
    item = get_object_or_404(CarritoItem, pk=index, perfil=profile)
    item.delete()
    messages.info(request, "Producto eliminado del carrito.")
    return redirect("clientes:carrito")


def _create_mercadopago_order(profile):
    with transaction.atomic():
        cart_items = list(
            CarritoItem.objects.select_for_update().filter(perfil=profile)
            .select_related("juego").order_by("juego_id", "pk")
        )
        if not cart_items:
            raise CheckoutError("Tu carrito está vacío.")
        game_ids = sorted({item.juego_id for item in cart_items})
        locked_games = {
            game.pk: game
            for game in Juego.objects.select_for_update()
            .filter(pk__in=game_ids, estado="publicado").order_by("pk")
        }
        if len(locked_games) != len(game_ids):
            raise CheckoutError("Uno de los juegos ya no está publicado. No se creó el pedido.")
        for game_id, quantity in _cart_quantities(cart_items).items():
            if quantity < 1 or locked_games[game_id].stock < quantity:
                raise CheckoutError(
                    f"Stock insuficiente para {locked_games[game_id].titulo}. "
                    "No se creó el pedido."
                )
        for item in cart_items:
            game = locked_games[item.juego_id]
            if not _game_has_download(game):
                raise CheckoutError(
                    f"{game.titulo} todavía no tiene una build descargable. "
                    "No se creó el pedido."
                )

        order = Pedido.objects.create(
            usuario=profile,
            estado="pendiente",
            total=Decimal("0.00"),
            currency_id=settings.MERCADOPAGO_CURRENCY_ID,
        )
        total = Decimal("0.00")
        for item in cart_items:
            game = locked_games[item.juego_id]
            unit_price = _price(game, item.edicion)
            DetallePedido.objects.create(
                pedido=order,
                juego=game,
                cantidad=item.cantidad,
                precio_unitario=unit_price,
                edicion=item.edicion,
            )
            total += unit_price * item.cantidad
        if total <= Decimal("0.00"):
            raise CheckoutError("El total debe ser mayor que cero para pagar con Mercado Pago.")
        order.total = total
        order.save(update_fields=["total"])

    try:
        preference = mercadopago.create_preference(order)
    except mercadopago.MercadoPagoError:
        Pedido.objects.filter(pk=order.pk).update(
            estado="cancelado",
            mercadopago_payment_status="preference_error",
        )
        raise

    order.mercadopago_preference_id = preference["id"]
    order.mercadopago_payment_status = "pending"
    order.save(update_fields=["mercadopago_preference_id", "mercadopago_payment_status"])
    return redirect(preference["init_point"])


def _validated_payment(order, payment):
    payment_id = str(payment.get("id", ""))
    if not payment_id.isdigit():
        raise mercadopago.MercadoPagoError("Mercado Pago devolvió un identificador inválido.")
    if payment.get("external_reference") != str(order.pk):
        raise mercadopago.MercadoPagoError("El pago no corresponde a este pedido.")
    if (
        not order.mercadopago_preference_id
        or payment.get("preference_id") != order.mercadopago_preference_id
    ):
        raise mercadopago.MercadoPagoError("La preferencia de pago no coincide con el pedido.")
    try:
        transaction_amount = Decimal(str(payment.get("transaction_amount")))
    except (InvalidOperation, TypeError):
        raise mercadopago.MercadoPagoError("Mercado Pago devolvió un importe inválido.")
    if transaction_amount != order.total:
        raise mercadopago.MercadoPagoError("El importe pagado no coincide con el pedido.")
    if payment.get("currency_id") != order.currency_id:
        raise mercadopago.MercadoPagoError("La moneda pagada no coincide con el pedido.")
    status = payment.get("status")
    if not status:
        raise mercadopago.MercadoPagoError("Mercado Pago no informó el estado del pago.")
    return payment_id, status


def _process_mercadopago_payment(order, payment):
    with transaction.atomic():
        order = Pedido.objects.select_for_update().get(pk=order.pk)
        payment_id, payment_status = _validated_payment(order, payment)
        if Pedido.objects.exclude(pk=order.pk).filter(
            mercadopago_payment_id=payment_id
        ).exists():
            raise mercadopago.MercadoPagoError(
                "Este pago ya fue asociado a otro pedido."
            )
        if order.estado == "completado":
            if order.mercadopago_payment_id == payment_id:
                return "approved" if payment_status == "approved" else payment_status
            if payment_status == "approved":
                logger.critical(
                    "Mercado Pago reportó un segundo pago aprobado para el pedido %s "
                    "(pago %s); requiere revisión o reembolso.",
                    order.pk,
                    payment_id,
                )
                return "duplicate_approved"

        order.mercadopago_payment_id = payment_id
        order.mercadopago_payment_status = payment_status
        if payment_status != "approved":
            if payment_status in {"rejected", "cancelled"}:
                order.estado = "cancelado"
            order.save(update_fields=[
                "mercadopago_payment_id",
                "mercadopago_payment_status",
                "estado",
            ])
            return payment_status

        details = list(order.detalles.select_related("juego").order_by("juego_id", "pk"))
        game_ids = sorted({detail.juego_id for detail in details})
        games = {
            game.pk: game
            for game in Juego.objects.select_for_update()
            .filter(pk__in=game_ids).order_by("pk")
        }
        required_quantities = {}
        for detail in details:
            required_quantities[detail.juego_id] = (
                required_quantities.get(detail.juego_id, 0) + detail.cantidad
            )

        unavailable = (
            len(games) != len(game_ids)
            or any(
                game_id not in games
                or games[game_id].stock < quantity
                or games[game_id].estado != "publicado"
                or not _game_has_download(games[game_id])
                for game_id, quantity in required_quantities.items()
            )
        )
        if unavailable:
            order.estado = "cancelado"
            order.mercadopago_payment_status = "approved_requires_review"
            order.save(update_fields=[
                "mercadopago_payment_id",
                "mercadopago_payment_status",
                "estado",
            ])
            logger.critical(
                "Pago aprobado por Mercado Pago para el pedido %s sin stock/build "
                "disponible; se requiere revisión y posible reembolso.",
                order.pk,
            )
            return "approved_requires_review"

        for game_id, quantity in required_quantities.items():
            game = games[game_id]
            game.stock -= quantity
            game.save(update_fields=["stock"])
        for detail in details:
            for _ in range(detail.cantidad):
                LicenciaCompra.objects.create(
                    jugador=order.usuario,
                    juego=detail.juego,
                    pedido=order,
                    edicion=detail.edicion,
                    clave=None,
                    origen="compra",
                    monto_pagado=detail.precio_unitario,
                )
            cart_item = CarritoItem.objects.select_for_update().filter(
                perfil=order.usuario,
                juego_id=detail.juego_id,
                edicion=detail.edicion,
            ).first()
            if cart_item:
                if cart_item.cantidad <= detail.cantidad:
                    cart_item.delete()
                else:
                    cart_item.cantidad -= detail.cantidad
                    cart_item.save(update_fields=["cantidad"])

        order.estado = "completado"
        order.save(update_fields=[
            "mercadopago_payment_id",
            "mercadopago_payment_status",
            "estado",
        ])
        return "approved"


@login_required
@require_POST
def checkout(request):
    profile = _profile(request.user)
    if _banned(request.user) or not profile or profile.rol not in ("jugador", "desarrollador"):
        messages.error(request, "Esta cuenta no puede realizar compras.")
        return redirect("administrador:catalogo")
    if profile.version_legal_aceptada != LEGAL_DOCUMENTS_VERSION:
        if not _legal_acceptance_provided(request):
            return redirect("clientes:carrito")
        profile.fecha_aceptacion_legal = timezone.now()
        profile.version_legal_aceptada = LEGAL_DOCUMENTS_VERSION
        profile.save(update_fields=["fecha_aceptacion_legal", "version_legal_aceptada"])

    if settings.MERCADOPAGO_ACCESS_TOKEN:
        try:
            return _create_mercadopago_order(profile)
        except (CheckoutError, mercadopago.MercadoPagoError) as exc:
            messages.error(request, str(exc))
            return redirect("clientes:carrito")
        except IntegrityError:
            messages.error(
                request,
                "No se pudo crear el pedido por un conflicto de datos. El carrito se conservó.",
            )
            return redirect("clientes:carrito")

    # El checkout de demostración no realiza cobros y solo se habilita mediante
    # ARG_GAMES_DEMO_CHECKOUT_ENABLED.
    if not settings.ARG_GAMES_DEMO_CHECKOUT_ENABLED:
        messages.error(
            request,
            "Mercado Pago no está configurado. No se procesó ningún pago ni pedido.",
        )
        return redirect("clientes:carrito")
    try:
        with transaction.atomic():
            cart_items = list(
                CarritoItem.objects.select_for_update().filter(perfil=profile)
                .select_related("juego").order_by("juego_id", "pk")
            )
            if not cart_items:
                raise CheckoutError("Tu carrito está vacío.")
            game_ids = sorted({item.juego_id for item in cart_items})
            locked_games = {
                game.pk: game
                for game in Juego.objects.select_for_update()
                .filter(pk__in=game_ids, estado="publicado").order_by("pk")
            }
            if len(locked_games) != len(game_ids):
                raise CheckoutError("Uno de los juegos ya no está publicado. No se realizó ninguna compra.")
            for game_id, quantity in _cart_quantities(cart_items).items():
                game = locked_games[game_id]
                if quantity < 1 or game.stock < quantity:
                    raise CheckoutError(f"Stock insuficiente para {game.titulo}. No se realizó ninguna compra.")
            for item in cart_items:
                game = locked_games[item.juego_id]
                if not _game_has_download(game):
                    raise CheckoutError(
                        f"{game.titulo} todavía no tiene una build descargable. "
                        "No se realizó ninguna compra."
                    )
            order = Pedido.objects.create(usuario=profile, estado="pendiente", total=Decimal("0.00"))
            total = Decimal("0.00")
            for item in cart_items:
                game = locked_games[item.juego_id]
                unit_price = _price(game, item.edicion)
                DetallePedido.objects.create(
                    pedido=order, juego=game, cantidad=item.cantidad,
                    precio_unitario=unit_price, edicion=item.edicion,
                )
                game.stock -= item.cantidad
                game.save(update_fields=["stock"])
                for _ in range(item.cantidad):
                    LicenciaCompra.objects.create(
                        jugador=profile, juego=game, pedido=order, edicion=item.edicion,
                        clave=None, origen="compra", monto_pagado=unit_price,
                    )
                total += unit_price * item.cantidad
            order.total = total
            order.estado = "completado"
            order.save(update_fields=["total", "estado"])
            CarritoItem.objects.filter(pk__in=[item.pk for item in cart_items]).delete()
    except CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect("clientes:carrito")
    except IntegrityError:
        messages.error(request, "No se pudo completar la compra por un conflicto de datos. El carrito se conservó.")
        return redirect("clientes:carrito")
    messages.success(request, f"Pedido #{order.pk} completado. Total: US$ {order.total}.")
    return redirect("clientes:pedido_detalle", pedido_id=order.pk)


@login_required
def mercadopago_return(request):
    profile = _profile(request.user)
    if not profile:
        messages.error(request, "Tu cuenta no tiene un perfil ARG GAMES.")
        return redirect("clientes:auth")
    order_id = request.GET.get("order_id", "")
    if not order_id.isdigit():
        raise Http404("Pedido no encontrado.")
    order = get_object_or_404(Pedido, pk=int(order_id), usuario=profile)
    payment_id = request.GET.get("payment_id") or request.GET.get("collection_id")
    if not payment_id or not payment_id.isdigit():
        messages.info(
            request,
            "Mercado Pago no informó un pago aprobado. El pedido sigue pendiente de verificación.",
        )
        return redirect("clientes:pedido_detalle", pedido_id=order.pk)
    try:
        payment = mercadopago.get_payment(payment_id)
        result = _process_mercadopago_payment(order, payment)
    except mercadopago.MercadoPagoError as exc:
        messages.error(request, str(exc))
        return redirect("clientes:pedido_detalle", pedido_id=order.pk)

    if result == "approved":
        messages.success(request, f"Pago confirmado. Pedido #{order.pk} completado.")
    elif result == "approved_requires_review":
        messages.error(
            request,
            "El pago fue aprobado, pero el juego ya no está disponible. "
            "Contactá soporte para resolverlo o solicitar un reembolso.",
        )
    elif result == "duplicate_approved":
        messages.error(
            request,
            "Se detectó un pago aprobado adicional. Contactá soporte para revisar el cobro.",
        )
    elif result in {"rejected", "cancelled"}:
        messages.error(request, "El pago no fue aprobado. Podés volver a intentarlo desde el carrito.")
    else:
        messages.info(request, f"El pago todavía está {result}. El pedido sigue pendiente.")
    return redirect("clientes:pedido_detalle", pedido_id=order.pk)


@csrf_exempt
@require_POST
def mercadopago_webhook(request):
    if not settings.MERCADOPAGO_WEBHOOK_SECRET:
        return JsonResponse({"error": "Webhook secret no configurado."}, status=503)
    try:
        notification = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Notificación inválida."}, status=400)
    if not isinstance(notification, dict):
        return JsonResponse({"error": "Notificación inválida."}, status=400)

    notification_type = (
        request.GET.get("type")
        or request.GET.get("topic")
        or notification.get("type")
    )
    if notification_type != "payment":
        return JsonResponse({"received": True})

    notification_data = notification.get("data")
    notification_data = notification_data if isinstance(notification_data, dict) else {}
    payment_id = request.GET.get("data.id") or notification_data.get("id")
    request_id = request.headers.get("x-request-id", "")
    if not payment_id or not mercadopago.verify_webhook_signature(
        request.headers.get("x-signature", ""),
        request_id,
        payment_id,
    ):
        return JsonResponse({"error": "Firma de notificación inválida."}, status=401)

    try:
        payment = mercadopago.get_payment(payment_id)
    except mercadopago.MercadoPagoError:
        logger.exception("No se pudo consultar en Mercado Pago el pago %s.", payment_id)
        return JsonResponse({"error": "No se pudo consultar el pago."}, status=503)

    external_reference = str(payment.get("external_reference", ""))
    if not external_reference.isdigit():
        logger.warning("Pago de Mercado Pago sin referencia local válida: %s.", payment_id)
        return JsonResponse({"received": True})
    order = Pedido.objects.filter(pk=int(external_reference)).first()
    if not order:
        logger.warning(
            "Mercado Pago notificó un pago sin pedido local: %s (referencia %s).",
            payment_id,
            external_reference,
        )
        return JsonResponse({"received": True})
    try:
        _process_mercadopago_payment(order, payment)
    except mercadopago.MercadoPagoError as exc:
        logger.warning(
            "No se pudo validar el pago %s para el pedido %s: %s",
            payment_id,
            order.pk,
            exc,
        )
    return JsonResponse({"received": True})


@login_required
def perfil(request):
    profile = _profile(request.user)
    god_account = is_dios(request.user)
    admin_account = get_admin_especial(request.user)
    if not profile and not god_account and not admin_account:
        messages.error(request, "Tu cuenta no tiene un perfil ARG GAMES.")
        return redirect("clientes:auth")
    if request.method == "POST" and not profile:
        return HttpResponseForbidden("Esta cuenta no tiene un perfil personal editable.")

    form = None
    if request.method == "POST":
        form = PerfilUsuarioForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Perfil actualizado correctamente.")
            return redirect("clientes:perfil")
    else:
        if profile:
            form = PerfilUsuarioForm(instance=profile)

    if god_account:
        role_label = "Dios"
    elif admin_account or (profile and profile.rol == "administrador"):
        role_label = "Administrador"
    elif profile and profile.rol == "desarrollador":
        role_label = "Desarrollador"
    else:
        role_label = "Jugador"

    licenses = (
        LicenciaCompra.objects.filter(jugador=profile).select_related("juego")
        if profile
        else LicenciaCompra.objects.none()
    )
    developer_games = (
        Juego.objects.filter(desarrollador=profile).order_by("-fecha_subida")
        if profile and profile.rol == "desarrollador"
        else Juego.objects.none()
    )
    permission_count = (
        sum(
            bool(getattr(admin_account, field))
            for field in (
                "puede_strike_usuario",
                "puede_ban_usuario",
                "puede_eliminar_usuario",
                "puede_strike_desarrollador",
                "puede_ban_desarrollador",
                "puede_eliminar_desarrollador",
                "puede_eliminar_juegos",
                "puede_generar_claves",
            )
        )
        if admin_account
        else 0
    )
    return render(
        request,
        "plataforma/perfil.html",
        {
            "form": form,
            "perfil": profile,
            "role_label": role_label,
            "profile_initial": request.user.username[:1].upper(),
            "member_since": request.user.date_joined,
            "library_count": licenses.count(),
            "developer_games": developer_games,
            "developer_games_count": developer_games.count(),
            "published_games_count": developer_games.filter(estado="publicado").count(),
            "permission_count": permission_count,
            "admin_account": admin_account,
        },
    )


@login_required
def pedidos(request):
    profile = _profile(request.user)
    if not profile and not is_dios(request.user):
        return redirect("clientes:auth")
    order_list = Pedido.objects.filter(usuario=profile).prefetch_related("detalles__juego")
    return render(request, "plataforma/pedidos.html", {"pedidos": order_list})


@login_required
def pedido_detalle(request, pedido_id):
    profile = _profile(request.user)
    if not profile:
        return redirect("clientes:auth")
    pedido = get_object_or_404(
        Pedido.objects.prefetch_related("detalles__juego", "licencias"),
        pk=pedido_id, usuario=profile,
    )
    return render(request, "plataforma/pedido_detalle.html", {"pedido": pedido})


@login_required
def descargar_juego(request, game_id):
    licencia = get_object_or_404(
        LicenciaCompra.objects.select_related("juego"),
        jugador__usuario=request.user,
        juego_id=game_id,
    )
    game = licencia.juego
    if game.estado != "publicado" or not _game_has_download(game):
        raise Http404("El archivo descargable no está disponible.")

    return FileResponse(
        game.archivo_exe.open("rb"),
        as_attachment=True,
        filename=Path(game.archivo_exe.name).name,
        content_type="application/zip",
    )


@login_required
@require_POST
def generar_clave(request, game_id):
    game = get_object_or_404(Juego, pk=game_id, estado="publicado")
    profile = _profile(request.user)
    if not profile:
        messages.error(request, "Tu cuenta no tiene un perfil ARG GAMES.")
        return redirect("administrador:catalogo")
    edition = request.POST.get("edition", "Estándar")
    if edition not in EDITION_EXTRA:
        edition = "Estándar"
    is_owner = profile.rol == "desarrollador" and game.desarrollador_id == profile.id
    if not (is_dios(request.user) or is_owner):
        messages.error(request, "Solo podés generar claves gratis para tus propios juegos.")
        return redirect("administrador:catalogo")
    LicenciaCompra.objects.create(
        jugador=profile, juego=game, edicion=edition,
        clave=_make_key("GOD" if is_dios(request.user) else "DEV"),
        origen="admin" if is_dios(request.user) else "desarrollador",
        monto_pagado=Decimal("0.00"),
    )
    messages.success(request, f'Clave gratis de "{game.titulo}" ({edition}) generada.')
    return redirect("clientes:biblioteca")
