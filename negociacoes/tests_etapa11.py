from decimal import Decimal

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

from . import resultados as calculo
from .models import AcaoInvalida, Mensagem, Negociacao, Recibo
from .tests import TERMOS, criar_empresa, criar_material


class BaseHistorico(TestCase):
    def setUp(self):
        self.fornecedora = criar_empresa('fornecedora')
        self.receptora = criar_empresa('receptora', cidade='Olinda')
        self.intrusa = criar_empresa('intrusa')
        self.oferta = criar_material(self.fornecedora, quantidade=Decimal('5000'), frequencia='mensal')
        self.f, self.r, self.i = self.client, Client(), Client()
        self.f.force_login(self.fornecedora.usuario)
        self.r.force_login(self.receptora.usuario)
        self.i.force_login(self.intrusa.usuario)

    def abrir(self, material=None, **termos):
        """A receptora propõe; devolve a negociação (aberta)."""
        antes = set(Negociacao.objects.values_list('pk', flat=True))
        self.r.post(reverse('negociacao_nova', args=[(material or self.oferta).pk]), {
            **TERMOS, 'quantidade': '100', 'preco': '0.45', 'modalidade': 'venda', 'mensagem': 'Olá!', **termos,
        })
        return Negociacao.objects.exclude(pk__in=antes).get()

    def concluir(self):
        neg = self.abrir()
        self.f.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.f.post(reverse('negociacao_confirmar', args=[neg.pk]))
        self.r.post(reverse('negociacao_confirmar', args=[neg.pk]))
        neg.refresh_from_db()
        return neg

    def recusar(self):
        neg = self.abrir()
        self.f.post(reverse('negociacao_encerrar', args=[neg.pk]))
        neg.refresh_from_db()
        return neg

    def excluir(self, cliente, neg):
        return cliente.post(reverse('negociacao_excluir', args=[neg.pk]), follow=True)


