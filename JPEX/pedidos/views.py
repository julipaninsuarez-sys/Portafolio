"""Vistas públicas: hacer un pedido, seguirlo, opinar, pedir un aviso y arrepentirse."""
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from config.formularios import en_pesos, mostrar_errores
from laboratory.cuidados import prendas_probadas
from products.models import Variante

from . import servicios
from .forms import ArrepentimientoForm, AvisoForm, OpinionForm, PedidoForm
from .models import AvisoStock, ItemPedido, Pedido


def nuevo_pedido(request):
    """El carrito vive en el navegador; acá se completan los datos y el servidor calcula todo de nuevo."""
    form = PedidoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            pedido = servicios.crear_pedido(
                form.save(commit=False), form.cleaned_data["carrito"], prendas_probadas(request))
        except ValidationError as error:
            mostrar_errores(request, error)
        else:
            request.session["pedido_recien_hecho"] = pedido.pk
            return redirect("pedidos:seguimiento", pedido.token)
    return render(request, "pedidos/nuevo.html", {"form": form})


def _mensaje_del_pedido(pedido):
    """El texto que sale por WhatsApp hacia la tienda."""
    lineas = [f"¡Hola JPEX! Hice el pedido *{pedido.codigo}*:", ""]
    for item in pedido.items.all():
        color = f" | Color: {item.color}" if item.color else ""
        lineas.append(f"• {item.cantidad}x *{item.variante.product.name}* (Talle: {item.variante.size.name}{color})")
    lineas += ["", f"*Total: {en_pesos(pedido.total)}* ({pedido.get_forma_pago_display()})",
               pedido.direccion if pedido.entrega == Pedido.ENVIO else "Lo retiro."]
    return "\n".join(lineas)


def _pedido_por_token(token):
    return get_object_or_404(Pedido.objects.prefetch_related(
        "items__variante__product", "items__variante__size", "items__opinion", "pagos"), token=token)


def seguimiento(request, token):
    """La página del pedido para quien lo hizo. El link es largo e imposible de adivinar."""
    pedido = _pedido_por_token(token)
    recien = request.session.pop("pedido_recien_hecho", None) == pedido.pk
    respuesta = render(request, "pedidos/seguimiento.html", {
        "pedido": pedido, "recien": recien,
        "whatsapp_url": f"https://wa.me/{settings.JPEX_WHATSAPP}?text={quote(_mensaje_del_pedido(pedido))}",
        "sin_opinar": [i for i in pedido.items.all() if not hasattr(i, "opinion")] if pedido.estado == Pedido.ENTREGADO else [],
        "form_opinion": OpinionForm(auto_id=False),
    })
    respuesta["Referrer-Policy"] = "no-referrer"  # que el link no se filtre a otros sitios
    return respuesta


@require_POST
def opinar(request, token, item_pk):
    """Opina solo quien compró esa prenda, una vez."""
    item = get_object_or_404(ItemPedido.objects.select_related("pedido", "variante"), pk=item_pk, pedido__token=token)
    form = OpinionForm(request.POST)
    if hasattr(item, "opinion"):
        messages.info(request, "Ya nos habías dejado tu opinión de esa prenda. ¡Gracias!")
    else:
        form.instance.item = item
        if form.is_valid():
            form.save()
            messages.success(request, "¡Gracias! Tu opinión se publica después de revisarla.")
        else:
            messages.error(request, "Elegí un puntaje y cómo te quedó el talle.")
    return redirect("pedidos:seguimiento", token)


@require_POST
def avisame(request, variante_pk):
    """Anota a alguien para avisarle cuando vuelva ese talle."""
    variante = get_object_or_404(Variante.objects.select_related("product", "size"), pk=variante_pk, product__available=True)
    form = AvisoForm(request.POST)
    if variante.stock:
        messages.info(request, f"¡Buenas noticias! El talle {variante.size.name} ya está disponible.")
    elif not form.is_valid():
        for errores in form.errors.values():
            messages.error(request, errores[0])
    else:
        AvisoStock.objects.get_or_create(
            variante=variante, telefono=form.cleaned_data["telefono"], avisado=None,
            defaults={"nombre": form.cleaned_data["nombre"]})
        messages.success(request, f"Listo. Te escribimos por WhatsApp cuando vuelva el talle {variante.size.name}.")
    return redirect(variante.product)


def arrepentimiento(request):
    """Botón de arrepentimiento: sin cuenta ni trámites, y con un código en el momento.

    No dice si el código de pedido existe: así nadie puede adivinar pedidos ajenos.
    """
    form = ArrepentimientoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        pedido = form.save()
        return render(request, "pedidos/arrepentimiento.html", {"hecho": pedido, "ahora": timezone.localtime()})
    return render(request, "pedidos/arrepentimiento.html", {"form": form})
