from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import Resolver404, resolve, reverse


class AutenticacionManualTest(TestCase):
    def test_rutas_de_integracion_eliminadas(self):
        for path in (
            "/auth/google/login/", "/auth/google/callback/",
            "/auth/gmail/leer-correos/", "/auth/gmail/desconectar/",
            "/auth/configuracion/correo/", "/api/gmail/status/",
        ):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)

    def test_interfaz_solo_manual(self):
        user = get_user_model().objects.create_user(username="manual", password="test123")
        self.client.force_login(user)
        response = self.client.get(reverse("applus"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Gmail", html=False)
        self.assertNotContains(response, "Outlook", html=False)
        self.assertContains(response, 'id="naCodigo"')
        self.assertContains(response, 'id="lgCodigo"')

    def test_login_sin_conexiones_externas(self):
        user = get_user_model().objects.create_user(username="local", password="test123")
        response = self.client.post(reverse("login"), {"username": user.username, "password": "test123"}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.wsgi_request.user.is_authenticated)
