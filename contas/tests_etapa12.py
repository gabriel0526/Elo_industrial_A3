import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from negociacoes.tests import criar_empresa, criar_material

from .models import Empresa
from .tests import DADOS
from .validadores import cnpj_valido, formatar_cnpj, normalizar_cnpj

User = get_user_model()
DADOS_EDICAO = {k: v for k, v in DADOS.items() if k not in ('email', 'senha', 'senha2', 'aceite_privacidade')}


class CnpjTests(TestCase):
    def test_cnpj_numerico_valido(self):
        for cnpj in ('11.222.333/0001-81', '04.252.011/0001-10', '11222333000181'):
            self.assertTrue(cnpj_valido(cnpj), cnpj)

    def test_cnpj_alfanumerico_valido_exemplo_oficial_da_receita(self):
        self.assertTrue(cnpj_valido('12.ABC.345/01DE-35'))
        self.assertTrue(cnpj_valido('12abc34501de35'))          # minúsculas e sem pontuação

    def test_cnpj_invalido(self):
        for cnpj in ('12.ABC.345/01DE-36', '11.222.333/0001-82', '00.000.000/0000-00', '11111111111111', 'AAAAAAAAAAAAAA',
                     '1234', '', '12.ABC.345/01DE-3A', 'AB.CDE.FGH/IJKL-MN', '11.222.333/0001-8'):
            self.assertFalse(cnpj_valido(cnpj), cnpj)

    def test_normalizar_e_formatar(self):
        self.assertEqual(normalizar_cnpj('12.abc.345/01de-35'), '12ABC34501DE35')
        self.assertEqual(formatar_cnpj('12abc34501de35'), '12.ABC.345/01DE-35')


class IdentificacaoDaEmpresaTests(TestCase):
    def setUp(self):
        self.client.post(reverse('cadastro'), DADOS)
        self.empresa = Empresa.objects.get()

    def salvar(self, **extra):
        return self.client.post(reverse('minha_empresa'), {**DADOS_EDICAO, **extra})

    def test_tela_traz_os_campos_novos(self):
        resp = self.client.get(reverse('minha_empresa'))
        for rotulo in ('CNPJ', 'Setor de atuação', 'Site (opcional)', 'Logotipo da empresa', 'Ver perfil público'):
            self.assertContains(resp, rotulo)

    def test_salva_cnpj_numerico_formatado(self):
        self.salvar(cnpj='11222333000181', setor='Metalurgia', site='https://exemplo.com.br')
        self.empresa.refresh_from_db()
        self.assertEqual((self.empresa.cnpj, self.empresa.setor, self.empresa.site),
                         ('11.222.333/0001-81', 'Metalurgia', 'https://exemplo.com.br'))

    def test_salva_cnpj_alfanumerico(self):
        self.salvar(cnpj='12abc34501de35')
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.cnpj, '12.ABC.345/01DE-35')

    def test_cnpj_invalido_e_recusado_com_mensagem(self):
        resp = self.salvar(cnpj='11.222.333/0001-82')
        self.assertContains(resp, 'CNPJ inválido')
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.cnpj, '')

    def test_cnpj_e_opcional(self):
        self.assertEqual(self.salvar(cnpj='').status_code, 302)

    def test_site_sem_esquema_vira_https_e_outros_esquemas_sao_recusados(self):
        self.salvar(site='exemplo.com.br')
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.site, 'https://exemplo.com.br')
        for ruim in ('javascript:alert(1)', 'ftp://exemplo.com', 'data:text/html,<script>1</script>'):
            self.assertNotEqual(self.salvar(site=ruim).status_code, 302, ruim)
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.site, 'https://exemplo.com.br')

    def test_cnpj_nao_aparece_para_outras_empresas_nem_visitantes(self):
        self.salvar(cnpj='11222333000181', telefone='81 98888-7777')
        material = criar_material(self.empresa, titulo='Meu anúncio')
        for url in (reverse('perfil_publico', args=[self.empresa.pk]), reverse('material_detalhe', args=[material.pk]), reverse('buscar')):
            html = Client().get(url).content.decode()
            self.assertNotIn('11.222.333', html, url)
            self.assertNotIn('98888-7777', html, url)

    def test_cadastro_continua_sem_pedir_cnpj(self):
        self.assertNotContains(Client().get(reverse('cadastro')), 'CNPJ')


def imagem_bytes(formato='PNG', tamanho=(300, 200), cor=(200, 30, 30), exif=False):
    img = Image.new('RGB', tamanho, cor)
    saida = BytesIO()
    if formato == 'JPEG' and exif:
        e = Image.Exif()
        e[0x010E] = 'segredo-no-exif'            # ImageDescription
        img.save(saida, 'JPEG', exif=e)
    else:
        img.save(saida, formato)
    return saida.getvalue()


