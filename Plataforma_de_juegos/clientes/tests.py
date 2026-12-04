import hashlib
import hmac
import io
import json
import tempfile
import zipfile
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.contrib.staticfiles.finders import find
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from administrador.models import DetallePedido, Juego, LicenciaCompra, Pedido, PerfilUsuario
from dios.models import AdministradorEspecial
from . import mercadopago
from .models import CarritoItem


class ClienteWorkflowTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls._media_directory = tempfile.TemporaryDirectory()
        cls._media_settings = override_settings(MEDIA_ROOT=cls._media_directory.name)
        cls._media_settings.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        try:
            super().tearDownClass()
        finally:
            cls._media_settings.disable()
            cls._media_directory.cleanup()

    @staticmethod
    def _zip_archive():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("README.txt", "download test build")
        return buffer.getvalue()

    @classmethod
    def setUpTestData(cls):
        cls.dev_user = User.objects.create_user(
            username="studio", email="studio@example.test", password="StrongTestPass!782"
        )
        cls.dev_profile = PerfilUsuario.objects.create(usuario=cls.dev_user, rol="desarrollador")
        cls.player_user = User.objects.create_user(
            username="player", email="player@example.test", password="StrongTestPass!782"
        )
        cls.player_profile = PerfilUsuario.objects.create(
            usuario=cls.player_user, rol="jugador", telefono="111222333",
            direccion="Calle 123", ciudad="Morón",
            fecha_aceptacion_legal=timezone.now(), version_legal_aceptada="1.1",
        )
        cls.game = Juego.objects.create(
            titulo="Juego de prueba", precio=Decimal("10.00"), stock=5,
            estado="publicado", desarrollador=cls.dev_profile,
        )
        cls.test_archive = cls._zip_archive()
        cls.game.archivo_exe.save(
            "test-build.zip",
            ContentFile(cls.test_archive),
            save=True,
        )

    def test_registration_creates_user_and_profile(self):
        response = self.client.post(reverse("clientes:registro_usuario"), {
            "name": "New Gamer", "email": "new-gamer@example.test",
            "password": "LongEnoughStrongPass!927", "fecha_nacimiento": "2000-01-01",
            "acepta_terminos": "on", "acepta_privacidad": "on",
        })
        self.assertRedirects(response, reverse("administrador:catalogo"))
        user = User.objects.get(email="new-gamer@example.test")
        self.assertEqual(user.perfilusuario.rol, "jugador")
        self.assertEqual(user.perfilusuario.fecha_nacimiento.isoformat(), "2000-01-01")
        self.assertIsNotNone(user.perfilusuario.fecha_aceptacion_legal)
        self.assertEqual(user.perfilusuario.version_legal_aceptada, "1.1")
        self.assertTrue(user.check_password("LongEnoughStrongPass!927"))

    def test_registration_requires_both_legal_acceptances(self):
        user_response = self.client.post(reverse("clientes:registro_usuario"), {
            "name": "No Consent Gamer", "email": "no-consent@example.test",
            "password": "LongEnoughStrongPass!927", "fecha_nacimiento": "2000-01-01",
            "acepta_terminos": "on",
        })
        developer_response = self.client.post(reverse("clientes:registro_desarrollador"), {
            "studio": "No Consent Studio", "email": "no-consent-studio@example.test",
            "password": "LongEnoughStrongPass!927", "fecha_nacimiento": "1990-01-01",
            "acepta_privacidad": "on",
        })

        self.assertRedirects(user_response, f'{reverse("clientes:auth")}?tab=regUser')
        self.assertRedirects(developer_response, f'{reverse("clientes:auth")}?tab=regDev')
        self.assertFalse(User.objects.filter(email="no-consent@example.test").exists())
        self.assertFalse(User.objects.filter(email="no-consent-studio@example.test").exists())

    def test_auth_page_serves_script_from_absolute_static_url_and_exposes_registration_urls(self):
        response = self.client.get(reverse("clientes:auth"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            '<script src="/static/js/arg-games-new.js?v=auth-role-2" defer></script>',
            html=True,
        )
        self.assertContains(response, f'data-user-action="{reverse("clientes:registro_usuario")}"')
        self.assertContains(response, f'data-developer-action="{reverse("clientes:registro_desarrollador")}"')
        self.assertTrue(find("js/arg-games-new.js"))

    def test_create_account_defaults_to_user_and_hides_role_picker(self):
        response = self.client.get(f'{reverse("clientes:auth")}?tab=regUser')

        self.assertContains(
            response,
            'id="role-selector" class="hidden flex flex-col gap-gutter-sm"',
        )
        self.assertContains(response, 'name="account_type" type="hidden" value="usuario"')
        self.assertContains(response, "Crear cuenta de Usuario")
        self.assertContains(response, 'name="acepta_terminos" required type="checkbox"')
        self.assertContains(response, 'name="acepta_privacidad" required type="checkbox"')
        self.assertContains(response, reverse("administrador:terminos_condiciones"))
        self.assertContains(response, reverse("administrador:politica_privacidad"))
        self.assertContains(
            response,
            f'href="{reverse("clientes:auth")}?tab=regDev&amp;role=desarrollador"',
        )

    def test_developer_registration_form_and_endpoint_create_developer_profile(self):
        registration_page = self.client.get(
            f'{reverse("clientes:auth")}?tab=regDev&role=desarrollador'
        )
        developer_endpoint = reverse("clientes:registro_desarrollador")
        self.assertContains(
            registration_page,
            f'action="{developer_endpoint}" aria-labelledby="tab-register"',
        )
        self.assertContains(registration_page, 'aria-checked="true"')
        self.assertContains(
            registration_page,
            'name="account_type" type="hidden" value="desarrollador"',
        )
        self.assertContains(registration_page, 'name="studio" placeholder="Ej. Studio Kaze" required')
        self.assertContains(registration_page, 'name="name" placeholder="Ej. SakuraPlayer99" disabled')
        self.assertContains(registration_page, 'name="acepta_terminos" required type="checkbox"')
        self.assertContains(registration_page, 'name="acepta_privacidad" required type="checkbox"')

        response = self.client.post(developer_endpoint, {
            "studio": "New Studio", "email": "new-studio@example.test",
            "account_type": "desarrollador", "password": "LongEnoughStrongPass!927",
            "fecha_nacimiento": "1990-01-01",
            "acepta_terminos": "on", "acepta_privacidad": "on",
        })

        self.assertRedirects(response, reverse("administrador:catalogo"))
        user = User.objects.get(email="new-studio@example.test")
        self.assertEqual(user.username, "new-studio")
        self.assertEqual(user.perfilusuario.rol, "desarrollador")
        self.assertEqual(user.perfilusuario.nombre_estudio, "New Studio")
        self.assertEqual(user.perfilusuario.fecha_nacimiento.isoformat(), "1990-01-01")
        self.assertIsNotNone(user.perfilusuario.fecha_aceptacion_legal)
        self.assertEqual(user.perfilusuario.version_legal_aceptada, "1.1")

    def test_user_endpoint_rejects_stale_developer_form_submission(self):
        response = self.client.post(reverse("clientes:registro_usuario"), {
            "account_type": "desarrollador", "name": "New Studio",
            "email": "stale-form@example.test", "password": "LongEnoughStrongPass!927",
        })

        self.assertRedirects(response, f'{reverse("clientes:auth")}?tab=regDev')
        self.assertFalse(User.objects.filter(email="stale-form@example.test").exists())

    def test_login_success_and_failure(self):
        response = self.client.post(reverse("clientes:login"), {
            "email": "player@example.test", "password": "StrongTestPass!782"
        })
        self.assertRedirects(response, reverse("administrador:catalogo"))
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        self.client.logout()
        response = self.client.post(reverse("clientes:login"), {
            "email": "player@example.test", "password": "wrong"
        })
        self.assertRedirects(response, "/usuarios/autenticacion/?tab=login")
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_superuser_login_opens_god_dashboard_without_dios_account(self):
        superuser = User.objects.create_superuser(
            username="root-admin",
            email="root-admin@example.test",
            password="StrongTestPass!782",
        )

        response = self.client.post(reverse("clientes:login"), {
            "email": "root-admin@example.test",
            "password": "StrongTestPass!782",
        })

        self.assertRedirects(
            response,
            reverse("dios:dashboard"),
            fetch_redirect_response=False,
        )
        dashboard = self.client.get(reverse("dios:dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Control global de ARG Games")
        self.assertIsNone(dashboard.context["dios_cuenta"])
        self.assertEqual(dashboard.wsgi_request.user, superuser)
        self.assertRedirects(
            self.client.get(reverse("clientes:auth")),
            reverse("dios:dashboard"),
            fetch_redirect_response=False,
        )
        profile = self.client.get(reverse("clientes:perfil"))
        self.assertEqual(profile.status_code, 200)
        self.assertContains(profile, "Control global de ARG Games")
        self.assertContains(profile, "Cuenta maestra")

    def test_profile_form_persists_current_users_profile(self):
        self.client.force_login(self.player_user)
        response = self.client.post(reverse("clientes:perfil"), {
            "telefono": "999888777", "direccion": "Av. Nueva 55",
            "ciudad": "Ituzaingó", "fecha_nacimiento": "",
        })
        self.assertRedirects(response, reverse("clientes:perfil"))
        self.player_profile.refresh_from_db()
        self.assertEqual(self.player_profile.telefono, "999888777")
        self.assertEqual(self.player_profile.direccion, "Av. Nueva 55")
        self.assertEqual(self.player_profile.ciudad, "Ituzaingó")

    def test_profile_pages_show_role_specific_sections(self):
        self.client.force_login(self.player_user)
        player_page = self.client.get(reverse("clientes:perfil"))
        self.assertContains(player_page, "Tu colección gamer")

        self.client.force_login(self.dev_user)
        developer_page = self.client.get(reverse("clientes:perfil"))
        self.assertContains(developer_page, "Perfil de desarrollador")
        self.assertContains(developer_page, "Abrir panel del estudio")

        creator = User.objects.create_superuser(
            username="profile-creator",
            email="profile-creator@example.test",
            password="StrongTestPass!782",
        )
        admin_user = User.objects.create_user(
            username="profile-admin",
            email="profile-admin@example.test",
            password="StrongTestPass!782",
            is_staff=True,
        )
        AdministradorEspecial.objects.create(usuario=admin_user, creado_por=creator)
        self.client.force_login(admin_user)
        admin_page = self.client.get(reverse("clientes:perfil"))
        self.assertContains(admin_page, "Panel de moderación")
        self.assertContains(admin_page, "Administrador")

    def test_profile_form_rejects_invalid_phone(self):
        self.client.force_login(self.player_user)
        response = self.client.post(reverse("clientes:perfil"), {
            "telefono": "teléfono-no-válido", "direccion": "Calle 1",
            "ciudad": "Morón", "fecha_nacimiento": "",
        })
        self.assertEqual(response.status_code, 200)
        self.player_profile.refresh_from_db()
        self.assertEqual(self.player_profile.telefono, "111222333")

    def test_cart_requires_login_and_removal_checks_ownership(self):
        response = self.client.get(reverse("clientes:carrito"))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.player_user)
        other_profile = PerfilUsuario.objects.create(
            usuario=User.objects.create_user(username="other", password="StrongTestPass!782")
        )
        other_item = CarritoItem.objects.create(perfil=other_profile, juego=self.game)
        response = self.client.post(reverse("clientes:carrito_eliminar", args=[other_item.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(CarritoItem.objects.filter(pk=other_item.pk).exists())

    def test_god_without_player_profile_can_open_cart_library_and_orders(self):
        god = User.objects.create_superuser(
            username="god-storefront",
            email="god-storefront@example.test",
            password="StrongTestPass!782",
        )
        self.client.force_login(god)

        cart = self.client.get(reverse("clientes:carrito"))
        library = self.client.get(reverse("clientes:biblioteca"))
        orders = self.client.get(reverse("clientes:pedidos"))

        self.assertEqual(cart.status_code, 200)
        self.assertContains(cart, "Carrito de compras")
        self.assertContains(cart, "Tu carrito está vacío")
        self.assertEqual(library.status_code, 200)
        self.assertContains(library, "Mi biblioteca")
        self.assertContains(library, "Tu biblioteca está vacía")
        self.assertEqual(orders.status_code, 200)
        self.assertContains(orders, "Mis pedidos")
        self.assertContains(orders, "Todavía no tenés pedidos.")
        self.assertFalse(PerfilUsuario.objects.filter(usuario=god).exists())

    def test_checkout_creates_order_detail_and_license_and_decrements_stock(self):
        self.client.force_login(self.player_user)
        CarritoItem.objects.create(perfil=self.player_profile, juego=self.game, cantidad=2, edicion="Deluxe")
        response = self.client.post(reverse("clientes:checkout"))
        order = Pedido.objects.get(usuario=self.player_profile)
        detail = DetallePedido.objects.get(pedido=order)
        self.game.refresh_from_db()
        self.assertRedirects(response, reverse("clientes:pedido_detalle", args=[order.pk]))
        self.assertEqual(order.estado, "completado")
        self.assertEqual(order.total, Decimal("44.00"))
        self.assertEqual(detail.precio_unitario, Decimal("22.00"))
        self.assertEqual(detail.cantidad, 2)
        self.assertEqual(self.game.stock, 3)
        self.assertEqual(LicenciaCompra.objects.filter(pedido=order).count(), 2)
        self.assertFalse(
            LicenciaCompra.objects.filter(pedido=order, clave__isnull=False).exists()
        )
        self.assertFalse(CarritoItem.objects.filter(perfil=self.player_profile).exists())

    def test_checkout_requires_acceptance_of_updated_legal_documents(self):
        self.client.force_login(self.player_user)
        self.player_profile.version_legal_aceptada = "1.0"
        self.player_profile.save(update_fields=["version_legal_aceptada"])
        CarritoItem.objects.create(perfil=self.player_profile, juego=self.game)

        cart = self.client.get(reverse("clientes:carrito"))
        blocked = self.client.post(reverse("clientes:checkout"))

        self.assertContains(cart, 'name="acepta_terminos" required type="checkbox"')
        self.assertContains(cart, 'name="acepta_privacidad" required type="checkbox"')
        self.assertRedirects(blocked, reverse("clientes:carrito"))
        self.assertFalse(Pedido.objects.filter(usuario=self.player_profile).exists())
        self.player_profile.refresh_from_db()
        self.assertEqual(self.player_profile.version_legal_aceptada, "1.0")

        accepted = self.client.post(reverse("clientes:checkout"), {
            "acepta_terminos": "on",
            "acepta_privacidad": "on",
        })
        self.player_profile.refresh_from_db()
        self.assertEqual(self.player_profile.version_legal_aceptada, "1.1")
        self.assertIsNotNone(self.player_profile.fecha_aceptacion_legal)
        self.assertRedirects(
            accepted,
            reverse("clientes:pedido_detalle", args=[Pedido.objects.get(usuario=self.player_profile).pk]),
        )

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="TEST-checkout-token",
        MERCADOPAGO_WEBHOOK_SECRET="test-webhook-secret",
        MERCADOPAGO_PUBLIC_BASE_URL="https://games.example.test",
        MERCADOPAGO_CURRENCY_ID="USD",
        ARG_GAMES_DEMO_CHECKOUT_ENABLED=False,
    )
    @patch(
        "clientes.views.mercadopago.create_preference",
        return_value={"id": "pref-test-123", "init_point": "https://pay.example.test/checkout"},
    )
    def test_mercadopago_checkout_creates_pending_order_without_delivering(self, create_preference):
        self.client.force_login(self.player_user)
        item = CarritoItem.objects.create(
            perfil=self.player_profile,
            juego=self.game,
            cantidad=2,
            edicion="Deluxe",
        )

        response = self.client.post(reverse("clientes:checkout"))

        order = Pedido.objects.get(usuario=self.player_profile)
        self.game.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://pay.example.test/checkout")
        self.assertEqual(order.estado, "pendiente")
        self.assertEqual(order.total, Decimal("44.00"))
        self.assertEqual(order.currency_id, "USD")
        self.assertEqual(order.mercadopago_preference_id, "pref-test-123")
        self.assertEqual(order.mercadopago_payment_status, "pending")
        self.assertEqual(self.game.stock, 5)
        self.assertFalse(LicenciaCompra.objects.filter(pedido=order).exists())
        self.assertTrue(CarritoItem.objects.filter(pk=item.pk).exists())
        create_preference.assert_called_once_with(order)

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="TEST-checkout-token",
        MERCADOPAGO_WEBHOOK_SECRET="test-webhook-secret",
        MERCADOPAGO_PUBLIC_BASE_URL="https://games.example.test",
        MERCADOPAGO_CURRENCY_ID="USD",
    )
    def test_preference_contains_server_priced_usd_items_and_https_callbacks(self):
        order = Pedido.objects.create(
            usuario=self.player_profile,
            estado="pendiente",
            total=Decimal("22.00"),
            currency_id="USD",
        )
        DetallePedido.objects.create(
            pedido=order,
            juego=self.game,
            cantidad=1,
            precio_unitario=Decimal("22.00"),
            edicion="Deluxe",
        )
        response_body = json.dumps({
            "id": "pref-test-456",
            "sandbox_init_point": "https://sandbox.example.test/checkout",
            "init_point": "https://pay.example.test/checkout",
        }).encode("utf-8")

        with patch(
            "clientes.mercadopago.urlopen", return_value=io.BytesIO(response_body)
        ) as open_url:
            preference = mercadopago.create_preference(order)

        request = open_url.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(preference, {
            "id": "pref-test-456",
            "init_point": "https://sandbox.example.test/checkout",
        })
        self.assertEqual(request.full_url, "https://api.mercadopago.com/checkout/preferences")
        self.assertEqual(request.get_header("Authorization"), "Bearer TEST-checkout-token")
        self.assertEqual(payload["items"][0]["unit_price"], 22.0)
        self.assertEqual(payload["items"][0]["currency_id"], "USD")
        self.assertEqual(payload["external_reference"], str(order.pk))
        self.assertIn("https://games.example.test/usuarios/mercadopago/webhook/", payload["notification_url"])
        self.assertTrue(payload["back_urls"]["success"].startswith(
            "https://games.example.test/usuarios/mercadopago/retorno/?"
        ))

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="TEST-checkout-token",
        MERCADOPAGO_WEBHOOK_SECRET="test-webhook-secret",
        MERCADOPAGO_PUBLIC_BASE_URL="https://games.example.test",
        MERCADOPAGO_CURRENCY_ID="USD",
        ARG_GAMES_DEMO_CHECKOUT_ENABLED=False,
    )
    @patch(
        "clientes.views.mercadopago.create_preference",
        side_effect=mercadopago.MercadoPagoError(
            "Mercado Pago no admite USD para esta cuenta."
        ),
    )
    def test_mercadopago_rejection_does_not_complete_or_charge_order(self, create_preference):
        self.client.force_login(self.player_user)
        item = CarritoItem.objects.create(perfil=self.player_profile, juego=self.game)

        response = self.client.post(reverse("clientes:checkout"), follow=True)

        order = Pedido.objects.get(usuario=self.player_profile)
        self.game.refresh_from_db()
        self.assertContains(response, "Mercado Pago no admite USD")
        self.assertEqual(order.estado, "cancelado")
        self.assertEqual(order.mercadopago_payment_status, "preference_error")
        self.assertEqual(self.game.stock, 5)
        self.assertFalse(LicenciaCompra.objects.filter(pedido=order).exists())
        self.assertTrue(CarritoItem.objects.filter(pk=item.pk).exists())
        create_preference.assert_called_once()

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="TEST-checkout-token",
        MERCADOPAGO_WEBHOOK_SECRET="test-webhook-secret",
    )
    @patch("clientes.views.mercadopago.get_payment")
    def test_verified_mercadopago_webhook_delivers_once(self, get_payment):
        order = Pedido.objects.create(
            usuario=self.player_profile,
            estado="pendiente",
            total=Decimal("10.00"),
            currency_id="USD",
            mercadopago_preference_id="pref-for-webhook",
        )
        DetallePedido.objects.create(
            pedido=order,
            juego=self.game,
            cantidad=1,
            precio_unitario=Decimal("10.00"),
            edicion="Estándar",
        )
        cart_item = CarritoItem.objects.create(perfil=self.player_profile, juego=self.game)
        payment = {
            "id": 123456789,
            "status": "approved",
            "external_reference": str(order.pk),
            "preference_id": "pref-for-webhook",
            "transaction_amount": 10.0,
            "currency_id": "USD",
        }
        get_payment.return_value = payment
        request_id = "request-for-webhook"
        timestamp = "1704908010"
        manifest = (
            f"id:{payment['id']};request-id:{request_id};ts:{timestamp};"
        )
        signature = hmac.new(
            b"test-webhook-secret", manifest.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        webhook_url = (
            f'{reverse("clientes:mercadopago_webhook")}?type=payment&data.id={payment["id"]}'
        )

        for _ in range(2):
            response = self.client.post(
                webhook_url,
                data=json.dumps({"type": "payment", "data": {"id": payment["id"]}}),
                content_type="application/json",
                HTTP_X_SIGNATURE=f"ts={timestamp},v1={signature}",
                HTTP_X_REQUEST_ID=request_id,
            )
            self.assertEqual(response.status_code, 200)

        order.refresh_from_db()
        self.game.refresh_from_db()
        self.assertEqual(order.estado, "completado")
        self.assertEqual(order.mercadopago_payment_id, str(payment["id"]))
        self.assertEqual(order.mercadopago_payment_status, "approved")
        self.assertEqual(self.game.stock, 4)
        self.assertEqual(LicenciaCompra.objects.filter(pedido=order).count(), 1)
        self.assertFalse(CarritoItem.objects.filter(pk=cart_item.pk).exists())
        self.assertEqual(get_payment.call_count, 2)

    @override_settings(
        MERCADOPAGO_ACCESS_TOKEN="TEST-checkout-token",
        MERCADOPAGO_WEBHOOK_SECRET="test-webhook-secret",
    )
    @patch("clientes.views.mercadopago.get_payment")
    def test_mercadopago_webhook_rejects_bad_signature_and_amount(self, get_payment):
        order = Pedido.objects.create(
            usuario=self.player_profile,
            estado="pendiente",
            total=Decimal("10.00"),
            currency_id="USD",
            mercadopago_preference_id="pref-for-webhook",
        )
        DetallePedido.objects.create(
            pedido=order,
            juego=self.game,
            cantidad=1,
            precio_unitario=Decimal("10.00"),
            edicion="Estándar",
        )
        payment = {
            "id": 123456790,
            "status": "approved",
            "external_reference": str(order.pk),
            "preference_id": "pref-for-webhook",
            "transaction_amount": 9.0,
            "currency_id": "USD",
        }
        get_payment.return_value = payment
        webhook_url = (
            f'{reverse("clientes:mercadopago_webhook")}?type=payment&data.id={payment["id"]}'
        )
        invalid_signature_response = self.client.post(
            webhook_url,
            data=json.dumps({"type": "payment", "data": {"id": payment["id"]}}),
            content_type="application/json",
            HTTP_X_SIGNATURE="ts=1704908010,v1=invalid",
            HTTP_X_REQUEST_ID="request-for-webhook",
        )
        self.assertEqual(invalid_signature_response.status_code, 401)
        get_payment.assert_not_called()

        timestamp = "1704908010"
        request_id = "request-for-webhook"
        manifest = f"id:{payment['id']};request-id:{request_id};ts:{timestamp};"
        signature = hmac.new(
            b"test-webhook-secret", manifest.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        response = self.client.post(
            webhook_url,
            data=json.dumps({"type": "payment", "data": {"id": payment["id"]}}),
            content_type="application/json",
            HTTP_X_SIGNATURE=f"ts={timestamp},v1={signature}",
            HTTP_X_REQUEST_ID=request_id,
        )

        order.refresh_from_db()
        self.game.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(order.estado, "pendiente")
        self.assertFalse(order.mercadopago_payment_id)
        self.assertEqual(self.game.stock, 5)
        self.assertFalse(LicenciaCompra.objects.filter(pedido=order).exists())
    def test_purchase_owner_can_download_zip_but_other_users_cannot(self):
        LicenciaCompra.objects.create(
            jugador=self.player_profile,
            juego=self.game,
            clave=None,
            origen="compra",
            monto_pagado=Decimal("10.00"),
        )
        download_url = reverse("clientes:descargar_juego", args=[self.game.pk])
        self.assertEqual(self.client.get(self.game.archivo_exe.url).status_code, 404)
        self.client.force_login(self.player_user)

        response = self.client.get(download_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), self.test_archive)
        response.close()

        other_user = User.objects.create_user(
            username="not-owner",
            password="StrongTestPass!782",
        )
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(download_url).status_code, 404)

    def test_checkout_rejects_game_without_downloadable_build(self):
        self.client.force_login(self.player_user)
        unavailable_game = Juego.objects.create(
            titulo="Sin build", precio=Decimal("3.00"), stock=5,
            estado="publicado", desarrollador=self.dev_profile,
        )
        cart_item = CarritoItem.objects.create(
            perfil=self.player_profile,
            juego=unavailable_game,
            cantidad=1,
        )

        response = self.client.post(reverse("clientes:checkout"))

        self.assertRedirects(response, reverse("clientes:carrito"))
        self.assertFalse(Pedido.objects.filter(usuario=self.player_profile).exists())
        self.assertTrue(CarritoItem.objects.filter(pk=cart_item.pk).exists())

    def test_game_without_build_cannot_be_added_to_cart(self):
        self.client.force_login(self.player_user)
        unavailable_game = Juego.objects.create(
            titulo="Sin archivo", precio=Decimal("3.00"), stock=5,
            estado="publicado", desarrollador=self.dev_profile,
        )

        response = self.client.post(
            reverse("clientes:carrito_agregar", args=[unavailable_game.pk])
        )

        self.assertRedirects(
            response,
            reverse("administrador:detalle", args=[unavailable_game.pk]),
        )
        self.assertFalse(CarritoItem.objects.filter(juego=unavailable_game).exists())

    def test_library_shows_download_link_instead_of_purchase_key(self):
        LicenciaCompra.objects.create(
            jugador=self.player_profile,
            juego=self.game,
            clave=None,
            origen="compra",
            monto_pagado=Decimal("10.00"),
        )
        self.client.force_login(self.player_user)

        response = self.client.get(reverse("clientes:biblioteca"))

        self.assertContains(
            response,
            reverse("clientes:descargar_juego", args=[self.game.pk]),
        )
        self.assertContains(response, "Descargar juego (.zip)")
        self.assertNotContains(response, "Clave digital")

    def test_price_snapshot_survives_catalog_price_change(self):
        self.client.force_login(self.player_user)
        CarritoItem.objects.create(perfil=self.player_profile, juego=self.game, cantidad=1)
        self.client.post(reverse("clientes:checkout"))
        detail = DetallePedido.objects.get(pedido__usuario=self.player_profile)
        self.game.precio = Decimal("99.00")
        self.game.save(update_fields=["precio"])
        detail.refresh_from_db()
        self.assertEqual(detail.precio_unitario, Decimal("10.00"))
        self.assertEqual(detail.pedido.total, Decimal("10.00"))

    def test_insufficient_stock_rolls_back_entire_checkout(self):
        self.client.force_login(self.player_user)
        second = Juego.objects.create(
            titulo="Juego sin stock", precio=Decimal("3.00"), stock=0,
            estado="publicado", desarrollador=self.dev_profile,
        )
        CarritoItem.objects.create(perfil=self.player_profile, juego=self.game, cantidad=1)
        CarritoItem.objects.create(perfil=self.player_profile, juego=second, cantidad=1)
        response = self.client.post(reverse("clientes:checkout"))
        self.assertRedirects(response, reverse("clientes:carrito"))
        self.assertFalse(Pedido.objects.filter(usuario=self.player_profile).exists())
        self.assertFalse(LicenciaCompra.objects.filter(jugador=self.player_profile, origen="compra").exists())
        self.assertEqual(CarritoItem.objects.filter(perfil=self.player_profile).count(), 2)
        self.game.refresh_from_db()
        self.assertEqual(self.game.stock, 5)


    @override_settings(ARG_GAMES_DEMO_CHECKOUT_ENABLED=False)
    def test_checkout_is_blocked_when_demo_payments_are_disabled(self):
        self.client.force_login(self.player_user)
        cart_item = CarritoItem.objects.create(
            perfil=self.player_profile, juego=self.game, cantidad=1
        )
        response = self.client.post(reverse("clientes:checkout"))
        self.assertRedirects(response, reverse("clientes:carrito"))
        self.assertFalse(Pedido.objects.filter(usuario=self.player_profile).exists())
        self.assertTrue(CarritoItem.objects.filter(pk=cart_item.pk).exists())
        self.assertFalse(
            LicenciaCompra.objects.filter(jugador=self.player_profile, origen="compra").exists()
        )

    def test_user_cannot_view_another_users_order(self):
        self.client.force_login(self.player_user)
        other_profile = PerfilUsuario.objects.create(
            usuario=User.objects.create_user(username="other-order", password="StrongTestPass!782")
        )
        order = Pedido.objects.create(usuario=other_profile, total=Decimal("5.00"))
        response = self.client.get(reverse("clientes:pedido_detalle", args=[order.pk]))
        self.assertEqual(response.status_code, 404)