class ExcluirUmaNegociacaoTests(BaseHistorico):
    def test_nao_deixa_excluir_negociacao_em_andamento(self):
        aberta = self.abrir()
        resp = self.excluir(self.r, aberta)
        self.assertContains(resp, 'Só dá para excluir negociações encerradas ou concluídas')
        aberta.refresh_from_db()
        self.assertFalse(aberta.oculta_proponente)
        outro = criar_material(self.fornecedora, titulo='Outro anúncio', quantidade=Decimal('900'), frequencia='mensal')
        aceita = self.abrir(material=outro, quantidade='50')   # o mesmo anúncio só aceita uma proposta aberta por empresa
        self.f.post(reverse('negociacao_aceitar', args=[aceita.pk]))
        self.assertContains(self.excluir(self.r, aceita), 'Só dá para excluir')

    def test_modelo_recusa_ocultar_negociacao_ativa(self):
        neg = self.abrir()
        with self.assertRaises(AcaoInvalida):
            neg.ocultar_para(self.receptora)

    def test_pagina_de_confirmacao_explica_e_nao_exclui_nada(self):
        neg = self.concluir()
        resp = self.r.get(reverse('negociacao_excluir', args=[neg.pk]))
        self.assertContains(resp, 'fornecedora continua com a cópia dela')
        self.assertContains(resp, 'Não dá para desfazer')
        self.assertContains(resp, neg.recibo.codigo)
        self.assertContains(resp, 'baixe o histórico em CSV')
        neg.refresh_from_db()
        self.assertFalse(neg.oculta_proponente or neg.oculta_destinataria)

    def test_exclui_so_para_quem_pediu_e_a_outra_empresa_continua_vendo(self):
        neg = self.concluir()
        resp = self.excluir(self.r, neg)
        self.assertContains(resp, 'A outra empresa continua com a cópia dela')
        # sumiu para a receptora (que era a proponente)
        self.assertNotIn(neg.pk, [n.pk for n in resp.context['encerradas']])
        self.assertEqual(self.r.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 404)
        self.assertEqual(self.r.get(reverse('recibo', args=[neg.recibo.pk])).status_code, 404)
        self.assertEqual(self.r.get(reverse('negociacao_ao_vivo', args=[neg.pk])).status_code, 404)
        self.assertEqual(self.r.post(reverse('recibo_enviar', args=[neg.recibo.pk])).status_code, 404)
        # a fornecedora continua com tudo
        self.assertEqual(self.f.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 200)
        self.assertEqual(self.f.get(reverse('recibo', args=[neg.recibo.pk])).status_code, 200)
        self.assertIn(neg.pk, [n.pk for n in self.f.get(reverse('negociacoes_lista')).context['encerradas']])

    def test_funciona_do_lado_de_quem_recebeu_a_proposta_tambem(self):
        neg = self.concluir()
        self.excluir(self.f, neg)
        neg.refresh_from_db()
        self.assertTrue(neg.oculta_destinataria)
        self.assertFalse(neg.oculta_proponente)
        self.assertEqual(self.f.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 404)
        self.assertEqual(self.r.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 200)

    def test_nao_mexe_na_data_de_atualizacao_nem_na_versao_da_outra_empresa(self):
        neg = self.concluir()
        antes = Negociacao.objects.get(pk=neg.pk).atualizada_em
        v_antes = self.f.get(reverse('negociacao_ao_vivo', args=[neg.pk])).json()['v']
        self.excluir(self.r, neg)
        self.assertEqual(Negociacao.objects.get(pk=neg.pk).atualizada_em, antes)
        self.assertEqual(self.f.get(reverse('negociacao_ao_vivo', args=[neg.pk])).json()['v'], v_antes)

    def test_sai_dos_resultados_e_do_csv_so_de_quem_excluiu(self):
        neg = self.concluir()
        self.assertEqual(len(calculo.concluidas(self.receptora, 'tudo')), 1)
        self.excluir(self.r, neg)
        self.assertEqual(calculo.concluidas(self.receptora, 'tudo'), [])
        self.assertEqual(len(calculo.concluidas(self.fornecedora, 'tudo')), 1)
        linhas = self.r.get(reverse('resultados_exportar'), {'periodo': 'tudo'}).content.decode('utf-8-sig').strip().splitlines()
        self.assertEqual(len(linhas), 1)                       # só o cabeçalho
        self.assertContains(self.r.get(reverse('resultados'), {'periodo': 'tudo'}), 'Nenhuma negociação concluída')

    def test_negociacao_recusada_tambem_pode_ser_excluida(self):
        neg = self.recusar()
        self.excluir(self.r, neg)
        self.assertEqual(self.r.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 404)

    def test_quando_as_duas_excluem_a_conversa_e_apagada_mas_o_recibo_fica(self):
        neg = self.concluir()
        self.assertGreater(neg.mensagens.count(), 0)
        self.excluir(self.r, neg)
        self.assertGreater(Mensagem.objects.filter(negociacao=neg).count(), 0)    # ainda há uma cópia
        self.excluir(self.f, neg)
        self.assertEqual(Mensagem.objects.filter(negociacao=neg).count(), 0)
        self.assertTrue(Negociacao.objects.filter(pk=neg.pk).exists())
        self.assertTrue(Recibo.objects.filter(negociacao=neg).exists())

    def test_quem_nao_participa_recebe_404_e_nada_muda(self):
        neg = self.concluir()
        self.assertEqual(self.i.post(reverse('negociacao_excluir', args=[neg.pk])).status_code, 404)
        self.assertEqual(self.i.get(reverse('negociacao_excluir', args=[neg.pk])).status_code, 404)
        neg.refresh_from_db()
        self.assertFalse(neg.oculta_proponente or neg.oculta_destinataria)

    def test_exige_login(self):
        neg = self.concluir()
        self.assertEqual(Client().post(reverse('negociacao_excluir', args=[neg.pk])).status_code, 302)

    def test_depois_de_excluir_da_para_negociar_o_mesmo_anuncio_de_novo(self):
        neg = self.concluir()
        self.excluir(self.r, neg)
        nova = self.abrir(quantidade='20')
        self.assertNotEqual(nova.pk, neg.pk)
        self.assertEqual(nova.status, Negociacao.ABERTA)

    def test_botoes_aparecem_so_onde_fazem_sentido(self):
        aberta = self.abrir()
        self.assertNotContains(self.r.get(reverse('negociacao_detalhe', args=[aberta.pk])), 'Excluir do meu histórico')
        self.assertNotContains(self.r.get(reverse('negociacoes_lista')), 'Limpar histórico')
        self.f.post(reverse('negociacao_encerrar', args=[aberta.pk]))
        self.assertContains(self.r.get(reverse('negociacao_detalhe', args=[aberta.pk])), 'Excluir do meu histórico')
        lista = self.r.get(reverse('negociacoes_lista'))
        self.assertContains(lista, 'Limpar histórico')
        self.assertContains(lista, reverse('negociacao_excluir', args=[aberta.pk]))

    def test_nao_aparece_botao_de_excluir_na_pagina_de_resultados(self):
        neg = self.concluir()
        self.assertNotContains(self.r.get(reverse('resultados'), {'periodo': 'tudo'}), reverse('negociacao_excluir', args=[neg.pk]))

    def test_tela_aberta_da_outra_empresa_nao_recebe_aviso_de_mudanca(self):
        neg = self.concluir()
        antes = self.f.get(reverse('ao_vivo')).json()['v']
        self.excluir(self.r, neg)
        self.assertEqual(self.f.get(reverse('ao_vivo')).json()['v'], antes)

    def test_recibo_enviado_antes_continua_valendo_mas_nao_envia_mais_depois_de_excluir(self):
        neg = self.concluir()
        self.assertEqual(len(mail.outbox), 2)
        mail.outbox.clear()
        self.excluir(self.r, neg)
        self.r.post(reverse('recibo_enviar', args=[neg.recibo.pk]))
        self.assertEqual(len(mail.outbox), 0)


