"""Las reglas de los pedidos. Las vistas solo llaman a estas funciones.

R1. El precio y el total los calcula el servidor. Lo que manda el navegador es solo prenda, talle, color y cantidad.
R2. Un pedido nuevo no toca el stock. Al confirmarlo se descuenta; al cancelarlo, vuelve.
R3. Los descuentos no se suman: entre transferencia y cupón vale el mayor.
R4. No se entrega sin cobrar, y un pedido pago no se puede cambiar.
R5. Cancelar un pedido pago exige haber devuelto la plata, y queda anotado.

Cada función que cambia algo es una transacción: si una regla falla, lanza ValidationError y no se guarda nada.
"""
import json
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from products import stock
from products.models import MovimientoStock, Variante

from .models import (
    TRANSFERENCIA, Arrepentimiento, AvisoStock, Cupon, ItemPedido, Opinion, Pago, Pedido,
)

# Topes solo para los pedidos de la página. En el local y en Recepción el único límite es el stock.
MAXIMO_LINEAS = 20
MAXIMO_UNIDADES = 10


# ---------------------------------------------------------------- armar el pedido

def leer_carrito(texto):
    """Pasa el carrito del navegador (JSON) a [(variante, color, cantidad)]. No confía en nada de lo que llega."""
    vacio = ValidationError("Tu carrito está vacío. Agregá una prenda para hacer el pedido.")
    try:
        crudo = json.loads(texto or "[]")
        pedidas = [(int(i["id"]), str(i["size"])[:10], str(i.get("color") or "")[:50], int(i["qty"])) for i in crudo]
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise ValidationError("No pudimos leer el carrito. Vacialo y volvé a agregar las prendas.")
    if not pedidas:
        raise vacio
    if len(pedidas) > MAXIMO_LINEAS:
        raise ValidationError(f"Son hasta {MAXIMO_LINEAS} prendas distintas por pedido.")

    lineas = {}
    for producto_id, talle, color, cantidad in pedidas:
        variante = Variante.objects.select_related("product", "size").filter(
            product_id=producto_id, size__name=talle, product__available=True).first()
        if variante is None:
            raise ValidationError("Una de las prendas del carrito ya no está disponible. Quitala y volvé a probar.")
        colores = {c.name for c in variante.product.colors.all()} | {variante.product.color}
        clave = (variante, color if color in colores else "")
        lineas[clave] = lineas.get(clave, 0) + cantidad
        if lineas[clave] > MAXIMO_UNIDADES:
            raise ValidationError(f"Son hasta {MAXIMO_UNIDADES} unidades por prenda. Para más, escribinos por WhatsApp.")
    return [(variante, color, cantidad) for (variante, color), cantidad in lineas.items()]


def revisar_stock(lineas):
    """Que alcance para todas las líneas juntas (dos colores del mismo talle comparten el stock)."""
    pedidas = {}
    for variante, _, cantidad in lineas:
        if cantidad < 1:
            raise ValidationError("La cantidad tiene que ser 1 o más.")
        pedidas[variante] = pedidas.get(variante, 0) + cantidad
    faltan = [v for v, cantidad in pedidas.items() if cantidad > v.stock]
    if faltan:
        raise ValidationError([
            f"{v.product.name} en talle {v.size.name}: " + (f"quedan {v.stock}." if v.stock else "se agotó.")
            for v in faltan
        ])


def buscar_cupon(codigo):
    """El cupón, si sirve hoy. Vacío no es un error."""
    codigo = (codigo or "").strip().upper()
    if not codigo:
        return None
    cupon = Cupon.objects.filter(codigo=codigo).first()
    if cupon is None:
        raise ValidationError("No encontramos ese cupón. Revisá que esté bien escrito.")
    if motivo := cupon.motivo_no_sirve():
        raise ValidationError(motivo)
    return cupon


def mejor_descuento(forma_pago, cupon):
    """R3: el mayor entre el de transferencia y el del cupón."""
    transferencia = settings.DESCUENTO_TRANSFERENCIA if forma_pago == TRANSFERENCIA else 0
    return max(transferencia, cupon.porcentaje if cupon else 0)


def con_descuento(subtotal, porcentaje):
    """El total sin centavos."""
    return (Decimal(subtotal) * (100 - porcentaje) / 100).quantize(Decimal("1"), ROUND_HALF_UP)


def recalcular(pedido):
    """R1: subtotal, descuento y total, desde los renglones guardados."""
    pedido.subtotal = sum((i.importe for i in pedido.items.all()), Decimal("0"))
    pedido.descuento_pct = mejor_descuento(pedido.forma_pago, pedido.cupon)
    pedido.total = con_descuento(pedido.subtotal, pedido.descuento_pct)
    pedido.save()


