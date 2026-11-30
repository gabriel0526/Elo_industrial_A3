from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from materiais import valores

from .models import Negociacao, Recibo
from .tests import TERMOS, criar_empresa, criar_material


class ValoresTests(TestCase):
    def test_formatacao_brasileira(self):
        self.assertEqual(valores.formatar_reais(Decimal('1234.5')), 'R$ 1.234,50')
        self.assertEqual(valores.formatar_quantidade(Decimal('100')), '100')
        self.assertEqual(valores.formatar_quantidade(Decimal('12.50')), '12,5')
        self.assertEqual(valores.formatar_quantidade(Decimal('1250.75')), '1.250,75')

    def test_quantidade_com_unidade_no_singular_e_no_plural(self):
        self.assertEqual(valores.quantidade_com_unidade(Decimal('1'), 't'), '1 tonelada')
        self.assertEqual(valores.quantidade_com_unidade(Decimal('2'), 't'), '2 toneladas')
        self.assertEqual(valores.quantidade_com_unidade(Decimal('100'), 'kg'), '100 kg')
        self.assertEqual(valores.quantidade_com_unidade(Decimal('1'), 'un'), '1 unidade')
        self.assertEqual(valores.quantidade_com_unidade(Decimal('5'), 'un'), '5 unidades')

    def test_preco_equivalente_kg_e_tonelada(self):
        self.assertEqual(valores.preco_equivalente(Decimal('0.45'), 'kg'), 'R$ 450,00 por tonelada')
        self.assertEqual(valores.preco_equivalente(Decimal('450'), 't'), 'R$ 0,45 por kg')
        self.assertEqual(valores.preco_equivalente(Decimal('453.33'), 't'), 'R$ 0,4533 por kg')
        self.assertEqual(valores.preco_equivalente(Decimal('35.5'), 'm3'), '')   # sem conversão confiável

    def test_calculo_mostra_de_onde_vem_o_total(self):
        self.assertEqual(
            valores.calculo(Decimal('100'), 'kg', Decimal('0.45'), Decimal('45.00')),
            '100 kg × R$ 0,45 por kg = R$ 45,00',
        )

    def test_unidade_gravada_em_recibo_antigo_continua_funcionando(self):
        self.assertEqual(valores.codigo_da_unidade('ton'), 't')
        self.assertEqual(valores.codigo_da_unidade('kg'), 'kg')


class BaseValor(TestCase):
    def setUp(self):
        cache.clear()
        self.fornecedora = criar_empresa('fornecedora')
        self.receptora = criar_empresa('receptora', cidade='Olinda')
        self.intrusa = criar_empresa('intrusa')
        self.oferta = criar_material(self.fornecedora, quantidade=Decimal('5000'), unidade='kg', frequencia='mensal')
        self.f = self.client
        self.r = Client()
        self.f.force_login(self.fornecedora.usuario)
        self.r.force_login(self.receptora.usuario)

    def propor(self, **termos):
        self.r.post(reverse('negociacao_nova', args=[self.oferta.pk]), {**TERMOS, 'mensagem': '', **termos})
        return Negociacao.objects.get()


class ClarezaDoValorTests(BaseValor):
    def test_formulario_explica_que_o_preco_e_de_uma_unidade(self):
        resp = self.r.get(reverse('negociacao_nova', args=[self.oferta.pk]))
        self.assertContains(resp, 'Preço de 1 kg (R$)')
        self.assertContains(resp, 'não o valor total')
        self.assertContains(resp, 'Quantidade (em kg)')
        self.assertContains(resp, 'id="calculo-neg"')
        self.assertContains(resp, 'js/proposta.js')

    def test_formulario_em_toneladas_fala_tonelada(self):
        oferta_t = criar_material(self.fornecedora, titulo='Aço', unidade='t', quantidade=Decimal('50'), frequencia='mensal')
        resp = self.r.get(reverse('negociacao_nova', args=[oferta_t.pk]))
        self.assertContains(resp, 'Preço de 1 tonelada (R$)')
        self.assertContains(resp, 'Quantidade (em toneladas)')

    def test_termos_mostram_preco_total_calculo_e_equivalencia(self):
        neg = self.propor(quantidade='100', preco='0.45', modalidade='venda')
        resp = self.r.get(reverse('negociacao_detalhe', args=[neg.pk]))
        self.assertContains(resp, 'Preço de 1 kg')
        self.assertContains(resp, 'R$ 0,45 por kg')
        self.assertContains(resp, 'equivale a R$ 450,00 por tonelada')
        self.assertContains(resp, '100 kg × R$ 0,45 por kg = R$ 45,00')

    def test_doacao_diz_sem_valor_em_vez_de_mostrar_preco(self):
        neg = self.propor(quantidade='100', preco='', modalidade='doacao')
        resp = self.r.get(reverse('negociacao_detalhe', args=[neg.pk]))
        self.assertContains(resp, 'Doação, sem valor a pagar')
        self.assertNotContains(resp, 'Preço de 1 kg')

    def test_lista_mostra_a_conta_completa(self):
        self.propor(quantidade='100', preco='0.45', modalidade='venda')
        self.assertContains(self.r.get(reverse('negociacoes_lista')), '100 kg × R$ 0,45 por kg = R$ 45,00')

    def test_resumo_na_conversa_usa_o_nome_da_unidade(self):
        neg = self.propor(quantidade='100', preco='0.45', modalidade='venda')
        self.assertIn('R$ 0,45 por kg', neg.resumo())

    def test_total_arredonda_a_metade_para_cima(self):
        neg = self.propor(quantidade='1.25', preco='0.10', modalidade='venda')      # 0,125
        self.assertEqual(neg.total, Decimal('0.13'))

    def test_total_acima_do_limite_e_recusado_com_mensagem(self):
        grande = criar_material(self.fornecedora, titulo='Grande', quantidade=Decimal('99999999'), frequencia='mensal')
        resp = self.r.post(reverse('negociacao_nova', args=[grande.pk]), {
            **TERMOS, 'quantidade': '99999999', 'preco': '99999999', 'modalidade': 'venda', 'mensagem': '',
        })
        self.assertContains(resp, 'passa do limite')
        self.assertEqual(Negociacao.objects.count(), 0)


