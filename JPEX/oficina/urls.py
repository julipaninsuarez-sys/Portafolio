from django.urls import path

from . import views

app_name = "oficina"

urlpatterns = [
    path("numeros/", views.numeros, name="numeros"),
    path("gastos/", views.listar_gastos, name="gastos"),
    path("gastos/nuevo/", views.cargar_gasto, name="crear_gasto"),
    path("gastos/<int:pk>/editar/", views.cargar_gasto, name="editar_gasto"),
    path("gastos/<int:pk>/anular/", views.anular_gasto, name="anular_gasto"),
    path("personal/", views.listar_empleados, name="empleados"),
    path("personal/nuevo/", views.cargar_empleado, name="crear_empleado"),
    path("personal/<int:pk>/", views.detalle_empleado, name="detalle_empleado"),
    path("personal/<int:pk>/editar/", views.cargar_empleado, name="editar_empleado"),
    path("personal/<int:pk>/acceso/", views.dar_acceso, name="dar_acceso"),
    path("personal/<int:pk>/estado/", views.cambiar_estado_empleado, name="estado_empleado"),
    path("cupones/", views.cupones, name="cupones"),
    path("cupones/<int:pk>/cambiar/", views.cambiar_cupon, name="cambiar_cupon"),
    path("opiniones/", views.opiniones, name="opiniones"),
    path("opiniones/<int:pk>/cambiar/", views.cambiar_opinion, name="cambiar_opinion"),
    path("historial/", views.historial, name="historial"),
]
