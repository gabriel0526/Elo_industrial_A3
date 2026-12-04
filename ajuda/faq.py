"""Perguntas frequentes. Uma única lista alimenta a página de dúvidas E a base de conhecimento da IA,
então o que a IA responde nunca fica diferente do que está escrito na página.

Regra: só descrever o que o sistema realmente faz.
"""

SECOES = [
    ('Primeiros passos', [
        ('Como crio a conta da minha empresa?',
         'Clique em "Criar conta", informe o nome da empresa, o que ela faz na plataforma, o endereço (ao digitar o CEP, '
         'o resto é preenchido), e-mail e senha, e aceite a Política de Privacidade. Se preferir, use "Entrar com o '
         'Google" (quando estiver disponível): na primeira vez você completa os dados da empresa.'),
        ('Posso entrar com a minha conta do Google?',
         'Sim, quando o botão "Entrar com o Google" aparece na tela de entrada. Na primeira vez, você completa os dados '
         'da empresa e aceita a Política. Se já existe uma conta criada com esse e-mail e senha, é preciso entrar com a senha.'),
        ('Como altero a minha senha?',
         'Entre na conta e abra "Configurações" no menu, depois "Alterar senha". Informe a senha atual e a nova. Contas que entram pelo Google não têm senha da plataforma.'),
        ('Esqueci a minha senha. E agora?',
         'Ainda não existe recuperação automática de senha por e-mail. Se você criou a conta pelo Google, entre pelo Google. '
         'Nos outros casos, ligue para o contato informado nesta página.'),
        ('Como instalo o Elo Industrial no celular?',
         'No Android, use o botão "Instalar o app" no rodapé do site ou o menu do navegador (Instalar app). No iPhone, '
         'abra no Safari, toque em Compartilhar e escolha "Adicionar à Tela de Início". O app precisa de internet para funcionar.'),
    ]),
    ('Materiais', [
        ('Como posto um material?',
         'Depois de entrar, clique em "Criar anúncio" (no menu lateral ou na Visão geral). Escolha se é uma oferta (você tem o material) '
         'ou uma procura (você precisa dele), a categoria, o título, a quantidade, a unidade e a frequência. Diga se é venda, '
         'doação ou a combinar, informe o preço se for venda, e, se quiser, descrição e foto. Se a IA estiver ativa, '
         'a caixa "Descreva com suas palavras" preenche o formulário para você conferir.'),
        ('Posso editar, desativar ou excluir um anúncio?',
         'Sim, pelo painel. Editar muda os dados. Desmarcar "Anúncio ativo" tira o anúncio da busca sem apagar. Excluir só é '
         'possível se o anúncio nunca teve negociação.'),
        ('Como encontro materiais perto de mim?',
         'Em "Explorar materiais" use os chips de categoria e os filtros. A faixa "Perto de" mostra de onde as distâncias são medidas: do endereço da '
         'sua empresa (se você estiver logado) ou de onde você está agora, se clicar em "Usar minha localização". Depois escolha "Mais próximos" na ordenação.'),
        ('Como a distância é calculada? O que significa o "~"?',
         'A distância é em linha reta, não por estrada. Se a empresa tem o ponto exato guardado (pelo botão "Usar o local onde estou agora", em Minha empresa), '
         'a conta usa esse ponto. Sem ele, usa o centro da cidade, e então a distância aparece com "~", porque é aproximada. Duas empresas na mesma cidade, sem '
         'ponto exato, aparecem como "na sua cidade". "Usar minha localização" na busca vale só para aquela busca e não é salvo; o botão de Minha empresa guarda o ponto da empresa quando você salva.'),
        ('O que são as "combinações"?',
         'Para cada anúncio, o sistema sugere anúncios compatíveis da outra ponta (oferta com procura) e dá uma nota de 0 a 100 '
         'considerando distância, volume, modalidade e frequência. Cada combinação mostra os motivos da nota.'),
    ]),
    ('Negociação', [
        ('Como faço uma proposta?',
         'Abra o anúncio e clique em "Fazer proposta". Informe quantidade, preço (se for venda), modalidade e quem faz a logística '
         '(retirada pela empresa que recebe ou entrega pela que fornece). Você pode mandar uma mensagem junto.'),
        ('O que é o preço por kg ou por tonelada? E como o total é calculado?',
         'O preço que você digita é o valor de 1 unidade (1 kg, 1 tonelada, 1 m³ ou 1 unidade), nunca o total. O sistema multiplica pela quantidade '
         'e mostra o total na hora, antes de você enviar. Exemplo: 100 kg a R$ 0,45 por kg dá R$ 45,00. Para comparar, a tela também mostra o preço '
         'na outra unidade: R$ 0,45 por kg equivale a R$ 450,00 por tonelada (1 tonelada tem 1.000 kg). Em doação não há valor.'),
        ('Como funciona a negociação?',
         'A outra empresa pode aceitar, fazer uma contraproposta ou recusar. Cada contraproposta volta para quem precisa responder. '
         'A conversa fica na própria tela da negociação e se atualiza sozinha em poucos segundos.'),
        ('Como confirmo a entrega e recebo o recibo?',
         'Depois que os termos são aceitos, as duas empresas combinam a entrega pela conversa e cada uma confirma na tela. '
         'Quando as duas confirmam, o recibo digital é emitido com um código no formato EI-ano-número e uma cópia é enviada por e-mail para as '
         'duas empresas (quando o envio de e-mail está configurado no servidor). Na página do recibo também dá para pedir o envio para o seu e-mail de novo.'),
        ('Como excluo o histórico de negociações?',
         'Em "Negociações", na seção "Encerradas" (ou na aba Concluídas e Canceladas), use "Excluir" em uma negociação ou "Limpar histórico" para todas. Só dá para excluir negociações já encerradas ou '
         'concluídas. A exclusão vale só para a sua empresa: a outra continua com a cópia dela. A negociação também sai dos seus Resultados e do CSV, e o recibo deixa de abrir '
         'para você, então guarde o recibo antes, se precisar. Quando as duas empresas excluem, a conversa é apagada em definitivo. Não dá para desfazer.'),
        ('Onde vejo meus resultados?',
         'No menu "Resultados": negociações concluídas, material entregue e recebido, receita, gasto e doações, por categoria e por mês. '
         'Dá para baixar o histórico em CSV. A estimativa de economia só aparece se você informar quanto pagava para descartar uma tonelada.'),
        ('O que a IA faz na plataforma?',
         'Ela preenche o formulário de anúncio a partir de uma frase, sugere rascunhos de mensagem na negociação e responde dúvidas '
         'nesta página. Ela só sugere: nada é salvo nem enviado sem você revisar.'),
    ]),
    ('Localização, conta e privacidade', [
        ('Outras empresas veem o meu endereço?',
         'Antes de uma negociação ser aceita, só aparecem o bairro e a cidade. O endereço completo é mostrado à outra empresa '
         'somente depois que os termos são aceitos, no local de retirada ou entrega combinado. O telefone cadastrado não é exibido a outras empresas.'),
        ('Como mudo o meu endereço ou a minha localização?',
         'No menu, abra "Minha empresa". Lá você altera o nome, o CNPJ, o setor, o site, o endereço e o telefone, envia o logotipo e pode usar ou remover a localização do aparelho (GPS).'),
        ('Como mudo o tema para claro ou escuro?',
         'No menu, abra "Configurações" e, na área "Aparência", escolha Automático, Claro ou Escuro. A escolha fica salva neste navegador.'),
        ('Como exerço os meus direitos da LGPD (acesso, correção, exclusão)?',
         'Leia a Política de Privacidade e fale com o contato informado nela. Nome, endereço e telefone você mesmo corrige em "Minha empresa". '
         'Pedidos de acesso, exclusão ou portabilidade são feitos pelo contato.'),
    ]),
]


def base_de_conhecimento():
    """Texto corrido com todas as perguntas e respostas, para a IA usar como fonte."""
    return '\n\n'.join(f'P: {p}\nR: {r}' for _, itens in SECOES for p, r in itens)
