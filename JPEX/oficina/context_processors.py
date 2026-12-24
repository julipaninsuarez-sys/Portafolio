from .models import Empleado


def empleado_actual(request):
    """El empleado del usuario con sesión, para el menú."""
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    return {"empleado_actual": Empleado.objects.filter(usuario=usuario).first()}