class ReciboComValorClaroTests(BaseValor):
    def concluir(self, **termos):
        neg = self.propor(**termos)
        self.f.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.f.post(reverse('negociacao_confirmar', args=[neg.pk]))
        self.r.post(reverse('negociacao_confirmar', args=[neg.pk]))
        neg.refresh_from_db()
        return neg

    def test_recibo_mostra_preco_de_uma_unidade_e_como_chegou_no_total(self):
        neg = self.concluir(quantidade='100', preco='0.45', modalidade='venda')
        resp = self.f.get(reverse('recibo', args=[neg.recibo.pk]))
        self.assertContains(resp, 'Preço de 1 kg')
        self.assertContains(resp, 'Como chegamos no total')
        self.assertContains(resp, '100 kg × R$ 0,45 por kg = R$ 45,00')

    def test_recibo_antigo_com_ton_gravado_continua_legivel(self):
        neg = self.concluir(quantidade='100', preco='0.45', modalidade='venda')
        Recibo.objects.filter(pk=neg.recibo.pk).update(unidade='ton', quantidade=Decimal('2'), preco_unitario=Decimal('450'), valor_total=Decimal('900'))
        resp = self.f.get(reverse('recibo', args=[neg.recibo.pk]))
        self.assertContains(resp, '2 toneladas × R$ 450,00 por tonelada = R$ 900,00')
        self.assertContains(resp, 'Preço de 1 tonelada')


