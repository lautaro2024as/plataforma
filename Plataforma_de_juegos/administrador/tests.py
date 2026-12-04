from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.contrib.staticfiles.finders import find
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import ConsultaSoporte, MensajeContacto


class SupportTests(TestCase):
    def setUp(self):
        self.support_user = User.objects.create_user(
            username="support-user",
            email="support-user@example.test",
            password="StrongTestPass!782",
        )
        self.client.force_login(self.support_user)

    def test_base_template_links_to_the_static_favicon(self):
        response = self.client.get(reverse("administrador:catalogo"))

        self.assertContains(
            response,
            '<link rel="icon" type="image/x-icon" href="/static/administrador/img/favicon.ico">',
            html=True,
        )
        self.assertTrue(find("administrador/img/favicon.ico"))

    @override_settings(ARG_GAMES_SUPPORT_EMAIL="private-support@example.test")
    def test_support_page_keeps_destination_private_and_email_field_blank(self):
        response = self.client.get(reverse("administrador:soporte"))

        self.assertContains(response, "placeholder=\"tu@email.com\"")
        self.assertContains(response, "Galería Jardín")
        self.assertContains(response, "google.com/maps")
        self.assertContains(response, "form-control")
        self.assertNotContains(response, "private-support@example.test")

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="ARG Games <support@example.test>",
        ARG_GAMES_SUPPORT_EMAIL="support@example.test",
    )
    def test_contact_form_saves_message_and_sends_both_emails(self):
        response = self.client.post(reverse("administrador:contacto"), {
            "nombre": "Jugador de prueba",
            "email": "user@example.test",
            "category": "Reporte de error",
            "reference": "Pedido #123",
            "subject": "No puedo iniciar sesión",
            "mensaje": "El login muestra un error inesperado.",
            "acepta_privacidad": "on",
        })

        self.assertRedirects(response, reverse("administrador:gracias"))
        self.assertEqual(len(mail.outbox), 2)
        notification, acknowledgement = mail.outbox
        self.assertEqual(notification.to, ["support@example.test"])
        self.assertEqual(notification.reply_to, ["user@example.test"])
        self.assertEqual(notification.content_subtype, "html")
        self.assertIn("<table", notification.body)
        self.assertIn("Pedido #123", notification.body)
        self.assertEqual(acknowledgement.to, ["user@example.test"])
        self.assertIn("Recibimos tu consulta", acknowledgement.body)
        contact = MensajeContacto.objects.get()
        self.assertEqual(contact.nombre, "Jugador de prueba")
        self.assertEqual(contact.email, "user@example.test")
        self.assertEqual(contact.mensaje, "El login muestra un error inesperado.")
        consultation = ConsultaSoporte.objects.get()
        self.assertEqual(consultation.remitente, "user@example.test")
        self.assertEqual(consultation.asunto, "No puedo iniciar sesión")
        self.assertEqual(consultation.mensaje, "El login muestra un error inesperado.")
        self.assertEqual(consultation.usuario, self.support_user)
        self.assertFalse(consultation.leida)

    def test_anonymous_users_must_log_in_before_viewing_or_sending_support_queries(self):
        self.client.logout()

        for route_name in ("administrador:contacto", "administrador:soporte"):
            path = reverse(route_name)
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(urlsplit(response.url).path, reverse("clientes:auth"))
                self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [path])

                response = self.client.post(path, {
                    "nombre": "Anónimo",
                    "email": "anonymous@example.test",
                    "subject": "Consulta anónima",
                    "mensaje": "No debería guardarse.",
                    "acepta_privacidad": "on",
                })
                self.assertEqual(response.status_code, 302)
                self.assertEqual(urlsplit(response.url).path, reverse("clientes:auth"))
                self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [path])

        self.assertFalse(ConsultaSoporte.objects.exists())
        self.assertFalse(MensajeContacto.objects.exists())

    def test_login_returns_user_to_the_requested_support_page(self):
        self.client.logout()
        support_path = reverse("administrador:contacto")
        response = self.client.get(support_path)
        login_page = self.client.get(response.url)

        self.assertContains(login_page, f'name="next" type="hidden" value="{support_path}"')

        response = self.client.post(reverse("clientes:login"), {
            "email": self.support_user.email,
            "password": "StrongTestPass!782",
            "next": support_path,
        })

        self.assertRedirects(response, support_path)

    def test_support_rejects_invalid_sender_email(self):
        response = self.client.post(reverse("administrador:soporte"), {
            "nombre": "Usuario",
            "email": "correo-invalido",
            "subject": "Problema",
            "mensaje": "Necesito ayuda.",
            "acepta_privacidad": "on",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(ConsultaSoporte.objects.exists())
        self.assertFalse(MensajeContacto.objects.exists())

    @override_settings(
        ARG_GAMES_SUPPORT_EMAIL="",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_support_message_is_saved_when_email_is_not_configured(self):
        response = self.client.post(reverse("administrador:soporte"), {
            "nombre": "Usuario",
            "email": "user@example.test",
            "category": "Contacto general",
            "subject": "Necesito ayuda",
            "mensaje": "No puedo acceder.",
            "acepta_privacidad": "on",
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        consultation = ConsultaSoporte.objects.get()
        self.assertEqual(consultation.asunto, "Necesito ayuda")
        self.assertTrue(MensajeContacto.objects.filter(email="user@example.test").exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertContains(response, "aviso interno por correo")

    def test_contact_requires_privacy_consent(self):
        response = self.client.post(reverse("administrador:contacto"), {
            "nombre": "Usuario",
            "email": "user@example.test",
            "subject": "Consulta",
            "mensaje": "Necesito ayuda.",
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(MensajeContacto.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_legal_pages_are_linked_in_the_shared_footer(self):
        privacy = self.client.get(reverse("administrador:politica_privacidad"))
        terms = self.client.get(reverse("administrador:terminos_condiciones"))

        self.assertContains(privacy, "artículos 5 y 6")
        self.assertContains(privacy, "artículo 14")
        self.assertContains(privacy, "artículo 16")
        self.assertContains(privacy, "Agencia de Acceso a la Información Pública")
        self.assertContains(privacy, reverse("administrador:terminos_condiciones"))
        self.assertContains(terms, "custodiar tu contraseña")
        self.assertContains(terms, "stock")
        self.assertContains(terms, "precios")
        self.assertContains(terms, reverse("administrador:politica_privacidad"))

    def test_staff_message_list_is_protected_and_paginated_by_five(self):
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse("administrador:listar_mensajes")).status_code,
            302,
        )
        regular_user = User.objects.create_user(
            username="regular-contact-user",
            email="regular-contact@example.test",
            password="StrongTestPass!782",
        )
        self.client.force_login(regular_user)
        self.assertEqual(
            self.client.get(reverse("administrador:listar_mensajes")).status_code,
            403,
        )
        public_catalog = self.client.get(reverse("administrador:catalogo"))
        self.assertNotContains(public_catalog, reverse("administrador:listar_mensajes"))

        staff_user = User.objects.create_user(
            username="staff-contact-user",
            email="staff-contact@example.test",
            password="StrongTestPass!782",
            is_staff=True,
        )
        for index in range(7):
            MensajeContacto.objects.create(
                nombre=f"Contacto {index}",
                email=f"contact-{index}@example.test",
                mensaje=f"Mensaje {index}",
            )
        self.client.force_login(staff_user)

        first_page = self.client.get(reverse("administrador:listar_mensajes"))
        self.assertContains(first_page, "Página 1 de 2")
        self.assertContains(first_page, "Mensaje 6")
        self.assertNotContains(first_page, "Mensaje 0")
        self.assertContains(first_page, reverse("administrador:listar_mensajes"))
        self.assertEqual(len(first_page.context["page_obj"].object_list), 5)

        second_page = self.client.get(
            reverse("administrador:listar_mensajes"),
            {"page": 2},
        )
        self.assertContains(second_page, "Página 2 de 2")
        self.assertContains(second_page, "Mensaje 0")
        self.assertEqual(len(second_page.context["page_obj"].object_list), 2)