class LimparHistoricoTests(BaseHistorico):
    def test_pagina_de_confirmacao_conta_o_que_sera_excluido(self):
        self.concluir()
        self.recusar()
        self.abrir(quantidade='10')                       # em andamento: não entra na conta
        resp = self.r.get(reverse('negociacoes_limpar'))
        self.assertContains(resp, '2 negociações')
        self.assertContains(resp, 'sendo 1 com recibo')
        self.assertContains(resp, 'continuam com a cópia delas')
        self.assertContains(resp, 'Negociações em andamento não são afetadas')

    def test_exclui_so_as_encerradas_e_deixa_as_em_andamento(self):
        concluida = self.concluir()
        recusada = self.recusar()
        aberta = self.abrir(quantidade='10')
        resp = self.r.post(reverse('negociacoes_limpar'), follow=True)
        self.assertContains(resp, '2 negociações removidas do seu histórico')
        ativas = [n.pk for n in resp.context['aguardando']] + [n.pk for n in resp.context['andamento']]
        self.assertEqual(ativas, [aberta.pk])
        self.assertEqual(resp.context['encerradas'], [])
        for neg in (concluida, recusada):
            self.assertEqual(self.r.get(reverse('negociacao_detalhe', args=[neg.pk])).status_code, 404)
        self.assertEqual(self.r.get(reverse('negociacao_detalhe', args=[aberta.pk])).status_code, 200)

    def test_nao_afeta_a_outra_empresa(self):
        self.concluir()
        self.recusar()
        self.r.post(reverse('negociacoes_limpar'))
        self.assertEqual(len(self.f.get(reverse('negociacoes_lista')).context['encerradas']), 2)

    def test_o_navegador_nao_escolhe_quais_excluir(self):
        concluida = self.concluir()
        outra_do_intruso = self.concluir()
        self.i.post(reverse('negociacoes_limpar'), {'ids': [concluida.pk, outra_do_intruso.pk]})
        for neg in (concluida, outra_do_intruso):
            neg.refresh_from_db()
            self.assertFalse(neg.oculta_proponente or neg.oculta_destinataria)

    def test_sem_nada_para_excluir(self):
        self.assertContains(self.r.get(reverse('negociacoes_limpar')), 'não tem negociações encerradas')
        resp = self.r.post(reverse('negociacoes_limpar'), follow=True)
        self.assertNotContains(resp, 'removida')

    def test_singular(self):
        self.recusar()
        resp = self.r.post(reverse('negociacoes_limpar'), follow=True)
        self.assertContains(resp, '1 negociação removida do seu histórico')

    def test_exige_login(self):
        self.assertEqual(Client().post(reverse('negociacoes_limpar')).status_code, 302)

    def test_as_duas_limpando_apaga_as_conversas(self):
        neg = self.concluir()
        self.r.post(reverse('negociacoes_limpar'))
        self.f.post(reverse('negociacoes_limpar'))
        self.assertEqual(Mensagem.objects.filter(negociacao=neg).count(), 0)
        self.assertTrue(Recibo.objects.filter(negociacao=neg).exists())


class TextosDeExclusaoTests(BaseHistorico):
    def test_politica_e_duvidas_explicam_a_exclusao(self):
        politica = self.client.get(reverse('privacidade')).content.decode()
        self.assertIn('excluir negociações encerradas ou concluídas do seu histórico', politica)
        self.assertIn('apagada em definitivo', politica)
        self.assertContains(self.client.get(reverse('duvidas')), 'Como excluo o histórico de negociações?')
