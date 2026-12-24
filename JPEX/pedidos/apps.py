from django.apps import AppConfig


class PedidosConfig(AppConfig):
    """Pedidos, cobros, opiniones y avisos de stock: el trabajo de todos los días."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "pedidos"
