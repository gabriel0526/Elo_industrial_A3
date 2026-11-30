from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from contas.decorators import empresa_obrigatoria
from materiais.models import Material

from . import aovivo, emails
from . import resultados as calculo
from .forms import MensagemForm, PropostaForm, TermosForm
from .models import AcaoInvalida, Negociacao, Recibo


def _local_combinado(neg):
    """Endereço completo da outra ponta, liberado só depois do aceite (antes, só bairro e cidade).

    Se quem recebe busca o material, o destino é a fornecedora; se quem fornece entrega, é a receptora.
    """
    if neg.status not in (Negociacao.ACEITA, Negociacao.CONCLUIDA):
        return None
    if neg.retirada == 'receptora':
        return {'rotulo': 'Local da retirada', 'empresa': neg.fornecedora}
    return {'rotulo': 'Local da entrega', 'empresa': neg.receptora}


def _carregar(request, pk):
    """Busca a negociação e garante que só as duas empresas envolvidas acessem."""
    neg = get_object_or_404(
        Negociacao.objects.select_related('material__empresa', 'proponente', 'ultima_alteracao_por'),
        pk=pk,
    )
    if not neg.acessivel_por(request.empresa):
        raise Http404
    return neg


@empresa_obrigatoria
def lista(request):
    empresa = request.empresa
    negociacoes = list(
        Negociacao.objects.da_empresa(empresa).select_related(
            'material__empresa', 'proponente', 'recibo'
        )
    )
    for n in negociacoes:
        n.outra = n.outra_parte(empresa)
        n.papel = n.papel_de(empresa)
        n.vez_de_mim = n.ativa and n.vez_de(empresa)

    aguardando = [n for n in negociacoes if n.ativa and n.vez_de(empresa)]
    andamento = [n for n in negociacoes if n.ativa and not n.vez_de(empresa)]
    encerradas = [n for n in negociacoes if not n.ativa]
    concluidas = [n for n in encerradas if n.status == Negociacao.CONCLUIDA]
    canceladas = [n for n in encerradas if n.status != Negociacao.CONCLUIDA]

    # filtros em "pílulas" (com contagem). Pendentes = a vez é minha; Em andamento = todas as ativas.
    filtro = request.GET.get('status', '')
    if filtro == 'pendentes':
        aguardando, andamento, encerradas = aguardando, [], []
    elif filtro == 'andamento':
        encerradas = []
    elif filtro == 'concluidas':
        aguardando, andamento, encerradas = [], [], concluidas
    elif filtro == 'canceladas':
        aguardando, andamento, encerradas = [], [], canceladas
    else:
        filtro = ''
    pilulas = [
        ('', 'Todas', len(negociacoes)),
        ('pendentes', 'Pendentes', sum(1 for n in negociacoes if n.ativa and n.vez_de(empresa))),
        ('andamento', 'Em andamento', sum(1 for n in negociacoes if n.ativa)),
        ('concluidas', 'Concluídas', len(concluidas)),
        ('canceladas', 'Canceladas', len(canceladas)),
    ]
    return render(request, 'negociacoes/lista.html', {
        'aguardando': aguardando,
        'andamento': andamento,
        'encerradas': encerradas,
        'pilulas': pilulas,
        'filtro': filtro,
        'total': len(negociacoes),
        'versao': aovivo.versao_das_negociacoes(empresa)[0],
    })


@empresa_obrigatoria
def nova(request, material_pk):
    material = get_object_or_404(Material.objects.select_related('empresa'), pk=material_pk, ativo=True)
    empresa = request.empresa

    if material.empresa_id == empresa.pk:
        messages.error(request, 'Você não pode negociar com o seu próprio anúncio.')
        return redirect('material_detalhe', pk=material.pk)

    existente = Negociacao.objects.filter(
        material=material, proponente=empresa, status__in=[Negociacao.ABERTA, Negociacao.ACEITA]
    ).first()
    if existente:
        messages.info(request, 'Você já tem uma negociação aberta neste anúncio.')
        return redirect('negociacao_detalhe', pk=existente.pk)

    if request.method == 'POST':
        form = PropostaForm(request.POST, material=material)
        if form.is_valid():
            neg = form.save(commit=False)
            neg.material = material
            neg.proponente = empresa
            neg.ultima_alteracao_por = empresa
            neg.save()
            neg.registrar(f'{empresa.nome} enviou uma proposta: {neg.resumo()}.')
            if form.cleaned_data['mensagem']:
                neg.registrar(form.cleaned_data['mensagem'], autor=empresa)
            messages.success(request, 'Proposta enviada. Agora é só aguardar a resposta.')
            return redirect('negociacao_detalhe', pk=neg.pk)
    else:
        form = PropostaForm(
            material=material,
            initial={
                'quantidade': material.quantidade,
                'preco': material.preco,
                'modalidade': 'doacao' if material.modalidade == 'doacao' else 'venda',
            },
        )
    return render(request, 'negociacoes/nova.html', {'form': form, 'material': material})


