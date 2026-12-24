from django.urls import path

from . import gestion, views

app_name = "products"

urlpatterns = [
    path("", views.home, name="home"),
    path("catalogo/", views.catalog, name="catalog"),
    path("catalogo/<slug:category_slug>/", views.catalog, name="catalog_by_category"),
    path("producto/<slug:slug>/", views.product_detail, name="detail"),
    path("favoritos/", views.favoritos, name="favoritos"),
    # Personal
    path("prendas/", gestion.listar_prendas, name="listar_prendas"),
    path("prendas/nueva/", gestion.crear_prenda, name="crear_prenda"),
    path("prendas/<int:pk>/", gestion.detalle_prenda, name="detalle_prenda"),
    path("prendas/<int:pk>/editar/", gestion.editar_prenda, name="editar_prenda"),
    path("prendas/<int:pk>/quitar/", gestion.quitar_prenda, name="quitar_prenda"),
    path("prendas/<int:pk>/talles/agregar/", gestion.agregar_talle, name="agregar_talle"),
    path("prendas/talles/<int:pk>/mover/", gestion.mover_stock, name="mover_stock"),
    path("prendas/talles/<int:pk>/quitar/", gestion.quitar_talle, name="quitar_talle"),
]
