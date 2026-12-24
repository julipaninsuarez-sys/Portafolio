from .models import Pedido


def pendientes(request):
    """Cuántos pedidos hay sin responder, para el menú del personal."""
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    return {"pedidos_nuevos": Pedido.objects.filter(estado=Pedido.NUEVO).count()}
