from django.urls import path

from . import gestion, views

app_name = "pedidos"

urlpatterns = [
    # Públicas
    path("pedido/", views.nuevo_pedido, name="nuevo"),
    path("pedido/<uuid:token>/", views.seguimiento, name="seguimiento"),
    path("pedido/<uuid:token>/opinar/<int:item_pk>/", views.opinar, name="opinar"),
    path("avisame/<int:variante_pk>/", views.avisame, name="avisame"),
    path("arrepentimiento/", views.arrepentimiento, name="arrepentimiento"),
    # Personal
    path("hoy/", gestion.hoy, name="hoy"),
    path("pedidos/", gestion.listar, name="listar"),
    path("pedidos/mostrador/", gestion.mostrador, name="mostrador"),
    path("pedidos/<int:pk>/", gestion.detalle, name="detalle"),
    path("pedidos/<int:pk>/confirmar/", gestion.confirmar, name="confirmar"),
    path("pedidos/<int:pk>/cobrar/", gestion.cobrar, name="cobrar"),
    path("pedidos/<int:pk>/listo/", gestion.marcar_listo, name="marcar_listo"),
    path("pedidos/<int:pk>/entregar/", gestion.entregar, name="entregar"),
    path("pedidos/<int:pk>/cancelar/", gestion.cancelar, name="cancelar"),
    path("pedidos/<int:pk>/agregar/", gestion.agregar_item, name="agregar_item"),
    path("pedidos/<int:pk>/quitar/<int:item_pk>/", gestion.quitar_item, name="quitar_item"),
    path("avisos/<int:pk>/listo/", gestion.marcar_avisado, name="marcar_avisado"),
    path("arrepentimientos/<int:pk>/resolver/", gestion.resolver_arrepentimiento, name="resolver_arrepentimiento"),
]
