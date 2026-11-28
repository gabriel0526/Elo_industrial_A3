// Assistente de dúvidas: manda a pergunta ao servidor e mostra a resposta como TEXTO (nunca como HTML).
(function () {
  const caixa = document.getElementById('assistente');
  if (!caixa) return;
  const pergunta = document.getElementById('pergunta');
  const botao = document.getElementById('perguntar');
  const status = document.getElementById('assistente-status');
  const resposta = document.getElementById('resposta');

  function csrf() {
    const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  async function perguntar() {
    const texto = pergunta.value.trim();
    if (texto.length < 5) { status.textContent = 'Escreva a sua dúvida com algumas palavras.'; status.className = 'erro'; return; }
    botao.disabled = true;
    status.className = '';
    status.textContent = 'Pensando...';
    resposta.hidden = true;
    try {
      const resp = await fetch(caixa.dataset.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
        body: JSON.stringify({ pergunta: texto }),
      });
      let dados = {};
      try { dados = await resp.json(); } catch (e) { /* resposta que não é JSON */ }
      if (!resp.ok) throw new Error(dados.erro || 'Não foi possível responder agora.');
      resposta.textContent = dados.resposta;
      resposta.hidden = false;
      status.textContent = '';
    } catch (e) {
      status.textContent = e.message;
      status.className = 'erro';
    } finally {
      botao.disabled = false;
    }
  }

  botao.addEventListener('click', perguntar);
  pergunta.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) perguntar(); });
})();
