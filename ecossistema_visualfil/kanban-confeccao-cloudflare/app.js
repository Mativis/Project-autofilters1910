/* Kanban de Prioridades — leitura do agregado publicado pelo Visualfil Cloud. */
(function () {
  "use strict";
  var C = window.VFContrato;
  var CFG = { apiUrl: "/api/visualfil", autoRefreshMs: 120000 };
  var state = {
    token: "", pub: null, cards: [], modo: "online", demandaId: "",
    atualizado_em: "", filtros: { busca: "", confeccao: "", prioridade: "", status: "" }, aba: "quadro"
  };
  var COLUNAS = [
    { key: "Pendente", rotulo: "A produzir" },
    { key: "Em andamento", rotulo: "Em produção" },
    { key: "Pronto", rotulo: "Pronto" },
    { key: "Entregue", rotulo: "Entregue" }
  ];

  function el(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
  }); }
  function fmt(n) { return new Intl.NumberFormat("pt-BR").format(Number(n || 0)); }
  function qs(k) { return new URLSearchParams(location.search).get(k) || ""; }

  function tokenAtual() {
    return String(qs("token") || localStorage.getItem("vf_kanban_token") || state.token || "").trim();
  }

  async function buscar(params) {
    var url = CFG.apiUrl + "?" + new URLSearchParams(params).toString();
    var resp = await fetch(url, { cache: "no-store" });
    var txt = await resp.text();
    try { return JSON.parse(txt); } catch (_) {
      var m = txt.match(/^[\w$.,]+\(([\s\S]*)\);?\s*$/);
      if (m) return JSON.parse(m[1]);
      throw new Error("Resposta inválida da API");
    }
  }

  function alerta(tipo, mensagem) {
    var caixa = el("alertas");
    caixa.innerHTML = '<div class="' + tipo + '">' + esc(mensagem) + "</div>";
  }

  function aplicarEventos(cards, eventos) {
    return C.mesclarEventos(cards, eventos || []);
  }

  async function carregar() {
    var token = tokenAtual();
    var pub = null, payload = null, modo = "online", ultimoErro = "", modoMotivo = "";
    try {
      pub = await buscar({ action: "publicacao", token: token });
      if (!pub.ok) throw new Error(pub.erro || "Falha na publicação");
      var ativa = pub.publicacao && pub.publicacao.demanda_id && pub.exibir !== false;
      if (ativa) {
        payload = await buscar({ action: "kanban", demanda_id: pub.publicacao.demanda_id, token: token });
        if (!payload.ok) throw new Error(payload.erro || "Falha no kanban");
      } else if (pub.publicacao) {
        // Publicação bloqueada para este token: mantém online, mas sem cartões.
        payload = { ok: true, demanda_id: pub.publicacao.demanda_id || "",
                    atualizado_em: "", dados: { cards: [] } };
      }
    } catch (err) {
      modo = "demo";
      ultimoErro = String((err && err.message) || err || "erro desconhecido");
      modoMotivo = "Falha na API: " + ultimoErro;
    }

    if (!payload) {
      modo = "demo";
      if (!modoMotivo) modoMotivo = "API indisponível ou sem backend configurado.";
      try {
        var demo = null;
        for (const arquivo of ["dados.json", "dados_demo.json"]) {
          try { demo = await (await fetch(arquivo, { cache: "no-store" })).json(); break; } catch (_) {}
        }
        if (!demo) throw new Error("Sem dados locais");
        if (demo.cards && !demo.agregado) {
          // Arquivo gerado por gerar_dados.py (fallback offline).
          payload = { ok: true, atualizado_em: demo.gerado_em, dados: { cards: demo.cards } };
          pub = { publicacao: { ativa: true, modo: "todas", confeccoes: [], nome_demanda: "Dados locais" }, exibir: true };
        } else {
          payload = demo.agregado;
          pub = { publicacao: demo.publicacao, exibir: true };
        }
        payload.dados.cards = aplicarEventos(payload.dados.cards || [], demo.eventos || []);
        state.demandaId = payload.demanda_id || (demo.publicacao && demo.publicacao.demanda_id) || "";
      } catch (_) {
        payload = { dados: { cards: [] } };
        pub = { publicacao: { ativa: false, modo: "nenhuma", confeccoes: [] }, exibir: false };
      }
    } else {
      state.demandaId = pub.publicacao.demanda_id;
    }

    state.modo = modo;
    state.pub = pub.publicacao || {};
    state.atualizado_em = payload.atualizado_em || payload.dados.atualizado_em || "";
    var normalizado = C.normalizarPayload(payload);
    state.cards = normalizado.cards;

    var confs = state.cards.map(function (c) { return c.confeccao; })
      .filter(function (v, i, a) { return a.indexOf(v) === i; }).sort();
    var sel = el("f-confeccao");
    var anterior = sel.value;
    sel.innerHTML = '<option value="">Todas</option>' + confs.map(function (c) {
      return '<option value="' + esc(c) + '">' + esc(c) + "</option>";
    }).join("");
    if (confs.indexOf(anterior) >= 0) sel.value = anterior;

    var decisao = C.decisaoPublicacao(state.pub, confs[0] || "", token);
    var visivel = state.pub.modo === "todas" || state.pub.modo === undefined || decisao.exibir;
    if (modo === "demo") {
      alerta("erro", "⚠️ DADOS DE EXEMPLO — não são pedidos reais. Motivo: " +
        (modoMotivo || "API indisponível."));
    } else if (!visivel) {
      alerta("aviso", "Sem exibição autorizada: " + (pub.motivo || "fora da seleção") +
        ". Solicite ao analista incluir sua confecção no painel Admin.");
    } else {
      el("alertas").innerHTML = "";
    }

    el("badge-modo").textContent = modo === "demo" ? "● DEMO" : "● ONLINE";
    el("badge-demanda").textContent = state.pub.nome_demanda || state.demandaId || "sem demanda";
    el("rodape").textContent = "Fonte: " + (modo === "demo" ? "dados_demo.json" : "Visualfil Cloud") +
      " · atualizado em " + (state.atualizado_em || "—") + " · " + state.cards.length + " cartões";
    render();
  }

  function filtrados() {
    var f = state.filtros;
    return state.cards.filter(function (c) {
      if (f.busca && String([c.pedido, c.produto, c.cod_confec, c.confeccao, c.marca].join(" "))
        .toLowerCase().indexOf(f.busca.toLowerCase()) < 0) return false;
      if (f.confeccao && c.confeccao !== f.confeccao) return false;
      if (f.prioridade && c.prioridade !== f.prioridade) return false;
      if (f.status && c.status !== f.status) return false;
      return true;
    });
  }

  function renderKpis(cards) {
    var k = C.kpis(cards);
    var itens = [
      ["Pedidos", k.total, "após filtros"], ["Confecções", k.confeccoes, "no filtro"],
      ["A produzir", k.pendente, "Pendente"], ["Em produção", k.em_andamento, "Em andamento"],
      ["Prontos", k.pronto, "Pronto"], ["Entregues", k.entregue, "Entregue"],
      ["Unidades", fmt(k.saldo), "saldo"], ["Q.E.", fmt(k.qe), "emergencial"],
      ["Atrasados", k.atrasados, "ação imediata"]
    ];
    el("kpis").innerHTML = itens.map(function (i) {
      return '<div class="kpi"><div class="label">' + esc(i[0]) + '</div><div class="value">' +
        esc(i[1]) + '</div><div class="foot">' + esc(i[2]) + "</div></div>";
    }).join("");
  }

  function cardHtml(c) {
    var progresso = 0;
    var total = Number(c.saldo || 0);
    if (total > 0) progresso = Math.min(100, Math.round(100 * (Number((c.extras || {}).qtd_pronta || 0) + Number((c.extras || {}).qtd_quebra || 0)) / total));
    return '<div class="card" data-chave="' + esc(c.chave) + '">' +
      '<div class="linha"><span class="pedido">#' + esc(c.pedido) + '</span><span class="pill ' + esc(c.prioridade) + '">' + esc(c.prioridade) + "</span></div>" +
      '<div class="produto">' + esc(c.produto || "—") + "</div>" +
      '<div class="small muted">' + esc(c.confeccao) + "</div>" +
      '<div class="chips"><span class="chip">' + esc(c.cod_confec) + '</span><span class="chip">Saldo ' + fmt(c.saldo) +
      '</span><span class="chip">Q.E. ' + fmt(c.qe) + '</span><span class="chip">' + esc(c.dt_entrega || "sem prazo") + "</span></div>" +
      (progresso > 0 ? '<div style="height:5px;background:#e2e8f0;border-radius:4px;margin-top:8px"><div style="height:5px;width:' +
        progresso + '%;background:#059669;border-radius:4px"></div></div>' : "") +
      (c.status_atualizado_em ? '<div class="small muted" style="margin-top:6px">Status: ' + esc(c.status) +
        " · " + esc(c.status_atualizado_em.slice(0, 16).replace("T", " ")) + "</div>" : "") +
      "</div>";
  }

  function render() {
    var cards = filtrados();
    renderKpis(cards);
    el("board").innerHTML = COLUNAS.map(function (col) {
      var itens = cards.filter(function (c) { return c.status === col.key; });
      return '<div class="coluna"><h3>' + esc(col.rotulo) + ' <span class="muted">' + itens.length +
        "</span></h3>" + (itens.length ? itens.map(cardHtml).join("") : '<p class="small muted">Nenhum pedido.</p>') + "</div>";
    }).join("");
    el("tbody").innerHTML = cards.map(function (c) {
      return "<tr><td>#" + esc(c.pedido) + "</td><td><span class=\"pill " + esc(c.prioridade) + '">' +
        esc(c.prioridade) + "</span></td><td>" + esc(c.confeccao) + "</td><td>" + esc(c.produto) +
        "</td><td>" + fmt(c.saldo) + "</td><td>" + esc(c.dt_entrega) + "</td><td>" + esc(c.status) +
        "</td><td>" + esc((c.status_atualizado_em || state.atualizado_em || "—").slice(0, 16).replace("T", " ")) + "</td></tr>";
    }).join("");
    document.querySelectorAll(".card").forEach(function (node) {
      node.addEventListener("click", function () {
        var cartao = state.cards.find(function (c) { return c.chave === node.dataset.chave; });
        if (cartao) abrirDetalhe(cartao);
      });
    });
  }

  function abrirDetalhe(c) {
    el("modal-titulo").textContent = "#" + c.pedido + " · " + c.produto;
    el("modal-sub").textContent = c.confeccao + " · " + c.cod_confec + " · " + c.status;
    var linhas = [
      ["Pedido", c.pedido], ["Item", c.produto], ["Confecção", c.confeccao],
      ["Código", c.cod_confec], ["Prioridade", c.prioridade], ["Status", c.status],
      ["Quantidade", fmt(c.qtd)], ["Saldo", fmt(c.saldo)], ["Q.E.", fmt(c.qe)],
      ["Entrega", c.dt_entrega], ["Marca", c.marca],
      ["Classificação", (c.extras || {}).classificacao || (c.extras || {}).Classificacao || "—"],
      ["Atualizado em", c.status_atualizado_em || state.atualizado_em || "—"]
    ];
    el("modal-corpo").innerHTML = "<table><tbody>" + linhas.map(function (l) {
      return "<tr><th>" + esc(l[0]) + "</th><td>" + esc(l[1]) + "</td></tr>";
    }).join("") + "</tbody></table>";
    el("modal").classList.add("aberto");
  }

  function exportar() {
    var cards = filtrados();
    var colunas = ["pedido", "prioridade", "confeccao", "cod_confec", "produto", "qtd", "saldo", "qe", "dt_entrega", "status"];
    var csv = colunas.join(";") + "\n" + cards.map(function (c) {
      return colunas.map(function (k) { return String(c[k] == null ? "" : c[k]).replace(/;/g, ","); }).join(";");
    }).join("\n");
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
    a.download = "kanban-prioridades.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function ligarEventos() {
    el("btn-recarregar").onclick = carregar;
    el("btn-token").onclick = function () {
      var t = el("token-input").value.trim();
      if (t) localStorage.setItem("vf_kanban_token", t); else localStorage.removeItem("vf_kanban_token");
      state.token = t;
      carregar();
    };
    el("btn-token-limpar").onclick = function () {
      localStorage.removeItem("vf_kanban_token"); el("token-input").value = ""; state.token = ""; carregar();
    };
    ["busca", "confeccao", "prioridade", "status"].forEach(function (nome) {
      el("f-" + nome).addEventListener("input", function (e) {
        state.filtros[nome] = e.target.value; render();
      });
    });
    el("btn-limpar").onclick = function () {
      state.filtros = { busca: "", confeccao: "", prioridade: "", status: "" };
      ["busca", "confeccao", "prioridade", "status"].forEach(function (n) { el("f-" + n).value = ""; });
      render();
    };
    el("btn-export").onclick = exportar;
    document.querySelectorAll(".tab").forEach(function (tab) {
      tab.onclick = function () {
        document.querySelectorAll(".tab").forEach(function (t) { t.classList.remove("ativo"); });
        tab.classList.add("ativo");
        state.aba = tab.dataset.aba;
        el("aba-quadro").classList.toggle("hide", state.aba !== "quadro");
        el("aba-tabela").classList.toggle("hide", state.aba !== "tabela");
      };
    });
    el("modal-fechar").onclick = function () { el("modal").classList.remove("aberto"); };
    el("modal").onclick = function (e) { if (e.target === el("modal")) el("modal").classList.remove("aberto"); };
  }

  el("token-input").value = tokenAtual();
  ligarEventos();
  carregar();
  if (CFG.autoRefreshMs > 0) setInterval(carregar, CFG.autoRefreshMs);
})();
