import hashlib
import hmac
import json
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.urls import reverse


API_BASE_URL = "https://api.mercadopago.com"


class MercadoPagoError(Exception):
    """Raised when Mercado Pago cannot safely process a request."""


def _request(method, path, payload=None):
    access_token = settings.MERCADOPAGO_ACCESS_TOKEN
    if not access_token:
        raise MercadoPagoError("Mercado Pago no está configurado.")

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{API_BASE_URL}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read()
    except HTTPError as exc:
        try:
            error_data = json.loads(exc.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            error_data = {}
        if not isinstance(error_data, dict):
            error_data = {}
        detail = error_data.get("message") or error_data.get("error")
        message = f"Mercado Pago rechazó la operación (HTTP {exc.code})."
        if detail:
            message = f"{message} {detail}"
        raise MercadoPagoError(message) from exc
    except (TimeoutError, URLError, OSError) as exc:
        raise MercadoPagoError(
            "No se pudo conectar con Mercado Pago. El carrito sigue intacto."
        ) from exc

    try:
        result = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MercadoPagoError("Mercado Pago devolvió una respuesta inválida.") from exc
    if not isinstance(result, dict):
        raise MercadoPagoError("Mercado Pago devolvió una respuesta inválida.")
    return result


def _public_base_url():
    base_url = settings.MERCADOPAGO_PUBLIC_BASE_URL.rstrip("/")
    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1", "testserver"}
        or parsed.path not in ("", "/")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise MercadoPagoError(
            "Configurá MERCADOPAGO_PUBLIC_BASE_URL con un dominio público HTTPS "
            "antes de habilitar los pagos."
        )
    return f"https://{parsed.netloc}"


def create_preference(order):
    if not settings.MERCADOPAGO_WEBHOOK_SECRET:
        raise MercadoPagoError(
            "Configurá MERCADOPAGO_WEBHOOK_SECRET antes de habilitar los pagos."
        )
    currency_id = settings.MERCADOPAGO_CURRENCY_ID.upper()
    if currency_id != "USD":
        raise MercadoPagoError(
            "El catálogo está expresado en USD. No se puede cobrar en otra moneda "
            "sin una conversión de precios aprobada."
        )

    items = []
    for detail in order.detalles.select_related("juego").all():
        if detail.precio_unitario <= Decimal("0.00"):
            raise MercadoPagoError("Mercado Pago no admite un pedido con precio cero.")
        items.append({
            "id": str(detail.juego_id),
            "title": f"{detail.juego.titulo} ({detail.edicion})",
            "quantity": detail.cantidad,
            "unit_price": float(detail.precio_unitario),
            "currency_id": currency_id,
        })
    if not items:
        raise MercadoPagoError("No hay artículos para enviar a Mercado Pago.")

    base_url = _public_base_url()
    return_url = (
        f"{base_url}{reverse('clientes:mercadopago_return')}?"
        f"{urlencode({'order_id': order.pk})}"
    )
    payload = {
        "items": items,
        "external_reference": str(order.pk),
        "back_urls": {
            "success": return_url,
            "pending": return_url,
            "failure": return_url,
        },
        "auto_return": "approved",
        "notification_url": (
            f"{base_url}{reverse('clientes:mercadopago_webhook')}"
        ),
    }
    email = order.usuario.usuario.email
    if email:
        payload["payer"] = {"email": email}

    preference = _request("POST", "/checkout/preferences", payload)
    preference_id = preference.get("id")
    access_token = settings.MERCADOPAGO_ACCESS_TOKEN
    payment_url = (
        preference.get("sandbox_init_point")
        if access_token.startswith("TEST-")
        else preference.get("init_point")
    )
    if not preference_id or not payment_url:
        raise MercadoPagoError(
            "Mercado Pago no devolvió una preferencia de pago utilizable."
        )
    return {"id": str(preference_id), "init_point": payment_url}


def get_payment(payment_id):
    payment_id = str(payment_id)
    if not payment_id.isdigit():
        raise MercadoPagoError("Mercado Pago devolvió un identificador de pago inválido.")
    return _request("GET", f"/v1/payments/{payment_id}")


def verify_webhook_signature(signature, request_id, data_id):
    secret = settings.MERCADOPAGO_WEBHOOK_SECRET
    if not secret or not signature or not request_id or not data_id:
        return False

    components = {}
    for component in signature.split(","):
        key, separator, value = component.strip().partition("=")
        if separator:
            components[key] = value
    timestamp = components.get("ts")
    received_signature = components.get("v1")
    if not timestamp or not received_signature:
        return False

    manifest = f"id:{str(data_id).lower()};request-id:{request_id};ts:{timestamp};"
    expected_signature = hmac.new(
        secret.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_signature, received_signature)
