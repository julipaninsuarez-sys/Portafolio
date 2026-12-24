"""Reglas del personal: el puesto decide a qué se puede entrar."""
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Empleado
from .permisos import GRUPO_DUENIO, GRUPO_RECEPCION

GRUPOS = {Empleado.DUENIO: GRUPO_DUENIO, Empleado.RECEPCION: GRUPO_RECEPCION}


@transaction.atomic
def sincronizar_acceso(empleado):
    """Deja el usuario en el grupo de su puesto. Sin puesto con acceso, o dado de baja, no puede entrar."""
    usuario = empleado.usuario
    if usuario is None:
        return
    grupo = GRUPOS.get(empleado.puesto) if empleado.activo else None
    usuario.groups.set(Group.objects.filter(name=grupo))
    usuario.is_active = grupo is not None
    usuario.first_name = empleado.nombre[:150]
    usuario.save()


@transaction.atomic
def crear_acceso(empleado, form):
    """Crea el usuario de un empleado activo que atiende."""
    if not empleado.activo or empleado.puesto not in Empleado.CON_ACCESO:
        raise ValidationError("Solo quienes trabajan hoy como Dueño o Recepción pueden entrar al sistema.")
    empleado.usuario = form.save()
    empleado.save(update_fields=["usuario"])
    sincronizar_acceso(empleado)


@transaction.atomic
def cambiar_estado(empleado, quien):
    """Baja (con fecha de hoy y sin acceso) o vuelta al trabajo. Nadie se da de baja a sí mismo."""
    if empleado.usuario_id and empleado.usuario_id == quien.pk:
        raise ValidationError("No podés darte de baja a vos mismo. Pedile a otra persona que lo haga.")
    empleado.activo = not empleado.activo
    empleado.egreso = None if empleado.activo else timezone.localdate()
    empleado.save(update_fields=["activo", "egreso"])
    sincronizar_acceso(empleado)
