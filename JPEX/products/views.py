"""Vistas públicas de la tienda."""
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, render

from .models import Category, Color, Product, Size, Variante

ORDENES = {"precio": "price", "-precio": "-price", "nuevo": "-id"}


def en_venta():
    """Las prendas publicadas, con todo lo que muestra una tarjeta."""
    return Product.objects.filter(available=True).select_related("category").prefetch_related(
        "sizes", Prefetch("variantes", Variante.objects.select_related("size")),
    )


def home(request):
    available = en_venta()
    return render(request, "products/home.html", {
        "categories": Category.objects.all(),
        "featured_products": available[:4],
        # Para que el hero no repita los destacados cuando hay stock suficiente.
        "hero_products": available[4:7] or available[:3],
    })


def catalog(request, category_slug=None):
    """El catálogo, con filtros por texto, talle con stock, color y orden."""
    products = en_venta()
    current_category = None
    if category_slug:
        current_category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=current_category)

    elegido = {k: request.GET.get(k, "").strip()[:60] for k in ("q", "talle", "color", "orden")}
    if elegido["q"]:
        products = products.filter(name__icontains=elegido["q"])
    if elegido["talle"]:
        products = products.filter(variantes__size__name=elegido["talle"], variantes__stock__gt=0)
    if elegido["color"]:
        products = products.filter(colors__name=elegido["color"])
    products = products.order_by(ORDENES.get(elegido["orden"], "-id")).distinct()

    return render(request, "products/catalog.html", {
        "categories": Category.objects.all(),
        "products": products,
        "current_category": current_category,
        "elegido": elegido,
        "hay_filtros": any(elegido.values()),
        "talles": Size.objects.filter(variantes__stock__gt=0, variantes__product__available=True).distinct().order_by("pk"),
        "colores": Color.objects.filter(product__available=True).distinct().order_by("name"),
    })


def product_detail(request, slug):
    product = get_object_or_404(en_venta().select_related("size_template"), slug=slug)
    return render(request, "products/detail.html", {
        "product": product,
        "variantes": sorted(product.variantes.all(), key=lambda v: v.size_id),
        "medidas": product.get_size_specs(),
        "related_products": en_venta().filter(category=product.category).exclude(pk=product.pk)[:4],
    })


def favoritos(request):
    """Los favoritos se guardan en el navegador; esta página recibe los números en ?ids=1,2,3."""
    ids = [int(i) for i in request.GET.get("ids", "").split(",") if i.isascii() and i.isdigit()][:60]
    return render(request, "products/favoritos.html", {"products": en_venta().filter(pk__in=ids)})
