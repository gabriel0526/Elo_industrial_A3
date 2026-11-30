from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse

from contas.tests import DADOS
from negociacoes.models import Negociacao
from negociacoes.tests import TERMOS, criar_empresa, criar_material

from .models import Material


class CartaoDoMaterialTests(TestCase):
    def test_textos_curtos_do_cartao(self):
        m = Material(quantidade=Decimal('1200'), unidade='kg', modalidade='venda', preco=Decimal('6.5'))
        self.assertEqual((m.quantidade_curta, m.preco_curto), ('1.200 kg', 'R$ 6,50/kg'))
        self.assertEqual(Material(quantidade=Decimal('8'), unidade='t', modalidade='negociavel').preco_curto, 'A combinar')
        self.assertEqual(Material(quantidade=Decimal('8'), unidade='t', modalidade='doacao').preco_curto, 'Doação')
        self.assertEqual(Material(quantidade=Decimal('12.5'), unidade='m3', modalidade='venda', preco=Decimal('3')).quantidade_curta, '12,5 m³')

    def test_categorias_novas_existem_e_filtram(self):
        chaves = [c for c, _ in Material.CATEGORIAS]
        self.assertIn('construcao', chaves)
        self.assertIn('oleos', chaves)
        e = criar_empresa('obra')
        criar_material(e, titulo='Entulho limpo', categoria='construcao')
        criar_material(e, titulo='Óleo usado', categoria='oleos')
        resp = Client().get(reverse('buscar'), {'categoria': 'construcao'})
        self.assertEqual([m.titulo for m in resp.context['pagina']], ['Entulho limpo'])


class PaginaInicialTests(TestCase):
    def test_mostra_todas_as_categorias_com_contagem_e_link_para_a_busca(self):
        e = criar_empresa('f')
        criar_material(e, titulo='A', categoria='metal')
        criar_material(e, titulo='B', categoria='metal')
        resp = Client().get(reverse('home'))
        for _, rotulo in [('', 'Plásticos'), ('', 'Metais'), ('', 'Papel e papelão'), ('', 'Madeira'),
                          ('', 'Tecidos e resíduos têxteis'), ('', 'Vidro'), ('', 'Resíduos da construção civil'),
                          ('', 'Óleos e subprodutos industriais'), ('', 'Outros materiais')]:
            self.assertContains(resp, rotulo)
        self.assertContains(resp, '2 anúncios')
        self.assertContains(resp, f'{reverse("buscar")}?categoria=metal')
        self.assertContains(resp, 'Ver anúncios')       # categorias sem anúncio

    def test_mostra_anuncios_recentes_em_cartoes_ou_estado_vazio(self):
        self.assertContains(Client().get(reverse('home')), 'Nenhum material publicado ainda')
        e = criar_empresa('f')
        criar_material(e, titulo='Sucata de aço', categoria='metal')
        resp = Client().get(reverse('home'))
        self.assertContains(resp, 'Sucata de aço')
        self.assertContains(resp, 'card-material')

    def test_botoes_mudam_conforme_o_visitante(self):
        anonimo = Client().get(reverse('home'))
        self.assertContains(anonimo, 'Criar conta da empresa')
        e = criar_empresa('f')
        c = Client(); c.force_login(e.usuario)
        logado = c.get(reverse('home'))
        self.assertNotContains(logado, 'Criar conta da empresa')
        self.assertContains(logado, 'Ir para o painel')

    def test_barra_de_baixo_do_celular(self):
        html = Client().get(reverse('home')).content.decode()
        self.assertIn('class="barra-publica', html)
        self.assertIn(f'href="{reverse("cadastro")}"', html.split('barra-publica')[1])
        e = criar_empresa('f')
        c = Client(); c.force_login(e.usuario)
        self.assertIn(reverse('material_novo'), c.get(reverse('home')).content.decode().split('barra-publica')[1])


class BuscaNovaTests(TestCase):
    def setUp(self):
        self.e = criar_empresa('Marcenaria Alfa')
        criar_material(self.e, titulo='Apara de pinus', categoria='madeira', quantidade=Decimal('1200'), unidade='kg',
                       modalidade='venda', preco=Decimal('0.4'))
        criar_material(self.e, titulo='Retalho de malha', categoria='tecido', modalidade='doacao')
        criar_material(self.e, titulo='Cavaco de aço', categoria='metal', modalidade='negociavel')

    def test_cartoes_mostram_quantidade_preco_e_modalidade(self):
        resp = Client().get(reverse('buscar'))
        self.assertContains(resp, '1.200 kg')
        self.assertContains(resp, 'R$ 0,40/kg')
        self.assertContains(resp, 'Doação')
        self.assertContains(resp, 'A combinar')

    def test_busca_tambem_procura_pelo_nome_da_empresa(self):
        resp = Client().get(reverse('buscar'), {'q': 'Alfa'})
        self.assertEqual(resp.context['total'], 3)
        self.assertEqual(Client().get(reverse('buscar'), {'q': 'inexistente'}).context['total'], 0)

    def test_chips_de_categoria_mantem_a_busca_e_marcam_o_ativo(self):
        resp = Client().get(reverse('buscar'), {'q': 'aço', 'categoria': 'metal', 'pagina': '1'})
        chips = {c['rotulo']: c for c in resp.context['chips']}
        self.assertTrue(chips['Metal']['ativo'])
        self.assertFalse(chips['Todas']['ativo'])
        self.assertIn('q=a%C3%A7o', chips['Madeira']['url'])
        self.assertIn('categoria=madeira', chips['Madeira']['url'])
        self.assertNotIn('pagina', chips['Madeira']['url'])
        self.assertNotIn('categoria', chips['Todas']['url'])
        self.assertEqual([m.titulo for m in resp.context['pagina']], ['Cavaco de aço'])

    def test_painel_de_filtros_e_botao_filtros(self):
        resp = Client().get(reverse('buscar'))
        self.assertContains(resp, 'data-alternar="filtros-avancados"')
        self.assertContains(resp, 'id="filtros-avancados" data-ativo=""')
        ativo = Client().get(reverse('buscar'), {'modalidade': 'doacao'})
        self.assertContains(ativo, 'data-ativo="1"')


