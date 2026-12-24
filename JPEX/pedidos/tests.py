import json
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from config.pruebas import TiendaTestCase
from pedidos import servicios
from pedidos.models import (
    EFECTIVO, TRANSFERENCIA, Arrepentimiento, AvisoStock, Cupon, Opinion, Pago, Pedido,
)
from products import stock
from products.models import MovimientoStock


class PedidosTestCase(TiendaTestCase):
    def pedido(self, cantidad=2, forma=EFECTIVO, **mas):
        datos = {"nombre": "Ana Ruiz", "telefono": "221 555-1234", "forma_pago": forma, **mas}
        return servicios.crear_pedido(Pedido(**datos), [(self.en_m, "", cantidad)])

    def cupon(self, **mas):
        hoy = timezone.localdate()
        return Cupon.objects.create(**{"codigo": "RECITAL20", "porcentaje": 20, "desde": hoy, "hasta": hoy, **mas})

    def hay(self):
        self.en_m.refresh_from_db()
        return self.en_m.stock

    def pago(self, **mas):
        p = servicios.confirmar(self.pedido(**mas))
        servicios.cobrar(p, p.forma_pago, "Ana")
        return p


class CarritoTest(PedidosTestCase):
    def linea(self, **c):
        return {"id": self.remera.pk, "size": "M", "color": "", "qty": 1, **c}

    def test_valido_y_suma_repetidas(self):
        lineas = servicios.leer_carrito(json.dumps([self.linea(), self.linea(qty=2, color="inventado")]))
        self.assertEqual(lineas, [(self.en_m, "", 3)])

    def test_invalidos(self):
        for malo in ("", "[]", "{", "5", "null", '["x"]', '[{"id": 1}]', json.dumps([self.linea(id="1 OR 1=1")]),
                     json.dumps([self.linea(size="XXL")]), json.dumps([self.linea()] * 21), '[{"id":1,"size":"M","qty":1e999}]'):
            with self.subTest(malo[:40]), self.assertRaises(ValidationError):
                servicios.leer_carrito(malo)

    def test_cantidad_fuera_de_rango(self):
        for cantidad in (0, -3, 6):
            with self.subTest(cantidad), self.assertRaises(ValidationError):
                self.pedido(cantidad)
        self.assertEqual(Pedido.objects.count(), 0)


class ReglasTest(PedidosTestCase):
    def test_r1_el_precio_lo_pone_el_servidor(self):
        r = self.client.post(reverse("pedidos:nuevo"), {
            "nombre": "Ana Ruiz", "telefono": "2215551234", "entrega": "retiro", "forma_pago": "efectivo",
            "carrito": json.dumps([{"id": self.remera.pk, "size": "M", "qty": 1, "price": 1, "total": 1}])})
        p = Pedido.objects.get()
        self.assertRedirects(r, reverse("pedidos:seguimiento", args=[p.token]))
        self.assertEqual(p.total, 10000)

    def test_r2_el_stock_se_descuenta_al_confirmar_y_vuelve_al_cancelar(self):
        p = self.pedido()
        self.assertEqual(self.hay(), 5)
        p = servicios.confirmar(p)
        self.assertEqual(self.hay(), 3)
        servicios.cancelar(p)
        self.assertEqual(self.hay(), 5)

    def test_r2_dos_pedidos_por_las_mismas_unidades(self):
        uno, otro = self.pedido(3), self.pedido(3)
        servicios.confirmar(uno)
        with self.assertRaisesMessage(ValidationError, "No alcanza el stock"):
            servicios.confirmar(otro)
        otro.refresh_from_db()
        self.assertEqual((otro.estado, self.hay()), (Pedido.NUEVO, 2))

    def test_no_se_confirma_dos_veces(self):
        p = self.pedido()
        servicios.confirmar(p)
        with self.assertRaises(ValidationError):
            servicios.confirmar(p)  # la copia vieja todavía dice "nuevo"
        self.assertEqual(self.hay(), 3)

    def test_r3_vale_el_descuento_mayor(self):
        self.assertEqual(self.pedido(1, TRANSFERENCIA).total, 8500)
        self.assertEqual(self.pedido(1, TRANSFERENCIA, cupon=self.cupon()).total, 8000)
        self.assertEqual(self.pedido(1, TRANSFERENCIA, cupon=self.cupon(codigo="CHICO", porcentaje=5)).total, 8500)
        self.assertEqual(self.pedido(1, EFECTIVO).total, 10000)

    def test_r4_no_se_entrega_sin_cobrar(self):
        p = servicios.confirmar(self.pedido())
        with self.assertRaisesMessage(ValidationError, "falta cobrar"):
            servicios.entregar(p)
        servicios.cobrar(p, EFECTIVO)
        self.assertEqual(servicios.entregar(p).estado, Pedido.ENTREGADO)

    def test_cobrar_de_otra_forma_recalcula_y_no_se_cobra_dos_veces(self):
        p = servicios.confirmar(self.pedido(1, TRANSFERENCIA))
        self.assertEqual(servicios.cobrar(p, EFECTIVO).monto, 10000)
        with self.assertRaises(ValidationError):
            servicios.cobrar(p, EFECTIVO)
        self.assertEqual(Pago.objects.count(), 1)

    def test_no_se_cobra_un_pedido_sin_confirmar(self):
        with self.assertRaises(ValidationError):
            servicios.cobrar(self.pedido(), EFECTIVO)

    def test_r5_cancelar_un_pedido_pago_exige_devolver(self):
        p = self.pago()
        with self.assertRaisesMessage(ValidationError, "devolviste la plata"):
            servicios.cancelar(p)
        servicios.cancelar(p, "Ana", plata_devuelta=True)
        self.assertEqual(Pedido.objects.get().cobrado, 0)
        self.assertEqual(self.hay(), 5)

    def test_agregar_y_quitar_prendas_de_un_pedido_confirmado(self):
        p = servicios.confirmar(self.pedido(1))
        servicios.stock.mover(self.en_s, 2, MovimientoStock.INGRESO)
        p = servicios.agregar_item(p, self.en_s, 2)
        self.en_s.refresh_from_db()
        self.assertEqual((p.total, self.en_s.stock), (30000, 0))
        p = servicios.quitar_item(p, p.items.last().pk)
        self.en_s.refresh_from_db()
        self.assertEqual((p.total, self.en_s.stock), (10000, 2))
        with self.assertRaisesMessage(ValidationError, "única prenda"):
            servicios.quitar_item(p, p.items.get().pk)

    def test_un_pedido_pago_no_se_edita(self):
        p = self.pago()
        for accion in (lambda: servicios.agregar_item(p, self.en_m, 1), lambda: servicios.quitar_item(p, p.items.get().pk)):
            with self.assertRaisesMessage(ValidationError, "ya está pago"):
                accion()

    def test_agregar_a_un_pedido_nuevo_cuenta_lo_que_ya_tenia(self):
        with self.assertRaises(ValidationError):
            servicios.agregar_item(self.pedido(4), self.en_m, 2)

    def test_venta_en_mostrador_es_todo_o_nada(self):
        p = servicios.vender_en_mostrador([(self.en_m, "", 2)], TRANSFERENCIA, quien="Ana")
        self.assertEqual((p.estado, p.total, self.hay()), (Pedido.ENTREGADO, 17000, 3))
        with self.assertRaises(ValidationError):
            servicios.vender_en_mostrador([(self.en_m, "", 9)], EFECTIVO)
        self.assertEqual(Pedido.objects.count(), 1)


