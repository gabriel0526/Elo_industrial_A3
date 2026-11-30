from django.db import models

from contas.models import Empresa

from . import valores


class Material(models.Model):
    """Um anúncio: a empresa oferece um resíduo ou procura um material."""

    INTENCOES = [
        ('oferta', 'Tenho este material'),
        ('procura', 'Preciso deste material'),
    ]
    CATEGORIAS = [
        ('madeira', 'Madeira'),
        ('plastico', 'Plástico'),
        ('metal', 'Metal'),
        ('tecido', 'Tecido'),
        ('papel', 'Papel e papelão'),
        ('vidro', 'Vidro'),
        ('borracha', 'Borracha'),
        ('construcao', 'Construção civil'),
        ('oleos', 'Óleos e subprodutos'),
        ('outros', 'Outros'),
    ]
    UNIDADES = [
        ('kg', 'kg'),
        ('t', 'ton'),
        ('m3', 'm³'),
        ('un', 'un'),
    ]
    FREQUENCIAS = [
        ('unica', 'Uma vez só'),
        ('semanal', 'Toda semana'),
        ('mensal', 'Todo mês'),
    ]
    MODALIDADES = [
        ('venda', 'Venda'),
        ('doacao', 'Doação'),
        ('negociavel', 'A combinar'),
    ]

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name='materiais')
    intencao = models.CharField('você', max_length=8, choices=INTENCOES, default='oferta')
    categoria = models.CharField(max_length=10, choices=CATEGORIAS)
    titulo = models.CharField('título', max_length=100)
    descricao = models.TextField('descrição', blank=True)
    quantidade = models.DecimalField(max_digits=10, decimal_places=2)
    unidade = models.CharField(max_length=3, choices=UNIDADES, default='kg')
    frequencia = models.CharField('frequência', max_length=8, choices=FREQUENCIAS, default='unica')
    modalidade = models.CharField(max_length=10, choices=MODALIDADES, default='negociavel')
    preco = models.DecimalField(
        'preço por unidade (R$)', max_digits=10, decimal_places=2, null=True, blank=True
    )
    foto = models.ImageField(upload_to='materiais/', blank=True)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']
        verbose_name_plural = 'materiais'

    @property
    def unidade_nome(self):
        """Nome para usar depois de 'por': kg, tonelada, m³, unidade."""
        return valores.nome_da_unidade(self.unidade)

    @property
    def unidade_plural(self):
        return valores.PLURAIS_UNIDADE.get(self.unidade, self.unidade)

    @property
    def quantidade_curta(self):
        """'1.200 kg', '8 t' (para os cartões)."""
        return f'{valores.formatar_quantidade(self.quantidade)} {valores.SIGLAS_UNIDADE.get(self.unidade, self.unidade)}'

    @property
    def preco_curto(self):
        """'R$ 6,50/kg', 'Doação' ou 'A combinar'."""
        if self.modalidade == 'doacao':
            return 'Doação'
        if self.modalidade == 'venda' and self.preco:
            return f'{valores.formatar_reais(self.preco)}/{valores.SIGLAS_UNIDADE.get(self.unidade, self.unidade)}'
        return 'A combinar'

    @property
    def preco_texto(self):
        """'R$ 0,45 por kg' (vazio se não tem preço)."""
        if not self.preco:
            return ''
        return f'{valores.formatar_reais(self.preco)} por {self.unidade_nome}'

    def __str__(self):
        return f'{self.titulo} ({self.empresa})'
