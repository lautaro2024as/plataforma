from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from administrador.models import ConsultaSoporte


class SupportInboxTests(TestCase):
    def setUp(self):
        self.god = User.objects.create_superuser(
            username="support-god",
            email="support-god@example.test",
            password="StrongTestPass!782",
        )
        self.regular_user = User.objects.create_user(
            username="support-user",
            email="support-user@example.test",
            password="StrongTestPass!782",
        )
        self.consultation = ConsultaSoporte.objects.create(
            remitente="player@example.test",
            categoria="Problema técnico",
            referencia="Juego #14",
            asunto="No inicia el juego",
            mensaje="Al abrirlo aparece una pantalla negra.",
        )

    def test_only_god_can_view_and_mark_support_consultations_read(self):
        self.client.force_login(self.regular_user)
        self.assertEqual(self.client.get(reverse("dios:consultas")).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("dios:marcar_consulta_leida", args=[self.consultation.pk])
            ).status_code,
            403,
        )

        self.client.force_login(self.god)
        response = self.client.get(reverse("dios:consultas"))
        self.assertContains(response, "No inicia el juego")
        self.assertContains(response, "player@example.test")
        self.assertContains(response, "Problema técnico")
        self.assertContains(response, "Marcar leída")

        response = self.client.post(
            reverse("dios:marcar_consulta_leida", args=[self.consultation.pk])
        )

        self.assertRedirects(response, reverse("dios:consultas"))
        self.consultation.refresh_from_db()
        self.assertTrue(self.consultation.leida)
