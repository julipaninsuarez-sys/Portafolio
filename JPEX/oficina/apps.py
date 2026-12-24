from django.apps import AppConfig
from django.db.models.signals import post_migrate


class OficinaConfig(AppConfig):
    """Lo que administra el Dueño: números, gastos, empleados, cupones, opiniones e historial."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "oficina"

    def ready(self):
        from . import historial
        from .permisos import crear_grupos

        post_migrate.connect(crear_grupos, sender=self)
        historial.conectar()
