from django.urls import path

from . import views

urlpatterns = [
    path('', views.lab_view, name='lab'),
    path('<int:product_id>/', views.lab_view, name='lab_product'),
    path('resultado/<int:pk>/', views.lab_resultado, name='lab_resultado'),
    path('foto/<int:pk>/<str:cual>/', views.lab_foto, name='lab_foto'),
    path('api/search/', views.live_search_api, name='live_search_api'),
]
