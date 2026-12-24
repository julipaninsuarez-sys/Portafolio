from datetime import timedelta
from unittest import mock

from django.core.files.base import ContentFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from config.pruebas import TiendaTestCase, foto
from laboratory import cuidados, utils
from laboratory.models import TryOnSession
from products.models import SizeTemplate, SizeTemplateItem


class LabTestCase(TiendaTestCase):
    def probar(self, **cambios):
        datos = {"product_id": self.remera.pk, "height_cm": 178, "weight_kg": 76, "preferred_fit": "oversize",
                 "requested_size": "auto", "acepta": "on", "user_image": foto(), **cambios}
        return self.client.post(reverse("lab"), {k: v for k, v in datos.items() if v is not None})


class ProbadorTest(LabTestCase):
    def test_una_prueba_valida_redirige_al_resultado(self):
        r = self.probar()
        prueba = TryOnSession.objects.get()
        self.assertRedirects(r, reverse("lab_resultado", args=[prueba.pk]))
        self.assertContains(self.client.get(r.url), f"TALLE {prueba.recommended_size}")

    def test_datos_invalidos_avisan_y_no_guardan(self):
        casos = {
            "altura con letras": {"height_cm": "abc"}, "altura baja": {"height_cm": 20}, "peso alto": {"weight_kg": 999},
            "calce inventado": {"preferred_fit": "x"}, "sin foto": {"user_image": None}, "sin aceptar": {"acepta": None},
            "prenda inexistente": {"product_id": 9999}, "foto chica": {"user_image": foto(lado=50)},
            "gif": {"user_image": foto("a.gif", formato="GIF")}, "no es foto": {"user_image": ContentFile(b"hola", "a.jpg")},
        }
        for nombre, cambio in casos.items():
            with self.subTest(nombre):
                r = self.probar(**cambio)
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.context["errores"])
        self.assertEqual(TryOnSession.objects.count(), 0)

    def test_no_se_prueba_una_prenda_quitada(self):
        self.remera.available = False
        self.remera.save()
        self.assertTrue(self.probar().context["errores"])
        self.assertEqual(self.client.get(reverse("lab_product", args=[self.remera.pk])).status_code, 404)

    def test_el_lab_sin_prendas_no_se_rompe(self):
        type(self.remera).objects.update(available=False)
        self.assertEqual(self.client.get(reverse("lab")).status_code, 200)

    @override_settings(LAB_PRUEBAS_POR_HORA=1)
    def test_limite_por_hora(self):
        self.assertEqual(self.probar().status_code, 302)
        self.assertEqual(self.probar().status_code, 429)
        self.assertEqual(TryOnSession.objects.count(), 1)


class PrivacidadTest(LabTestCase):
    def test_la_foto_la_ve_solo_quien_hizo_la_prueba(self):
        self.probar()
        pk = TryOnSession.objects.get().pk
        url = reverse("lab_foto", args=[pk, "persona"])
        propia = self.client.get(url)
        self.assertEqual(propia.status_code, 200)
        self.assertIn("no-store", propia["Cache-Control"])
        propia.close()
        self.client.cookies.clear()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("lab_resultado", args=[pk])).status_code, 404)

    def test_las_fotos_viejas_se_borran_y_la_fila_queda(self):
        self.probar()
        prueba = TryOnSession.objects.get()
        archivo = prueba.user_image.path
        self.assertEqual(cuidados.borrar_fotos_viejas(), 0)
        TryOnSession.objects.update(created_at=timezone.now() - timedelta(days=8))
        self.assertEqual(cuidados.borrar_fotos_viejas(), 1)
        prueba.refresh_from_db()
        self.assertFalse(prueba.user_image)
        from pathlib import Path
        self.assertFalse(Path(archivo).exists())


class TallesTest(LabTestCase):
    def setUp(self):
        super().setUp()
        plantilla = SizeTemplate.objects.create(name="Remera")
        for talle, pecho in ((self.s, 53), (self.m, 60)):
            SizeTemplateItem.objects.create(template=plantilla, size=talle, chest_width_cm=pecho, total_length_cm=70, shoulder_width_cm=50)
        self.remera.size_template = plantilla
        self.remera.save()

    def test_recomienda_segun_el_cuerpo(self):
        self.assertEqual(utils.calculate_size_and_prompt(self.remera, 165, 55, "ajustado")[0], "S")
        self.assertEqual(utils.calculate_size_and_prompt(self.remera, 185, 95, "oversize")[0], "M")

    def test_respeta_el_talle_elegido_y_avisa_cual_es_el_ideal(self):
        talle, texto, _, datos = utils.calculate_size_and_prompt(self.remera, 185, 95, "oversize", "S")
        self.assertEqual((talle, datos["ideal_size"], datos["user_forced_size"]), ("S", "M", True))
        self.assertIn("recomendado por JPEX es el M", texto)

    def test_un_talle_inventado_vuelve_al_ideal(self):
        self.probar(requested_size="XXXL")
        self.assertIn(TryOnSession.objects.get().recommended_size, ("S", "M"))


class MotoresTest(LabTestCase):
    """La cascada de motores, sin salir a internet."""

    def setUp(self):
        super().setUp()
        self.remera.image.save("r.png", foto())
        con_ia = override_settings(LAB_IA_ACTIVA=True)
        con_ia.enable()
        self.addCleanup(con_ia.disable)

    def test_si_falla_el_primero_sigue_con_el_segundo(self):
        import os

        from django.conf import settings

        os.makedirs(settings.PRIVADO_ROOT, exist_ok=True)
        salida = os.path.join(settings.PRIVADO_ROOT, "salida.png")
        with open(salida, "wb") as f:
            f.write(foto().read())
        with mock.patch.object(utils, "_llamar", side_effect=[RuntimeError("ocupado"), (salida, salida)]) as llamar, \
                self.assertLogs("laboratory.utils", "WARNING"):
            r = self.probar()
        self.assertEqual([c.args[0] for c in llamar.call_args_list], ["yisol/IDM-VTON", "Nymbo/Virtual-Try-On"])
        prueba = TryOnSession.objects.get()
        self.assertTrue(prueba.result_image)
        self.assertContains(self.client.get(r.url), reverse("lab_foto", args=[prueba.pk, "resultado"]))

    def test_si_fallan_todos_igual_recomienda_el_talle_y_no_muestra_el_error_tecnico(self):
        with mock.patch.object(utils, "_llamar", side_effect=RuntimeError("secreto interno")), \
                self.assertLogs("laboratory.utils", "WARNING"):
            r = self.client.get(self.probar().url)
        self.assertContains(r, "La imagen no salió esta vez")
        self.assertNotContains(r, "secreto interno")

    def test_el_cliente_de_gradio_acepta_los_parametros_que_le_pasamos(self):
        """Con gradio_client nuevo, `hf_token` dejó de existir y rompía los tres motores."""
        import inspect

        from gradio_client import Client

        parametros = inspect.signature(Client.__init__).parameters
        for nombre in ("token", "verbose", "download_files", "httpx_kwargs"):
            self.assertIn(nombre, parametros)


class BuscadorTest(TiendaTestCase):
    def test_busca_y_exige_dos_letras(self):
        url = reverse("live_search_api")
        self.assertEqual(self.client.get(url, {"q": "too"}).json()["results"][0]["price"], 10000)
        self.assertEqual(self.client.get(url, {"q": "t"}).json()["results"], [])
