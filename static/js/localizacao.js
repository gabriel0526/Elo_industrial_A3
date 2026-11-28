// Endereço: preenche pelo CEP (ViaCEP) e captura a localização do aparelho (GPS), se a pessoa permitir.
(function () {
  const bloco = document.querySelector('[data-localizacao]');
  if (!bloco) return;
  const $ = (id) => document.getElementById(id);

  // ---------- CEP ----------
  const cep = $('id_cep');
  const statusCep = $('cep-status');
  let ultimoCep = '';

  async function consultarCep() {
    const digitos = cep.value.replace(/\D/g, '');
    if (digitos.length > 5) cep.value = digitos.slice(0, 5) + '-' + digitos.slice(5, 8);
    if (digitos.length !== 8 || digitos === ultimoCep) return;
    ultimoCep = digitos;
    statusCep.textContent = 'Buscando o endereço...';
    try {
      const resp = await fetch('https://viacep.com.br/ws/' + digitos + '/json/');
      const dados = await resp.json();
      if (dados.erro) { statusCep.textContent = 'CEP não encontrado. Preencha o endereço à mão.'; return; }
      const preencher = (id, valor) => { const c = $(id); if (c && valor) c.value = valor; };
      preencher('id_logradouro', dados.logradouro);
      preencher('id_bairro', dados.bairro);
      preencher('id_cidade', dados.localidade);
      preencher('id_estado', dados.uf);
      statusCep.textContent = 'Endereço preenchido. Confira e complete o número.';
      if (!$('id_numero').value) $('id_numero').focus();
    } catch (e) {
      statusCep.textContent = 'Não consegui consultar o CEP agora. Preencha o endereço à mão.';
    }
  }
  cep.addEventListener('input', consultarCep);
  cep.addEventListener('blur', consultarCep);

  // ---------- GPS ----------
  const botao = $('usar-gps');
  const remover = $('remover-gps');
  const status = $('gps-status');
  const lat = $('id_latitude');
  const lng = $('id_longitude');

  function mostrarEstado() {
    const tem = lat.value && lng.value;
    remover.hidden = !tem;
    status.textContent = tem ? 'Localização do aparelho salva.' : '';
  }
  mostrarEstado();

  botao.addEventListener('click', () => {
    if (!('geolocation' in navigator)) { status.textContent = 'Este navegador não consegue informar a localização.'; return; }
    status.textContent = 'Pedindo a localização...';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        lat.value = pos.coords.latitude.toFixed(6);
        lng.value = pos.coords.longitude.toFixed(6);
        mostrarEstado();
        status.textContent = 'Localização capturada (precisão de cerca de ' + Math.round(pos.coords.accuracy) + ' m).';
      },
      (erro) => {
        status.textContent = erro.code === 1
          ? 'A permissão foi negada. Tudo bem: usamos a sua cidade.'
          : 'Não consegui obter a localização agora. Usamos a sua cidade.';
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
    );
  });

  remover.addEventListener('click', () => { lat.value = ''; lng.value = ''; mostrarEstado(); });
})();