def _agregar_renglon(pedido, variante, color, cantidad, probada=False):
    item = ItemPedido(pedido=pedido, variante=variante, color=color, cantidad=cantidad,
                      precio=variante.product.price, probada_en_lab=probada)
    item.full_clean()
    item.save()
    return item


@transaction.atomic
def crear_pedido(pedido, lineas, probadas=()):
    """Guarda un pedido nuevo. `probadas` son las prendas que esa persona se probó en el Lab."""
    if not lineas:
        raise ValidationError("El pedido no tiene prendas.")
    revisar_stock(lineas)
    if pedido.cupon and (motivo := pedido.cupon.motivo_no_sirve()):
        raise ValidationError(motivo)
    pedido.full_clean()
    pedido.save()
    for variante, color, cantidad in lineas:
        _agregar_renglon(pedido, variante, color, cantidad, variante.product_id in probadas)
    recalcular(pedido)
    return pedido


# ---------------------------------------------------------------- el recorrido

def _traer(pedido, *estados):
    """El pedido como está ahora en la base (otra persona pudo haberlo cambiado), si está en uno de esos estados."""
    actual = Pedido.objects.select_related("cupon").get(pk=pedido.pk)
    if actual.estado not in estados:
        raise ValidationError(f"Este pedido está «{actual.get_estado_display()}»: no se puede hacer eso.")
    return actual


def _pasar_a(pedido, estado):
    pedido.estado = estado
    pedido.save(update_fields=["estado"])
    return pedido


def _mover_todo(pedido, signo, motivo, quien):
    for item in pedido.items.select_related("variante"):
        stock.mover(item.variante, signo * item.cantidad, motivo, quien, pedido.codigo)


@transaction.atomic
def confirmar(pedido, quien=""):
    """R2: recién acá se descuenta el stock. Si no alcanza, no se confirma nada."""
    pedido = _traer(pedido, Pedido.NUEVO)
    _mover_todo(pedido, -1, MovimientoStock.VENTA, quien)
    return _pasar_a(pedido, Pedido.CONFIRMADO)


@transaction.atomic
def cobrar(pedido, forma, quien=""):
    """Registra el pago completo. Si paga de otra forma que la elegida, el total se vuelve a calcular."""
    pedido = _traer(pedido, Pedido.CONFIRMADO, Pedido.LISTO)
    if pedido.esta_pago:
        raise ValidationError("Este pedido ya estaba pago.")
    if forma != pedido.forma_pago:
        pedido.forma_pago = forma
        recalcular(pedido)
    pago = Pago(pedido=pedido, forma=forma, monto=pedido.total, quien=quien)
    pago.full_clean()
    pago.save()
    return pago


@transaction.atomic
def marcar_listo(pedido):
    return _pasar_a(_traer(pedido, Pedido.CONFIRMADO), Pedido.LISTO)


@transaction.atomic
def entregar(pedido):
    """R4: no se entrega sin cobrar."""
    pedido = _traer(pedido, Pedido.CONFIRMADO, Pedido.LISTO)
    if not pedido.esta_pago:
        raise ValidationError("Todavía falta cobrar este pedido. Registrá el pago antes de entregarlo.")
    return _pasar_a(pedido, Pedido.ENTREGADO)


@transaction.atomic
def cancelar(pedido, quien="", plata_devuelta=False):
    """R2 y R5: devuelve el stock que tenía tomado y, si estaba pago, anota la devolución."""
    pedido = _traer(pedido, Pedido.NUEVO, Pedido.CONFIRMADO, Pedido.LISTO, Pedido.ENTREGADO)
    if pedido.esta_pago:
        if not plata_devuelta:
            raise ValidationError("Este pedido está pago. Marcá que ya devolviste la plata para poder cancelarlo.")
        Pago.objects.create(pedido=pedido, tipo=Pago.DEVOLUCION, forma=pedido.pagos.first().forma,
                            monto=pedido.cobrado, quien=quien)
    if pedido.estado in Pedido.CON_STOCK_TOMADO:
        _mover_todo(pedido, 1, MovimientoStock.DEVOLUCION, quien)
    return _pasar_a(pedido, Pedido.CANCELADO)


# ---------------------------------------------------------------- agregar y quitar prendas de un pedido

def _editable(pedido):
    pedido = _traer(pedido, Pedido.NUEVO, Pedido.CONFIRMADO)
    if pedido.esta_pago:
        raise ValidationError("Este pedido ya está pago: no se le pueden cambiar las prendas.")
    return pedido


