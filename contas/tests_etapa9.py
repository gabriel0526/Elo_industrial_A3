import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from . import google
from .models import Empresa
from .tests import DADOS

User = get_user_model()


class CadastroComEnderecoTests(TestCase):
    def cadastrar(self, **mudancas):
        return self.client.post(reverse('cadastro'), {**DADOS, **mudancas})

    def test_exige_aceite_da_politica(self):
        dados = {k: v for k, v in DADOS.items() if k != 'aceite_privacidade'}
        resp = self.client.post(reverse('cadastro'), dados)
        self.assertContains(resp, 'preciso aceitar a Política de Privacidade')
        self.assertEqual(Empresa.objects.count(), 0)

    def test_registra_quando_e_qual_versao_foi_aceita(self):
        self.cadastrar()
        empresa = Empresa.objects.get()
        self.assertIsNotNone(empresa.privacidade_aceita_em)
        self.assertEqual(empresa.privacidade_versao, '1.0')

    def test_exige_endereco(self):
        for campo in ('cep', 'logradouro', 'numero', 'bairro'):
            resp = self.cadastrar(**{campo: ''})
            self.assertContains(resp, 'Este campo é obrigatório', msg_prefix=campo)
        self.assertEqual(Empresa.objects.count(), 0)

    def test_cep_e_normalizado_e_validado(self):
        self.cadastrar(cep='50790000')
        self.assertEqual(Empresa.objects.get().cep, '50790-000')
        self.client.logout()
        resp = self.cadastrar(email='b@teste.com', cep='123')
        self.assertContains(resp, 'CEP com 8 números')

    def test_gps_valido_vira_localizacao_precisa(self):
        self.cadastrar(latitude='-8.0631', longitude='-34.8711')
        empresa = Empresa.objects.get()
        self.assertTrue(empresa.localizacao_precisa)
        self.assertAlmostEqual(empresa.latitude, -8.0631)
        self.assertAlmostEqual(empresa.longitude, -34.8711)

    def test_gps_fora_do_brasil_ou_incompleto_e_ignorado(self):
        for lat, lng in [('48.85', '2.35'), ('abc', '-34.8'), ('-8.06', ''), ('999', '999')]:
            Empresa.objects.all().delete()
            User.objects.all().delete()
            self.client.logout()
            self.cadastrar(latitude=lat, longitude=lng)
            empresa = Empresa.objects.get()
            self.assertFalse(empresa.localizacao_precisa, (lat, lng))
            # sem GPS válido, usa a cidade (Recife está na tabela)
            self.assertAlmostEqual(empresa.latitude, -8.0476)


class ModeloEnderecoTests(TestCase):
    def setUp(self):
        usuario = User.objects.create_user(username='a@teste.com', email='a@teste.com', password='x' * 10)
        self.empresa = Empresa.objects.create(
            usuario=usuario, nome='Marcenaria', tipo='gerador', cidade='Recife', estado='PE',
            cep='50790-000', logradouro='Rua das Oficinas', numero='120', complemento='galpão 2', bairro='Imbiribeira',
        )

    def test_endereco_aproximado_nao_revela_rua_nem_numero(self):
        self.assertEqual(self.empresa.endereco_aproximado, 'Imbiribeira, Recife - PE')
        self.assertNotIn('Oficinas', self.empresa.endereco_aproximado)
        self.assertNotIn('120', self.empresa.endereco_aproximado)

    def test_endereco_completo(self):
        self.assertEqual(
            self.empresa.endereco_completo,
            'Rua das Oficinas, 120 (galpão 2), Imbiribeira, Recife - PE, 50790-000',
        )

    def test_link_publico_do_maps_usa_so_bairro_e_cidade(self):
        url = self.empresa.url_mapa()
        self.assertTrue(url.startswith('https://www.google.com/maps/search/?api=1&query='))
        self.assertIn('Imbiribeira', url)
        self.assertNotIn('Oficinas', url)
        self.assertNotIn('120', url)

    def test_link_exato_usa_o_endereco_completo_e_a_rota_abre_o_caminho(self):
        self.assertIn('Oficinas', self.empresa.url_mapa_exato)
        self.assertTrue(self.empresa.url_rota_exata.startswith('https://www.google.com/maps/dir/?api=1&destination='))

    def test_com_gps_o_link_exato_usa_as_coordenadas_mas_o_publico_nao(self):
        self.empresa.latitude, self.empresa.longitude, self.empresa.localizacao_precisa = -8.0631, -34.8711, True
        self.empresa.save()
        self.assertIn('-8.063100%2C-34.871100', self.empresa.url_mapa_exato)
        self.assertNotIn('8.0631', self.empresa.url_mapa())

    def test_sem_chave_nenhuma_e_sem_mapa_embutido(self):
        self.assertFalse(hasattr(self.empresa, 'url_mapa_incorporado'))

    def test_gps_sobrevive_ao_save_e_remover_volta_para_a_cidade(self):
        self.empresa.latitude, self.empresa.longitude, self.empresa.localizacao_precisa = -8.0631, -34.8711, True
        self.empresa.save()
        self.empresa.refresh_from_db()
        self.assertAlmostEqual(self.empresa.latitude, -8.0631)
        self.empresa.localizacao_precisa = False
        self.empresa.save()
        self.assertAlmostEqual(self.empresa.latitude, -8.0476)