class EmailDoReciboTests(BaseValor):
    def propor_e_aceitar(self, **termos):
        neg = self.propor(**{'quantidade': '100', 'preco': '0.45', 'modalidade': 'venda', **termos})
        self.f.post(reverse('negociacao_aceitar', args=[neg.pk]))
        return neg

    def confirmar(self, cliente, neg):
        return cliente.post(reverse('negociacao_confirmar', args=[neg.pk]), follow=True)

    def test_so_a_ultima_confirmacao_dispara_e_cada_empresa_recebe_a_sua_copia(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.assertEqual(len(mail.outbox), 0)                 # só uma confirmou: ainda não há recibo
        self.confirmar(self.r, neg)
        self.assertEqual(len(mail.outbox), 2)
        destinos = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(destinos, sorted([self.fornecedora.usuario.email, self.receptora.usuario.email]))
        self.assertTrue(all(len(m.to) == 1 for m in mail.outbox))   # ninguém vê o e-mail do outro

    def test_conteudo_do_email(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        neg.refresh_from_db()
        email = next(m for m in mail.outbox if m.to[0] == self.receptora.usuario.email)
        self.assertEqual(email.subject, f'Recibo {neg.recibo.codigo}: negociação concluída no Elo Industrial')
        for trecho in ('Olá, receptora!', neg.recibo.codigo, 'RECEPTORA', 'fornecedora', 'Apara de madeira', '100 kg',
                       'R$ 0,45', 'R$ 45,00', '100 kg × R$ 0,45 por kg = R$ 45,00', 'R$ 450,00 por tonelada',
                       reverse('recibo', args=[neg.recibo.pk]), 'não substitui nota fiscal'):
            self.assertIn(trecho, email.body, trecho)
        html = email.alternatives[0][0]
        self.assertEqual(email.alternatives[0][1], 'text/html')
        self.assertIn(neg.recibo.codigo, html)
        self.assertIn('R$ 45,00', html)

    def test_email_nao_leva_telefone_nem_endereco(self):
        self.fornecedora.telefone, self.fornecedora.logradouro, self.fornecedora.numero = '81 98888-1111', 'Rua Secreta', '777'
        self.fornecedora.save()
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        for m in mail.outbox:
            conteudo = m.body + m.alternatives[0][0]
            for proibido in ('98888-1111', 'Rua Secreta', '777'):
                self.assertNotIn(proibido, conteudo)

    def test_doacao_diz_sem_valor(self):
        neg = self.propor_e_aceitar(preco='', modalidade='doacao')
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        self.assertIn('doação, sem valor a pagar', mail.outbox[0].body)
        self.assertNotIn('Preço de 1', mail.outbox[0].body)

    def test_nome_de_empresa_malicioso_nao_vira_html_nem_cabecalho(self):
        self.receptora.nome = '<script>alert(1)</script>\nBcc: alguem@x.com'
        self.receptora.save()
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        self.assertEqual(len(mail.outbox), 2)
        html = mail.outbox[0].alternatives[0][0]
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('\n', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].bcc, [])

    @override_settings(SITE_URL='https://exemplo-8000.app.github.dev/')
    def test_link_usa_site_url_quando_definido(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        neg.refresh_from_db()
        self.assertIn(f'https://exemplo-8000.app.github.dev/recibos/{neg.recibo.pk}/', mail.outbox[0].body)

    @override_settings(SITE_URL='')
    def test_sem_site_url_usa_o_endereco_da_requisicao(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        self.assertIn('http://testserver/recibos/', mail.outbox[0].body)

    @override_settings(EMAIL_REAL=True)
    def test_mensagem_de_sucesso_so_quando_o_email_esta_configurado(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        resp = self.confirmar(self.r, neg)
        self.assertContains(resp, 'Recibo enviado por e-mail para as duas empresas')

    @override_settings(EMAIL_REAL=False)
    def test_sem_smtp_nao_afirma_que_enviou(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        resp = self.confirmar(self.r, neg)
        self.assertContains(resp, 'ainda não está configurado neste servidor')
        self.assertNotContains(resp, 'Recibo enviado por e-mail')

    @override_settings(EMAIL_REAL=True)
    def test_falha_no_envio_nao_desfaz_a_conclusao(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        with patch('django.core.mail.EmailMultiAlternatives.send', side_effect=OSError('SMTP fora do ar')):
            resp = self.confirmar(self.r, neg)
        neg.refresh_from_db()
        self.assertEqual(neg.status, Negociacao.CONCLUIDA)
        self.assertTrue(Recibo.objects.filter(negociacao=neg).exists())
        self.assertContains(resp, 'Não consegui enviar o recibo por e-mail')
        self.assertContains(resp, 'Enviar para o meu e-mail')

    def test_confirmar_de_novo_nao_manda_outro_email(self):
        neg = self.propor_e_aceitar()
        self.confirmar(self.f, neg)
        self.confirmar(self.r, neg)
        self.confirmar(self.r, neg)
        self.assertEqual(len(mail.outbox), 2)


class ReenvioDoReciboTests(BaseValor):
    def setUp(self):
        super().setUp()
        neg = self.propor(quantidade='100', preco='0.45', modalidade='venda')
        self.f.post(reverse('negociacao_aceitar', args=[neg.pk]))
        self.f.post(reverse('negociacao_confirmar', args=[neg.pk]))
        self.r.post(reverse('negociacao_confirmar', args=[neg.pk]))
        neg.refresh_from_db()
        self.recibo = neg.recibo
        mail.outbox.clear()

    def test_pagina_do_recibo_tem_o_botao_com_o_proprio_email(self):
        resp = self.r.get(reverse('recibo', args=[self.recibo.pk]))
        self.assertContains(resp, f'Enviar para {self.receptora.usuario.email}')

    def test_reenvio_vai_so_para_quem_pediu(self):
        self.r.post(reverse('recibo_enviar', args=[self.recibo.pk]))
        self.assertEqual([m.to for m in mail.outbox], [[self.receptora.usuario.email]])

    def test_so_participante_pode_pedir(self):
        c = Client()
        c.force_login(self.intrusa.usuario)
        self.assertEqual(c.post(reverse('recibo_enviar', args=[self.recibo.pk])).status_code, 404)
        self.assertEqual(len(mail.outbox), 0)

    def test_exige_login_e_post(self):
        self.assertEqual(Client().post(reverse('recibo_enviar', args=[self.recibo.pk])).status_code, 302)
        self.assertEqual(self.r.get(reverse('recibo_enviar', args=[self.recibo.pk])).status_code, 405)

    def test_limite_de_reenvios_por_hora(self):
        for _ in range(5):
            self.r.post(reverse('recibo_enviar', args=[self.recibo.pk]))
        resp = self.r.post(reverse('recibo_enviar', args=[self.recibo.pk]), follow=True)
        self.assertContains(resp, 'várias vezes')
        self.assertEqual(len(mail.outbox), 5)

    @override_settings(EMAIL_REAL=True)
    def test_mensagem_de_reenvio(self):
        resp = self.r.post(reverse('recibo_enviar', args=[self.recibo.pk]), follow=True)
        self.assertContains(resp, 'Recibo enviado para o seu e-mail')
