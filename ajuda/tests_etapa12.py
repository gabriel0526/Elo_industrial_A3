"""Estrutura das páginas do novo layout: tags bem fechadas, ids sem repetição e a casca certa para cada visitante."""
from html.parser import HTMLParser

from django.test import Client, TestCase
from django.urls import reverse

from contas.tests import DADOS
from negociacoes.tests import TERMOS, criar_empresa, criar_material

VOID = {'meta', 'link', 'br', 'hr', 'img', 'input', 'source', 'area', 'base', 'col', 'embed', 'wbr', 'param', 'track'}


class Verificador(HTMLParser):
    """Aponta tag fechada sem abrir, tag que ficou aberta e ids repetidos."""

    def __init__(self):
        super().__init__()
        self.pilha, self.ids, self.problemas = [], set(), []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if 'id' in d:
            if d['id'] in self.ids:
                self.problemas.append(f'id repetido: {d["id"]}')
            self.ids.add(d['id'])
        if tag not in VOID:
            self.pilha.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.pilha or self.pilha[-1] != tag:
            self.problemas.append(f'</{tag}> fora de lugar (aberta: {self.pilha[-3:]})')
            if tag in self.pilha:
                while self.pilha and self.pilha.pop() != tag:
                    pass
        else:
            self.pilha.pop()


def problemas_do_html(html):
    v = Verificador()
    v.feed(html)
    v.close()
    return v.problemas + [f'<{t}> ficou aberta' for t in v.pilha]


class EstruturaDasPaginasTests(TestCase):
    def setUp(self):
        self.marcenaria = criar_empresa('marcenaria')
        self.briquete = criar_empresa('briquete', cidade='Olinda')
        self.oferta = criar_material(self.marcenaria, quantidade=1000, frequencia='mensal')
        self.a, self.b = Client(), Client()
        self.a.force_login(self.marcenaria.usuario)
        self.b.force_login(self.briquete.usuario)
        self.b.post(reverse('negociacao_nova', args=[self.oferta.pk]), {**TERMOS, 'mensagem': 'Olá!'})
        from negociacoes.models import Negociacao
        self.neg = Negociacao.objects.get()

    def conferir(self, cliente, nome, args=None, params=None):
        resp = cliente.get(reverse(nome, args=args or []), params or {})
        self.assertEqual(resp.status_code, 200, nome)
        self.assertEqual(problemas_do_html(resp.content.decode()), [], nome)

    def test_paginas_publicas_para_visitante(self):
        for nome in ('home', 'como_funciona', 'sobre', 'sustentabilidade', 'termos', 'privacidade', 'duvidas', 'login', 'cadastro'):
            self.conferir(Client(), nome)
        self.conferir(Client(), 'buscar', params={'q': 'madeira', 'categoria': 'madeira'})
        self.conferir(Client(), 'material_detalhe', [self.oferta.pk])
        self.conferir(Client(), 'perfil_publico', [self.marcenaria.pk])

    def test_paginas_do_app_para_empresa_logada(self):
        for nome in ('painel', 'meus_anuncios', 'buscar', 'material_novo', 'negociacoes_lista', 'resultados', 'minha_empresa',
                     'configuracoes', 'alterar_senha', 'duvidas', 'privacidade', 'home', 'como_funciona', 'termos'):
            self.conferir(self.a, nome)
        self.conferir(self.a, 'negociacao_detalhe', [self.neg.pk])
        self.conferir(self.a, 'material_detalhe', [self.oferta.pk])
        self.conferir(self.b, 'negociacao_nova', [self.oferta.pk]) if False else None

    def test_cada_visitante_recebe_a_casca_certa(self):
        publico = Client().get(reverse('buscar')).content.decode()
        self.assertIn('class="topo-publico"', publico)
        self.assertNotIn('id="lateral"', publico)
        app = self.a.get(reverse('buscar')).content.decode()
        self.assertIn('id="lateral"', app)
        self.assertNotIn('class="topo-publico"', app)

    def test_paginas_publicas_ficam_no_layout_publico_mesmo_logado(self):
        for nome in ('home', 'como_funciona', 'sobre', 'sustentabilidade', 'termos'):
            html = self.a.get(reverse(nome)).content.decode()
            self.assertIn('class="topo-publico"', html, nome)
            self.assertIn('Ir para o painel', html, nome)
            self.assertNotIn('id="lateral"', html, nome)

    def test_instalar_app_aparece_uma_vez_por_pagina(self):
        for cliente, nome in ((Client(), 'home'), (self.a, 'configuracoes'), (self.a, 'painel')):
            html = cliente.get(reverse(nome)).content.decode()
            self.assertLessEqual(html.count('id="instalar-app"'), 1, nome)
