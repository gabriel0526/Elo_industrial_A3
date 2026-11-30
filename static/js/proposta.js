// Calcula o total ao vivo enquanto a pessoa digita, para ficar claro o que é "preço de 1 kg" e o que é o total.
// As contas usam números inteiros (centavos), no mesmo arredondamento do servidor (metade sobe).
(function () {
  const caixa = document.getElementById('calculo-neg');
  if (!caixa) return;
  const qtd = document.getElementById('id_quantidade');
  const preco = document.getElementById('id_preco');
  const modalidade = document.getElementById('id_modalidade');
  const linha = document.getElementById('calculo-linha');
  const equiv = document.getElementById('calculo-equiv');
  const unidade = caixa.dataset.unidade;
  const nome = caixa.dataset.nome;
  const plural = caixa.dataset.plural;

  const reais = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
  const reaisCurto = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', minimumFractionDigits: 2, maximumFractionDigits: 4 });
  const numero = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 2 });

  // "1.250,50", "0,45" ou "0.45" -> centavos (BigInt). Devolve null se não for um número com até 2 casas.
  function emCentavos(texto) {
    let t = String(texto).replace(/\s/g, '');
    if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
    if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
    const [inteiro, decimais = ''] = t.split('.');
    return BigInt(inteiro) * 100n + BigInt(decimais.padEnd(2, '0'));
  }

  function quantidadeTexto(centavos) {
    const n = Number(centavos) / 100;
    return numero.format(n) + ' ' + (n === 1 ? nome : plural);
  }

  function atualizar() {
    const doacao = modalidade.value === 'doacao';
    const campoPreco = preco.closest('.campo');
    if (campoPreco) campoPreco.hidden = doacao;
    equiv.textContent = '';

    const q = emCentavos(qtd.value);
    if (q === null || q <= 0n) {
      linha.textContent = qtd.value.trim() === ''
        ? 'Informe a quantidade para ver o resumo.'
        : 'Use uma quantidade maior que zero, com no máximo 2 casas decimais.';
      return;
    }
    if (doacao) {
      linha.textContent = quantidadeTexto(q) + ': doação, sem valor a pagar.';
      return;
    }
    const p = emCentavos(preco.value);
    if (p === null || p <= 0n) {
      linha.textContent = preco.value.trim() === ''
        ? 'Informe o preço de 1 ' + nome + ' (em reais) para ver o total.'
        : 'O preço aceita no máximo 2 casas decimais. Exemplo: 0,45.';
      return;
    }
    const totalCentavos = (q * p + 50n) / 100n;   // metade sobe, como no servidor
    if (totalCentavos > 999999999999n) {
      linha.textContent = 'O total passa do limite de R$ 9.999.999.999,99. Reduza a quantidade ou o preço.';
      return;
    }
    linha.textContent = quantidadeTexto(q) + ' × ' + reais.format(Number(p) / 100) + ' por ' + nome +
      ' = ' + reais.format(Number(totalCentavos) / 100);
    if (unidade === 'kg') equiv.textContent = 'Equivale a ' + reais.format(Number(p) * 1000 / 100) + ' por tonelada.';
    if (unidade === 't') equiv.textContent = 'Equivale a ' + reaisCurto.format(Number(p) / 100 / 1000) + ' por kg.';
  }

  [qtd, preco].forEach((c) => c.addEventListener('input', atualizar));
  modalidade.addEventListener('change', atualizar);
  atualizar();
})();
