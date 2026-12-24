"""Las cuentas del Dueño: cuánto entró, cuánto salió, qué se vende y qué aporta JPEX LAB.

Este módulo solo lee la base: nunca guarda nada.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from laboratory.models import TryOnSession
from pedidos.models import FORMAS_PAGO, AvisoStock, ItemPedido, Opinion, Pago, Pedido

from .models import Gasto

CERO = Decimal("0")
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DIAS_POR_SEMANA = 45  # hasta este largo, el gráfico va por semana; si no, por mes


def mes_actual(hoy=None):
    hoy = hoy or timezone.localdate()
    return hoy.replace(day=1), hoy


def atajos(desde, hasta, hoy=None):
    hoy = hoy or timezone.localdate()
    fin_anterior = hoy.replace(day=1) - timedelta(days=1)
    return [
        {"texto": texto, "consulta": f"desde={d.isoformat()}&hasta={h.isoformat()}", "activo": (d, h) == (desde, hasta)}
        for texto, d, h in (
            ("Este mes", *mes_actual(hoy)),
            ("Mes pasado", fin_anterior.replace(day=1), fin_anterior),
            ("Últimos 90 días", hoy - timedelta(days=89), hoy),
        )
    ]


def _suma(consulta):
    return consulta.aggregate(s=Sum("monto"))["s"] or CERO


def _entro(pagos):
    """Cobros menos devoluciones."""
    return _suma(pagos.filter(tipo=Pago.COBRO)) - _suma(pagos.filter(tipo=Pago.DEVOLUCION))


def _tramos(desde, hasta):
    """[(etiqueta, desde, hasta)] por semana o por mes."""
    tramos, inicio = [], desde
    por_semana = (hasta - desde).days < DIAS_POR_SEMANA
    while inicio <= hasta:
        if por_semana:
            fin = min(inicio + timedelta(days=6), hasta)
            etiqueta = f"{inicio.day}/{inicio.month} al {fin.day}/{fin.month}"
        else:
            siguiente = (inicio.replace(day=1) + timedelta(days=32)).replace(day=1)
            fin = min(siguiente - timedelta(days=1), hasta)
            etiqueta = f"{MESES[inicio.month - 1]} {inicio.year}"
        tramos.append((etiqueta, inicio, fin))
        inicio = fin + timedelta(days=1)
    return tramos


def tope_redondo(maximo):
    """El tope del eje: 1, 2 o 5 seguido de ceros."""
    if maximo <= 0:
        return Decimal(1)
    base = Decimal(10) ** (len(str(int(maximo))) - 1)
    return next(base * m for m in (1, 2, 5, 10) if base * m >= maximo)


def _serie(pagos, gastos, desde, hasta):
    filas = [{"etiqueta": e, "entro": _entro(pagos.filter(fecha__range=(d, h))), "salio": _suma(gastos.filter(fecha__range=(d, h)))}
             for e, d, h in _tramos(desde, hasta)]
    tope = tope_redondo(max((max(f["entro"], f["salio"]) for f in filas), default=CERO))
    for f in filas:
        f["alto_entro"] = int(max(f["entro"], 0) * 100 / tope)
        f["alto_salio"] = int(f["salio"] * 100 / tope)
        f["quedo"] = f["entro"] - f["salio"]
    return {"filas": filas, "tope": tope, "medio": tope / 2}


def _con_porcentaje(filas, clave):
    """Le suma a cada fila el largo de su barra: la más grande ocupa todo."""
    filas = list(filas)
    mayor = max((f[clave] for f in filas), default=0)
    for f in filas:
        f["largo"] = int(f[clave] * 100 / mayor) if mayor else 0
    return filas


def lab(desde, hasta):
    """Qué aporta JPEX LAB: qué se prueba, qué talles hacen falta y cuánto termina en venta."""
    pruebas = TryOnSession.objects.filter(created_at__date__range=(desde, hasta))
    vendidos = ItemPedido.objects.filter(pedido__creado__date__range=(desde, hasta), pedido__canal=Pedido.WEB).exclude(
        pedido__estado__in=[Pedido.CANCELADO, Pedido.NUEVO])
    total, con_lab = vendidos.count(), vendidos.filter(probada_en_lab=True).count()
    opiniones = Opinion.objects.filter(creada__date__range=(desde, hasta), item__probada_en_lab=True)
    opinaron = opiniones.count()
    return {
        "pruebas": pruebas.count(),
        "vendidas_con_lab": con_lab,
        "porcentaje_ventas": round(100 * con_lab / total) if total else None,
        "acierto": round(100 * opiniones.filter(calce=Opinion.JUSTO).count() / opinaron) if opinaron else None,
        "opinaron": opinaron,
        "mas_probadas": _con_porcentaje(pruebas.values("product__name").annotate(n=Count("pk")).order_by("-n", "product__name")[:5], "n"),
        "talles": _con_porcentaje(pruebas.exclude(recommended_size="").values("recommended_size").annotate(n=Count("pk")).order_by("-n")[:6], "n"),
    }


def resumen(desde, hasta):
    """Todo lo que muestra la pantalla Números."""
    pagos = Pago.objects.filter(fecha__range=(desde, hasta))
    gastos = Gasto.objects.filter(fecha__range=(desde, hasta), anulado=False)
    entro, salio = _entro(pagos), _suma(gastos)
    ventas = Pedido.objects.filter(pagos__in=pagos.filter(tipo=Pago.COBRO)).exclude(estado=Pedido.CANCELADO).distinct()
    cuantas = ventas.count()
    vendido = ventas.aggregate(s=Sum("total"))["s"] or CERO
    return {
        "entro": entro, "salio": salio, "quedo": entro - salio,
        "ventas": cuantas, "promedio": vendido / cuantas if cuantas else CERO,
        "por_forma": [(texto, _entro(pagos.filter(forma=clave))) for clave, texto in FORMAS_PAGO],
        "por_categoria": gastos.values("categoria__nombre").annotate(monto_total=Sum("monto")).order_by("-monto_total"),
        "serie": _serie(pagos, gastos, desde, hasta),
        "mas_vendidas": _con_porcentaje(ItemPedido.objects.filter(pedido__in=ventas).values("variante__product__name").annotate(
            n=Sum("cantidad")).order_by("-n", "variante__product__name")[:5], "n"),
        "lab": lab(desde, hasta),
        "esperados": AvisoStock.objects.filter(avisado__isnull=True).values(
            "variante__product__name", "variante__size__name").annotate(n=Count("pk")).order_by("-n")[:5],
    }
