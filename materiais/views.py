from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render

from contas.decorators import empresa_obrigatoria
from contas.forms import LAT_BRASIL, LNG_BRASIL
from negociacoes.models import Negociacao

from .forms import FiltroForm, MaterialForm
from . import categorias as cat
from .geo import distancia_km
from .match import combinacoes_para
from .models import Material

POR_PAGINA = 10


def _coordenada(texto, limites):
    try:
        valor = float(str(texto).replace(',', '.'))
    except (TypeError, ValueError):
        return None
    return valor if limites[0] <= valor <= limites[1] else None


def home(request):
    contagem = dict(
        Material.objects.filter(ativo=True).values_list('categoria').annotate(n=Count('id'))
    )
    categorias = [
        {'chave': chave, 'rotulo': cat.PLURAIS.get(chave, rotulo), 'n': contagem.get(chave, 0)}
        for chave, rotulo in Material.CATEGORIAS
    ]
    recentes = Material.objects.filter(ativo=True).select_related('empresa')[:6]
    return render(request, 'home.html', {'categorias': categorias, 'recentes': recentes})


def _com_contagens(materiais):
    for m in materiais:
        # quantas combinações o sistema encontrou para cada anúncio ativo
        m.qtd_combinacoes = len(combinacoes_para(m, limite=50)) if m.ativo else 0
        m.qtd_negociacoes = m.negociacoes.filter(status__in=['aberta', 'aceita']).count()
    return materiais


@empresa_obrigatoria
def painel(request):
    """Visão geral: números rápidos, últimos anúncios e negociações recentes."""
    empresa = request.empresa
    materiais = list(empresa.materiais.all())
    negociacoes = list(
        Negociacao.objects.da_empresa(empresa)
        .select_related('material__empresa', 'proponente', 'recibo')
        .order_by('-atualizada_em')
    )
    for n in negociacoes:
        n.outra = n.outra_parte(empresa)
        n.papel = n.papel_de(empresa)
    return render(request, 'materiais/painel.html', {
        'empresa': empresa,
        'anuncios_ativos': sum(1 for m in materiais if m.ativo),
        'anuncios_total': len(materiais),
        'em_andamento': sum(1 for n in negociacoes if n.ativa),
        'concluidas': sum(1 for n in negociacoes if n.status == Negociacao.CONCLUIDA),
        'pendentes': sum(1 for n in negociacoes if n.ativa and n.vez_de(empresa)),
        'ultimos_anuncios': materiais[:3],
        'negociacoes_recentes': negociacoes[:4],
    })


@empresa_obrigatoria
def meus_anuncios(request):
    empresa = request.empresa
    todos = list(empresa.materiais.all())
    filtro = request.GET.get('f', '')
    if filtro not in ('ativos', 'pausados'):
        filtro = ''
    mostrados = [m for m in todos if (filtro == '' or (m.ativo if filtro == 'ativos' else not m.ativo))]
    return render(request, 'materiais/meus_anuncios.html', {
        'materiais': _com_contagens(mostrados),
        'filtro': filtro,
        'n_todos': len(todos),
        'n_ativos': sum(1 for m in todos if m.ativo),
        'n_pausados': sum(1 for m in todos if not m.ativo),
    })


@empresa_obrigatoria
def material_novo(request):
    if request.method == 'POST':
        form = MaterialForm(request.POST, request.FILES)
        if form.is_valid():
            material = form.save(commit=False)
            material.empresa = request.empresa
            material.save()
            messages.success(request, 'Material cadastrado.')
            return redirect('painel')
    else:
        form = MaterialForm()
    return render(request, 'materiais/form.html', {'form': form, 'titulo': 'Novo material', 'ia_material': True})


@empresa_obrigatoria
def material_editar(request, pk):
    # só a dona do anúncio consegue editar
    material = get_object_or_404(Material, pk=pk, empresa=request.empresa)
    if request.method == 'POST':
        form = MaterialForm(request.POST, request.FILES, instance=material)
        if form.is_valid():
            form.save()
            messages.success(request, 'Alterações salvas.')
            return redirect('painel')
    else:
        form = MaterialForm(instance=material)
    return render(request, 'materiais/form.html', {'form': form, 'titulo': 'Editar material'})


@empresa_obrigatoria
def material_excluir(request, pk):
    material = get_object_or_404(Material, pk=pk, empresa=request.empresa)
    if request.method == 'POST':
        try:
            material.delete()
        except ProtectedError:
            messages.error(
                request,
                'Este anúncio tem negociações registradas e não pode ser excluído. '
                'Desmarque "Anúncio ativo" ao editar para tirá-lo da busca.',
            )
            return redirect('painel')
        messages.success(request, 'Material excluído.')
        return redirect('painel')
    return render(request, 'materiais/excluir.html', {'material': material})


