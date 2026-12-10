/* Melhorias opcionais. O site funciona sem este arquivo; ele só acrescenta:
     1. o botão "Copia a oferta" (área de transferência);
     2. o leitor de código de barras pela câmera do celular.
   A câmera só funciona em endereço seguro (https ou localhost). */
(function () {
  "use strict";

  /* ---------- 1. Copiar ---------- */
  var botaoCopiar = document.getElementById("copia");
  var texto = document.getElementById("copiaTexto");
  var aviso = document.getElementById("aviso");

  function avisa(msg) {
    if (!aviso) return;
    aviso.textContent = msg;
    aviso.classList.add("on");
    setTimeout(function () { aviso.classList.remove("on"); }, 2500);
  }

  if (botaoCopiar && texto) {
    botaoCopiar.hidden = false;
    botaoCopiar.addEventListener("click", function () {
      function selecionar() {
        texto.focus();
        texto.select();
        avisa("Selecionei o texto. Copia com o menu do celular.");
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(texto.value).then(
          function () { avisa("Copiado. É só colar no grupo."); },
          selecionar
        );
      } else {
        selecionar();
      }
    });
  }

  /* ---------- 2. Câmera ---------- */
  var botoesCamera = document.querySelectorAll(".btn-camera");
  if (!botoesCamera.length || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
  botoesCamera.forEach(function (b) { b.hidden = false; });

  var leitor, video, fluxo, parar = false, cartaoAtual = null;

  function montaLeitor() {
    leitor = document.createElement("div");
    leitor.id = "leitor";
    leitor.hidden = true;
    leitor.innerHTML =
      '<video playsinline muted></video>' +
      '<p>Aponta a câmera para o código de barras.</p>' +
      '<button type="button" class="btn sec">Fecha</button>';
    document.body.appendChild(leitor);
    video = leitor.querySelector("video");
    leitor.querySelector("button").addEventListener("click", fecha);
  }

  function fecha() {
    parar = true;
    if (fluxo) { fluxo.getTracks().forEach(function (t) { t.stop(); }); fluxo = null; }
    if (leitor) leitor.hidden = true;
  }

  function achou(codigo) {
    var campo = document.getElementById("gtin_" + cartaoAtual);
    fecha();
    if (!campo) return;
    campo.value = codigo;
    // aperta o botão "Busca" desse cartão, que manda o formulário para o Python
    var busca = document.querySelector('button[value="buscar:' + cartaoAtual + '"]');
    if (busca) busca.click();
  }

  async function abre(i) {
    if (!leitor) montaLeitor();
    cartaoAtual = i;
    parar = false;
    try {
      fluxo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    } catch (e) {
      alert("Não consegui abrir a câmera. Digita o código de barras no campo.");
      return;
    }
    video.srcObject = fluxo;
    leitor.hidden = false;
    await video.play();

    if ("BarcodeDetector" in window) {                       // Chrome no Android
      var detector = new BarcodeDetector({ formats: ["ean_13", "ean_8", "upc_a", "upc_e"] });
      (async function ciclo() {
        while (!parar) {
          try {
            var lidos = await detector.detect(video);
            if (lidos.length) return achou(lidos[0].rawValue);
          } catch (e) { /* tenta de novo */ }
          await new Promise(function (r) { setTimeout(r, 250); });
        }
      })();
    } else {                                                 // Safari/iPhone: biblioteca ZXing
      carregaZXing().then(function () {
        var leitorZ = new ZXing.BrowserMultiFormatReader();
        leitorZ.decodeFromVideoElement(video, function (resultado) {
          if (resultado && !parar) { leitorZ.reset(); achou(resultado.getText()); }
        });
      });
    }
  }

  function carregaZXing() {
    return new Promise(function (resolve, reject) {
      if (window.ZXing) return resolve();
      var s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/@zxing/library@0.21.3/umd/index.min.js";
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
  }

  botoesCamera.forEach(function (b) {
    b.addEventListener("click", function () { abre(b.dataset.i); });
  });
})();
