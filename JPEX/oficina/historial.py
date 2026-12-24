"""Historial: quién del personal cargó, cambió o eliminó algo, y cuándo.

1. El middleware anota qué usuario está haciendo cada pedido web.
2. Las señales de Django avisan cuando se guarda o se elimina algo.
3. `anotar` escribe el renglón, solo si hay alguien del personal. Lo de los visitantes no se anota.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from django.apps import apps
from django.db.models.signals import post_delete, post_save

from config.permisos import quien_es

from .models import RegistroCambio

# Lo que se anota. Para sumar un modelo alcanza con agregarlo acá.
MODELOS = [
    "products.Product", "products.MovimientoStock", "products.SizeTemplate", "products.Category",
    "pedidos.Pedido", "pedidos.ItemPedido", "pedidos.Pago", "pedidos.Cupon", "pedidos.Opinion",
    "oficina.Empleado", "oficina.Gasto", "oficina.CategoriaGasto",
]

_usuario = ContextVar("usuario_del_historial", default=None)


@contextmanager
def actuando_como(usuario):
    """Lo que se guarde dentro del bloque queda a nombre de `usuario`."""
    marca = _usuario.set(usuario)
    try:
        yield
    finally:
        _usuario.reset(marca)


class RecordarUsuarioMiddleware:
    """Va después de AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with actuando_como(request.user):
            return self.get_response(request)


def anotar(accion, instancia):
    usuario = _usuario.get()
    if usuario is None or not usuario.is_authenticated:
        return
    objeto = f"{instancia._meta.verbose_name.lower()}: {instancia}"
    if hasattr(instancia, "get_estado_display"):
        objeto += f" · {instancia.get_estado_display()}"
    if hasattr(instancia, "price"):
        objeto += f" · $ {instancia.price:.0f}"  # así se ve si cambió el precio
    RegistroCambio.objects.create(quien=quien_es(usuario), accion=accion, objeto=objeto[:200])


def al_guardar(sender, instance, created, raw=False, **kwargs):
    if not raw:
        anotar(RegistroCambio.ALTA if created else RegistroCambio.CAMBIO, instance)


def al_eliminar(sender, instance, **kwargs):
    anotar(RegistroCambio.BORRADO, instance)


def conectar():
    """dispatch_uid evita conectar las señales dos veces."""
    for etiqueta in MODELOS:
        modelo = apps.get_model(etiqueta)
        post_save.connect(al_guardar, sender=modelo, dispatch_uid=f"historial_guardar_{etiqueta}")
        post_delete.connect(al_eliminar, sender=modelo, dispatch_uid=f"historial_eliminar_{etiqueta}")