@empresa_obrigatoria
def detalhe(request, pk):
    neg = _carregar(request, pk)
    empresa = request.empresa
    return render(request, 'negociacoes/detalhe.html', {
        'neg': neg,
        'outra': neg.outra_parte(empresa),
        'papel': neg.papel_de(empresa),
        'minha_vez': neg.vez_de(empresa),
        'ja_confirmei': neg.confirmou(empresa),
        'mensagens': neg.mensagens.select_related('autor'),
        'form_mensagem': MensagemForm(),
        'versao': aovivo.versao_da_negociacao(neg),
        'local': _local_combinado(neg),
    })


@empresa_obrigatoria
def alterar(request, pk):
    neg = _carregar(request, pk)
    if neg.status != Negociacao.ABERTA:
        messages.error(request, 'Só dá para alterar os termos enquanto a negociação está aberta.')
        return redirect('negociacao_detalhe', pk=neg.pk)

    if request.method == 'POST':
        form = TermosForm(request.POST, instance=neg, material=neg.material)
        if form.is_valid():
            dados = form.cleaned_data
            # ao validar, o form já colocou os novos valores na instância (ainda sem salvar),
            # então neg.resumo() descreve os termos novos
            try:
                neg.alterar_termos(
                    request.empresa, dados['quantidade'], dados['preco'],
                    dados['modalidade'], dados['retirada'], neg.resumo(),
                )
            except AcaoInvalida as erro:
                messages.error(request, str(erro))
            else:
                messages.success(request, 'Termos atualizados. A outra empresa precisa aceitar.')
            return redirect('negociacao_detalhe', pk=neg.pk)
    else:
        form = TermosForm(instance=neg, material=neg.material)
    return render(request, 'negociacoes/alterar.html', {'form': form, 'neg': neg})


@empresa_obrigatoria
@require_POST
def mensagem(request, pk):
    neg = _carregar(request, pk)
    if not neg.ativa:
        messages.error(request, 'Esta negociação está encerrada, não dá mais para enviar mensagens.')
        return redirect('negociacao_detalhe', pk=neg.pk)
    form = MensagemForm(request.POST)
    if form.is_valid():
        neg.registrar(form.cleaned_data['texto'], autor=request.empresa)
        neg.save()  # atualiza "atualizada_em" para a negociação subir na lista
    else:
        messages.error(request, 'Escreva uma mensagem de até 1000 caracteres.')
    return redirect('negociacao_detalhe', pk=neg.pk)


def _acao(request, pk, metodo, sucesso):
    neg = _carregar(request, pk)
    try:
        getattr(neg, metodo)(request.empresa)
    except AcaoInvalida as erro:
        messages.error(request, str(erro))
    else:
        messages.success(request, sucesso)
    return redirect('negociacao_detalhe', pk=neg.pk)


@empresa_obrigatoria
@require_POST
def aceitar(request, pk):
    return _acao(request, pk, 'aceitar', 'Proposta aceita.')


@empresa_obrigatoria
@require_POST
def encerrar(request, pk):
    return _acao(request, pk, 'encerrar', 'Negociação encerrada.')


