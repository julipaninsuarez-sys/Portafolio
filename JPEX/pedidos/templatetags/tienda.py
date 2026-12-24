from django import template

from config.validaciones import telefono_whatsapp
from pedidos import servicios

register = template.Library()


@register.filter
def pesos(monto):
    """24000 → $ 24.000. Es la misma forma en todo el sitio."""
    from config.formularios import en_pesos

    return en_pesos(monto or 0)


@register.filter
def wa(telefono):
    """El teléfono como lo pide wa.me."""
    return telefono_whatsapp(telefono)


@register.simple_tag
def opiniones_de(producto):
    """Así el detalle de la prenda muestra las opiniones sin que `products` importe `pedidos`."""
    return servicios.opiniones_de(producto)
