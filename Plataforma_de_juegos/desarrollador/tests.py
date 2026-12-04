import io
import tempfile
import zipfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from administrador.models import Juego, PerfilUsuario


class DeveloperPublishingTests(TestCase):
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

    def setUp(self):
        self.user = User.objects.create_user(
            username="developer",
            email="developer@example.test",
            password="StrongTestPass!782",
        )
        self.profile = PerfilUsuario.objects.create(
            usuario=self.user,
            rol="desarrollador",
            nombre_estudio="Studio",
        )
        self.client.force_login(self.user)

    @staticmethod
    def valid_zip():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("README.txt", "test build")
        buffer.seek(0)
        return SimpleUploadedFile("build.zip", buffer.read(), content_type="application/zip")

    def test_developer_upload_enters_quarantine(self):
        response = self.client.post(reverse("desarrollador:publicar"), {
            "titulo": "Juego enviado",
            "categoria": "Indie",
            "precio": "9.99",
            "stock": "10",
            "precio_original": "9.99",
            "imagen_url": "",
            "descripcion": "Descripcion",
            "calificacion": "0",
            "tipo_clave": "Steam Key Global",
            "etiqueta_mas_18": "",
            "archivo_exe": self.valid_zip(),
        })

        self.assertRedirects(response, reverse("desarrollador:panel"))
        game = Juego.objects.get(titulo="Juego enviado")
        self.assertEqual(game.estado, "cuarentena")
        self.assertEqual(game.desarrollador, self.profile)

    def test_developer_cannot_publish_without_a_downloadable_build(self):
        response = self.client.post(reverse("desarrollador:publicar"), {
            "titulo": "Juego sin build",
            "categoria": "Indie",
            "precio": "9.99",
            "stock": "10",
            "imagen_url": "",
            "descripcion": "Descripcion",
            "calificacion": "0",
            "etiqueta_mas_18": "",
        })

        self.assertRedirects(response, reverse("desarrollador:panel"))
        self.assertFalse(Juego.objects.filter(titulo="Juego sin build").exists())
