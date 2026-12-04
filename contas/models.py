from urllib.parse import quote_plus

from django.conf import settings
from django.db import models

from materiais.geo import coordenadas, distancia_km


class Empresa(models.Model):
    """Perfil da empresa, ligado ao usuário que faz login."""

    TIPOS = [
        ('gerador', 'Gero resíduo e quero destiná-lo'),
        ('comprador', 'Preciso de material como insumo'),
        ('ambos', 'As duas coisas'),
    ]

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='empresa'
    )
    nome = models.CharField('nome da empresa', max_length=120)
    tipo = models.CharField('o que a empresa faz na plataforma', max_length=10, choices=TIPOS)
    cidade = models.CharField(max_length=80)
    estado = models.CharField(max_length=2, help_text='Sigla, por exemplo PE')
    telefone = models.CharField(max_length=20, blank=True)
    cnpj = models.CharField('CNPJ', max_length=18, blank=True)
    setor = models.CharField('setor de atuação', max_length=80, blank=True)
    site = models.URLField('site', blank=True)
    logo = models.ImageField('logotipo', upload_to='logos/', blank=True)
    cep = models.CharField('CEP', max_length=9, blank=True)
    logradouro = models.CharField('rua ou avenida', max_length=120, blank=True)
    numero = models.CharField('número', max_length=10, blank=True)
    complemento = models.CharField(max_length=60, blank=True)
    bairro = models.CharField(max_length=80, blank=True)
    latitude = models.FloatField(null=True, blank=True, editable=False)
    longitude = models.FloatField(null=True, blank=True, editable=False)
    # True quando a localização veio do aparelho (GPS) e não da tabela de cidades
    localizacao_precisa = models.BooleanField(default=False, editable=False)
    # prova do aceite da Política de Privacidade (LGPD): quando e qual versão
    privacidade_aceita_em = models.DateTimeField(null=True, blank=True, editable=False)
    privacidade_versao = models.CharField(max_length=10, blank=True, editable=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nome']

    def save(self, *args, **kwargs):
        # Com GPS, mantém o ponto exato. Sem GPS, usa a cidade para calcular distâncias.
        tem_gps = self.localizacao_precisa and self.latitude is not None and self.longitude is not None
        if not tem_gps:
            xy = coordenadas(self.cidade, self.estado)
            self.latitude, self.longitude = xy if xy else (None, None)
            self.localizacao_precisa = False
        super().save(*args, **kwargs)

    # ---------- endereço e Google Maps ----------
    @property
    def iniciais(self):
        """'Gabriel Phellipi Lima Silva' -> 'GP' (para o avatar)."""
        partes = [p for p in self.nome.split() if p[:1].isalnum()]
        return ''.join(p[0] for p in partes[:2]).upper() or '?'

    @property
    def endereco_aproximado(self):
        """O que qualquer visitante pode ver: bairro e cidade, sem rua nem número."""
        return ', '.join(p for p in [self.bairro, f'{self.cidade} - {self.estado}'] if p)

    @property
    def endereco_completo(self):
        """Só aparece para a outra empresa depois que uma negociação é aceita."""
        rua = ', '.join(p for p in [self.logradouro, self.numero] if p)
        if rua and self.complemento:
            rua += f' ({self.complemento})'
        partes = [rua, self.bairro, f'{self.cidade} - {self.estado}', self.cep]
        return ', '.join(p for p in partes if p)

    def consulta_mapa(self, exato=False):
        """O que vai para o Google Maps. Sem 'exato', só bairro e cidade: nunca revela rua e número."""
        if not exato:
            return self.endereco_aproximado
        if self.localizacao_precisa and self.ponto:
            return f'{self.latitude:.6f},{self.longitude:.6f}'
        return self.endereco_completo

    def url_mapa(self, exato=False):
        """Abre o local no Google Maps (link oficial; não precisa de chave)."""
        return 'https://www.google.com/maps/search/?api=1&query=' + quote_plus(self.consulta_mapa(exato))

    def url_rota(self, exato=False):
        """Abre o Google Maps já traçando o caminho até o local."""
        return 'https://www.google.com/maps/dir/?api=1&destination=' + quote_plus(self.consulta_mapa(exato))

    # os templates não passam argumentos, então o endereço exato ganha propriedades próprias
    @property
    def url_mapa_exato(self):
        return self.url_mapa(exato=True)

    @property
    def url_rota_exata(self):
        return self.url_rota(exato=True)

    @property
    def endereco_completo_preenchido(self):
        return bool(self.logradouro and self.numero and self.bairro)

    @property
    def ponto(self):
        if self.latitude is None or self.longitude is None:
            return None
        return (self.latitude, self.longitude)

    @property
    def precisao_localizacao(self):
        """'exata' (GPS), 'cidade' (centro da cidade) ou 'desconhecida' (cidade fora da tabela e sem GPS)."""
        if self.ponto is None:
            return 'desconhecida'
        return 'exata' if self.localizacao_precisa else 'cidade'

    def distancia_ate(self, outra):
        """Distância em km até outra empresa, ou None se não der para calcular."""
        if self.ponto and outra.ponto:
            return distancia_km(self.ponto, outra.ponto)
        return None

    def __str__(self):
        return self.nome
