// Recebe a credencial do botão "Entrar com o Google" e entrega ao servidor, que confere se é de verdade.
window.eloGoogle = async function (resposta) {
  const caixa = document.querySelector('.google-entrar');
  const erro = document.getElementById('google-erro');
  const csrf = document.querySelector('input[name=csrfmiddlewaretoken]');
  erro.hidden = true;
  try {
    const resp = await fetch(caixa.dataset.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf ? csrf.value : '' },
      body: JSON.stringify({ credential: resposta.credential }),
    });
    let dados = {};
    try { dados = await resp.json(); } catch (e) { /* resposta que não é JSON */ }
    if (!resp.ok) throw new Error(dados.erro || 'Não foi possível entrar com o Google agora.');
    window.location.href = dados.proximo;
  } catch (e) {
    erro.textContent = e.message;
    erro.hidden = false;
  }
};
