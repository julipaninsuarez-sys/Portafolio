"""Quién entra a cada pantalla. Los grupos Dueño y Recepción se crean en oficina/permisos.py."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ATENDER = "pedidos.atender_tienda"  # Recepción y Dueño
OFICINA = "oficina.ver_oficina"  # solo Dueño


def _con_permiso(permiso):
    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.has_perm(permiso):
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        envoltura.permiso = permiso
        return envoltura

    return decorador


solo_personal = _con_permiso(ATENDER)
solo_duenio = _con_permiso(OFICINA)


def quien_es(usuario):
    """El nombre que queda escrito en los registros."""
    return usuario.get_full_name() or usuario.get_username()
