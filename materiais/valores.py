"""Formatação de valores e unidades no padrão brasileiro (1.234,56), num lugar só.

Usado pela negociação, pelo recibo, pelos e-mails e pelo painel de resultados, para o mesmo valor
aparecer sempre igual em todas as telas.
"""
from decimal import ROUND_HALF_UP, Decimal

# nome da unidade depois de "por": "R$ 0,45 por kg", "R$ 450,00 por tonelada"
NOMES_UNIDADE = {'kg': 'kg', 't': 'tonelada', 'm3': 'm³', 'un': 'unidade'}
PLURAIS_UNIDADE = {'kg': 'kg', 't': 'toneladas', 'm3': 'm³', 'un': 'unidades'}
SIGLAS_UNIDADE = {'kg': 'kg', 't': 't', 'm3': 'm³', 'un': 'un'}   # versão curta, para os cartões
# como a unidade aparece gravada nos recibos antigos (texto de exibição) -> código
_CODIGO_PELO_TEXTO = {'kg': 'kg', 'ton': 't', 'm³': 'm3', 'un': 'un'}


def formatar_numero(valor, casas=2):
    texto = format(Decimal(valor), f',.{casas}f')
    return texto.replace(',', '#').replace('.', ',').replace('#', '.')


def formatar_reais(valor):
    return f'R$ {formatar_numero(valor)}'


def formatar_quantidade(valor):
    """300 -> '300', 12.5 -> '12,5', 1250.75 -> '1.250,75' (sem zeros sobrando)."""
    valor = Decimal(valor)
    if valor == valor.to_integral_value():
        return formatar_numero(valor, 0)
    return formatar_numero(valor, 2).rstrip('0')


def preco_curto(valor):
    """Preço com 2 a 4 casas, sem zeros sobrando: 0.45 -> 'R$ 0,45'; 0.45333 -> 'R$ 0,4533'."""
    texto = formatar_numero(Decimal(valor).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP), 4)
    inteiro, decimais = texto.rsplit(',', 1)
    return f'R$ {inteiro},{decimais.rstrip("0").ljust(2, "0")}'


def nome_da_unidade(codigo):
    return NOMES_UNIDADE.get(codigo, codigo)


def codigo_da_unidade(texto):
    """Aceita o código ('t') ou o texto gravado em recibos antigos ('ton')."""
    return _CODIGO_PELO_TEXTO.get(texto, texto)


def quantidade_com_unidade(quantidade, codigo):
    """100 kg, 1 tonelada, 2 toneladas, 12 m³, 5 unidades."""
    unidade = NOMES_UNIDADE.get(codigo, codigo) if Decimal(quantidade) == 1 else PLURAIS_UNIDADE.get(codigo, codigo)
    return f'{formatar_quantidade(quantidade)} {unidade}'


def preco_equivalente(preco, codigo):
    """Ajuda a comparar: quem pensa em quilos vê o preço da tonelada, e vice-versa. Vazio para m³ e unidade."""
    if preco is None:
        return ''
    if codigo == 'kg':
        return f'{formatar_reais(Decimal(preco) * 1000)} por tonelada'
    if codigo == 't':
        return f'{preco_curto(Decimal(preco) / 1000)} por kg'
    return ''


def calculo(quantidade, codigo, preco, total):
    """'100 kg × R$ 0,45 por kg = R$ 45,00': mostra de onde vem o total."""
    return (
        f'{quantidade_com_unidade(quantidade, codigo)} × {formatar_reais(preco)} por {nome_da_unidade(codigo)}'
        f' = {formatar_reais(total)}'
    )
