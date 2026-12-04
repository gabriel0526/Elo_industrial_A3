"""A localização explicada: de onde a distância é medida, o que o "~" quer dizer e o que fazer quando não dá para medir."""
from django.test import Client, TestCase
from django.urls import reverse

from contas.models import Empresa
from contas.tests import DADOS
from negociacoes.tests import criar_empresa, criar_material


def com_ponto_exato(empresa, lat, lng):
    empresa.latitude, empresa.longitude, empresa.localizacao_precisa = lat, lng, True
    empresa.save()
    return empresa


class PrecisaoDaLocalizacaoTests(TestCase):
    def test_tres_estados(self):
        recife = criar_empresa('a')                                   # cidade na tabela
        self.assertEqual(recife.precisao_localizacao, 'cidade')
        self.assertEqual(com_ponto_exato(recife, -8.06, -34.87).precisao_localizacao, 'exata')
        longe = criar_empresa('b', cidade='Cidade Que Nao Existe')
        self.assertEqual(longe.precisao_localizacao, 'desconhecida')


class OrigemDaBuscaTests(TestCase):
    def setUp(self):
        self.dona = criar_empresa('dona', cidade='Caruaru')           # a ~120 km do Recife
        criar_material(self.dona, titulo='Material em Caruaru')
        self.cliente = criar_empresa('cliente')                        # Recife
        self.c = Client()
        self.c.force_login(self.cliente.usuario)

    def busca(self, cliente=None, **params):
        return (cliente or self.c).get(reverse('buscar'), params)

    def test_empresa_so_com_cidade_diz_centro_da_cidade_e_marca_aproximado(self):
        resp = self.busca()
        self.assertEqual(resp.context['origem_tipo'], 'empresa_cidade')
        self.assertContains(resp, 'Recife - PE (centro da cidade)')
        self.assertContains(resp, 'por isso as distâncias aparecem com "~"')
        self.assertContains(resp, 'a ~')                              # o cartão também marca como aproximada
        self.assertTrue(resp.context['pagina'][0].distancia_aprox)

    def test_os_dois_lados_com_ponto_exato_nao_tem_til(self):
        com_ponto_exato(self.cliente, -8.0631, -34.8711)
        com_ponto_exato(self.dona, -8.2800, -35.9800)
        resp = self.busca()
        self.assertEqual(resp.context['origem_tipo'], 'empresa_exata')
        self.assertContains(resp, 'a sua empresa (ponto exato)')
        self.assertFalse(resp.context['pagina'][0].distancia_aprox)
        self.assertNotContains(resp, 'a ~')
        self.assertContains(resp, 'km de você')

    def test_ponto_exato_so_de_um_lado_continua_aproximado(self):
        com_ponto_exato(self.cliente, -8.0631, -34.8711)               # a dona só tem a cidade
        self.assertTrue(self.busca().context['pagina'][0].distancia_aprox)

    def test_gps_da_busca_diz_que_nao_e_salvo(self):
        resp = self.busca(lat='-8.28', lng='-35.98')
        self.assertEqual(resp.context['origem_tipo'], 'gps')
        self.assertContains(resp, 'a sua localização atual (GPS)')
        self.assertContains(resp, 'não é salvo na sua conta')
        self.cliente.refresh_from_db()
        self.assertFalse(self.cliente.localizacao_precisa)             # a busca nunca grava nada

    def test_visitante_sem_origem_recebe_orientacao(self):
        resp = self.busca(cliente=Client())
        self.assertEqual(resp.context['origem_tipo'], 'nenhuma')
        self.assertContains(resp, 'Escolha de onde medir as distâncias')
        self.assertContains(resp, 'entre na sua conta')
        self.assertContains(resp, 'não é salva')

    def test_cidade_fora_da_tabela_explica_por_que_nao_ha_distancia(self):
        sem_ponto = criar_empresa('fora', cidade='Cidade Que Nao Existe')
        c = Client(); c.force_login(sem_ponto.usuario)
        resp = self.busca(cliente=c)
        self.assertEqual(resp.context['origem_tipo'], 'empresa_sem_ponto')
        self.assertContains(resp, 'Não temos as coordenadas de Cidade Que Nao Existe')
        self.assertTrue(all(m.distancia is None for m in resp.context['pagina']))

    def test_ordenar_por_proximos_sem_origem_avisa(self):
        resp = self.busca(cliente=Client(), ordem='proximos')
        self.assertTrue(resp.context['aviso_proximos'])
        self.assertContains(resp, 'é preciso escolher de onde medir')
        self.assertFalse(self.busca(ordem='proximos').context['aviso_proximos'])
        self.assertNotContains(self.busca(), 'é preciso escolher de onde medir')

    def test_sempre_diz_que_e_em_linha_reta(self):
        self.assertContains(self.busca(), 'em linha reta')
        self.assertContains(self.busca(cliente=Client()), 'em linha reta')


