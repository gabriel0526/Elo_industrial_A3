"""CNPJ (numérico e alfanumérico) e imagem de logotipo.

CNPJ: desde 31/07/2026 o CNPJ pode ter letras nas 12 primeiras posições. O dígito verificador continua sendo
módulo 11; só muda a conversão do caractere: valor = código ASCII - 48 ('0'..'9' valem 0..9 e 'A'..'Z' valem 17..42).
O mesmo cálculo vale para o CNPJ numérico antigo.
"""
import re
import secrets
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

PESOS_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
PESOS_2 = [6] + PESOS_1


def normalizar_cnpj(texto):
    """Tira pontos, barra e hífen e põe em maiúsculas: '12.abc.345/01de-35' -> '12ABC34501DE35'."""
    return re.sub(r'[^0-9A-Za-z]', '', str(texto or '')).upper()


def _digito(valores, pesos):
    resto = sum(v * p for v, p in zip(valores, pesos)) % 11
    return 0 if resto < 2 else 11 - resto


def cnpj_valido(texto):
    cnpj = normalizar_cnpj(texto)
    if not re.fullmatch(r'[0-9A-Z]{12}[0-9]{2}', cnpj):
        return False
    if len(set(cnpj)) == 1:          # 00000000000000, 11111111111111...
        return False
    valores = [ord(c) - 48 for c in cnpj]
    return valores[12] == _digito(valores[:12], PESOS_1) and valores[13] == _digito(valores[:13], PESOS_2)


def formatar_cnpj(texto):
    c = normalizar_cnpj(texto)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}'


# ---------------------------------------------------------------------------
# Logotipo
# ---------------------------------------------------------------------------
LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_MAX_PIXELS = 25_000_000         # recusa "bombas de descompressão" (imagem minúscula em bytes e gigante em pixels)
LOGO_LADO_MAXIMO = 512


def processar_logo(arquivo):
    """Valida e REGRAVA o logotipo: formato PNG ou JPG de verdade, no máximo 512 px e sem metadados.

    Regravar (em vez de guardar o arquivo enviado) descarta EXIF (que pode ter GPS), scripts escondidos e
    qualquer coisa que não seja imagem. O nome do arquivo é aleatório: o nome enviado nunca é usado.
    """
    if arquivo.size > LOGO_MAX_BYTES:
        raise ValidationError('A imagem passa de 2 MB. Envie um arquivo menor.')
    try:
        imagem = Image.open(arquivo)
        formato = imagem.format
        if formato not in ('PNG', 'JPEG'):
            raise ValidationError('Envie uma imagem PNG ou JPG.')
        if imagem.width * imagem.height > LOGO_MAX_PIXELS:
            raise ValidationError('A imagem é grande demais. Use uma de até 5000 x 5000 pixels.')
        imagem.load()
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError('Não consegui ler esta imagem. Envie um PNG ou JPG válido.')

    imagem.thumbnail((LOGO_LADO_MAXIMO, LOGO_LADO_MAXIMO))
    saida = BytesIO()
    if formato == 'PNG':
        imagem.convert('RGBA').save(saida, 'PNG', optimize=True)
        extensao = 'png'
    else:
        imagem.convert('RGB').save(saida, 'JPEG', quality=88, optimize=True)
        extensao = 'jpg'
    return ContentFile(saida.getvalue(), name=f'logo-{secrets.token_hex(8)}.{extensao}')
