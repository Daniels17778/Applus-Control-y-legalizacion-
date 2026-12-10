import tempfile
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import LegalizacionForm
from .models import Anticipo, Archivo, Legalizacion


class GuardadoManualTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="manual", password="test123")
        self.client.force_login(self.user)
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.media.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

    def anticipo_data(self, **changes):
        return {
            "codigo": "000123-A", "fecha": "2026-11-12",
            "empleado": self.user.pk, "valor": "1250.75",
            "concepto": "Visita técnica", "proyecto": "Proyecto Norte", **changes,
        }

    def crear_anticipo(self, **changes):
        response = self.client.post(reverse("crear_anticipo"), self.anticipo_data(**changes))
        self.assertEqual(response.status_code, 201, response.content)
        return Anticipo.objects.get(pk=response.json()["anticipo"]["id"])

    def legalizacion_data(self, anticipo, **changes):
        return {
            "anticipo": anticipo.codigo, "codigo": "00045-L",
            "fecha_presentado": "2026-11-12", "valor_presentado": "1250.75",
            "estado": "revision", **changes,
        }

    def test_codigos_manuales_y_decimales_se_recuperan_tras_nueva_sesion(self):
        anticipo = self.crear_anticipo(codigo=" 000123-A ")
        self.assertEqual(anticipo.codigo, "000123-A")
        self.assertEqual(anticipo.valor, Decimal("1250.75"))
        self.client.logout()
        self.client.force_login(self.user)
        data = self.client.get(reverse("api_anticipo", args=[anticipo.codigo])).json()
        self.assertEqual(data["codigo"], "000123-A")
        self.assertEqual(data["proyecto"], "Proyecto Norte")
        self.assertEqual(data["valor"], 1250.75)

    def test_codigo_duplicado_no_altera_el_registro(self):
        self.crear_anticipo()
        response = self.client.post(reverse("crear_anticipo"), self.anticipo_data(codigo="000123-a", valor="999"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Anticipo.objects.count(), 1)
        self.assertEqual(Anticipo.objects.get().valor, Decimal("1250.75"))

    def test_anticipo_y_soporte_se_guardan_juntos_y_se_listan_sin_legalizacion(self):
        anticipo = self.crear_anticipo(soporte=SimpleUploadedFile("soporte.pdf", b"%PDF-1.4"))
        archivo = Archivo.objects.get(anticipo=anticipo)
        self.assertTrue(archivo.archivo.storage.exists(archivo.archivo.name))
        data = self.client.get(reverse("api_anticipos")).json()[0]
        self.assertNotIn("legalizacion", data)
        self.assertEqual(len(data["archivos"]), 1)
        self.assertTrue(data["archivos"][0]["url"])

    def test_soporte_invalido_no_crea_anticipo(self):
        response = self.client.post(reverse("crear_anticipo"), self.anticipo_data(
            soporte=SimpleUploadedFile("soporte.exe", b"invalid")
        ))
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Anticipo.objects.exists())
        self.assertFalse(Archivo.objects.exists())

    def test_fallo_de_almacenamiento_revierte_anticipo(self):
        with patch("django.core.files.storage.FileSystemStorage._save", side_effect=OSError("sin espacio")):
            with self.assertRaises(OSError):
                self.client.post(reverse("crear_anticipo"), self.anticipo_data(
                    soporte=SimpleUploadedFile("soporte.pdf", b"%PDF-1.4")
                ))
        self.assertFalse(Anticipo.objects.exists())
        self.assertFalse(Archivo.objects.exists())

    def test_actualizar_resultado_conserva_codigo_y_relacion(self):
        anticipo = self.crear_anticipo()
        response = self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(anticipo))
        self.assertEqual(response.status_code, 201)
        original_pk = Legalizacion.objects.get().pk
        response = self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(
            anticipo, estado="parcial", valor_reconocido="1000.25",
            motivo_devolucion="soporte", fecha_resultado="2026-11-13",
        ))
        self.assertEqual(response.status_code, 201, response.content)
        leg = Legalizacion.objects.get()
        self.assertEqual(leg.pk, original_pk)
        self.assertEqual(leg.codigo, "00045-L")
        self.assertEqual(leg.fecha_resultado, date(2026, 11, 13))
        self.assertEqual(leg.valor_devuelto, Decimal("250.50"))
        anticipo.refresh_from_db()
        self.assertEqual(anticipo.saldo_pendiente, Decimal("250.50"))
        data = self.client.get(reverse("api_anticipo", args=[anticipo.codigo])).json()["legalizacion"]
        self.assertEqual(data["estado"], "parcial")
        self.assertNotIn("origen", data)

    def test_otro_codigo_no_reemplaza_la_legalizacion(self):
        anticipo = self.crear_anticipo()
        self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(anticipo))
        response = self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(anticipo, codigo="OTRA"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Legalizacion.objects.get().codigo, "00045-L")

    def test_codigo_legalizacion_duplicado_no_se_asigna_a_otro_anticipo(self):
        anticipo = self.crear_anticipo()
        self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(anticipo))
        otro = self.crear_anticipo(codigo="OTRO-ANT")
        response = self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(otro))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Legalizacion.objects.get().anticipo, anticipo)

    def test_rechazo_manual_reconoce_cero_y_calcula_no_reconocido(self):
        anticipo = self.crear_anticipo()
        response = self.client.post(reverse("crear_legalizacion"), self.legalizacion_data(
            anticipo, estado="rechazada", motivo_devolucion="soporte",
        ))
        self.assertEqual(response.status_code, 201, response.content)
        leg = Legalizacion.objects.get()
        self.assertEqual(leg.valor_reconocido, Decimal("0"))
        self.assertEqual(leg.valor_devuelto, Decimal("1250.75"))

    def test_valores_invalidos_no_se_guardan(self):
        for valor in ("-1", "0", "12.345"):
            with self.subTest(valor=valor):
                response = self.client.post(reverse("crear_anticipo"), self.anticipo_data(valor=valor))
                self.assertEqual(response.status_code, 400)
        self.assertFalse(Anticipo.objects.exists())


class ValidacionLegalizacionManualTest(TestCase):
    def data(self, **changes):
        return {
            "codigo": "L-MANUAL", "fecha_presentado": "2026-11-12",
            "valor_presentado": "100", "estado": "parcial",
            "valor_reconocido": "75", "motivo_devolucion": "soporte", **changes,
        }

    def test_resultados_incoherentes_son_rechazados(self):
        for changes in (
            {"valor_presentado": "0"}, {"valor_reconocido": "-1"},
            {"valor_reconocido": "101"}, {"valor_reconocido": "100"},
            {"motivo_devolucion": ""}, {"estado": "aprobada"},
            {"estado": "rechazada"}, {"fecha_resultado": "2026-11-11"},
        ):
            with self.subTest(changes=changes):
                form = LegalizacionForm(self.data(**changes))
                self.assertFalse(form.is_valid())

    def test_revision_limpia_los_datos_del_resultado_anterior(self):
        form = LegalizacionForm(self.data(estado="revision", fecha_resultado="2026-11-13"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data["valor_reconocido"])
        self.assertIsNone(form.cleaned_data["fecha_resultado"])
        self.assertEqual(form.cleaned_data["motivo_devolucion"], "")