class LogoTests(TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.pasta)
        self.override.enable()
        self.client.post(reverse('cadastro'), DADOS)
        self.empresa = Empresa.objects.get()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.pasta, ignore_errors=True)

    def enviar(self, conteudo, nome='logo.png', tipo='image/png'):
        return self.client.post(reverse('enviar_logo'), {'arquivo': SimpleUploadedFile(nome, conteudo, content_type=tipo)}, follow=True)

    def arquivos(self):
        return [p for p in Path(self.pasta).rglob('*') if p.is_file()]

    def test_png_valido_e_salvo_com_nome_aleatorio_e_reduzido(self):
        resp = self.enviar(imagem_bytes('PNG', (1600, 800)), nome='../../meu logo original.png')
        self.assertContains(resp, 'Logotipo atualizado')
        self.empresa.refresh_from_db()
        nome = Path(self.empresa.logo.name)
        self.assertEqual(nome.parent.name, 'logos')
        self.assertRegex(nome.name, r'^logo-[0-9a-f]{16}\.png$')          # o nome enviado nunca é usado
        with Image.open(self.empresa.logo.path) as salvo:
            self.assertEqual(salvo.format, 'PNG')
            self.assertLessEqual(max(salvo.size), 512)

    def test_jpeg_perde_os_metadados(self):
        self.enviar(imagem_bytes('JPEG', exif=True), nome='foto.jpg', tipo='image/jpeg')
        self.empresa.refresh_from_db()
        with Image.open(self.empresa.logo.path) as salvo:
            self.assertEqual(salvo.format, 'JPEG')
            self.assertNotIn(0x010E, dict(salvo.getexif()))
        self.assertNotIn(b'segredo-no-exif', Path(self.empresa.logo.path).read_bytes())

    def test_arquivo_que_nao_e_imagem_e_recusado_mesmo_com_extensao_de_imagem(self):
        resp = self.enviar(b'<?php echo 1; ?> isto nao e imagem', nome='logo.png')
        self.assertContains(resp, 'Não consegui ler esta imagem')
        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.logo)
        self.assertEqual(self.arquivos(), [])

    def test_svg_e_gif_sao_recusados(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        self.assertContains(self.enviar(svg, nome='logo.svg', tipo='image/svg+xml'), 'Não consegui ler esta imagem')
        self.assertContains(self.enviar(imagem_bytes('GIF'), nome='logo.gif', tipo='image/gif'), 'Envie uma imagem PNG ou JPG')
        self.assertEqual(self.arquivos(), [])

    def test_arquivo_grande_demais_e_recusado(self):
        self.assertContains(self.enviar(b'0' * (2 * 1024 * 1024 + 1)), 'passa de 2 MB')

    def test_imagem_com_pixels_demais_e_recusada(self):
        grande = imagem_bytes('PNG', (6000, 5000), cor=(1, 1, 1))     # poucos bytes, 30 milhões de pixels
        self.assertLess(len(grande), 2 * 1024 * 1024)
        self.assertContains(self.enviar(grande), 'grande demais')

    def test_trocar_o_logo_apaga_o_antigo(self):
        self.enviar(imagem_bytes('PNG'))
        self.empresa.refresh_from_db()
        antigo = Path(self.empresa.logo.path)
        self.enviar(imagem_bytes('PNG', cor=(10, 10, 200)))
        self.empresa.refresh_from_db()
        self.assertFalse(antigo.exists())
        self.assertEqual(len(self.arquivos()), 1)

    def test_remover(self):
        self.enviar(imagem_bytes('PNG'))
        self.client.post(reverse('remover_logo'))
        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.logo)
        self.assertEqual(self.arquivos(), [])

    def test_exige_login_e_post(self):
        c = Client()
        for nome in ('enviar_logo', 'remover_logo'):
            self.assertEqual(c.post(reverse(nome)).status_code, 302)
            self.assertEqual(self.client.get(reverse(nome)).status_code, 405)

    def test_cada_empresa_so_mexe_no_proprio_logo(self):
        outra = criar_empresa('outra')
        c = Client()
        c.force_login(outra.usuario)
        c.post(reverse('enviar_logo'), {'arquivo': SimpleUploadedFile('l.png', imagem_bytes('PNG'), content_type='image/png')})
        outra.refresh_from_db(); self.empresa.refresh_from_db()
        self.assertTrue(outra.logo)
        self.assertFalse(self.empresa.logo)