@override_settings(GOOGLE_CLIENT_ID='cliente-de-teste')
class GoogleLoginTests(TestCase):
    URL = 'entrar_google'

    def entrar(self, credencial='token'):
        return self.client.post(
            reverse(self.URL), json.dumps({'credential': credencial}), content_type='application/json'
        )

    def test_botao_so_aparece_com_client_id(self):
        self.assertContains(self.client.get(reverse('login')), 'g_id_onload')
        with override_settings(GOOGLE_CLIENT_ID=''):
            self.assertNotContains(self.client.get(reverse('login')), 'g_id_onload')

    @override_settings(GOOGLE_CLIENT_ID='')
    def test_sem_client_id_devolve_503(self):
        self.assertEqual(self.entrar().status_code, 503)

    def test_somente_post_e_credencial_obrigatoria(self):
        self.assertEqual(self.client.get(reverse(self.URL)).status_code, 405)
        self.assertEqual(self.client.post(reverse(self.URL), '{}', content_type='application/json').status_code, 400)

    def test_credencial_falsa_e_recusada(self):
        resp = self.entrar('lixo')
        self.assertEqual(resp.status_code, 401)
        self.assertNotIn('_auth_user_id', self.client.session)

    @patch('contas.google.verificar_credencial', return_value={'email': 'nova@teste.com', 'nome': 'Nova Empresa'})
    def test_primeira_vez_pede_dados_da_empresa_sem_criar_nada(self, _):
        resp = self.entrar()
        self.assertEqual(resp.json()['proximo'], reverse('completar_cadastro'))
        self.assertEqual(User.objects.count(), 0)           # nada é criado antes do aceite
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_completar_exige_ter_passado_pelo_google(self):
        resp = self.client.get(reverse('completar_cadastro'))
        self.assertRedirects(resp, reverse('login'))

    @patch('contas.google.verificar_credencial', return_value={'email': 'nova@teste.com', 'nome': 'Nova Empresa'})
    def test_completar_cria_conta_sem_senha_e_faz_login(self, _):
        self.entrar()
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2')}
        resp = self.client.post(reverse('completar_cadastro'), dados)
        self.assertRedirects(resp, reverse('painel'))
        usuario = User.objects.get(username='nova@teste.com')
        self.assertFalse(usuario.has_usable_password())
        self.assertEqual(usuario.empresa.privacidade_versao, '1.0')
        self.assertIn('_auth_user_id', self.client.session)

    @patch('contas.google.verificar_credencial', return_value={'email': 'nova@teste.com', 'nome': 'Nova'})
    def test_completar_exige_aceite(self, _):
        self.entrar()
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2', 'aceite_privacidade')}
        resp = self.client.post(reverse('completar_cadastro'), dados)
        self.assertContains(resp, 'preciso aceitar a Política')
        self.assertEqual(User.objects.count(), 0)

    @patch('contas.google.verificar_credencial', return_value={'email': 'contato@boamadeira.com', 'nome': 'X'})
    def test_conta_com_senha_nao_e_juntada_ao_google(self, _):
        self.client.post(reverse('cadastro'), DADOS)
        self.client.logout()
        resp = self.entrar()
        self.assertEqual(resp.status_code, 409)
        self.assertIn('senha', resp.json()['erro'])
        self.assertNotIn('_auth_user_id', self.client.session)

    @patch('contas.google.verificar_credencial', return_value={'email': 'nova@teste.com', 'nome': 'Nova'})
    def test_quem_ja_criou_conta_pelo_google_entra_direto(self, _):
        self.entrar()
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2')}
        self.client.post(reverse('completar_cadastro'), dados)
        self.client.logout()
        resp = self.entrar()
        self.assertEqual(resp.json()['proximo'], reverse('painel'))
        self.assertIn('_auth_user_id', self.client.session)


