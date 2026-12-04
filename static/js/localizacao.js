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

  const tinhaSalvo = Boolean(lat.value && lng.value);   // já havia um ponto guardado ao abrir a página?

  function mostrarEstado(mensagem) {
    const tem = lat.value && lng.value;
    remover.hidden = !tem;
    if (mensagem) status.textContent = mensagem;
    else status.textContent = tem ? 'Ponto exato da empresa guardado.' : '';
  }
  mostrarEstado();

  botao.addEventListener('click', () => {
    if (!('geolocation' in navigator)) { status.textContent = 'Este navegador não consegue informar a localização.'; return; }
    status.textContent = 'Pedindo a localização...';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        lat.value = pos.coords.latitude.toFixed(6);
        lng.value = pos.coords.longitude.toFixed(6);
        mostrarEstado('Ponto capturado (precisão de cerca de ' + Math.round(pos.coords.accuracy) +
          ' m). Ele só é guardado quando você salvar o formulário.');
      },
      (erro) => {
        status.textContent = erro.code === 1
          ? 'A permissão foi negada. Tudo bem: usamos o centro da sua cidade.'
          : 'Não consegui obter a localização agora. Usamos o centro da sua cidade.';
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
    );
  });

  remover.addEventListener('click', () => {
    lat.value = ''; lng.value = '';
    mostrarEstado(tinhaSalvo
      ? 'Ponto removido. Depois de salvar, as distâncias voltam a usar o centro da cidade.'
      : 'Ponto removido.');
  });
})();
