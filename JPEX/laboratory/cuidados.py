"""Privacidad y uso justo del Lab.

- Cada prueba la ve solo el navegador que la hizo (los números quedan en su sesión).
- Las fotos se borran a los LAB_DIAS_FOTOS días. Queda la fila (talle, medidas y prenda) para los números.
- Cada conexión puede hacer LAB_PRUEBAS_POR_HORA pruebas por hora: la IA es gratuita y compartida.
"""
import time
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .models import TryOnSession

CLAVE_PRUEBAS = "lab_pruebas"
CLAVE_PRENDAS = "lab_prendas"


def recordar(request, prueba):
    """Anota la prueba en la sesión: da permiso para verla y sirve para medir si después se compra."""
    request.session[CLAVE_PRUEBAS] = [*request.session.get(CLAVE_PRUEBAS, []), prueba.pk][-30:]
    prendas = [p for p in request.session.get(CLAVE_PRENDAS, []) if p != prueba.product_id]
    request.session[CLAVE_PRENDAS] = [*prendas, prueba.product_id][-30:]


def es_suya(request, pk):
    return pk in request.session.get(CLAVE_PRUEBAS, [])


def prendas_probadas(request):
    """Los números de las prendas que este navegador probó en el Lab."""
    return set(request.session.get(CLAVE_PRENDAS, []))


def tomar_cupo(request):
    """True si le queda una prueba en esta hora, y la descuenta."""
    clave = f"lab_cupo:{request.META.get('REMOTE_ADDR', '')}:{int(time.time() // 3600)}"
    cache.add(clave, 0, 3600)
    return cache.incr(clave) <= settings.LAB_PRUEBAS_POR_HORA


def borrar_fotos_viejas(dias=None):
    """Borra las fotos de las pruebas viejas. Devuelve de cuántas pruebas."""
    dias = settings.LAB_DIAS_FOTOS if dias is None else dias
    viejas = TryOnSession.objects.filter(created_at__lte=timezone.now() - timedelta(days=dias)).exclude(user_image="")
    cuantas = 0
    for prueba in viejas:
        prueba.user_image.delete(save=False)
        if prueba.result_image:
            prueba.result_image.delete(save=False)
        prueba.save(update_fields=["user_image", "result_image"])
        cuantas += 1
    return cuantas


def limpiar_si_toca():
    """Se llama en cada prueba, pero limpia como mucho una vez cada 6 horas."""
    if cache.add("lab_limpieza", 1, 6 * 3600):
        borrar_fotos_viejas()
