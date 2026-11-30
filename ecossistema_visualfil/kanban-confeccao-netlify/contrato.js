/*
 * Contrato único do ecossistema Visualfil — espelho de contrato.py.
 * Funciona no navegador (window.VFContrato) e no Node (module.exports).
 */
(function (raiz) {
  "use strict";

  var VERSAO_CONTRATO = "1.0.0";
  var STATUS = ["Pendente", "Em andamento", "Pronto", "Entregue"];

  function semAcento(valor) {
    return String(valor == null ? "" : valor)
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function codigoConfeccao(nome) {
    var texto = semAcento(nome).toUpperCase().replace(/[^A-Z0-9]+/g, " ").replace(/\s+/g, " ").trim();
    return texto ? texto.replace(/ /g, "-").substring(0, 60) : "SEM-CONFECCAO";
  }

  function texto(valor) {
    if (valor == null) return "";
    var s = String(valor).trim();
    return ["nan", "nat", "none", "undefined"].indexOf(s.toLowerCase()) >= 0 ? "" : s;
  }

  function numero(valor) {
    if (valor == null || typeof valor === "boolean") return 0;
    if (typeof valor === "number") return isFinite(valor) ? valor : 0;
    var s = texto(valor).replace(/R\$/g, "").replace(/ /g, "");
    if (s.indexOf(",") >= 0 && s.indexOf(".") >= 0) s = s.replace(/\./g, "").replace(",", ".");
    else if (s.indexOf(",") >= 0) s = s.replace(",", ".");
    var n = Number(s);
    return isFinite(n) ? n : 0;
  }

  function dataIso(valor) {
    var s = texto(valor);
    if (!s) return "";
    var m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
    if (m) return m[1] + "-" + ("0" + m[2]).slice(-2) + "-" + ("0" + m[3]).slice(-2);
    m = s.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})/);
    if (m) {
      var ano = m[3].length === 2 ? "20" + m[3] : m[3];
      return ano + "-" + ("0" + m[2]).slice(-2) + "-" + ("0" + m[1]).slice(-2);
    }
    return "";
  }

  function primeiro(registro, nomes, padrao) {
    for (var i = 0; i < nomes.length; i++) {
      if (registro && registro[nomes[i]] != null && texto(registro[nomes[i]])) return registro[nomes[i]];
    }
    return padrao === undefined ? "" : padrao;
  }

  function normalizarStatus(valor) {
    var s = semAcento(texto(valor)).trim().toLowerCase();
    var mapa = {
      "a produzir": "Pendente", "produzir": "Pendente", "pendente": "Pendente",
      "em producao": "Em andamento", "em andamento": "Em andamento",
      "pronto": "Pronto", "entregue": "Entregue"
    };
    return mapa[s] || "Pendente";
  }

  function normalizarPrioridade(valor) {
    var s = semAcento(texto(valor)).trim().toLowerCase();
    var mapa = { atrasado: "Atrasado", alta: "Alta", media: "Média", média: "Média", urgente: "Alta" };
    return mapa[s] || "Baixa";
  }

  function chaveCartao(pedido, codigo, produto, indice) {
    var partes = [texto(pedido), texto(codigo), texto(produto)].filter(Boolean);
    var chave = partes.join("|");
    return (chave || ("sem-id-" + (indice || 0))).substring(0, 180);
  }

  var CAMPOS = {
    chave: 1, pedido: 1, cod_confec: 1, confeccao: 1, produto: 1, qtd: 1,
    saldo: 1, dt_entrega: 1, prioridade: 1, status: 1, marca: 1, qe: 1,
    atualizado_em: 1, extras: 1
  };

  function cartaoDeRegistro(registro, indice) {
    var pedido = texto(primeiro(registro, ["pedido", "Pedido", "Compra", "compra"]));
    var codigo = texto(primeiro(registro, ["cod_confec", "Cód Confec", "Cod Confec", "codigo", "Código"]));
    var confeccao = texto(primeiro(registro, ["confeccao", "Confecção", "Confeccao", "fornecedor"])) || "Sem Confecção";
    var produto = texto(primeiro(registro, ["produto", "Confeccionado", "item", "Item"]));
    var extras = {};
    Object.keys(registro || {}).forEach(function (k) {
      if (!CAMPOS[k] && k.indexOf("_") !== 0) extras[k] = registro[k];
    });
    return {
      chave: texto(registro.chave) || chaveCartao(pedido, codigo, produto, indice || 0),
      pedido: pedido,
      cod_confec: codigo || codigoConfeccao(confeccao),
      confeccao: confeccao,
      produto: produto,
      qtd: numero(primeiro(registro, ["qtd", "Qtd", "quantidade"])),
      saldo: numero(primeiro(registro, ["saldo", "Saldo", "saldo2", "Saldo 2"])),
      dt_entrega: dataIso(primeiro(registro, ["dt_entrega", "Dt Entrega", "Data Entrega"])),
      prioridade: normalizarPrioridade(primeiro(registro, ["prioridade", "Prioridade"], "Baixa")),
      status: normalizarStatus(primeiro(registro, ["status", "Status"], "Pendente")),
      marca: texto(primeiro(registro, ["marca", "Marca"])),
      qe: numero(primeiro(registro, ["qe", "Q.E", "QE", "Quantidade Emergencial"])),
      atualizado_em: texto(registro.atualizado_em),
      extras: extras
    };
  }

  function normalizarPayload(payload) {
    payload = payload && typeof payload === "object" ? payload : {};
    var dados = payload.dados && typeof payload.dados === "object" ? payload.dados : payload;
    var brutos = dados.cards || dados.pedidos || dados.kanban || [];
    if (brutos && !Array.isArray(brutos)) brutos = Object.keys(brutos).map(function (k) { return brutos[k]; });
    var cards = (brutos || []).filter(function (r) { return r && typeof r === "object"; })
      .map(function (r, i) { return cartaoDeRegistro(r, i); });
    return {
      contrato: VERSAO_CONTRATO,
      demanda_id: texto(payload.demanda_id || dados.demanda_id),
      atualizado_em: texto(payload.atualizado_em || dados.atualizado_em),
      origem: texto(payload.origem || dados.origem || "visualfil-cloud"),
      cards: cards,
      confeccoes: cards.map(function (c) { return c.confeccao; })
        .filter(function (v, i, a) { return a.indexOf(v) === i; }).sort()
    };
  }

  function decisaoPublicacao(publicacao, confeccao, token) {
    var pub = publicacao && typeof publicacao === "object" ? publicacao : {};
    var bruto = pub.ativa === undefined ? pub.ativo : pub.ativa;
    var ativa = bruto === undefined ? true : ["nao", "n", "false", "0", ""].indexOf(String(bruto).trim().toLowerCase()) < 0;
    if (!ativa) return { exibir: false, motivo: "publicacao-inativa" };
    var modo = String(pub.modo || "todas").trim().toLowerCase();
    if (modo === "nenhuma") return { exibir: false, motivo: "modo-nenhuma" };
    if (modo === "todas") return { exibir: true, motivo: "modo-todas" };
    var alvos = pub.confeccoes || [];
    if (typeof alvos === "string") alvos = alvos.split(",").map(function (a) { return a.trim(); }).filter(Boolean);
    var codigos = alvos.map(codigoConfeccao);
    if (codigos.indexOf(codigoConfeccao(confeccao)) >= 0) return { exibir: true, motivo: "selecionada" };
    if (token && texto(pub.token) === texto(token)) return { exibir: true, motivo: "token-autorizado" };
    return { exibir: false, motivo: "fora-da-selecao" };
  }

  function eventoStatus(chave, status, extra) {
    var c = texto(chave);
    if (!c) throw new Error("Evento sem chave do cartão.");
    var ev = {
      tipo: "status",
      chave: c,
      status: normalizarStatus(status),
      atualizado_em: texto((extra || {}).atualizado_em) || new Date().toISOString()
    };
    Object.keys(extra || {}).forEach(function (k) {
      if (k !== "atualizado_em" && extra[k] != null && extra[k] !== "") ev[k] = extra[k];
    });
    return ev;
  }

  function mesclarEventos(cards, eventos) {
        var vencedores = {};
    (eventos || []).forEach(function (ev) {
      if (!ev || !texto(ev.chave)) return;
      var anterior = vencedores[ev.chave];
      if (!anterior || texto(ev.atualizado_em) >= texto(anterior.atualizado_em)) vencedores[ev.chave] = ev;
    });
    return (cards || []).map(function (cartao) {
      var copia = Object.assign({}, cartao);
      var ev = vencedores[texto(copia.chave)];
      if (ev && texto(ev.status)) {
        copia.status = normalizarStatus(ev.status);
        copia.atualizado_em = texto(ev.atualizado_em) || copia.atualizado_em || "";
      }
      return copia;
    });
  }

  function kpis(cards) {
    var c = cards || [];
    return {
      total: c.length,
      confeccoes: c.map(function (x) { return x.confeccao; })
        .filter(function (v, i, a) { return a.indexOf(v) === i; }).length,
      pendente: c.filter(function (x) { return x.status === "Pendente"; }).length,
      em_andamento: c.filter(function (x) { return x.status === "Em andamento"; }).length,
      pronto: c.filter(function (x) { return x.status === "Pronto"; }).length,
      entregue: c.filter(function (x) { return x.status === "Entregue"; }).length,
      saldo: Math.round(c.reduce(function (s, x) { return s + numero(x.saldo); }, 0) * 100) / 100,
      qe: Math.round(c.reduce(function (s, x) { return s + numero(x.qe); }, 0) * 100) / 100,
      atrasados: c.filter(function (x) { return x.prioridade === "Atrasado"; }).length
    };
  }

  var api = {
    VERSAO_CONTRATO: VERSAO_CONTRATO,
    STATUS: STATUS,
    semAcento: semAcento,
    codigoConfeccao: codigoConfeccao,
    texto: texto,
    numero: numero,
    dataIso: dataIso,
    primeiro: primeiro,
    normalizarStatus: normalizarStatus,
    normalizarPrioridade: normalizarPrioridade,
    chaveCartao: chaveCartao,
    cartaoDeRegistro: cartaoDeRegistro,
    normalizarPayload: normalizarPayload,
    decisaoPublicacao: decisaoPublicacao,
    eventoStatus: eventoStatus,
    mesclarEventos: mesclarEventos,
    kpis: kpis
  };

  raiz.VFContrato = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