def _avisar_envio(request, empresas, enviados, falhas, ao_concluir):
    """Diz o que realmente aconteceu com o e-mail, sem prometer o que não foi feito."""
    if not settings.EMAIL_REAL:
        messages.info(
            request,
            'O envio por e-mail ainda não está configurado neste servidor: a mensagem ficou só no terminal do servidor (modo de teste).',
        )
    elif falhas:
        nomes = ', '.join(e.nome for e in falhas)
        messages.warning(
            request,
            f'Não consegui enviar o recibo por e-mail para: {nomes}. '
            + ('Use "Enviar para o meu e-mail" na página do recibo.' if ao_concluir else 'Tente de novo em instantes.'),
        )
    else:
        messages.success(
            request,
            'Recibo enviado por e-mail para as duas empresas.' if len(empresas) > 1 else 'Recibo enviado para o seu e-mail.',
        )


@empresa_obrigatoria
@require_POST
def confirmar(request, pk):
    neg = _carregar(request, pk)
    ja_concluida = neg.status == Negociacao.CONCLUIDA
    try:
        neg.confirmar_entrega(request.empresa)
    except AcaoInvalida as erro:
        messages.error(request, str(erro))
        return redirect('negociacao_detalhe', pk=neg.pk)

    messages.success(request, 'Confirmação registrada.')
    if neg.status == Negociacao.CONCLUIDA and not ja_concluida:
        # a última confirmação conclui e emite o recibo: manda a cópia para as duas empresas
        recibo = neg.recibo
        empresas = [neg.fornecedora, neg.receptora]
        enviados, falhas = emails.enviar_recibo(recibo, empresas, emails.url_do_recibo(recibo, request))
        _avisar_envio(request, empresas, enviados, falhas, ao_concluir=True)
    return redirect('negociacao_detalhe', pk=neg.pk)


def _recibo_do_participante(request, pk):
    recibo = get_object_or_404(
        Recibo.objects.select_related('negociacao__material__empresa', 'negociacao__proponente'), pk=pk
    )
    if not recibo.negociacao.acessivel_por(request.empresa):
        raise Http404
    return recibo


@empresa_obrigatoria
def recibo(request, pk):
    recibo = _recibo_do_participante(request, pk)
    return render(request, 'negociacoes/recibo.html', {
        'recibo': recibo,
        'email_destino': emails.endereco_da_empresa(request.empresa),
        'email_real': settings.EMAIL_REAL,
    })


LIMITE_REENVIOS_POR_HORA = 5


@empresa_obrigatoria
@require_POST
def recibo_enviar(request, pk):
    """Reenvia o recibo só para o e-mail de quem pediu (nunca para a outra empresa)."""
    recibo = _recibo_do_participante(request, pk)
    chave = f'recibo-email:{request.user.pk}:{recibo.pk}'
    cache.add(chave, 0, 3600)
    if cache.incr(chave) > LIMITE_REENVIOS_POR_HORA:
        messages.error(request, 'Você já pediu o envio várias vezes. Tente de novo daqui a pouco.')
        return redirect('recibo', pk=recibo.pk)
    empresas = [request.empresa]
    enviados, falhas = emails.enviar_recibo(recibo, empresas, emails.url_do_recibo(recibo, request))
    _avisar_envio(request, empresas, enviados, falhas, ao_concluir=False)
    return redirect('recibo', pk=recibo.pk)


# ---------- painel de resultados (Etapa 5) ----------
def _periodo(request):
    chave = request.GET.get('periodo', calculo.PERIODO_PADRAO)
    return chave if chave in calculo.PERIODOS else calculo.PERIODO_PADRAO


@empresa_obrigatoria
def resultados(request):
    empresa = request.empresa
    periodo = _periodo(request)

    custo_texto = request.GET.get('custo', '').strip()
    custo = calculo.ler_valor(custo_texto)
    if custo_texto and custo is None:
        messages.error(request, 'Não entendi o valor por tonelada. Use um número, por exemplo 180,50.')

    negociacoes = calculo.concluidas(empresa, periodo)
    recentes = negociacoes[:10]
    for n in recentes:
        n.outra = n.outra_parte(empresa)
        n.papel = n.papel_de(empresa)
    return render(request, 'negociacoes/resultados.html', {
        'dados': calculo.calcular(empresa, negociacoes, custo),
        'periodos': [(chave, rotulo) for chave, (rotulo, _) in calculo.PERIODOS.items()],
        'periodo': periodo,
        'periodo_rotulo': calculo.PERIODOS[periodo][0],
        'custo_texto': custo_texto if custo else '',
        'recentes': recentes,
        'total_concluidas': len(negociacoes),
    })


