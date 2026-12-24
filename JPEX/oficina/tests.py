from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings
from django.urls import get_resolver, reverse
from django.utils import timezone

from config.permisos import ATENDER, OFICINA
from config.pruebas import TiendaTestCase
from oficina import numeros
from oficina.models import CategoriaGasto, Empleado, Gasto, RegistroCambio
from pedidos import servicios
from pedidos.models import EFECTIVO, TRANSFERENCIA, Opinion, Pedido

HOY = timezone.localdate


class DireccionDeImportsTest(SimpleTestCase):
    """products ← laboratory ← pedidos ← oficina. Ninguna app importa de una que está más adelante."""

    def test_cada_app_importa_solo_de_las_anteriores(self):
        orden = ["products", "laboratory", "pedidos", "oficina"]
        for i, app in enumerate(orden):
            for archivo in (Path(settings.BASE_DIR) / app).rglob("*.py"):
                if "migrations" in archivo.parts:
                    continue
                for otra in orden[i + 1:]:
                    self.assertNotRegex(archivo.read_text(encoding="utf-8"), rf"(?m)^\s*(from|import) {otra}\b", str(archivo))


class PermisosTest(TiendaTestCase):
    """Recorre todas las rutas del personal: si alguien agrega una sin protección, el test lo nota."""

    PUBLICAS = {"home", "catalog", "catalog_by_category", "detail", "favoritos", "nuevo", "seguimiento", "opinar",
                "avisame", "arrepentimiento"}

    def rutas(self):
        for incluida in get_resolver().url_patterns:
            if getattr(incluida, "app_name", None) in ("products", "pedidos", "oficina"):
                for ruta in incluida.url_patterns:
                    if ruta.name not in self.PUBLICAS:
                        args = [1] * len(ruta.pattern.converters)
                        yield reverse(f"{incluida.app_name}:{ruta.name}", args=args), getattr(ruta.callback, "permiso", None), incluida.app_name

    def test_toda_ruta_del_personal_pide_permiso(self):
        rutas = list(self.rutas())
        self.assertGreater(len(rutas), 35)
        for url, permiso, app in rutas:
            with self.subTest(url):
                self.assertEqual(permiso, OFICINA if app == "oficina" else ATENDER)
                self.assertEqual(self.client.get(url).status_code, 302)  # sin sesión, al login

    def test_recepcion_no_entra_a_lo_del_duenio(self):
        self.entrar("Recepción")
        self.assertEqual(self.client.get("/hoy/").status_code, 200)
        for url, permiso, _ in self.rutas():
            if permiso == OFICINA:
                self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertNotContains(self.client.get("/hoy/"), "/numeros/")

    def test_el_duenio_entra_a_todo(self):
        self.entrar("Dueño")
        for url in ("/hoy/", "/numeros/", "/gastos/", "/personal/", "/cupones/", "/opiniones/", "/historial/", "/prendas/", "/prendas/nueva/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_login(self):
        self.usuario("Recepción")
        r = self.client.post(reverse("login"), {"username": "recepción", "password": "clave-larga-1"})
        self.assertRedirects(r, "/hoy/")
        self.client.post(reverse("logout"))
        self.assertContains(self.client.post(reverse("login"), {"username": "recepción", "password": "mala"}), "alert-danger")


class EmpleadosTest(TiendaTestCase):
    def empleado(self, **mas):
        return Empleado.objects.create(**{"nombre": "Leo Paz", "dni": "30111222", "puesto": Empleado.RECEPCION, "sueldo": 1, **mas})

    def test_validaciones(self):
        bien = {"nombre": "Leo", "dni": "30111222", "puesto": "recepcion", "sueldo": 0}
        Empleado(**bien).full_clean()
        for malo in ({"dni": "30.111.222"}, {"dni": "1"}, {"nombre": " "}, {"sueldo": -1}, {"ingreso": HOY() + timedelta(1)}):
            with self.subTest(malo), self.assertRaises(ValidationError):
                Empleado(**{**bien, **malo}).full_clean()

    def test_dar_acceso_cambiar_puesto_y_baja(self):
        self.entrar("Dueño")
        e = self.empleado()
        self.client.post(reverse("oficina:dar_acceso", args=[e.pk]), {"username": "leo", "password1": "guitarra-88", "password2": "guitarra-88"})
        leo = User.objects.get(username="leo")
        self.assertTrue(leo.has_perm(ATENDER) and not leo.has_perm(OFICINA))
        self.client.post(reverse("oficina:editar_empleado", args=[e.pk]), {"nombre": "Leo Paz", "dni": "30111222", "puesto": "deposito", "sueldo": 1, "ingreso": HOY()})
        self.assertFalse(User.objects.get(username="leo").is_active)
        self.client.post(reverse("oficina:editar_empleado", args=[e.pk]), {"nombre": "Leo Paz", "dni": "30111222", "puesto": "duenio", "sueldo": 1, "ingreso": HOY()})
        self.assertTrue(User.objects.get(username="leo").has_perm(OFICINA))
        self.client.post(reverse("oficina:estado_empleado", args=[e.pk]))
        e.refresh_from_db()
        self.assertEqual((e.activo, e.egreso, e.usuario.is_active), (False, HOY(), False))

    def test_nadie_se_da_de_baja_ni_se_cambia_el_puesto(self):
        yo = self.entrar("Dueño")
        e = self.empleado(puesto=Empleado.DUENIO, usuario=yo)
        self.client.post(reverse("oficina:estado_empleado", args=[e.pk]))
        self.client.post(reverse("oficina:editar_empleado", args=[e.pk]), {"nombre": "Yo", "dni": "30111222", "puesto": "deposito", "sueldo": 0, "ingreso": HOY()})
        e.refresh_from_db()
        self.assertEqual((e.activo, e.puesto), (True, Empleado.DUENIO))

    def test_una_clave_facil_no_sirve(self):
        self.entrar("Dueño")
        self.client.post(reverse("oficina:dar_acceso", args=[self.empleado().pk]), {"username": "leo", "password1": "12345678", "password2": "12345678"})
        self.assertFalse(User.objects.filter(username="leo").exists())


class GastosTest(TiendaTestCase):
    def test_alta_con_categoria_nueva_y_errores(self):
        self.entrar("Dueño")
        url, base = reverse("oficina:crear_gasto"), {"fecha": HOY(), "monto": 500}
        self.client.post(url, {**base, "categoria_nueva": "Envíos"})
        cat = CategoriaGasto.objects.get()
        for malo in ({}, {"categoria": cat.pk, "categoria_nueva": "Otra"}, {"categoria_nueva": "ENVIOS"},
                     {"categoria": cat.pk, "monto": 0}, {"categoria": cat.pk, "fecha": HOY() + timedelta(1)}):
            with self.subTest(malo):
                self.assertEqual(self.client.post(url, {**base, **malo}).status_code, 200)
        self.assertEqual((Gasto.objects.count(), CategoriaGasto.objects.count()), (1, 1))

    def test_anular_no_borra_y_deja_de_sumar(self):
        self.entrar("Dueño")
        g = Gasto.objects.create(categoria=CategoriaGasto.objects.create(nombre="Local"), monto=900)
        self.assertEqual(numeros.resumen(HOY(), HOY())["salio"], 900)
        self.client.post(reverse("oficina:anular_gasto", args=[g.pk]))
        self.assertEqual((Gasto.objects.count(), numeros.resumen(HOY(), HOY())["salio"]), (1, 0))


class NumerosTest(TiendaTestCase):
    def vender(self, forma):
        return servicios.vender_en_mostrador([(self.en_m, "", 1)], forma)

    def test_entro_menos_devoluciones_y_gastos(self):
        self.vender(EFECTIVO)
        devuelto = self.vender(TRANSFERENCIA)
        Gasto.objects.create(categoria=CategoriaGasto.objects.create(nombre="Local"), monto=3000)
        r = numeros.resumen(HOY(), HOY())
        self.assertEqual((r["entro"], r["quedo"], r["ventas"], r["promedio"]), (18500, 15500, 2, 9250))
        servicios.cancelar(devuelto, plata_devuelta=True)
        r = numeros.resumen(HOY(), HOY())
        self.assertEqual((r["entro"], r["ventas"], dict(r["por_forma"])["Transferencia"]), (10000, 1, 0))

    def test_los_tramos_cubren_el_periodo_sin_pisarse(self):
        for dias in (0, 6, 44, 45, 365):
            desde = HOY() - timedelta(dias)
            tramos = numeros._tramos(desde, HOY())
            self.assertEqual((tramos[0][1], tramos[-1][2]), (desde, HOY()))
            for a, b in zip(tramos, tramos[1:]):
                self.assertEqual(a[2] + timedelta(1), b[1])

    def test_tope_del_eje(self):
        self.assertEqual([numeros.tope_redondo(n) for n in (0, 1, 1500, 2001, 60000)], [1, 1, 2000, 5000, 100000])

    def test_aporte_del_lab(self):
        self.assertIsNone(numeros.lab(HOY(), HOY())["porcentaje_ventas"])
        for probadas, calce in (({self.remera.pk}, Opinion.JUSTO), ((), Opinion.CHICO)):
            p = servicios.confirmar(servicios.crear_pedido(Pedido(nombre="Ana", telefono="2215551234"), [(self.en_m, "", 1)], probadas))
            servicios.cobrar(p, EFECTIVO)
            o = Opinion(item=servicios.entregar(p).items.get(), puntaje=4, calce=calce)
            o.full_clean()
            o.save()
        lab = numeros.lab(HOY(), HOY())
        self.assertEqual((lab["porcentaje_ventas"], lab["acierto"], lab["opinaron"]), (50, 100, 1))

    def test_periodos_invalidos_avisan(self):
        self.entrar("Dueño")
        for q in ("desde=2026-05-01&hasta=2026-01-01", "desde=2020-01-01&hasta=2026-01-01", "desde=ayer"):
            r = self.client.get(f"/numeros/?{q}")
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, "alert-danger")