@override_settings(GOOGLE_CLIENT_ID='cliente-de-teste')
class VerificarCredencialTests(TestCase):
    def test_token_que_nao_e_um_jwt_e_invalido(self):
        with self.assertRaises(google.CredencialInvalida):
            google.verificar_credencial('isto-nao-e-um-token')

    def test_email_nao_verificado_e_recusado(self):
        with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'email': 'a@b.com', 'email_verified': False}):
            with self.assertRaises(google.CredencialInvalida):
                google.verificar_credencial('x')

    def test_token_valido_devolve_email_em_minusculas(self):
        retorno = {'email': 'Ana@Empresa.COM', 'email_verified': True, 'name': 'Ana'}
        with patch('google.oauth2.id_token.verify_oauth2_token', return_value=retorno) as verificar:
            dados = google.verificar_credencial('x')
        self.assertEqual(dados, {'email': 'ana@empresa.com', 'nome': 'Ana'})
        self.assertEqual(verificar.call_args.args[2], 'cliente-de-teste')   # confere o aplicativo

    @override_settings(GOOGLE_CLIENT_ID='')
    def test_sem_client_id(self):
        with self.assertRaises(google.GoogleIndisponivel):
            google.verificar_credencial('x')


class MinhaEmpresaTests(TestCase):
    def setUp(self):
        self.client.post(reverse('cadastro'), DADOS)
        self.empresa = Empresa.objects.get()

    def test_exige_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('minha_empresa')).status_code, 302)

    def test_formulario_vem_preenchido_e_sem_aceite(self):
        resp = self.client.get(reverse('minha_empresa'))
        self.assertContains(resp, 'Rua das Oficinas')
        self.assertNotContains(resp, 'aceite_privacidade')

    def test_atualiza_endereco_e_localizacao(self):
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2', 'aceite_privacidade')}
        dados.update(logradouro='Avenida Nova', numero='900', latitude='-8.05', longitude='-34.9')
        resp = self.client.post(reverse('minha_empresa'), dados)
        self.assertRedirects(resp, reverse('painel'))
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.logradouro, 'Avenida Nova')
        self.assertTrue(self.empresa.localizacao_precisa)

    def test_remover_gps_volta_para_a_cidade(self):
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2', 'aceite_privacidade')}
        self.client.post(reverse('minha_empresa'), {**dados, 'latitude': '-8.05', 'longitude': '-34.9'})
        self.client.post(reverse('minha_empresa'), {**dados, 'latitude': '', 'longitude': ''})
        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.localizacao_precisa)
        self.assertAlmostEqual(self.empresa.latitude, -8.0476)

    def test_a_edicao_nao_apaga_o_aceite_ja_registrado(self):
        dados = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2', 'aceite_privacidade')}
        self.client.post(reverse('minha_empresa'), dados)
        self.empresa.refresh_from_db()
        self.assertIsNotNone(self.empresa.privacidade_aceita_em)


class PoliticaETelaDeEntradaTests(TestCase):
    def test_politica_e_publica_e_traz_o_contato(self):
        resp = self.client.get(reverse('privacidade'))
        self.assertContains(resp, 'Política de Privacidade')
        self.assertContains(resp, '(61) 2017-3441')
        self.assertContains(resp, 'Ouvidoria da ANPD')
        self.assertContains(resp, 'LGPD')

    @override_settings(CONTATO_TELEFONE='(81) 98888-7777', CONTATO_NOME='Equipe Elo', CONTATO_HORARIO='todos os dias')
    def test_contato_pode_ser_trocado_pelo_env(self):
        resp = self.client.get(reverse('privacidade'))
        self.assertContains(resp, '(81) 98888-7777')
        self.assertContains(resp, 'tel:+5581988887777')
        self.assertNotContains(resp, '2017-3441')

    def test_login_e_cadastro_mostram_o_aviso_no_comeco(self):
        for nome in ('login', 'cadastro'):
            html = self.client.get(reverse(nome)).content.decode()
            self.assertIn('aviso-lgpd', html, nome)
            self.assertIn(reverse('privacidade'), html, nome)
            self.assertIn('Qualquer dúvida, ligue para', html, nome)
            self.assertLess(html.index('aviso-lgpd'), html.index('<form'), nome)   # antes do formulário

    def test_politica_nao_promete_o_que_o_sistema_nao_faz(self):
        texto = self.client.get(reverse('privacidade')).content.decode()
        self.assertIn('não é exibido a outras empresas', texto)      # telefone realmente não aparece
        self.assertIn('a pedido', texto)                               # exclusão não é automática
