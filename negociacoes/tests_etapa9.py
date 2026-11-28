from django.test import Client, TestCase
from django.urls import reverse

from .models import Negociacao
from .tests import TERMOS, criar_empresa, criar_material


class EnderecoSoDepoisDoAceiteTests(TestCase):
    def setUp(self):
        self.fornecedora = criar_empresa('fornecedora')
        self.fornecedora.cep, self.fornecedora.logradouro, self.fornecedora.numero, self.fornecedora.bairro = (
            '50790-000', 'Rua da Fornecedora', '111', 'Imbiribeira')
        self.fornecedora.save()
        self.receptora = criar_empresa('receptora', cidade='Olinda')
        self.receptora.cep, self.receptora.logradouro, self.receptora.numero, self.receptora.bairro = (
            '53080-000', 'Rua da Receptora', '222', 'Rio Doce')
        self.receptora.save()
        self.oferta = criar_material(self.fornecedora)
        self.a = self.client
        self.b = Client()
        self.a.force_login(self.fornecedora.usuario)
        self.b.force_login(self.receptora.usuario)

    def propor(self, retirada):
        self.b.post(reverse('negociacao_nova', args=[self.oferta.pk]), {**TERMOS, 'retirada': retirada, 'mensagem': ''})
        return Negociacao.objects.get()

    def pagina(self, cliente, neg):
        return cliente.get(reverse('negociacao_detalhe', args=[neg.pk]))

    def test_antes_do_aceite_ninguem_ve_a_rua_do_outro(self):
        neg = self.propor('receptora')
        for cliente in (self.a, self.b):
            resp = self.pagina(cliente, neg)
            self.assertNotContains(resp, 'Rua da Fornecedora')
            self.assertNotContains(resp, 'Rua da Receptora')
            self.assertNotContains(resp, 'Local da retirada')
            self.assertNotContains(resp, 'google.com/maps')      # antes do aceite não há link com o endereço

    def test_retirada_pela_receptora_libera_o_endereco_da_fornecedora_nos_dois_lados(self):
        neg = self.propor('receptora')
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        for cliente in (self.a, self.b):
            resp = self.pagina(cliente, neg)
            self.assertContains(resp, 'Local da retirada')
            self.assertContains(resp, 'Rua da Fornecedora, 111')
            self.assertNotContains(resp, 'Rua da Receptora')        # o endereço de quem busca não é necessário
            self.assertContains(resp, 'Como chegar')
            self.assertContains(resp, 'google.com/maps/dir/?api=1&amp;destination=')
            self.assertContains(resp, 'Rua+da+Fornecedora')   # o link leva o endereço completo
            self.assertNotContains(resp, '<iframe')

    def test_entrega_pela_fornecedora_libera_o_endereco_da_receptora(self):
        neg = self.propor('fornecedora')
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        resp = self.pagina(self.a, neg)
        self.assertContains(resp, 'Local da entrega')
        self.assertContains(resp, 'Rua da Receptora, 222')
        self.assertNotContains(resp, 'Rua da Fornecedora')

    def test_depois_de_concluida_o_endereco_continua_disponivel(self):
        neg = self.propor('receptora')
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.a.post(reverse('negociacao_confirmar', args=[neg.pk]))
        self.b.post(reverse('negociacao_confirmar', args=[neg.pk]))
        self.assertContains(self.pagina(self.b, neg), 'Rua da Fornecedora, 111')

    def test_recusada_nao_libera_endereco(self):
        neg = self.propor('receptora')
        self.a.post(reverse('negociacao_encerrar', args=[neg.pk]))
        self.assertNotContains(self.pagina(self.b, neg), 'Rua da Fornecedora')

    def test_quem_nao_participa_nunca_ve_nada(self):
        neg = self.propor('receptora')
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        intrusa = criar_empresa('intrusa')
        c = Client()
        c.force_login(intrusa.usuario)
        self.assertEqual(self.pagina(c, neg).status_code, 404)

    def test_endereco_nao_preenchido_avisa_para_combinar_na_conversa(self):
        self.fornecedora.logradouro = ''
        self.fornecedora.save()
        neg = self.propor('receptora')
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.assertContains(self.pagina(self.b, neg), 'ainda não informou o endereço completo')

    def test_o_aceite_muda_a_versao_ao_vivo_e_o_endereco_aparece_sozinho(self):
        neg = self.propor('receptora')
        antes = self.b.get(reverse('negociacao_ao_vivo', args=[neg.pk])).json()['v']
        self.a.post(reverse('negociacao_aceitar', args=[neg.pk]))
        depois = self.b.get(reverse('negociacao_ao_vivo', args=[neg.pk])).json()['v']
        self.assertNotEqual(antes, depois)
        self.assertContains(self.pagina(self.b, neg), 'id="neg-painel"')
