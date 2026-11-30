// Menu no celular: o menu lateral do app e o menu do topo do site público abrem e fecham por aqui.
(function () {
  const corpo = document.body;

  function alvoDe(botao) { return document.getElementById(botao.dataset.menu); }

  function definir(id, aberto) {
    const alvo = document.getElementById(id);
    if (!alvo) return;
    alvo.classList.toggle('aberto', aberto);
    corpo.classList.toggle('menu-aberto', aberto && id === 'lateral');
    const fundo = document.querySelector('.lateral-fundo');
    if (fundo && id === 'lateral') fundo.hidden = !aberto;
    document.querySelectorAll('[data-menu="' + id + '"][aria-expanded]').forEach((b) => b.setAttribute('aria-expanded', String(aberto)));
    if (aberto) { const primeiro = alvo.querySelector('a, button'); if (primeiro && id === 'lateral') primeiro.focus(); }
  }

  document.addEventListener('click', (e) => {
    const botao = e.target.closest('[data-menu]');
    if (botao) {
      const alvo = alvoDe(botao);
      if (alvo) definir(botao.dataset.menu, !alvo.classList.contains('aberto'));
    }
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { definir('lateral', false); definir('menu-publico', false); }
  });
  // trocar de página fecha o menu
  window.addEventListener('pageshow', () => { definir('lateral', false); definir('menu-publico', false); });

  // Filtros da busca: "Filtros" mostra/esconde o painel. Sem JavaScript o painel fica visível.
  const alternar = document.querySelector('[data-alternar]');
  if (alternar) {
    const painel = document.getElementById(alternar.dataset.alternar);
    const ativo = painel.dataset.ativo === '1';
    painel.hidden = !ativo;
    alternar.setAttribute('aria-expanded', String(ativo));
    alternar.addEventListener('click', () => {
      painel.hidden = !painel.hidden;
      alternar.setAttribute('aria-expanded', String(!painel.hidden));
    });
  }
})();