class TextoDaDistanciaTests(TestCase):
    def setUp(self):
        self.outra = criar_empresa('outra')                            # Recife
        self.material = criar_material(self.outra)

    def detalhe(self, empresa):
        c = Client(); c.force_login(empresa.usuario)
        return c.get(reverse('material_detalhe', args=[self.material.pk]))

    def test_mesma_cidade_sem_ponto_exato_diz_na_sua_cidade(self):
        self.assertContains(self.detalhe(criar_empresa('eu')), 'na sua cidade')

    def test_cidades_diferentes_aproximadas_levam_til(self):
        self.assertContains(self.detalhe(criar_empresa('eu', cidade='Caruaru')), 'a ~')

    def test_pontos_exatos_muito_proximos_dizem_menos_de_1_km(self):
        com_ponto_exato(self.outra, -8.0631, -34.8711)
        eu = com_ponto_exato(criar_empresa('eu'), -8.0632, -34.8712)
        resp = self.detalhe(eu)
        self.assertContains(resp, 'a menos de 1 km de você')
        self.assertNotContains(resp, 'na sua cidade')

    def test_pontos_exatos_distantes_dizem_km_sem_til(self):
        com_ponto_exato(self.outra, -8.0631, -34.8711)
        eu = com_ponto_exato(criar_empresa('eu', cidade='Caruaru'), -8.2800, -35.9800)
        resp = self.detalhe(eu)
        self.assertContains(resp, 'km de você')
        self.assertNotContains(resp, 'a ~')


class MinhaEmpresaExplicaAPrecisaoTests(TestCase):
    def setUp(self):
        self.client.post(reverse('cadastro'), DADOS)
        self.empresa = Empresa.objects.get()

    def test_cidade_na_tabela(self):
        resp = self.client.get(reverse('minha_empresa'))
        self.assertContains(resp, 'Como as distâncias são medidas hoje')
        self.assertContains(resp, 'centro da cidade')
        self.assertContains(resp, 'precisao-cidade')

    def test_ponto_exato_guardado(self):
        com_ponto_exato(self.empresa, -8.0631, -34.8711)
        resp = self.client.get(reverse('minha_empresa'))
        self.assertContains(resp, 'ponto exato')
        self.assertContains(resp, 'precisao-exata')

    def test_cidade_fora_da_tabela(self):
        self.empresa.cidade = 'Cidade Que Nao Existe'
        self.empresa.save()
        resp = self.client.get(reverse('minha_empresa'))
        self.assertContains(resp, 'Ainda não dá para medir distâncias')
        self.assertContains(resp, 'precisao-desconhecida')

    def test_botao_de_gps_diz_o_que_faz_e_quando_guarda(self):
        for nome in ('minha_empresa', 'cadastro'):
            resp = self.client.get(reverse(nome)) if nome == 'minha_empresa' else Client().get(reverse(nome))
            self.assertContains(resp, 'Usar o local onde estou agora', msg_prefix=nome)
            self.assertContains(resp, 'Use só se você estiver na empresa neste momento', msg_prefix=nome)
            self.assertContains(resp, 'só é guardado quando você salvar o formulário', msg_prefix=nome)
            self.assertNotContains(resp, 'Usar minha localização atual', msg_prefix=nome)


class FaqDaLocalizacaoTests(TestCase):
    def test_explica_a_distancia_e_o_til(self):
        resp = self.client.get(reverse('duvidas'))
        self.assertContains(resp, 'Como a distância é calculada?')
        self.assertContains(resp, 'linha reta')
        self.assertContains(resp, 'centro da cidade')
        self.assertContains(resp, 'não é salvo')
