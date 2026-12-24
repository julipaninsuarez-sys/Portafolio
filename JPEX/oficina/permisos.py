"""Los roles del sistema: grupos Dueño y Recepción. Se crean solos al migrar."""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

GRUPO_DUENIO = "Dueño"
GRUPO_RECEPCION = "Recepción"


def crear_grupos(**kwargs):
    from pedidos.models import Pedido

    from .models import Empleado

    def permiso(modelo, codigo, nombre):
        tipo = ContentType.objects.get_for_model(modelo)
        return Permission.objects.get_or_create(codename=codigo, content_type=tipo, defaults={"name": nombre})[0]

    atender = permiso(Pedido, "atender_tienda", "Puede atender pedidos, prendas y stock")
    oficina = permiso(Empleado, "ver_oficina", "Puede ver números, gastos, empleados e historial")
    Group.objects.get_or_create(name=GRUPO_DUENIO)[0].permissions.add(atender, oficina)
    Group.objects.get_or_create(name=GRUPO_RECEPCION)[0].permissions.add(atender)