class PerfilPublicoTests(TestCase):
    def setUp(self):
        self.empresa = criar_empresa('marcenaria')
        self.empresa.setor, self.empresa.site, self.empresa.cnpj = 'Marcenaria e móveis', 'https://exemplo.com.br', '11.222.333/0001-81'
        self.empresa.telefone, self.empresa.logradouro, self.empresa.numero, self.empresa.bairro = '81 98888-7777', 'Rua Secreta', '123', 'Imbiribeira'
        self.empresa.save()
        criar_material(self.empresa, titulo='Anúncio ativo')
        criar_material(self.empresa, titulo='Anúncio pausado', ativo=False)

    def pagina(self):
        return Client().get(reverse('perfil_publico', args=[self.empresa.pk]))

    def test_e_publico_e_mostra_o_que_a_empresa_quis_mostrar(self):
        resp = self.pagina()
        self.assertContains(resp, 'marcenaria')
        self.assertContains(resp, 'Marcenaria e móveis')
        self.assertContains(resp, 'Imbiribeira, Recife - PE')
        self.assertContains(resp, 'rel="noopener noreferrer nofollow"')
        self.assertContains(resp, 'Anúncio ativo')
        self.assertNotContains(resp, 'Anúncio pausado')

    def test_nao_vaza_cnpj_telefone_rua_nem_email(self):
        html = self.pagina().content.decode()
        for segredo in ('11.222.333', '98888-7777', 'Rua Secreta', '123,', self.empresa.usuario.email):
            self.assertNotIn(segredo, html)

    def test_empresa_inexistente_da_404(self):
        self.assertEqual(Client().get(reverse('perfil_publico', args=[99999])).status_code, 404)


class ConfiguracoesTests(TestCase):
    def test_exige_login(self):
        self.assertEqual(Client().get(reverse('configuracoes')).status_code, 302)

    def test_mostra_conta_aparencia_e_sessao(self):
        self.client.post(reverse('cadastro'), DADOS)
        resp = self.client.get(reverse('configuracoes'))
        self.assertContains(resp, 'contato@boamadeira.com')
        self.assertContains(resp, 'E-mail e senha')
        self.assertContains(resp, 'name="tema" value="escuro"')
        self.assertContains(resp, 'Alterar senha')
        self.assertContains(resp, 'Sair da conta')
        self.assertContains(resp, 'Política de Privacidade')

    def test_conta_google_nao_tem_botao_de_senha(self):
        self.client.post(reverse('cadastro'), DADOS)
        usuario = User.objects.get()
        usuario.set_unusable_password()
        usuario.save()
        self.client.force_login(usuario)          # trocar a senha invalida a sessão antiga
        resp = self.client.get(reverse('configuracoes'))
        self.assertContains(resp, 'Conta Google')
        self.assertNotContains(resp, 'href="/conta/senha/"')


class AlterarSenhaTests(TestCase):
    def setUp(self):
        self.client.post(reverse('cadastro'), DADOS)
        self.usuario = User.objects.get()

    def trocar(self, antiga='senha-segura-123', nova='outra-senha-forte-456', confirma=None):
        return self.client.post(reverse('alterar_senha'), {
            'old_password': antiga, 'new_password1': nova, 'new_password2': confirma or nova,
        }, follow=True)

    def test_exige_login(self):
        self.assertEqual(Client().get(reverse('alterar_senha')).status_code, 302)

    def test_troca_com_sucesso_e_continua_logado(self):
        resp = self.trocar()
        self.assertContains(resp, 'Senha alterada')
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('outra-senha-forte-456'))
        self.assertEqual(self.client.get(reverse('painel')).status_code, 200)

    def test_senha_atual_errada(self):
        resp = self.trocar(antiga='errada')
        self.assertNotContains(resp, 'Senha alterada')
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('senha-segura-123'))

    def test_confirmacao_diferente_e_senha_fraca(self):
        self.assertNotContains(self.trocar(confirma='diferente-123456'), 'Senha alterada')
        self.assertNotContains(self.trocar(nova='12345678', confirma='12345678'), 'Senha alterada')

    def test_conta_google_e_redirecionada(self):
        self.usuario.set_unusable_password()
        self.usuario.save()
        self.client.force_login(self.usuario)
        resp = self.client.get(reverse('alterar_senha'), follow=True)
        self.assertContains(resp, 'entra pelo Google')


class IniciaisTests(TestCase):
    def test_iniciais_do_avatar(self):
        e = Empresa(nome='Gabriel phellipi lima silva')
        self.assertEqual(e.iniciais, 'GP')
        self.assertEqual(Empresa(nome='Elo').iniciais, 'E')
        self.assertEqual(Empresa(nome='  ').iniciais, '?')
        self.assertEqual(Empresa(nome='& Cia 3M').iniciais, 'C3')
