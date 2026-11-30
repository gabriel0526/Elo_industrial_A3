from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse

from .models import Negociacao
from .tests import TERMOS, criar_empresa, criar_material


class ListaComFiltrosTests(TestCase):
    def setUp(self):
        self.fornecedora = criar_empresa('fornecedora')
        self.receptora = criar_empresa('receptora', cidade='Olinda')
        self.f, self.r = self.client, Client()
        self.f.force_login(self.fornecedora.usuario)
        self.r.force_login(self.receptora.usuario)

    def nova(self, titulo, **termos):
        material = criar_material(self.fornecedora, titulo=titulo, quantidade=Decimal('5000'), frequencia='mensal')
        self.r.post(reverse('negociacao_nova', args=[material.pk]), {**TERMOS, 'mensagem': '', **termos})
        return Negociacao.objects.get(material=material)

    def montar(self):
        pendente = self.nova('Pendente para a fornecedora')                  # a receptora propôs: a vez é da fornecedora
        aguardando = self.nova('Esperando a outra')
        self.f.post(reverse('negociacao_alterar', args=[aguardando.pk]), {
            'quantidade': '50', 'preco': '0.5', 'modalidade': 'venda', 'retirada': 'fornecedora'})   # agora a vez é da receptora
        concluida = self.nova('Concluída')
        self.f.post(reverse('negociacao_aceitar', args=[concluida.pk]))
        self.f.post(reverse('negociacao_confirmar', args=[concluida.pk]))
        self.r.post(reverse('negociacao_confirmar', args=[concluida.pk]))
        cancelada = self.nova('Cancelada')
        self.f.post(reverse('negociacao_encerrar', args=[cancelada.pk]))
        return pendente, aguardando, concluida, cancelada

    def pilulas(self, cliente=None, **params):
        resp = (cliente or self.f).get(reverse('negociacoes_lista'), params)
        return {rotulo: n for _, rotulo, n in resp.context['pilulas']}, resp

    def titulos(self, resp):
        c = resp.context
        return sorted(n.material.titulo for n in c['aguardando'] + c['andamento'] + c['encerradas'])

    def test_contagens_das_pilulas(self):
        self.montar()
        contagens, _ = self.pilulas()
        self.assertEqual(contagens, {'Todas': 4, 'Pendentes': 1, 'Em andamento': 2, 'Concluídas': 1, 'Canceladas': 1})

    def test_cada_filtro_mostra_so_o_que_diz(self):
        self.montar()
        _, todas = self.pilulas()
        self.assertEqual(len(self.titulos(todas)), 4)
        _, pend = self.pilulas(status='pendentes')
        self.assertEqual(self.titulos(pend), ['Pendente para a fornecedora'])
        _, andamento = self.pilulas(status='andamento')
        self.assertEqual(self.titulos(andamento), ['Esperando a outra', 'Pendente para a fornecedora'])
        _, conc = self.pilulas(status='concluidas')
        self.assertEqual(self.titulos(conc), ['Concluída'])
        _, canc = self.pilulas(status='canceladas')
        self.assertEqual(self.titulos(canc), ['Cancelada'])

    def test_filtro_invalido_mostra_tudo_e_a_pilula_ativa_e_marcada(self):
        self.montar()
        _, resp = self.pilulas(status='bobagem')
        self.assertEqual(len(self.titulos(resp)), 4)
        self.assertEqual(resp.context['filtro'], '')
        _, pend = self.pilulas(status='pendentes')
        self.assertContains(pend, 'pilula ativa')

    def test_cartao_diz_se_voce_recebe_ou_fornece_e_mostra_a_conta(self):
        self.nova('Cacos de vidro', quantidade='3', preco='0.9')
        da_receptora = self.r.get(reverse('negociacoes_lista'))
        self.assertContains(da_receptora, 'Você recebe de')
        self.assertContains(da_receptora, 'fornecedora')
        da_fornecedora = self.f.get(reverse('negociacoes_lista'))
        self.assertContains(da_fornecedora, 'Você fornece para')
        self.assertContains(da_fornecedora, '3 kg × R$ 0,90 por kg = R$ 2,70')
        self.assertContains(da_fornecedora, 'Criada em')
        self.assertContains(da_fornecedora, 'Atualizada em')
        self.assertContains(da_fornecedora, 'Abrir')

    def test_filtro_funciona_com_a_atualizacao_ao_vivo(self):
        self.montar()
        _, resp = self.pilulas(status='concluidas')
        self.assertContains(resp, 'id="lista-ao-vivo"')                 # as pílulas ficam dentro do trecho que se atualiza
        trecho = resp.content.decode().split('id="lista-ao-vivo"')[1]
        self.assertIn('pilulas', trecho)
