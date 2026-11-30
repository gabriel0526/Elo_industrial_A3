"""E-mail do recibo (enviado quando a negociação conclui e quando a empresa pede o reenvio).

Cada empresa recebe a sua própria mensagem (as duas não veem o e-mail uma da outra). O e-mail leva os dados do
recibo e o link para a página dele; não leva telefone nem endereço. Se o envio falhar, quem chama decide o que
avisar: uma falha aqui nunca pode desfazer a conclusão da negociação.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

log = logging.getLogger(__name__)


def endereco_da_empresa(empresa):
    """E-mail da conta da empresa ('' se por algum motivo não houver um válido)."""
    usuario = empresa.usuario
    email = (usuario.email or usuario.username or '').strip()
    return email if '@' in email else ''


def url_do_recibo(recibo, request=None):
    """Link absoluto. SITE_URL (no .env) tem prioridade, porque o Codespaces muda de endereço."""
    caminho = reverse('recibo', args=[recibo.pk])
    if settings.SITE_URL:
        return settings.SITE_URL.rstrip('/') + caminho
    return request.build_absolute_uri(caminho) if request is not None else caminho


def montar_mensagem(recibo, empresa, url):
    neg = recibo.negociacao
    contexto = {
        'recibo': recibo,
        'empresa': empresa,
        'papel': 'fornecedora' if neg.papel_de(empresa) == 'fornecedora' else 'receptora',
        'outra': neg.outra_parte(empresa),
        'concluida_em': timezone.localtime(neg.concluida_em) if neg.concluida_em else recibo.emitido_em,
        'url': url,
        'contato': {
            'telefone': settings.CONTATO_TELEFONE, 'nome': settings.CONTATO_NOME, 'horario': settings.CONTATO_HORARIO,
        },
    }
    # o assunto só leva o código do recibo: nada digitado por usuários entra no cabeçalho do e-mail
    assunto = f'Recibo {recibo.codigo}: negociação concluída no Elo Industrial'
    mensagem = EmailMultiAlternatives(
        assunto, render_to_string('emails/recibo.txt', contexto), settings.DEFAULT_FROM_EMAIL,
        [endereco_da_empresa(empresa)],
    )
    mensagem.attach_alternative(render_to_string('emails/recibo.html', contexto), 'text/html')
    return mensagem


def enviar_recibo(recibo, empresas, url):
    """Envia a cada empresa a sua cópia. Devolve (quem recebeu, quem falhou)."""
    enviados, falhas = [], []
    for empresa in empresas:
        if not endereco_da_empresa(empresa):
            falhas.append(empresa)
            continue
        try:
            montar_mensagem(recibo, empresa, url).send(fail_silently=False)
            enviados.append(empresa)
        except Exception:   # SMTP fora do ar, senha errada, tempo esgotado...
            log.exception('Falha ao enviar o recibo %s para a empresa %s', recibo.codigo, empresa.pk)
            falhas.append(empresa)
    return enviados, falhas
