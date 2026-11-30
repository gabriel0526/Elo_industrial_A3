from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone

from .models import Empresa
from .validadores import cnpj_valido, formatar_cnpj, processar_logo

User = get_user_model()

ESTADOS = [
    'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG',
    'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO',
]


# limites do Brasil (com folga), para descartar coordenadas absurdas vindas do navegador
LAT_BRASIL = (-34.0, 6.0)
LNG_BRASIL = (-74.5, -28.0)


class DadosEmpresaForm(forms.Form):
    """Dados da empresa e da localização. Base do cadastro, do cadastro com Google e da edição."""

    nome = forms.CharField(label='Nome da empresa', max_length=120)
    tipo = forms.ChoiceField(label='O que a empresa faz na plataforma', choices=Empresa.TIPOS)
    cep = forms.CharField(label='CEP', max_length=9, help_text='Ao digitar o CEP, preenchemos o resto do endereço.')
    logradouro = forms.CharField(label='Rua ou avenida', max_length=120)
    numero = forms.CharField(label='Número', max_length=10)
    complemento = forms.CharField(label='Complemento (opcional)', max_length=60, required=False)
    bairro = forms.CharField(max_length=80)
    cidade = forms.CharField(max_length=80)
    estado = forms.ChoiceField(choices=[(e, e) for e in ESTADOS], initial='PE')
    telefone = forms.CharField(label='Telefone (opcional)', max_length=20, required=False)
    # preenchidos pelo botão "Usar minha localização atual" (GPS do aparelho)
    latitude = forms.CharField(required=False, widget=forms.HiddenInput)
    longitude = forms.CharField(required=False, widget=forms.HiddenInput)
    aceite_privacidade = forms.BooleanField(
        label='Li e concordo com a Política de Privacidade',
        error_messages={'required': 'Para criar a conta é preciso aceitar a Política de Privacidade.'},
    )

    def __init__(self, *args, exigir_aceite=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not exigir_aceite:
            del self.fields['aceite_privacidade']

    def clean_cep(self):
        digitos = ''.join(c for c in self.cleaned_data['cep'] if c.isdigit())
        if len(digitos) != 8:
            raise forms.ValidationError('Digite um CEP com 8 números.')
        return f'{digitos[:5]}-{digitos[5:]}'

    def clean_estado(self):
        return self.cleaned_data['estado'].upper()

    @staticmethod
    def _coordenada(texto, limites):
        try:
            valor = float(str(texto).replace(',', '.'))
        except (TypeError, ValueError):
            return None
        return valor if limites[0] <= valor <= limites[1] else None

    def clean(self):
        dados = super().clean()
        lat = self._coordenada(dados.get('latitude'), LAT_BRASIL)
        lng = self._coordenada(dados.get('longitude'), LNG_BRASIL)
        # só vale se vierem as duas e dentro do Brasil; senão ignora e usa a cidade
        dados['latitude'], dados['longitude'] = (lat, lng) if lat is not None and lng is not None else (None, None)
        return dados

    def campos_da_empresa(self):
        """Valores prontos para gravar no modelo Empresa."""
        d = self.cleaned_data
        campos = {
            'nome': d['nome'], 'tipo': d['tipo'], 'cep': d['cep'], 'logradouro': d['logradouro'],
            'numero': d['numero'], 'complemento': d.get('complemento', ''), 'bairro': d['bairro'],
            'cidade': d['cidade'], 'estado': d['estado'], 'telefone': d.get('telefone', ''),
            'localizacao_precisa': d['latitude'] is not None,
        }
        if d['latitude'] is not None:
            campos['latitude'], campos['longitude'] = d['latitude'], d['longitude']
        else:
            campos['latitude'] = campos['longitude'] = None
        if d.get('aceite_privacidade'):
            campos['privacidade_aceita_em'] = timezone.now()
            campos['privacidade_versao'] = settings.POLITICA_VERSAO
        return campos


class CadastroForm(DadosEmpresaForm):
    """Cria o usuário (login por e-mail) e o perfil da empresa de uma vez."""

    email = forms.EmailField(label='E-mail')
    senha = forms.CharField(label='Senha', widget=forms.PasswordInput, min_length=8)
    senha2 = forms.CharField(label='Repita a senha', widget=forms.PasswordInput)

    field_order = [
        'nome', 'tipo', 'cep', 'logradouro', 'numero', 'complemento', 'bairro', 'cidade', 'estado',
        'telefone', 'email', 'senha', 'senha2', 'latitude', 'longitude', 'aceite_privacidade',
    ]

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError('Já existe uma conta com esse e-mail.')
        return email

    def clean(self):
        dados = super().clean()
        if dados.get('senha') and dados.get('senha') != dados.get('senha2'):
            self.add_error('senha2', 'As senhas não são iguais.')
        return dados

    def salvar(self):
        dados = self.cleaned_data
        usuario = User.objects.create_user(
            username=dados['email'], email=dados['email'], password=dados['senha']
        )
        Empresa.objects.create(usuario=usuario, **self.campos_da_empresa())
        return usuario


class CompletarCadastroForm(DadosEmpresaForm):
    """Segunda etapa de quem entrou com o Google: dados da empresa e aceite da política."""

    def salvar(self, email):
        usuario = User.objects.filter(username=email).first()
        if usuario is None:
            usuario = User(username=email, email=email)
            usuario.set_unusable_password()   # esta conta só entra pelo Google
            usuario.save()
        Empresa.objects.create(usuario=usuario, **self.campos_da_empresa())
        return usuario


class EditarEmpresaForm(DadosEmpresaForm):
    """Atualizar identificação, endereço e localização de uma empresa que já existe."""

    cnpj = forms.CharField(label='CNPJ', max_length=18, required=False, help_text='Opcional. Aceita o CNPJ numérico e o alfanumérico.')
    setor = forms.CharField(label='Setor de atuação', max_length=80, required=False)
    site = forms.URLField(label='Site (opcional)', required=False, assume_scheme='https')

    field_order = [
        'nome', 'tipo', 'cnpj', 'setor', 'telefone', 'site', 'cep', 'logradouro', 'numero', 'complemento',
        'bairro', 'cidade', 'estado', 'latitude', 'longitude',
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, exigir_aceite=False, **kwargs)

    def clean_cnpj(self):
        texto = self.cleaned_data['cnpj'].strip()
        if not texto:
            return ''
        if not cnpj_valido(texto):
            raise forms.ValidationError('CNPJ inválido. Confira os 14 caracteres e os dois últimos dígitos.')
        return formatar_cnpj(texto)

    def clean_site(self):
        site = self.cleaned_data['site']
        if site and not site.lower().startswith(('http://', 'https://')):
            raise forms.ValidationError('Use um endereço que comece com http:// ou https://.')
        return site

    def salvar(self, empresa):
        for campo, valor in self.campos_da_empresa().items():
            setattr(empresa, campo, valor)
        d = self.cleaned_data
        empresa.cnpj, empresa.setor, empresa.site = d['cnpj'], d['setor'].strip(), d['site']
        empresa.save()
        return empresa


class LogoForm(forms.Form):
    """Envio do logotipo. O arquivo é validado e regravado (veja contas/validadores.py)."""

    arquivo = forms.FileField(label='Logotipo')

    def clean_arquivo(self):
        return processar_logo(self.cleaned_data['arquivo'])


class LoginForm(AuthenticationForm):
    username = forms.EmailField(label='E-mail')

    def clean_username(self):
        return self.cleaned_data['username'].lower()
