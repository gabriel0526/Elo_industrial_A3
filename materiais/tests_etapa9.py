from decimal import Decimal

from django.urls import reverse

from negociacoes.tests import criar_empresa, criar_material
from django.test import TestCase


class BuscaPorLocalizacaoTests(TestCase):
    def setUp(self):
        # Recife (-8.05, -34.88) e Caruaru (-8.28, -35.98): ~120 km de distância
        self.perto = criar_empresa('perto', cidade='Recife')
        self.longe = criar_empresa('longe', cidade='Caruaru')
        self.m_perto = criar_material(self.perto, titulo='Material do Recife')
        self.m_longe = criar_material(self.longe, titulo='Material de Caruaru')

    def titulos(self, resp):
        return [m.titulo for m in resp.context['pagina']]

    def test_visitante_sem_login_ordena_pelo_gps(self):
        # aparelho em Caruaru: o anúncio de Caruaru vem primeiro
        resp = self.client.get(reverse('buscar'), {'ordem': 'proximos', 'lat': '-8.28', 'lng': '-35.98'})
        self.assertEqual(self.titulos(resp)[0], 'Material de Caruaru')
        self.assertContains(resp, 'a sua localização atual')
        self.assertContains(resp, 'Parar de usar a minha localização')

    def test_gps_mostra_distancia_em_cada_resultado(self):
        resp = self.client.get(reverse('buscar'), {'lat': '-8.05', 'lng': '-34.88'})
        distancias = {m.titulo: m.distancia for m in resp.context['pagina']}
        self.assertLess(distancias['Material do Recife'], 5)
        self.assertGreater(distancias['Material de Caruaru'], 100)

    def test_gps_fora_do_brasil_e_ignorado(self):
        resp = self.client.get(reverse('buscar'), {'ordem': 'proximos', 'lat': '48.85', 'lng': '2.35'})
        self.assertNotContains(resp, 'a sua localização atual')
        self.assertTrue(all(m.distancia is None for m in resp.context['pagina']))

    def test_gps_nao_conta_como_filtro_e_vai_na_paginacao(self):
        resp = self.client.get(reverse('buscar'), {'lat': '-8.05', 'lng': '-34.88'})
        self.assertFalse(resp.context['tem_filtro'])
        self.assertIn('lat=', resp.context['consulta'])

    def test_logado_usa_o_endereco_da_empresa_e_diz_de_onde(self):
        self.client.force_login(self.perto.usuario)
        resp = self.client.get(reverse('buscar'), {'ordem': 'proximos'})
        self.assertEqual(self.titulos(resp)[0], 'Material do Recife')
        self.assertContains(resp, 'Perto de:')
        self.assertContains(resp, 'Recife - PE')

    def test_botao_de_localizacao_aparece_para_todos(self):
        self.assertContains(self.client.get(reverse('buscar')), 'id="buscar-gps"')

    def test_gps_tem_prioridade_sobre_o_endereco_da_empresa(self):
        self.client.force_login(self.perto.usuario)
        resp = self.client.get(reverse('buscar'), {'ordem': 'proximos', 'lat': '-8.28', 'lng': '-35.98'})
        self.assertEqual(self.titulos(resp)[0], 'Material de Caruaru')


class DetalheDoMaterialLocalTests(TestCase):
    def setUp(self):
        self.dona = criar_empresa('dona')
        self.dona.cep, self.dona.logradouro, self.dona.numero, self.dona.bairro = (
            '50790-000', 'Rua Secreta das Oficinas', '777', 'Imbiribeira')
        self.dona.save()
        self.material = criar_material(self.dona)
        self.outra = criar_empresa('outra', cidade='Olinda')

    def test_visitante_ve_so_bairro_e_cidade(self):
        resp = self.client.get(reverse('material_detalhe', args=[self.material.pk]))
        self.assertContains(resp, 'Imbiribeira, Recife - PE')
        self.assertNotContains(resp, 'Rua Secreta')
        self.assertNotContains(resp, '777')
        self.assertContains(resp, 'liberado depois que uma negociação é aceita')

    def test_botao_redireciona_ao_google_maps_so_com_bairro_e_cidade(self):
        html = self.client.get(reverse('material_detalhe', args=[self.material.pk])).content.decode()
        self.assertIn('Ver no Google Maps', html)
        self.assertIn('https://www.google.com/maps/search/?api=1&amp;query=Imbiribeira', html)
        self.assertNotIn('Secreta', html)
        self.assertIn('rel="noopener noreferrer"', html)         # não manda o endereço da página ao Google
        self.assertNotIn('<iframe', html)                          # só redireciona: nenhum mapa dentro da página

    def test_outra_empresa_logada_ve_a_distancia_e_como_chegar(self):
        self.client.force_login(self.outra.usuario)
        resp = self.client.get(reverse('material_detalhe', args=[self.material.pk]))
        self.assertContains(resp, 'km de você')
        self.assertContains(resp, 'Como chegar')

    def test_dona_ve_que_e_assim_que_os_outros_veem(self):
        self.client.force_login(self.dona.usuario)
        resp = self.client.get(reverse('material_detalhe', args=[self.material.pk]))
        self.assertContains(resp, 'É assim que as outras empresas veem')
        self.assertNotContains(resp, 'Como chegar')

    def test_lista_de_busca_tambem_nao_vaza_a_rua(self):
        resp = self.client.get(reverse('buscar'))
        self.assertContains(resp, 'Imbiribeira, Recife - PE')
        self.assertNotContains(resp, 'Rua Secreta')
