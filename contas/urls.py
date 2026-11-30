from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

urlpatterns = [
    path('cadastro/', views.cadastro, name='cadastro'),
    path(
        'entrar/',
        auth_views.LoginView.as_view(
            template_name='registration/login.html', authentication_form=LoginForm
        ),
        name='login',
    ),
    path('sair/', auth_views.LogoutView.as_view(), name='logout'),
    path('entrar/google/', views.entrar_google, name='entrar_google'),
    path('cadastro/completar/', views.completar_cadastro, name='completar_cadastro'),
    path('conta/empresa/', views.minha_empresa, name='minha_empresa'),
    path('conta/empresa/logo/', views.enviar_logo, name='enviar_logo'),
    path('conta/empresa/logo/remover/', views.remover_logo, name='remover_logo'),
    path('conta/configuracoes/', views.configuracoes, name='configuracoes'),
    path('conta/senha/', views.AlterarSenhaView.as_view(), name='alterar_senha'),
    path('empresas/<int:pk>/', views.perfil_publico, name='perfil_publico'),
]
