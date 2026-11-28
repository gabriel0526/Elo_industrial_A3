import json

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import google
from .decorators import empresa_obrigatoria
from .forms import CadastroForm, CompletarCadastroForm, EditarEmpresaForm

User = get_user_model()
CHAVE_SESSAO_GOOGLE = 'google_identidade'


def cadastro(request):
    if request.user.is_authenticated:
        return redirect('painel')

    if request.method == 'POST':
        form = CadastroForm(request.POST)
        if form.is_valid():
            usuario = form.salvar()
            login(request, usuario)
            messages.success(request, 'Conta criada! Agora cadastre o seu primeiro material.')
            return redirect('painel')
    else:
        form = CadastroForm()

    return render(request, 'contas/cadastro.html', {'form': form})


# ---------- entrar com o Google ----------
@require_POST
def entrar_google(request):
    try:
        corpo = json.loads(request.body or '{}')
    except ValueError:
        corpo = {}
    token = str(corpo.get('credential') or '')
    if not token:
        return JsonResponse({'erro': 'Credencial ausente.'}, status=400)
    try:
        identidade = google.verificar_credencial(token)
    except google.GoogleIndisponivel as erro:
        return JsonResponse({'erro': str(erro)}, status=503)
    except google.CredencialInvalida as erro:
        return JsonResponse({'erro': str(erro)}, status=401)

    usuario = User.objects.filter(username=identidade['email']).first()
    if usuario is not None and usuario.has_usable_password():
        # Conta criada com e-mail e senha: não juntamos automaticamente com o Google, porque o e-mail
        # dela nunca foi verificado e alguém poderia ter cadastrado o e-mail de outra pessoa antes.
        return JsonResponse({
            'erro': 'Já existe uma conta com esse e-mail criada com senha. Entre com o e-mail e a senha.'
        }, status=409)

    if usuario is not None and hasattr(usuario, 'empresa'):
        login(request, usuario)
        return JsonResponse({'proximo': reverse('painel')})

    # primeira vez: guarda só na sessão e pede os dados da empresa e o aceite antes de criar qualquer coisa
    request.session[CHAVE_SESSAO_GOOGLE] = identidade
    return JsonResponse({'proximo': reverse('completar_cadastro')})


def completar_cadastro(request):
    identidade = request.session.get(CHAVE_SESSAO_GOOGLE)
    if request.user.is_authenticated and hasattr(request.user, 'empresa'):
        return redirect('painel')
    if not identidade:
        messages.error(request, 'Entre com o Google de novo para continuar o cadastro.')
        return redirect('login')

    if request.method == 'POST':
        form = CompletarCadastroForm(request.POST)
        if form.is_valid():
            usuario = form.salvar(identidade['email'])
            request.session.pop(CHAVE_SESSAO_GOOGLE, None)
            login(request, usuario)
            messages.success(request, 'Conta criada! Agora cadastre o seu primeiro material.')
            return redirect('painel')
    else:
        form = CompletarCadastroForm(initial={'nome': identidade.get('nome', '')})
    return render(request, 'contas/completar.html', {'form': form, 'email': identidade['email']})


# ---------- editar a empresa e a localização ----------
@empresa_obrigatoria
def minha_empresa(request):
    empresa = request.empresa
    if request.method == 'POST':
        form = EditarEmpresaForm(request.POST)
        if form.is_valid():
            form.salvar(empresa)
            messages.success(request, 'Dados da empresa atualizados.')
            return redirect('painel')
    else:
        form = EditarEmpresaForm(initial={
            'nome': empresa.nome, 'tipo': empresa.tipo, 'cep': empresa.cep, 'logradouro': empresa.logradouro,
            'numero': empresa.numero, 'complemento': empresa.complemento, 'bairro': empresa.bairro,
            'cidade': empresa.cidade, 'estado': empresa.estado, 'telefone': empresa.telefone,
            'latitude': empresa.latitude if empresa.localizacao_precisa else '',
            'longitude': empresa.longitude if empresa.localizacao_precisa else '',
        })
    return render(request, 'contas/empresa.html', {'form': form, 'empresa': empresa})
