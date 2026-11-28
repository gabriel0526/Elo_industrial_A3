"""Confere o "Entrar com o Google".

O botão do Google entrega ao navegador uma credencial (um token assinado pelo Google). Aqui o servidor
confere que ela é de verdade: assinatura, validade e se foi emitida para o NOSSO aplicativo (GOOGLE_CLIENT_ID).
Nunca se confia no e-mail que o navegador diz ter: só no que está dentro do token verificado.
"""
from django.conf import settings


class GoogleIndisponivel(Exception):
    """Sem GOOGLE_CLIENT_ID ou biblioteca não instalada."""


class CredencialInvalida(Exception):
    """Token falso, vencido, de outro aplicativo, ou e-mail não verificado."""


def verificar_credencial(token):
    if not settings.GOOGLE_CLIENT_ID:
        raise GoogleIndisponivel('Defina GOOGLE_CLIENT_ID no .env para ativar o login com Google.')
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
    except ImportError as erro:
        raise GoogleIndisponivel('Instale o pacote: pip install -r requirements.txt') from erro

    try:
        dados = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except ValueError as erro:     # assinatura inválida, vencido, outro aplicativo
        raise CredencialInvalida('Não foi possível confirmar o login com o Google.') from erro
    except Exception as erro:      # falha de rede ao buscar as chaves do Google
        raise CredencialInvalida('Não consegui falar com o Google agora. Tente de novo.') from erro

    if not dados.get('email') or not dados.get('email_verified'):
        raise CredencialInvalida('O Google não confirmou o seu e-mail.')
    return {'email': dados['email'].lower(), 'nome': dados.get('name', '')}
