// "Usar minha localização" na busca: pega a posição do aparelho e refaz a busca ordenada pelos mais próximos.
(function () {
  const botao = document.getElementById('buscar-gps');
  const form = document.getElementById('form-busca');
  if (!botao || !form) return;
  const status = document.getElementById('buscar-gps-status');

  botao.addEventListener('click', () => {
    if (!('geolocation' in navigator)) { status.textContent = 'Este navegador não consegue informar a localização.'; return; }
    status.textContent = 'Pedindo a localização...';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        form.elements.lat.value = pos.coords.latitude.toFixed(5);
        form.elements.lng.value = pos.coords.longitude.toFixed(5);
        form.elements.ordem.value = 'proximos';
        form.submit();
      },
      (erro) => {
        status.textContent = erro.code === 1
          ? 'A permissão foi negada. Você ainda pode filtrar por cidade e estado.'
          : 'Não consegui obter a localização agora.';
      },
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 }
    );
  });
})();
