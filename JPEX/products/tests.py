from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from config.pruebas import TiendaTestCase, foto
from products import stock
from products.models import Category, Color, MovimientoStock, Product, Variante


class ModelosTest(TiendaTestCase):
    def test_precio_tiene_que_ser_mayor_que_cero(self):
        self.remera.full_clean()
        for precio in (0, -1):
            self.remera.price = precio
            with self.assertRaises(ValidationError):
                self.remera.full_clean()

    def test_categoria_repetida_sin_mirar_mayusculas_ni_acentos(self):
        Category(name="Buzos", slug="buzos").full_clean()
        with self.assertRaises(ValidationError):
            Category(name=" RÉMERAS ", slug="otra").full_clean()

    def test_color_hexadecimal(self):
        Color(name="Rojo", hex_code="#ff0000").full_clean()
        with self.assertRaises(ValidationError):
            Color(name="Malo", hex_code="red;x").full_clean()

    def test_la_base_no_acepta_stock_negativo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Variante.objects.filter(pk=self.en_m.pk).update(stock=-1)


class StockTest(TiendaTestCase):
    def test_agregar_y_quitar_deja_el_movimiento(self):
        stock.mover(self.en_m, 3, MovimientoStock.INGRESO, "Ana")
        mov = stock.mover(self.en_m, -1, MovimientoStock.ROTURA, "Ana")
        self.assertEqual((self.en_m.stock, mov.quedo, mov.quien), (7, 7, "Ana"))

    def test_no_se_puede_quitar_mas_de_lo_que_hay(self):
        with self.assertRaisesMessage(ValidationError, "quedan 5"):
            stock.mover(self.en_m, -6, MovimientoStock.AJUSTE)
        self.en_m.refresh_from_db()
        self.assertEqual(self.en_m.stock, 5)

    def test_motivo_y_signo_tienen_que_coincidir(self):
        for cantidad, motivo in ((-1, MovimientoStock.INGRESO), (1, MovimientoStock.ROTURA), (0, MovimientoStock.AJUSTE)):
            with self.assertRaises(ValidationError):
                stock.mover(self.en_m, cantidad, motivo)

    def test_quitar_talle_solo_sin_unidades(self):
        with self.assertRaises(ValidationError):
            stock.quitar_talle(self.en_m)
        stock.quitar_talle(self.en_s)
        self.assertEqual([t.name for t in self.remera.sizes.all()], ["M"])


class TiendaPublicaTest(TiendaTestCase):
    def test_paginas_publicas(self):
        for url in ("/", "/catalogo/", "/catalogo/remeras/", "/producto/remera-tool/", "/favoritos/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_filtro_por_talle_muestra_solo_con_stock(self):
        self.assertContains(self.client.get("/catalogo/?talle=M"), "Remera Tool")
        self.assertNotContains(self.client.get("/catalogo/?talle=S"), "Remera Tool")

    def test_filtros_raros_no_rompen(self):
        r = self.client.get("/catalogo/", {"orden": "password", "talle": "x'", "q": "<b>"})
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'value="<b>"')
        self.assertEqual(self.client.get("/favoritos/?ids=1,abc,²,-3").status_code, 200)

    def test_una_prenda_quitada_no_se_ve(self):
        Product.objects.update(available=False)
        self.assertEqual(self.client.get("/producto/remera-tool/").status_code, 404)
        self.assertEqual(self.client.get(f"/favoritos/?ids={self.remera.pk}").context["products"].count(), 0)


class GestionTest(TiendaTestCase):
    def test_recepcion_agrega_una_prenda_con_stock(self):
        self.entrar()
        r = self.client.post(reverse("products:crear_prenda"), {
            "name": "Remera Tool", "category": self.categoria.pk, "price": 20000, "image": foto(), f"talle_{self.s.pk}": 4})
        nueva = Product.objects.exclude(pk=self.remera.pk).get()
        self.assertRedirects(r, reverse("products:detalle_prenda", args=[nueva.pk]))
        self.assertEqual((nueva.slug, nueva.stock_total, nueva.variantes.count()), ("remera-tool-2", 4, 1))

    def test_alta_invalida_no_guarda(self):
        self.entrar()
        base = {"name": "X", "category": self.categoria.pk, "price": 100}
        sin_talle = self.client.post(reverse("products:crear_prenda"), base)
        self.assertContains(sin_talle, "al menos un talle")
        falsa = foto()
        falsa.file.seek(0)
        falsa.file.write(b"esto no es una foto")
        falsa.file.seek(0)
        self.client.post(reverse("products:crear_prenda"), {**base, f"talle_{self.s.pk}": 1, "image": falsa})
        self.client.post(reverse("products:crear_prenda"), {**base, f"talle_{self.s.pk}": -1})
        self.assertEqual(Product.objects.count(), 1)

    def test_mover_stock_desde_la_pantalla(self):
        self.entrar()
        url = reverse("products:mover_stock", args=[self.en_m.pk])
        self.client.post(url, {"accion": "agregar", "cantidad": 2, "motivo": "ingreso"})
        self.client.post(url, {"accion": "quitar", "cantidad": 1, "motivo": "rotura"})
        self.client.post(url, {"accion": "quitar", "cantidad": 1, "motivo": "ingreso"})  # no corresponde
        self.client.post(url, {"accion": "quitar", "cantidad": 99, "motivo": "ajuste"})  # no alcanza
        self.en_m.refresh_from_db()
        self.assertEqual(self.en_m.stock, 6)

    def test_quitar_de_la_tienda_y_volver_a_publicar(self):
        self.entrar()
        url = reverse("products:quitar_prenda", args=[self.remera.pk])
        self.client.get(url)
        self.remera.refresh_from_db()
        self.assertTrue(self.remera.available)  # el GET solo pregunta
        self.client.post(url)
        self.remera.refresh_from_db()
        self.assertFalse(self.remera.available)
        self.client.post(url)
        self.remera.refresh_from_db()
        self.assertTrue(self.remera.available)

    def test_agregar_y_quitar_talle_desde_la_pantalla(self):
        self.entrar()
        self.client.post(reverse("products:quitar_talle", args=[self.en_s.pk]))
        self.assertEqual(self.remera.variantes.count(), 1)
        self.client.post(reverse("products:agregar_talle", args=[self.remera.pk]), {"talle": self.s.pk})
        self.assertEqual(self.remera.variantes.count(), 2)

    def test_editar_no_cambia_la_direccion(self):
        self.entrar()
        self.client.post(reverse("products:editar_prenda", args=[self.remera.pk]), {
            "name": "Otro nombre", "category": self.categoria.pk, "price": 12000})
        self.remera.refresh_from_db()
        self.assertEqual((self.remera.name, self.remera.slug), ("Otro nombre", "remera-tool"))
