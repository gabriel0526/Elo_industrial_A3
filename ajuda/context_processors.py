from django.conf import settings


def _link_telefone(texto):
    """'(61) 2017-3441' -> '+556120173441', para o link tel: funcionar no celular."""
    digitos = ''.join(c for c in texto if c.isdigit())
    if not digitos:
        return ''
    return '+' + (digitos if digitos.startswith('55') and len(digitos) > 11 else '55' + digitos)


def site(request):
    """Dados que várias páginas usam: contato, chaves públicas do Google e versão da política."""
    return {
        'contato': {
            'telefone': settings.CONTATO_TELEFONE,
            'link': _link_telefone(settings.CONTATO_TELEFONE),
            'nome': settings.CONTATO_NOME,
            'horario': settings.CONTATO_HORARIO,
        },
        'GOOGLE_CLIENT_ID': settings.GOOGLE_CLIENT_ID,
        'POLITICA_VERSAO': settings.POLITICA_VERSAO,
        'POLITICA_DATA': settings.POLITICA_DATA,
    }