class HistorialTest(TiendaTestCase):
    def test_anota_al_personal_y_no_a_los_visitantes(self):
        self.assertEqual(RegistroCambio.objects.count(), 0)
        self.entrar()
        self.client.post(reverse("products:mover_stock", args=[self.en_m.pk]), {"accion": "agregar", "cantidad": 1, "motivo": "ingreso"})
        self.client.post(reverse("products:editar_prenda", args=[self.remera.pk]), {"name": "Remera Tool", "category": self.categoria.pk, "price": 15000})
        frases = " ".join(str(r) for r in RegistroCambio.objects.all())
        self.assertIn("recepción cargó movimiento de stock", frases)
        self.assertIn("$ 15000", frases)


class DemoTest(TiendaTestCase):
    def test_no_pisa_una_tienda_con_prendas(self):
        with self.assertRaises(CommandError):
            call_command("cargar_demo")

    @override_settings(DEMO_CLAVE="demo2026", DEBUG=True)
    def test_carga_en_una_base_vacia(self):
        self.remera.delete()
        self.categoria.delete()
        self.s.delete()
        self.m.delete()
        salida = StringIO()
        call_command("cargar_demo", stdout=salida)
        self.assertRegex(salida.getvalue(), r"20 prendas, \d+ pedidos")
        self.assertTrue(User.objects.get(username="duenio").has_perm(OFICINA))
