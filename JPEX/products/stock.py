"""Las reglas del stock. Es el único lugar que cambia Variante.stock."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MovimientoStock, Variante

# De qué lado puede ir cada motivo que carga una persona
SOLO_ENTRA = {MovimientoStock.INGRESO, MovimientoStock.DEVOLUCION}
SOLO_SALE = {MovimientoStock.VENTA, MovimientoStock.ROTURA}


@transaction.atomic
def mover(variante, cantidad, motivo, quien="", nota=""):
    """Suma (o resta, si es negativa) unidades y deja el movimiento anotado. Nunca queda en negativo."""
    if not cantidad:
        raise ValidationError("La cantidad no puede ser 0.")
    if (motivo in SOLO_ENTRA and cantidad < 0) or (motivo in SOLO_SALE and cantidad > 0):
        raise ValidationError("Esa cantidad no corresponde con el motivo.")
    actual = Variante.objects.select_related("product", "size").get(pk=variante.pk)  # el dato de ahora
    if actual.stock + cantidad < 0:
        quedan = f"quedan {actual.stock}" if actual.stock != 1 else "queda 1"
        raise ValidationError(f"No alcanza el stock de {actual.product.name} en talle {actual.size.name}: {quedan}.")
    actual.stock += cantidad
    actual.save(update_fields=["stock"])
    variante.stock = actual.stock
    return MovimientoStock.objects.create(
        variante=actual, cantidad=cantidad, motivo=motivo, quedo=actual.stock, quien=quien, nota=nota,
    )


@transaction.atomic
def agregar_talle(producto, talle):
    """Suma un talle a la prenda (con 0 unidades) y lo muestra en la tienda."""
    variante, _ = Variante.objects.get_or_create(product=producto, size=talle)
    producto.sizes.add(talle)
    return variante


@transaction.atomic
def quitar_talle(variante):
    """Saca un talle de la prenda. Solo si no quedan unidades y nunca se vendió."""
    from django.db.models import ProtectedError

    if Variante.objects.get(pk=variante.pk).stock:
        raise ValidationError("Todavía hay unidades de ese talle. Primero dejá el stock en 0.")
    try:
        producto, talle = variante.product, variante.size
        variante.delete()
    except ProtectedError:
        raise ValidationError("Ese talle ya se vendió alguna vez: dejalo en 0 y se muestra agotado.")
    producto.sizes.remove(talle)
