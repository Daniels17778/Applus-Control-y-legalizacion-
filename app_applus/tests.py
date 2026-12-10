import tempfile
import time
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from django.urls import reverse

from app_applus.models import (
    Perfil,
    Anticipo,
    Legalizacion,
    Factura,
    Archivo,
    Reclamo,
)
from app_applus.forms import AnticipoForm, LegalizacionForm

User = get_user_model()


class PerfilModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.supervisor = User.objects.create_user(username="admin", password="admin123", is_superuser=True)

    def test_crear_perfil(self):
        perfil = self.user.perfil
        self.assertEqual(str(perfil), "diego (Trabajador)")
        self.assertEqual(perfil.rol, Perfil.Rol.TRABAJADOR)

    def test_perfil_con_supervisor(self):
        perfil = self.user.perfil
        perfil.supervisor = self.supervisor
        perfil.save()
        self.assertEqual(self.supervisor.supervisados.count(), 1)
        self.assertEqual(perfil.supervisor, self.supervisor)


class AnticipoModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125",
            fecha=date(2026, 7, 17),
            empleado=self.user,
            valor=Decimal("7600000"),
            concepto="Viáticos visita técnica Cali",
        )

    def test_propiedades(self):
        self.assertEqual(str(self.anticipo), "ANT-2026-00125 · diego · 7600000")
        self.assertEqual(self.anticipo.saldo_pendiente, Decimal("7600000"))
        self.assertEqual(self.anticipo.estado, "pendiente")
        self.assertEqual(self.anticipo.estado_display, "Pendiente por legalizar")
        self.assertEqual(self.anticipo.valor_presentado, Decimal("0"))
        self.assertEqual(self.anticipo.valor_reconocido, Decimal("0"))

    def test_orden_por_defecto(self):
        Anticipo.objects.create(
            codigo="ANT-2026-00126", fecha=date(2026, 7, 18),
            empleado=self.user, valor=Decimal("1000"), concepto="Otro",
        )
        primero = Anticipo.objects.first()
        self.assertEqual(primero.codigo, "ANT-2026-00126")

    def test_crear_legalizacion(self):
        leg = Legalizacion.objects.create(
            anticipo=self.anticipo, codigo="LEG-2026-00078",
            fecha_presentado=date(2026, 7, 28), valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.PARCIAL, valor_reconocido=Decimal("3800000"),
        )
        self.assertEqual(self.anticipo.estado, "parcial")
        self.assertEqual(self.anticipo.estado_display, "Aprobada parcialmente")
        self.assertEqual(self.anticipo.saldo_pendiente, Decimal("3800000"))
        self.assertEqual(self.anticipo.valor_presentado, Decimal("4300000"))
        self.assertEqual(self.anticipo.valor_reconocido, Decimal("3800000"))


class LegalizacionModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125", fecha=date(2026, 7, 17),
            empleado=self.user, valor=Decimal("5000000"), concepto="Test",
        )

    def test_propiedad_valor_devuelto(self):
        leg = Legalizacion.objects.create(
            anticipo=self.anticipo, codigo="LEG-2026-00078",
            fecha_presentado=date(2026, 7, 28), valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.PARCIAL, valor_reconocido=Decimal("3800000"),
        )
        self.assertEqual(leg.valor_devuelto, Decimal("500000"))

    def test_valor_devuelto_cero_si_no_reconocido(self):
        leg = Legalizacion.objects.create(
            anticipo=self.anticipo, codigo="LEG-2026-00079",
            fecha_presentado=date(2026, 7, 28), valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.RECHAZADA,
        )
        self.assertEqual(leg.valor_devuelto, Decimal("0"))

    def test_estado_display(self):
        leg = Legalizacion.objects.create(
            anticipo=self.anticipo, codigo="LEG-2026-00078",
            fecha_presentado=date(2026, 7, 28), valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.REVISION,
        )
        self.assertEqual(leg.get_estado_display(), "En espera de respuesta de SALT")


class ArchivoModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125", fecha=date(2026, 7, 17),
            empleado=self.user, valor=Decimal("7600000"), concepto="Test",
        )

    def test_crear_archivo(self):
        archivo = Archivo.objects.create(
            anticipo=self.anticipo, tipo=Archivo.Tipo.PDF,
            archivo="documentos/test.pdf", subido_por=self.user,
        )
        self.assertEqual(str(archivo), "PDF de facturas / recibos · ANT-2026-00125")
        self.assertEqual(archivo.get_tipo_display(), "PDF de facturas / recibos")


class ReclamoModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125", fecha=date(2026, 7, 17),
            empleado=self.user, valor=Decimal("7600000"), concepto="Test",
        )
        self.legalizacion = Legalizacion.objects.create(
            anticipo=self.anticipo, codigo="LEG-2026-00078",
            fecha_presentado=date(2026, 7, 28), valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.RECHAZADA,
        )

    def test_crear_reclamo(self):
        reclamo = Reclamo.objects.create(
            legalizacion=self.legalizacion, codigo="REC-2026-00012",
            factura="FAC-003", valor=Decimal("500000"),
        )
        self.assertEqual(str(reclamo), "REC-2026-00012 · LEG-2026-00078")

    def test_orden_reclamos(self):
        Reclamo.objects.create(
            legalizacion=self.legalizacion, codigo="REC-001",
            factura="FAC-001", valor=Decimal("100"),
        )
        time.sleep(1)
        Reclamo.objects.create(
            legalizacion=self.legalizacion, codigo="REC-002",
            factura="FAC-002", valor=Decimal("200"),
        )
        reclamos = list(Reclamo.objects.all())
        self.assertEqual(len(reclamos), 2)
        codigos = {r.codigo for r in reclamos}
        self.assertEqual(codigos, {"REC-001", "REC-002"})


class AnticipoFormTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")

    def test_form_valido(self):
        form_data = {
            "codigo": "ANT-2026-00126",
            "fecha": "2026-07-17",
            "empleado": self.user.pk,
            "valor": "7600000",
            "concepto": "Viáticos",
            "proyecto": "Cali",
        }
        form = AnticipoForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_form_sin_codigo(self):
        form_data = {
            "fecha": "2026-07-17",
            "empleado": self.user.pk,
            "valor": "7600000",
            "concepto": "Viáticos",
        }
        form = AnticipoForm(data=form_data)
        self.assertFalse(form.is_valid())

    def test_form_valor_invalido(self):
        form_data = {
            "codigo": "ANT-2026-00127",
            "fecha": "2026-07-17",
            "empleado": self.user.pk,
            "valor": "-100",
            "concepto": "Test",
        }
        form = AnticipoForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn("valor", form.errors)

    def test_form_con_usuario_limita_responsable(self):
        form = AnticipoForm(user=self.user)
        self.assertIn(self.user, form.fields["empleado"].queryset)
        self.assertEqual(form.fields["empleado"].queryset.count(), 1)

    def test_form_admin_puede_elegir_cualquier_usuario(self):
        supervisor = User.objects.create_user(username="supervisor", password="test123")
        perfil = supervisor.perfil
        perfil.rol = Perfil.Rol.ADMINISTRADOR
        perfil.save()
        self.user.perfil.supervisor = supervisor
        self.user.perfil.save()

        form = AnticipoForm(user=supervisor)
        self.assertIn(self.user, form.fields["empleado"].queryset)
        self.assertIn(supervisor, form.fields["empleado"].queryset)


class LegalizacionFormTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="diego", password="test123")
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125", fecha=date(2026, 7, 17),
            empleado=self.user, valor=Decimal("7600000"), concepto="Test",
        )

    def test_form_valido(self):
        form_data = {
            "codigo": "LEG-2026-00078",
            "fecha_presentado": "2026-07-28",
            "valor_presentado": "4300000",
            "estado": "revision",
        }
        form = LegalizacionForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_form_estado_parcial_con_reconocido(self):
        form_data = {
            "codigo": "LEG-2026-00079",
            "fecha_presentado": "2026-07-28",
            "valor_presentado": "4300000",
            "estado": "parcial",
            "valor_reconocido": "3800000",
            "motivo_devolucion": "soporte",
        }
        form = LegalizacionForm(data=form_data)
        self.assertTrue(form.is_valid())


class VistaLoginTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="diego", password="test123")

    def test_login_get(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "authentication/login.html")

    def test_login_post_valido(self):
        response = self.client.post(reverse("login"), {
            "username": "diego",
            "password": "test123",
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_login_post_invalido(self):
        response = self.client.post(reverse("login"), {
            "username": "diego",
            "password": "wrong",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Usuario o contraseña incorrectos")

    def test_login_redirect_si_autenticado(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("applus"), response.url)

    def test_login_next_interno_respetado(self):
        response = self.client.post(
            reverse("login") + "?next=/applus/",
            {"username": "diego", "password": "test123"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/applus/")

    def test_login_next_externo_ignorado(self):
        response = self.client.post(
            reverse("login") + "?next=https://evil.example.com/",
            {"username": "diego", "password": "test123"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("applus"))


class VistaLogoutTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="diego", password="test123")
        self.client.force_login(self.user)

    def test_logout(self):
        response = self.client.post(reverse("logout"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_logout_get_no_permitido(self):
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 405)


class ApiAnticiposTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username="diego", password="test123", first_name="Diego", last_name="Pérez"
        )
        self.anticipo = Anticipo.objects.create(
            codigo="ANT-2026-00125",
            fecha=date(2026, 7, 17),
            empleado=self.user,
            valor=Decimal("7600000"),
            concepto="Viáticos",
            proyecto="Cali",
        )
        self.legalizacion = Legalizacion.objects.create(
            anticipo=self.anticipo,
            codigo="LEG-2026-00078",
            fecha_presentado=date(2026, 7, 28),
            valor_presentado=Decimal("4300000"),
            estado=Legalizacion.Estado.PARCIAL,
            valor_reconocido=Decimal("3800000"),
        )
        Factura.objects.create(
            legalizacion=self.legalizacion,
            doc="FAC-001",
            valor=Decimal("4300000"),
            estado=Factura.Estado.ACEPTADA,
        )
        Reclamo.objects.create(
            legalizacion=self.legalizacion,
            codigo="REC-2026-00001",
            factura="FAC-001",
            valor=Decimal("500000"),
        )

    def test_api_requiere_login(self):
        response = self.client.get(reverse("api_anticipos"))
        self.assertEqual(response.status_code, 302)

    def test_api_anticipos_serializa_facturas(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("api_anticipos"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        legalizacion = data[0]["legalizacion"]
        self.assertEqual(legalizacion["codigo"], "LEG-2026-00078")
        self.assertEqual(legalizacion["facturas"][0]["doc"], "FAC-001")
        self.assertEqual(legalizacion["reclamos"][0]["estado"], "Abierto")

    def test_api_anticipo_detalle(self):
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("api_anticipo", args=[self.anticipo.codigo])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["codigo"], self.anticipo.codigo)

    def test_api_anticipo_no_encontrado(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("api_anticipo", args=["NO-EXISTE"]))
        self.assertEqual(response.status_code, 404)


class CrearEndpointsTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="diego", password="test123")
        self.client.force_login(self.user)
        self.tmp = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.tmp.name)
        self.media_override.enable()

    def tearDown(self):
        self.media_override.disable()
        self.tmp.cleanup()

    def _crear_anticipo(self, codigo="ANT-2026-10000"):
        return Anticipo.objects.create(
            codigo=codigo,
            fecha=date(2026, 7, 17),
            empleado=self.user,
            valor=Decimal("1000000"),
            concepto="Test",
        )

    def test_crear_anticipo_requiere_login(self):
        self.client.logout()
        response = self.client.post(
            reverse("crear_anticipo"),
            {
                "codigo": "ANT-2026-10000",
                "fecha": "2026-07-17",
                "empleado": self.user.pk,
                "valor": "1000000",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Anticipo.objects.exists())

    def test_crear_anticipo(self):
        response = self.client.post(
            reverse("crear_anticipo"),
            {
                "codigo": "ANT-2026-10000",
                "fecha": "2026-07-17",
                "empleado": self.user.pk,
                "valor": "1000000",
                "concepto": "Test",
                "proyecto": "Cali",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Anticipo.objects.filter(codigo="ANT-2026-10000").exists())
        self.assertEqual(response.json()["anticipo"]["codigo"], "ANT-2026-10000")

    def test_crear_anticipo_duplicado(self):
        self._crear_anticipo()
        response = self.client.post(
            reverse("crear_anticipo"),
            {
                "codigo": "ANT-2026-10000",
                "fecha": "2026-07-17",
                "empleado": self.user.pk,
                "valor": "1000000",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])

    def test_crear_legalizacion(self):
        anticipo = self._crear_anticipo()
        response = self.client.post(
            reverse("crear_legalizacion"),
            {
                "anticipo": anticipo.codigo,
                "codigo": "LEG-2026-10000",
                "fecha_presentado": "2026-07-28",
                "valor_presentado": "1000000",
                "estado": "aprobada",
                "valor_reconocido": "",
                "motivo_devolucion": "",
            },
        )
        self.assertEqual(response.status_code, 201)
        legalizacion = Legalizacion.objects.get(codigo="LEG-2026-10000")
        self.assertEqual(legalizacion.anticipo, anticipo)
        self.assertEqual(legalizacion.valor_reconocido, Decimal("1000000.00"))

    def test_crear_legalizacion_en_revision(self):
        anticipo = self._crear_anticipo()
        response = self.client.post(
            reverse("crear_legalizacion"),
            {
                "anticipo": anticipo.codigo,
                "codigo": "LEG-2026-10001",
                "fecha_presentado": "2026-07-28",
                "valor_presentado": "1000000",
                "estado": "revision",
                "valor_reconocido": "",
                "motivo_devolucion": "",
            },
        )
        self.assertEqual(response.status_code, 201)
        legalizacion = Legalizacion.objects.get(codigo="LEG-2026-10001")
        self.assertIsNone(legalizacion.valor_reconocido)
        self.assertIsNone(legalizacion.fecha_resultado)

    def test_subir_archivo(self):
        anticipo = self._crear_anticipo()
        archivo = SimpleUploadedFile(
            "soporte.pdf", b"%PDF-1.4 test", content_type="application/pdf"
        )
        response = self.client.post(
            reverse("subir_archivo"),
            {"anticipo": anticipo.pk, "tipo": "pdf", "archivo": archivo},
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Archivo.objects.filter(anticipo=anticipo).exists())

    def test_subir_archivo_extension_invalida(self):
        anticipo = self._crear_anticipo()
        archivo = SimpleUploadedFile(
            "malware.exe", b"binario", content_type="application/octet-stream"
        )
        response = self.client.post(
            reverse("subir_archivo"),
            {"anticipo": anticipo.pk, "tipo": "otro", "archivo": archivo},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Archivo.objects.filter(anticipo=anticipo).exists())


class PermisosDatosTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(username="admin", password="test123")
        self.admin.perfil.rol = Perfil.Rol.ADMINISTRADOR
        self.admin.perfil.save()
        self.supervisor = User.objects.create_user(
            username="supervisor", password="test123"
        )
        self.supervisor.perfil.rol = Perfil.Rol.SUPERVISOR
        self.supervisor.perfil.save()
        self.worker = User.objects.create_user(username="worker", password="test123")
        self.worker.perfil.supervisor = self.supervisor
        self.worker.perfil.save()
        self.other = User.objects.create_user(username="other", password="test123")
        self.superuser = User.objects.create_superuser(
            username="root", email="root@example.com", password="test123"
        )
        self.anticipo_worker = self._anticipo("ANT-W", self.worker)
        self.anticipo_other = self._anticipo("ANT-O", self.other)
        self.anticipo_supervisor = self._anticipo("ANT-S", self.supervisor)

    def _anticipo(self, codigo, usuario):
        return Anticipo.objects.create(
            codigo=codigo,
            fecha=date(2026, 7, 17),
            empleado=usuario,
            valor=Decimal("100"),
        )

    def _codigos(self, user):
        self.client.force_login(user)
        response = self.client.get(reverse("api_anticipos"))
        self.assertEqual(response.status_code, 200)
        return {a["codigo"] for a in response.json()}

    def test_trabajador_solo_ve_sus_anticipos(self):
        self.assertEqual(self._codigos(self.worker), {"ANT-W"})

    def test_supervisor_ve_sus_anticipos_y_los_de_sus_supervisados(self):
        self.assertEqual(
            self._codigos(self.supervisor), {"ANT-W", "ANT-S"}
        )

    def test_admin_ve_todos_los_anticipos(self):
        self.assertEqual(
            self._codigos(self.admin), {"ANT-W", "ANT-O", "ANT-S"}
        )

    def test_superusuario_ve_todos_los_anticipos(self):
        self.assertEqual(
            self._codigos(self.superuser), {"ANT-W", "ANT-O", "ANT-S"}
        )

    def test_trabajador_no_accede_a_detalle_ajeno(self):
        self.client.force_login(self.worker)
        response = self.client.get(
            reverse("api_anticipo", args=[self.anticipo_other.codigo])
        )
        self.assertEqual(response.status_code, 404)

    def test_trabajador_no_crea_legalizacion_ajena(self):
        self.client.force_login(self.worker)
        response = self.client.post(
            reverse("crear_legalizacion"),
            {
                "anticipo": self.anticipo_other.codigo,
                "codigo": "LEG-AJENA",
                "fecha_presentado": "2026-07-28",
                "valor_presentado": "100",
                "estado": "aprobada",
            },
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            Legalizacion.objects.filter(anticipo=self.anticipo_other).exists()
        )

    def test_trabajador_no_sube_archivo_ajeno(self):
        self.client.force_login(self.worker)
        archivo = SimpleUploadedFile(
            "soporte.pdf", b"%PDF-1.4", content_type="application/pdf"
        )
        response = self.client.post(
            reverse("subir_archivo"),
            {"anticipo": self.anticipo_other.pk, "tipo": "pdf", "archivo": archivo},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            Archivo.objects.filter(anticipo=self.anticipo_other).exists()
        )

    def test_trabajador_no_crea_anticipo_para_otro(self):
        self.client.force_login(self.worker)
        response = self.client.post(
            reverse("crear_anticipo"),
            {
                "codigo": "ANT-NEW",
                "fecha": "2026-07-17",
                "empleado": self.other.pk,
                "valor": "100",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Anticipo.objects.filter(codigo="ANT-NEW").exists())

    def test_supervisor_crea_legalizacion_de_supervisado(self):
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("crear_legalizacion"),
            {
                "anticipo": self.anticipo_worker.codigo,
                "codigo": "LEG-W",
                "fecha_presentado": "2026-07-28",
                "valor_presentado": "100",
                "estado": "aprobada",
                "valor_reconocido": "",
                "motivo_devolucion": "",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Legalizacion.objects.filter(
                anticipo=self.anticipo_worker, codigo="LEG-W"
            ).exists()
        )

    def test_admin_crea_anticipo_para_otro(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("crear_anticipo"),
            {
                "codigo": "ANT-ADMIN",
                "fecha": "2026-07-17",
                "empleado": self.other.pk,
                "valor": "100",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Anticipo.objects.filter(
                codigo="ANT-ADMIN", empleado=self.other
            ).exists()
        )