def material_detalhe(request, pk):
    material = get_object_or_404(Material.objects.select_related('empresa'), pk=pk, ativo=True)
    combinacoes = combinacoes_para(material)

    # o que a empresa logada pode fazer neste anúncio
    minha_negociacao = None
    empresa = getattr(request.user, 'empresa', None) if request.user.is_authenticated else None
    if empresa and material.empresa_id != empresa.pk:
        minha_negociacao = Negociacao.objects.filter(
            material=material, proponente=empresa, status__in=[Negociacao.ABERTA, Negociacao.ACEITA]
        ).first()

    dono = bool(empresa and material.empresa_id == empresa.pk)
    return render(request, 'materiais/detalhe.html', {
        'material': material,
        'combinacoes': combinacoes,
        'dono': dono,
        'minha_negociacao': minha_negociacao,
        'distancia': empresa.distancia_ate(material.empresa) if empresa and not dono else None,
        'distancia_aprox': not (empresa and empresa.localizacao_precisa and material.empresa.localizacao_precisa),
    })


def buscar(request):
    """Lista pública de anúncios com filtros e ordenação."""
    form = FiltroForm(request.GET)
    form.is_valid()  # todos os campos são opcionais
    filtros = form.cleaned_data

    anuncios = Material.objects.filter(ativo=True).select_related('empresa')
    if filtros.get('q'):
        termo = filtros['q']
        anuncios = anuncios.filter(
            Q(titulo__icontains=termo) | Q(descricao__icontains=termo) | Q(empresa__nome__icontains=termo)
        )
    if filtros.get('intencao'):
        anuncios = anuncios.filter(intencao=filtros['intencao'])
    if filtros.get('categoria'):
        anuncios = anuncios.filter(categoria=filtros['categoria'])
    if filtros.get('modalidade'):
        anuncios = anuncios.filter(modalidade=filtros['modalidade'])
    if filtros.get('cidade'):
        anuncios = anuncios.filter(empresa__cidade__icontains=filtros['cidade'])
    if filtros.get('estado'):
        anuncios = anuncios.filter(empresa__estado__iexact=filtros['estado'])

    # "Perto de onde?": do aparelho (GPS), se a pessoa permitiu; senão, do endereço da empresa logada
    minha_empresa = getattr(request.user, 'empresa', None) if request.user.is_authenticated else None
    # origem_tipo diz de onde a distância é medida (a tela explica isso para a pessoa):
    #   gps | empresa_exata | empresa_cidade | empresa_sem_ponto | nenhuma
    origem, origem_rotulo, usando_gps, origem_precisa, origem_tipo = None, '', False, False, 'nenhuma'
    lat, lng = _coordenada(filtros.get('lat'), LAT_BRASIL), _coordenada(filtros.get('lng'), LNG_BRASIL)
    if lat is not None and lng is not None:
        origem, origem_rotulo, usando_gps, origem_precisa, origem_tipo = (
            (lat, lng), 'a sua localização atual (GPS)', True, True, 'gps')
    elif minha_empresa and minha_empresa.ponto:
        origem, origem_precisa = minha_empresa.ponto, minha_empresa.localizacao_precisa
        if origem_precisa:
            origem_rotulo, origem_tipo = 'a sua empresa (ponto exato)', 'empresa_exata'
        else:
            origem_rotulo = f'{minha_empresa.cidade} - {minha_empresa.estado} (centro da cidade)'
            origem_tipo = 'empresa_cidade'
    elif minha_empresa:
        origem_tipo = 'empresa_sem_ponto'

    anuncios = list(anuncios)
    for m in anuncios:
        m.distancia = distancia_km(origem, m.empresa.ponto) if origem and m.empresa.ponto else None
        # só é "exata" se os dois lados têm ponto próprio; senão a conta usa o centro da cidade
        m.distancia_aprox = not (origem_precisa and m.empresa.localizacao_precisa)

    if filtros.get('ordem') == 'proximos' and origem:
        # quem não tem distância calculável vai para o fim da lista
        anuncios.sort(key=lambda m: (m.distancia is None, m.distancia or 0))

    pagina = Paginator(anuncios, POR_PAGINA).get_page(request.GET.get('pagina'))

    # mantém os filtros nos links de paginação
    consulta = request.GET.copy()
    consulta.pop('pagina', None)
    so_filtros = consulta.copy()
    so_filtros.pop('ordem', None)
    so_filtros.pop('lat', None)
    so_filtros.pop('lng', None)

    # chips de categoria: cada um troca só a categoria e mantém a busca, os filtros e a localização
    chips = []
    for valor, rotulo in [('', 'Todas')] + Material.CATEGORIAS:
        params = request.GET.copy()
        params.pop('pagina', None)
        if valor:
            params['categoria'] = valor
        else:
            params.pop('categoria', None)
        chips.append({
            'rotulo': rotulo,
            'url': '?' + params.urlencode() if params else request.path,
            'ativo': (filtros.get('categoria') or '') == valor,
        })

    return render(request, 'materiais/buscar.html', {
        'form': form,
        'pagina': pagina,
        'total': len(anuncios),
        'consulta': consulta.urlencode(),
        'tem_filtro': any(v for v in so_filtros.values()),
        'proximos_disponivel': bool(origem),
        'origem_tipo': origem_tipo,
        'aviso_proximos': filtros.get('ordem') == 'proximos' and not origem,
        'origem_rotulo': origem_rotulo,
        'usando_gps': usando_gps,
        'chips': chips,
    })
