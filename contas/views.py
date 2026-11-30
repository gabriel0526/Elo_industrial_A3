import json

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from . import google
from .decorators import empresa_obrigatoria
from .forms import CadastroForm, CompletarCadastroForm, EditarEmpresaForm, LogoForm
from .models import Empresa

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
            'cnpj': empresa.cnpj, 'setor': empresa.setor, 'site': empresa.site,
            'latitude': empresa.latitude if empresa.localizacao_precisa else '',
            'longitude': empresa.longitude if empresa.localizacao_precisa else '',
        })
    return render(request, 'contas/empresa.html', {'form': form, 'empresa': empresa, 'form_logo': LogoForm()})


@empresa_obrigatoria
@require_POST
def enviar_logo(request):
    empresa = request.empresa
    form = LogoForm(request.POST, request.FILES)
    if form.is_valid():
        if empresa.logo:
            empresa.logo.delete(save=False)           # não deixa logotipos velhos acumulando no disco
        empresa.logo.save(form.cleaned_data['arquivo'].name, form.cleaned_data['arquivo'], save=True)
        messages.success(request, 'Logotipo atualizado.')
    else:
        messages.error(request, ' '.join(form.errors['arquivo']))
    return redirect('minha_empresa')


@empresa_obrigatoria
@require_POST
def remover_logo(request):
    if request.empresa.logo:
        request.empresa.logo.delete(save=True)
        messages.success(request, 'Logotipo removido.')
    return redirect('minha_empresa')


@empresa_obrigatoria
def configuracoes(request):
    return render(request, 'contas/configuracoes.html', {
        'empresa': request.empresa,
        'usa_senha': request.user.has_usable_password(),
    })


class AlterarSenhaView(SuccessMessageMixin, PasswordChangeView):
    template_name = 'contas/alterar_senha.html'
    success_url = reverse_lazy('configuracoes')
    success_message = 'Senha alterada.'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.has_usable_password():
            messages.info(request, 'Esta conta entra pelo Google e não tem senha para alterar.')
            return redirect('configuracoes')
        return super().dispatch(request, *args, **kwargs)


def perfil_publico(request, pk):
    """Página pública da empresa: só o que a própria empresa quis mostrar (sem CNPJ, telefone nem rua)."""
    empresa = get_object_or_404(Empresa, pk=pk)
    anuncios = list(empresa.materiais.filter(ativo=True).select_related('empresa')[:12])
    return render(request, 'contas/perfil_publico.html', {'empresa_perfil': empresa, 'anuncios': anuncios})