@transaction.atomic
def agregar_item(pedido, variante, cantidad, quien=""):
    """Suma una prenda. Si ya estaba, suma unidades. Si el pedido está confirmado, también descuenta stock."""
    pedido = _editable(pedido)
    if not variante.product.available:
        raise ValidationError("Esa prenda está quitada de la tienda.")
    item = pedido.items.filter(variante=variante).first()
    ya_pedidas = sum(i.cantidad for i in pedido.items.filter(variante=variante))
    if pedido.estado == Pedido.CONFIRMADO:
        stock.mover(variante, -cantidad, MovimientoStock.VENTA, quien, pedido.codigo)
    else:
        revisar_stock([(Variante.objects.select_related("product", "size").get(pk=variante.pk), "", ya_pedidas + cantidad)])
    if item:
        item.cantidad += cantidad
        item.full_clean()
        item.save()
    else:
        _agregar_renglon(pedido, variante, "", cantidad)
    recalcular(pedido)
    return pedido


@transaction.atomic
def quitar_item(pedido, item_pk, quien=""):
    """Saca una prenda. La última no: para eso se cancela el pedido."""
    pedido = _editable(pedido)
    item = pedido.items.select_related("variante").filter(pk=item_pk).first()
    if item is None:
        raise ValidationError("Esa prenda ya no está en el pedido.")
    if pedido.items.count() == 1:
        raise ValidationError("Es la única prenda del pedido. Si no la quiere más, cancelá el pedido.")
    if pedido.estado == Pedido.CONFIRMADO:
        stock.mover(item.variante, item.cantidad, MovimientoStock.DEVOLUCION, quien, pedido.codigo)
    item.delete()
    recalcular(pedido)
    return pedido


@transaction.atomic
def vender_en_mostrador(lineas, forma, nombre="", quien=""):
    """La venta en el local: se cobra y se entrega en el momento."""
    pedido = Pedido(canal=Pedido.MOSTRADOR, nombre=nombre or "Mostrador", forma_pago=forma)
    pedido = crear_pedido(pedido, lineas)
    pedido = confirmar(pedido, quien)
    cobrar(pedido, forma, quien)
    return entregar(pedido)


# ---------------------------------------------------------------- lo que se mira todos los días

def resumen_de_hoy():
    """Lo que hay para hacer, de lo más urgente a lo menos."""
    pedidos = Pedido.objects.prefetch_related("items__variante__product", "items__variante__size", "pagos").order_by("creado")
    en_curso = list(pedidos.filter(estado__in=[Pedido.CONFIRMADO, Pedido.LISTO]))
    return {
        "nuevos": list(pedidos.filter(estado=Pedido.NUEVO)),
        "por_cobrar": [p for p in en_curso if not p.esta_pago],
        "por_entregar": [p for p in en_curso if p.esta_pago],
        "arrepentimientos": Arrepentimiento.objects.filter(resuelto__isnull=True),
        "avisos": AvisoStock.objects.filter(avisado__isnull=True, variante__stock__gt=0, variante__product__available=True)
        .select_related("variante__product", "variante__size"),
        "stock_bajo": Variante.objects.filter(product__available=True, stock__lte=settings.STOCK_BAJO)
        .select_related("product", "size").annotate(esperan=Count("avisos", Q(avisos__avisado__isnull=True)))
        .order_by("stock", F("esperan").desc(), "product__name"),
        "cobrado_hoy": sum((p.monto if p.tipo == Pago.COBRO else -p.monto)
                           for p in Pago.objects.filter(fecha=timezone.localdate())),
    }


def opiniones_de(producto):
    """Las opiniones publicadas de una prenda, el promedio y cómo queda el talle."""
    lista = list(Opinion.objects.filter(producto=producto, publicada=True).select_related("item__pedido", "item__variante__size"))
    if not lista:
        return {"lista": [], "cuantas": 0}
    cuantas = len(lista)
    calces = [(clave, texto, round(100 * sum(o.calce == clave for o in lista) / cuantas)) for clave, texto in (
        (Opinion.CHICO, "Queda chico"), (Opinion.JUSTO, "Queda como se espera"), (Opinion.GRANDE, "Queda grande"))]
    consejo = {
        Opinion.CHICO: "La mayoría dice que queda chico: conviene un talle más.",
        Opinion.JUSTO: "La mayoría dice que el talle es el esperado.",
        Opinion.GRANDE: "La mayoría dice que queda grande: conviene un talle menos.",
    }[max(calces, key=lambda c: c[2])[0]]
    return {"lista": lista[:6], "cuantas": cuantas, "promedio": sum(o.puntaje for o in lista) / cuantas,
            "calces": calces, "consejo": consejo}
