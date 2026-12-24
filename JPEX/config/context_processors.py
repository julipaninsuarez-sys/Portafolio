"""Datos de la tienda disponibles en todos los templates."""
from django.conf import settings


def tienda(request):
    return {
        "jpex_whatsapp": settings.JPEX_WHATSAPP,
        "pago_alias": settings.PAGO_ALIAS,
        "descuento_transferencia": settings.DESCUENTO_TRANSFERENCIA,
    }