@empresa_obrigatoria
def resultados_exportar(request):
    empresa = request.empresa
    negociacoes = calculo.concluidas(empresa, _periodo(request))
    resposta = HttpResponse(content_type='text/csv; charset=utf-8')
    resposta['Content-Disposition'] = 'attachment; filename="elo-industrial-historico.csv"'
    resposta.write('\ufeff')  # marca de UTF-8 para o Excel mostrar os acentos certos
    calculo.escrever_csv(resposta, empresa, negociacoes)
    return resposta


# ---------- atualização automática (Etapa 8) ----------
def _json_sem_cache(dados, status=200):
    resposta = JsonResponse(dados, status=status)
    resposta['Cache-Control'] = 'no-store'
    return resposta


def _ao_vivo(view):
    """Como empresa_obrigatoria, mas responde em JSON (a página de login não faz sentido para o script)."""

    def interna(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _json_sem_cache({'erro': 'login'}, status=401)
        empresa = getattr(request.user, 'empresa', None)
        if empresa is None:
            return _json_sem_cache({'erro': 'empresa'}, status=403)
        request.empresa = empresa
        return view(request, *args, **kwargs)

    interna.__name__ = view.__name__
    return require_GET(interna)


@_ao_vivo
def ao_vivo(request):
    versao, pendencias = aovivo.versao_das_negociacoes(request.empresa)
    return _json_sem_cache({'v': versao, 'pendencias': pendencias})


@_ao_vivo
def ao_vivo_negociacao(request, pk):
    neg = (
        Negociacao.objects.select_related('material__empresa', 'proponente')
        .filter(pk=pk).first()
    )
    # quem não participa recebe o mesmo 404 de uma negociação que não existe
    if neg is None or not neg.acessivel_por(request.empresa):
        return _json_sem_cache({'erro': 'nao_encontrada'}, status=404)
    pendencias = Negociacao.objects.pendentes_de(request.empresa).count()
    return _json_sem_cache({'v': aovivo.versao_da_negociacao(neg), 'pendencias': pendencias})


# ---------- excluir do histórico ----------
@empresa_obrigatoria
def excluir_historico(request, pk):
    """Confirma e tira UMA negociação encerrada do histórico desta empresa."""
    neg = _carregar(request, pk)
    if neg.ativa:
        messages.error(request, 'Só dá para excluir negociações encerradas ou concluídas. Cancele ou conclua esta antes.')
        return redirect('negociacao_detalhe', pk=neg.pk)
    if request.method == 'POST':
        try:
            neg.ocultar_para(request.empresa)
        except AcaoInvalida as erro:
            messages.error(request, str(erro))
            return redirect('negociacao_detalhe', pk=neg.pk)
        messages.success(request, 'Negociação removida do seu histórico. A outra empresa continua com a cópia dela.')
        return redirect('negociacoes_lista')
    return render(request, 'negociacoes/excluir.html', {'neg': neg, 'outra': neg.outra_parte(request.empresa)})


@empresa_obrigatoria
def limpar_historico(request):
    """Confirma e tira TODAS as negociações encerradas ou concluídas do histórico desta empresa."""
    empresa = request.empresa
    # a lista é sempre recalculada aqui: o navegador não escolhe quais negociações serão excluídas
    encerradas = [
        n for n in Negociacao.objects.da_empresa(empresa).select_related('material__empresa', 'proponente') if not n.ativa
    ]
    if request.method == 'POST':
        for n in encerradas:
            n.ocultar_para(empresa)
        if encerradas:
            messages.success(
                request,
                f'{len(encerradas)} negociaç{"ão removida" if len(encerradas) == 1 else "ões removidas"} do seu histórico. '
                'As outras empresas continuam com a cópia delas.',
            )
        return redirect('negociacoes_lista')
    return render(request, 'negociacoes/limpar.html', {
        'total': len(encerradas),
        'concluidas': sum(1 for n in encerradas if n.status == Negociacao.CONCLUIDA),
    })