class ValidacionesTest(PedidosTestCase):
    def test_datos_de_contacto(self):
        self.pedido()
        for malo in ({"nombre": " "}, {"nombre": "123"}, {"telefono": ""}, {"telefono": "abc"}, {"telefono": "12"},
                     {"entrega": "envio", "direccion": "x"}):
            with self.subTest(malo), self.assertRaises(ValidationError):
                self.pedido(**malo)

    def test_cupones_que_no_sirven(self):
        hoy = timezone.localdate()
        self.cupon()
        self.assertIsNotNone(servicios.buscar_cupon(" recital20 "))
        self.cupon(codigo="VENCIDO", desde=hoy - timedelta(9), hasta=hoy - timedelta(1))
        self.cupon(codigo="FUTURO", desde=hoy + timedelta(1), hasta=hoy + timedelta(9))
        self.cupon(codigo="APAGADO", activo=False)
        usado = self.cupon(codigo="USADO", usos_maximos=1)
        self.pedido(1, cupon=usado)
        for codigo in ("VENCIDO", "FUTURO", "APAGADO", "USADO", "NOEXISTE"):
            with self.subTest(codigo), self.assertRaises(ValidationError):
                servicios.buscar_cupon(codigo)

    def test_cupon_mal_armado(self):
        hoy = timezone.localdate()
        for malo in ({"codigo": "con espacio"}, {"porcentaje": 90}, {"porcentaje": 0}, {"hasta": hoy - timedelta(1)}):
            with self.subTest(malo), self.assertRaises(ValidationError):
                Cupon(**{"codigo": "OK", "porcentaje": 10, "desde": hoy, "hasta": hoy, **malo}).full_clean()

    def test_un_robot_no_hace_pedidos(self):
        self.client.post(reverse("pedidos:nuevo"), {
            "nombre": "Bot", "telefono": "2215551234", "entrega": "retiro", "forma_pago": "efectivo", "web": "http://spam",
            "carrito": json.dumps([{"id": self.remera.pk, "size": "M", "qty": 1}])})
        self.assertEqual(Pedido.objects.count(), 0)


