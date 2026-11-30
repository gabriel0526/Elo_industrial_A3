import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from ia import servico

from .faq import SECOES, base_de_conhecimento

MAX_PERGUNTA = 300


def privacidade(request):
    return render(request, 'legal/privacidade.html')


def como_funciona(request):
    return render(request, 'publico/como_funciona.html')


def sobre(request):
    return render(request, 'publico/sobre.html')


def sustentabilidade(request):
    return render(request, 'publico/sustentabilidade.html')


def termos(request):
    return render(request, 'publico/termos.html')


def duvidas(request):
    return render(request, 'ajuda/duvidas.html', {'secoes': SECOES, 'max_pergunta': MAX_PERGUNTA})


def _quem_pergunta(request):
    """Logado: pelo usuário. Visitante: pela sessão (criada na hora), para um não gastar o limite de todos."""
    if request.user.is_authenticated:
        return f'usuario:{request.user.pk}'
    if not request.session.session_key:
        request.session.create()
    return f'sessao:{request.session.session_key}'


@require_POST
def perguntar(request):
    if not servico.disponivel():
        return JsonResponse({'erro': 'O assistente não está ativado neste servidor. Veja as respostas abaixo.'}, status=503)
    try:
        corpo = json.loads(request.body or '{}')
    except ValueError:
        corpo = {}
    pergunta = str(corpo.get('pergunta') or '').strip()
    if len(pergunta) < 5:
        return JsonResponse({'erro': 'Escreva a sua dúvida com algumas palavras.'}, status=400)
    if len(pergunta) > MAX_PERGUNTA:
        return JsonResponse({'erro': f'Use no máximo {MAX_PERGUNTA} caracteres.'}, status=400)

    try:
        servico.checar_limite_chave('duvidas-global', settings.IA_LIMITE_DUVIDAS_GLOBAL)
        servico.checar_limite_chave(f'duvidas:{_quem_pergunta(request)}', settings.IA_LIMITE_DUVIDAS_POR_HORA)
    except servico.LimiteExcedido:
        return JsonResponse({'erro': 'Muitas perguntas por agora. Tente mais tarde ou leia as respostas abaixo.'}, status=429)

    contato = f'{settings.CONTATO_TELEFONE} ({settings.CONTATO_NOME}, {settings.CONTATO_HORARIO})'
    try:
        resposta = servico.responder_duvida(pergunta, base_de_conhecimento(), contato)
    except servico.IAIndisponivel as erro:
        return JsonResponse({'erro': str(erro)}, status=503)
    except servico.IAErro as erro:
        return JsonResponse({'erro': str(erro)}, status=502)
    return JsonResponse({'resposta': resposta})
