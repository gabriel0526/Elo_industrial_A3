from django.urls import path

from . import views

urlpatterns = [
    path('privacidade/', views.privacidade, name='privacidade'),
    path('duvidas/', views.duvidas, name='duvidas'),
    path('duvidas/perguntar/', views.perguntar, name='duvidas_perguntar'),
]
