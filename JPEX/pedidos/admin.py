"""El admin de pedidos es solo para mirar: los cambios se hacen desde la gestión, que aplica las reglas."""
from django.contrib import admin

from products.admin import SoloLectura

from .models import Arrepentimiento, AvisoStock, Cupon, ItemPedido, Opinion, Pago, Pedido


class ItemInline(SoloLectura, admin.TabularInline):
    model = ItemPedido
    extra = 0


class PagoInline(SoloLectura, admin.TabularInline):
    model = Pago
    extra = 0


@admin.register(Pedido)
class PedidoAdmin(SoloLectura, admin.ModelAdmin):
    list_display = ("codigo", "nombre", "estado", "canal", "forma_pago", "total", "creado")
    list_filter = ("estado", "canal", "forma_pago")
    search_fields = ("codigo", "nombre", "telefono")
    inlines = [ItemInline, PagoInline]


@admin.register(Cupon)
class CuponAdmin(admin.ModelAdmin):
    list_display = ("codigo", "porcentaje", "desde", "hasta", "activo")


@admin.register(Opinion)
class OpinionAdmin(admin.ModelAdmin):
    list_display = ("producto", "puntaje", "calce", "publicada", "creada")
    list_filter = ("publicada", "calce")
    raw_id_fields = ("item",)


admin.site.register(AvisoStock)
admin.site.register(Arrepentimiento)