class VisaoGeralTests(TestCase):
    def setUp(self):
        self.client.post(reverse('cadastro'), DADOS)

    def test_zerada_mostra_estados_vazios(self):
        resp = self.client.get(reverse('painel'))
        self.assertContains(resp, 'Você ainda não publicou materiais')
        self.assertContains(resp, 'Nenhuma negociação ainda')
        self.assertEqual((resp.context['anuncios_ativos'], resp.context['em_andamento'],
                          resp.context['concluidas'], resp.context['pendentes']), (0, 0, 0, 0))

    def test_numeros_e_ultimos_itens(self):
        from contas.models import Empresa
        eu = Empresa.objects.get()
        for i in range(4):
            criar_material(eu, titulo=f'Meu anúncio {i}')
        criar_material(eu, titulo='Pausado', ativo=False)
        resp = self.client.get(reverse('painel'))
        self.assertEqual((resp.context['anuncios_ativos'], resp.context['anuncios_total']), (4, 5))
        self.assertEqual(len(resp.context['ultimos_anuncios']), 3)
        self.assertContains(resp, '5 no total')

    def test_negociacoes_contam_em_andamento_pendentes_e_concluidas(self):
        from contas.models import Empresa
        eu = Empresa.objects.get()
        outra = criar_empresa('parceira', cidade='Olinda')
        oferta = criar_material(eu, titulo='Meu material', quantidade=Decimal('5000'), frequencia='mensal')
        c = Client(); c.force_login(outra.usuario)
        c.post(reverse('negociacao_nova', args=[oferta.pk]), {**TERMOS, 'mensagem': ''})      # a vez é minha
        resp = self.client.get(reverse('painel'))
        self.assertEqual((resp.context['em_andamento'], resp.context['pendentes'], resp.context['concluidas']), (1, 1, 0))
        neg = Negociacao.objects.get()
        self.client.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.client.post(reverse('negociacao_confirmar', args=[neg.pk]))
        c.post(reverse('negociacao_confirmar', args=[neg.pk]))
        resp = self.client.get(reverse('painel'))
        self.assertEqual((resp.context['em_andamento'], resp.context['concluidas']), (0, 1))
        self.assertContains(resp, f'{reverse("negociacoes_lista")}?status=concluidas')

    def test_aviso_de_endereco_incompleto(self):
        from contas.models import Empresa
        self.assertNotContains(self.client.get(reverse('painel')), 'Complete o endereço')
        Empresa.objects.update(logradouro='')
        self.assertContains(self.client.get(reverse('painel')), 'Complete o endereço')

    def test_exige_login(self):
        self.assertEqual(Client().get(reverse('painel')).status_code, 302)


class MeusAnunciosTests(TestCase):
    def setUp(self):
        self.eu = criar_empresa('eu')
        self.outra = criar_empresa('outra')
        criar_material(self.eu, titulo='Ativo 1')
        criar_material(self.eu, titulo='Ativo 2')
        criar_material(self.eu, titulo='Pausado 1', ativo=False)
        criar_material(self.outra, titulo='De outra empresa')
        self.client.force_login(self.eu.usuario)

    def titulos(self, **params):
        return sorted(m.titulo for m in self.client.get(reverse('meus_anuncios'), params).context['materiais'])

    def test_abas_e_contagens(self):
        resp = self.client.get(reverse('meus_anuncios'))
        self.assertEqual((resp.context['n_todos'], resp.context['n_ativos'], resp.context['n_pausados']), (3, 2, 1))
        self.assertEqual(self.titulos(), ['Ativo 1', 'Ativo 2', 'Pausado 1'])
        self.assertEqual(self.titulos(f='ativos'), ['Ativo 1', 'Ativo 2'])
        self.assertEqual(self.titulos(f='pausados'), ['Pausado 1'])
        self.assertEqual(len(self.titulos(f='qualquer-coisa')), 3)

    def test_nunca_mostra_anuncio_de_outra_empresa(self):
        self.assertNotIn('De outra empresa', self.titulos())
        self.assertNotContains(self.client.get(reverse('meus_anuncios')), 'De outra empresa')

    def test_tem_acoes_de_editar_e_excluir(self):
        resp = self.client.get(reverse('meus_anuncios'))
        self.assertContains(resp, 'Editar')
        self.assertContains(resp, 'Excluir')

    def test_estado_vazio_e_login(self):
        c = Client(); c.force_login(criar_empresa('nova').usuario)
        self.assertContains(c.get(reverse('meus_anuncios')), 'Nenhum anúncio publicado ainda')
        self.assertEqual(Client().get(reverse('meus_anuncios')).status_code, 302)
