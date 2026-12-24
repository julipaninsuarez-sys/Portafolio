"""Vistas del personal: agregar y quitar prendas, talles y unidades. Las reglas están en stock.py."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from config.formularios import mostrar_errores
from config.permisos import quien_es, solo_personal

from . import stock
from .forms import AgregarTalleForm, MoverStockForm, PrendaForm
from .models import Category, MovimientoStock, Product, Variante

VARIANTES = Prefetch("variantes", Variante.objects.select_related("size").order_by("size_id"))


@solo_personal
def listar_prendas(request):
    """Todas las prendas con su stock por talle. Las quitadas van en su propia solapa."""
    quitadas = request.GET.get("ver") == "quitadas"
    q = request.GET.get("q", "").strip()[:60]
    categoria = request.GET.get("categoria", "")
    prendas = Product.objects.filter(available=not quitadas).select_related("category").prefetch_related(VARIANTES)
    if q:
        prendas = prendas.filter(name__icontains=q)
    if categoria:
        prendas = prendas.filter(category__slug=categoria)
    return render(request, "prendas/listar.html", {
        "page_obj": Paginator(prendas.order_by("name"), 15).get_page(request.GET.get("page")),
        "quitadas": quitadas, "q": q, "categoria": categoria,
        "categorias": Category.objects.order_by("name"),
    })


@solo_personal
def crear_prenda(request):
    """Alta de una prenda con las unidades de cada talle."""
    form = PrendaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            prenda = form.save()
            for talle, unidades in form.talles_cargados():
                variante = stock.agregar_talle(prenda, talle)
                if unidades:
                    stock.mover(variante, unidades, MovimientoStock.INGRESO, quien_es(request.user), "Carga inicial")
        messages.success(request, f"Listo, {prenda.name} ya está en la tienda.")
        return redirect("products:detalle_prenda", prenda.pk)
    return render(request, "formulario.html", {
        "titulo": "Agregar prenda", "form": form, "texto_boton": "Agregar a la tienda",
        "ayuda": "En cada talle poné cuántas unidades hay. Dejá vacío el talle que no viene.",
        "url_volver": reverse("products:listar_prendas"),
    })


@solo_personal
def detalle_prenda(request, pk):
    """La ficha: talles, unidades y últimos movimientos."""
    prenda = get_object_or_404(Product.objects.select_related("category").prefetch_related(VARIANTES), pk=pk)
    return render(request, "prendas/detalle.html", {
        "prenda": prenda,
        "form_talle": AgregarTalleForm(producto=prenda),
        "motivos": MoverStockForm.MOTIVOS,
        "movimientos": MovimientoStock.objects.filter(variante__product=prenda).select_related("variante__size")[:12],
    })


@solo_personal
def editar_prenda(request, pk):
    prenda = get_object_or_404(Product, pk=pk)
    form = PrendaForm(request.POST or None, request.FILES or None, instance=prenda)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Listo, se guardaron los cambios de {prenda.name}.")
        return redirect("products:detalle_prenda", prenda.pk)
    return render(request, "formulario.html", {
        "titulo": "Editar prenda", "form": form, "texto_boton": "Guardar cambios",
        "url_volver": reverse("products:detalle_prenda", args=[pk]),
    })


@solo_personal
def quitar_prenda(request, pk):
    """Quita la prenda de la tienda, o la vuelve a poner. No se borra: las ventas la siguen nombrando."""
    prenda = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        prenda.available = not prenda.available
        prenda.save(update_fields=["available"])
        messages.success(request, f"Listo, {prenda.name} {'volvió a' if prenda.available else 'ya no está en'} la tienda.")
        return redirect("products:detalle_prenda", pk)
    return render(request, "confirmar_accion.html", {
        "titulo": "¿Quitar de la tienda?" if prenda.available else "¿Volver a publicar?",
        "objeto": prenda.name,
        "mensaje": ("Los clientes dejan de verla. El stock y las ventas se conservan, y la podés volver a publicar."
                    if prenda.available else "Los clientes la van a ver de nuevo en el catálogo y en JPEX LAB."),
        "texto_boton": "Sí, quitarla" if prenda.available else "Sí, publicarla",
        "clase_boton": "btn-danger" if prenda.available else "btn-dark",
        "url_volver": reverse("products:detalle_prenda", args=[pk]),
    })


@solo_personal
@require_POST
def mover_stock(request, pk):
    """Agrega o quita unidades de un talle."""
    variante = get_object_or_404(Variante.objects.select_related("product", "size"), pk=pk)
    form = MoverStockForm(request.POST)
    if form.is_valid():
        try:
            stock.mover(variante, form.cantidad_con_signo, form.cleaned_data["motivo"],
                        quien_es(request.user), form.cleaned_data["nota"])
        except ValidationError as error:
            mostrar_errores(request, error)
        else:
            messages.success(request, f"Listo, quedan {variante.stock} de {variante.product.name} en talle {variante.size.name}.")
    else:
        for errores in form.errors.values():
            for texto in errores:
                messages.error(request, texto)
    return redirect("products:detalle_prenda", variante.product_id)


@solo_personal
@require_POST
def agregar_talle(request, pk):
    prenda = get_object_or_404(Product, pk=pk)
    form = AgregarTalleForm(request.POST, producto=prenda)
    if form.is_valid():
        stock.agregar_talle(prenda, form.cleaned_data["talle"])
        messages.success(request, f"Listo, se agregó el talle {form.cleaned_data['talle']}. Ahora cargá las unidades.")
    else:
        messages.error(request, "Elegí un talle que la prenda todavía no tenga.")
    return redirect("products:detalle_prenda", pk)


@solo_personal
@require_POST
def quitar_talle(request, pk):
    variante = get_object_or_404(Variante.objects.select_related("product", "size"), pk=pk)
    prenda, talle = variante.product_id, variante.size.name
    try:
        stock.quitar_talle(variante)
    except ValidationError as error:
        mostrar_errores(request, error)
    else:
        messages.success(request, f"Listo, se quitó el talle {talle}.")
    return redirect("products:detalle_prenda", prenda)