class PublicoTest(PedidosTestCase):
    def test_opina_solo_quien_recibio_la_prenda_y_una_vez(self):
        p = self.pago()
        url = reverse("pedidos:opinar", args=[p.token, p.items.get().pk])
        datos = {"puntaje": 5, "calce": "justo", "texto": "<script>x</script>"}
        self.client.post(url, datos)
        self.assertEqual(Opinion.objects.count(), 0)
        servicios.entregar(p)
        self.client.post(url, datos)
        self.client.post(url, datos)
        self.assertEqual(Opinion.objects.count(), 1)
        self.assertNotContains(self.client.get("/producto/remera-tool/"), "Cómo le quedó")  # falta aprobarla
        Opinion.objects.update(publicada=True)
        r = self.client.get("/producto/remera-tool/")
        self.assertContains(r, "Cómo le quedó")
        self.assertNotContains(r, "<script>x</script>")

    def test_no_se_opina_con_el_link_de_otro(self):
        mio, ajeno = self.pago(cantidad=1), self.pago(cantidad=1)
        r = self.client.post(reverse("pedidos:opinar", args=[mio.token, ajeno.items.get().pk]), {"puntaje": 1, "calce": "chico"})
        self.assertEqual(r.status_code, 404)

    def test_avisame_solo_si_esta_agotado_y_sin_repetir(self):
        datos = {"nombre": "Leo", "telefono": "2215551234"}
        for _ in range(2):
            self.client.post(reverse("pedidos:avisame", args=[self.en_s.pk]), datos)
        self.client.post(reverse("pedidos:avisame", args=[self.en_m.pk]), datos)
        self.client.post(reverse("pedidos:avisame", args=[self.en_s.pk]), {**datos, "telefono": "x"})
        self.assertEqual(AvisoStock.objects.count(), 1)
        self.assertFalse(servicios.resumen_de_hoy()["avisos"])
        servicios.stock.mover(self.en_s, 1, MovimientoStock.INGRESO)
        self.assertEqual(len(servicios.resumen_de_hoy()["avisos"]), 1)

    def test_arrepentimiento_da_un_codigo_sin_cuenta(self):
        r = self.client.post(reverse("pedidos:arrepentimiento"), {"pedido_codigo": "jpx-abc", "nombre": "Leo", "telefono": "2215551234"})
        self.assertContains(r, Arrepentimiento.objects.get().codigo)

    def test_el_seguimiento_no_se_adivina_y_marca_probada_en_lab(self):
        self.assertEqual(self.client.get("/pedido/00000000-0000-0000-0000-000000000000/").status_code, 404)
        p = servicios.crear_pedido(Pedido(nombre="Ana", telefono="2215551234"), [(self.en_m, "", 1)], {self.remera.pk})
        self.assertTrue(p.items.get().probada_en_lab)
        self.assertContains(self.client.get(reverse("pedidos:seguimiento", args=[p.token])), p.codigo)


class RecepcionTest(PedidosTestCase):
    def test_recorrido_completo_por_pantalla(self):
        self.entrar()
        p = self.pedido()
        ir = lambda accion, **d: self.client.post(reverse(f"pedidos:{accion}", args=[p.pk]), d)
        ir("confirmar")
        ir("cobrar", forma="efectivo")  # falta marcar que se revisó
        self.assertEqual(Pago.objects.count(), 0)
        ir("cobrar", forma="efectivo", revisado="on")
        ir("marcar_listo")
        ir("entregar")
        p.refresh_from_db()
        self.assertEqual(p.estado, Pedido.ENTREGADO)
        for url in (p.get_absolute_url(), reverse("pedidos:hoy"), reverse("pedidos:listar") + "?q=ana&estado=entregado"):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_vender_en_el_local(self):
        self.entrar()
        base = {"form-TOTAL_FORMS": 5, "form-INITIAL_FORMS": 0, "forma": "efectivo", **{f"form-{i}-cantidad": 1 for i in range(5)}}
        self.assertContains(self.client.post(reverse("pedidos:mostrador"), base), "Elegí al menos una prenda")
        self.client.post(reverse("pedidos:mostrador"), {**base, "form-0-variante": self.en_m.pk, "form-1-variante": self.en_m.pk})
        self.assertEqual((Pedido.objects.get().total, self.hay()), (20000, 3))

    def test_en_el_local_el_unico_limite_es_el_stock(self):
        self.entrar()
        stock.mover(self.en_m, 95, MovimientoStock.INGRESO)
        venta = {"form-TOTAL_FORMS": 40, "form-INITIAL_FORMS": 0, "forma": "efectivo",
                 **{f"form-{i}-cantidad": 2 for i in range(40)}, **{f"form-{i}-variante": self.en_m.pk for i in range(40)}}
        self.client.post(reverse("pedidos:mostrador"), venta)
        self.assertEqual((Pedido.objects.get().items.get().cantidad, self.hay()), (80, 20))
        self.assertContains(self.client.post(reverse("pedidos:mostrador"), venta), "quedan 20")
        self.assertEqual((Pedido.objects.count(), self.hay()), (1, 20))

    def test_en_la_pagina_son_hasta_10_por_prenda(self):
        def carrito(n):
            return json.dumps([{"id": self.en_m.product_id, "size": self.en_m.size.name, "qty": n}])
        self.assertEqual(servicios.leer_carrito(carrito(10))[0][2], 10)
        with self.assertRaises(ValidationError):
            servicios.leer_carrito(carrito(11))
