"""Vistas de Recepción: el día, los pedidos y la venta en el mostrador."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from config.formularios import en_pesos, mostrar_errores
from config.permisos import quien_es, solo_personal

from . import servicios
from .forms import CobroForm, MostradorForm, RenglonesFormSet, RenglonForm
from .models import Arrepentimiento, AvisoStock, Pedido


@solo_personal
@require_GET
def hoy(request):
    return render(request, "pedidos/hoy.html", {"hoy": timezone.localdate(), **servicios.resumen_de_hoy()})


@solo_personal
@require_GET
def listar(request):
    q, estado = request.GET.get("q", "").strip()[:60], request.GET.get("estado", "")
    pedidos = Pedido.objects.prefetch_related("pagos", "items")
    if q:
        pedidos = pedidos.filter(Q(codigo__icontains=q) | Q(nombre__icontains=q) | Q(telefono__icontains=q))
    if estado in dict(Pedido.ESTADOS):
        pedidos = pedidos.filter(estado=estado)
    return render(request, "pedidos/listar.html", {
        "page_obj": Paginator(pedidos, 15).get_page(request.GET.get("page")),
        "q": q, "estado": estado, "estados": Pedido.ESTADOS,
    })


@solo_personal
@require_GET
def detalle(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related("cupon").prefetch_related(
        "items__variante__product", "items__variante__size", "pagos"), pk=pk)
    return render(request, "pedidos/detalle.html", {
        "pedido": pedido,
        "link_seguimiento": request.build_absolute_uri(f"/pedido/{pedido.token}/"),
        "form_cobro": CobroForm(initial={"forma": pedido.forma_pago}),
        "form_renglon": RenglonForm() if pedido.se_puede_editar else None,
    })


def _intentar(request, pedido, accion, aviso):
    """Hace la acción y muestra el resultado, o la regla que no se cumplió."""
    try:
        accion()
    except ValidationError as error:
        mostrar_errores(request, error)
    else:
        messages.success(request, aviso)
    return redirect(pedido)


@solo_personal
@require_POST
def confirmar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    return _intentar(request, pedido, lambda: servicios.confirmar(pedido, quien_es(request.user)),
                     f"Listo, {pedido.codigo} quedó confirmado y el stock ya se descontó.")


@solo_personal
@require_POST
def cobrar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    form = CobroForm(request.POST)
    if not form.is_valid():
        for errores in form.errors.values():
            messages.error(request, errores[0])
        return redirect(pedido)
    return _intentar(request, pedido, lambda: servicios.cobrar(pedido, form.cleaned_data["forma"], quien_es(request.user)),
                     f"Listo, se registró el pago de {pedido.codigo}.")


@solo_personal
@require_POST
def marcar_listo(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    return _intentar(request, pedido, lambda: servicios.marcar_listo(pedido), "Listo, ya se puede entregar.")


@solo_personal
@require_POST
def entregar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    return _intentar(request, pedido, lambda: servicios.entregar(pedido), f"Listo, {pedido.codigo} quedó entregado.")


@solo_personal
def cancelar(request, pk):
    pedido = get_object_or_404(Pedido.objects.prefetch_related("pagos"), pk=pk)
    if request.method == "POST":
        return _intentar(request, pedido, lambda: servicios.cancelar(
            pedido, quien_es(request.user), request.POST.get("plata_devuelta") == "on"),
            f"Listo, {pedido.codigo} quedó cancelado.")
    return render(request, "pedidos/cancelar.html", {"pedido": pedido})


@solo_personal
@require_POST
def agregar_item(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    form = RenglonForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Elegí la prenda y una cantidad de 1 o más.")
        return redirect(pedido)
    datos = form.cleaned_data
    return _intentar(request, pedido, lambda: servicios.agregar_item(
        pedido, datos["variante"], datos["cantidad"], quien_es(request.user)), f"Listo, se agregó {datos['variante']}.")


@solo_personal
@require_POST
def quitar_item(request, pk, item_pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    return _intentar(request, pedido, lambda: servicios.quitar_item(pedido, item_pk, quien_es(request.user)),
                     "Listo, se quitó la prenda del pedido.")


@solo_personal
def mostrador(request):
    """Venta en el local: todas las prendas que hagan falta, se cobra y se entrega en el momento."""
    form = MostradorForm(request.POST or None)
    renglones = RenglonesFormSet(request.POST or None)
    if request.method == "POST" and form.is_valid() and renglones.is_valid():
        try:
            pedido = servicios.vender_en_mostrador(
                renglones.lineas(), form.cleaned_data["forma"], form.cleaned_data["nombre"], quien_es(request.user))
        except ValidationError as error:
            mostrar_errores(request, error)
        else:
            messages.success(request, f"Venta registrada: {en_pesos(pedido.total)}.")
            return redirect(pedido)
    return render(request, "pedidos/mostrador.html", {"form": form, "renglones": renglones})


@solo_personal
@require_POST
def marcar_avisado(request, pk):
    aviso = get_object_or_404(AvisoStock, pk=pk, avisado__isnull=True)
    aviso.avisado = timezone.now()
    aviso.save(update_fields=["avisado"])
    messages.success(request, f"{aviso.nombre}: aviso hecho.")
    return redirect("pedidos:hoy")


@solo_personal
@require_POST
def resolver_arrepentimiento(request, pk):
    caso = get_object_or_404(Arrepentimiento, pk=pk, resuelto__isnull=True)
    caso.resuelto = timezone.now()
    caso.save(update_fields=["resuelto"])
    messages.success(request, f"Listo, {caso.codigo} quedó resuelto.")
    return redirect("pedidos:hoy")
