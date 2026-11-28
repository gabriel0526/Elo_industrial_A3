// Tema claro/escuro: a escolha fica salva neste navegador (o começo da página já aplica antes de desenhar).
(function () {
  const CHAVE = 'elo-tema';
  const raiz = document.documentElement;
  const meta = document.querySelector('meta[name="theme-color"]');

  function lerEscolha() {
    try { return localStorage.getItem(CHAVE) || 'auto'; } catch (e) { return 'auto'; }
  }
  function escuroAgora(escolha) {
    return escolha === 'escuro' || (escolha === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  }
  function aplicar(escolha) {
    if (escolha === 'claro' || escolha === 'escuro') raiz.setAttribute('data-tema', escolha);
    else raiz.removeAttribute('data-tema');
    if (meta) meta.setAttribute('content', escuroAgora(escolha) ? '#12171a' : '#2d5c44');
  }

  aplicar(lerEscolha());

  document.querySelectorAll('input[name="tema"]').forEach((opcao) => {
    opcao.checked = opcao.value === lerEscolha();
    opcao.addEventListener('change', () => {
      try { localStorage.setItem(CHAVE, opcao.value); } catch (e) { /* navegador sem armazenamento: vale só agora */ }
      aplicar(opcao.value);
    });
  });
})();
