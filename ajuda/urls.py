from django.urls import path

from . import views

urlpatterns = [
    path('privacidade/', views.privacidade, name='privacidade'),
    path('como-funciona/', views.como_funciona, name='como_funciona'),
    path('sobre/', views.sobre, name='sobre'),
    path('sustentabilidade/', views.sustentabilidade, name='sustentabilidade'),
    path('termos/', views.termos, name='termos'),
    path('duvidas/', views.duvidas, name='duvidas'),
    path('duvidas/perguntar/', views.perguntar, name='duvidas_perguntar'),
]
