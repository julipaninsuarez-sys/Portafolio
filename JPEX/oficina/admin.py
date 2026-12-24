from django.contrib import admin

from products.admin import SoloLectura

from .models import CategoriaGasto, Empleado, Gasto, RegistroCambio


@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "puesto", "usuario", "activo")


@admin.register(Gasto)
class GastoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "categoria", "detalle", "monto", "anulado")
    list_filter = ("categoria", "anulado")


@admin.register(RegistroCambio)
class RegistroCambioAdmin(SoloLectura, admin.ModelAdmin):
    list_display = ("fecha", "quien", "accion", "objeto")


admin.site.register(CategoriaGasto)
