/* Painel de controle administrativo — sessão assinada + CSRF + auditoria. */
(function () {
  "use strict";
  var API = "/api/admin-api";
  var C = window.VFContrato;
  var sessao = { csrf: "", usuario: "" };
  var cache = { demandas: [], cards: [], tokens: [], publicacao: null };

  function el(id) { return document.getElementById(id); }
  function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
  }); }
  function fmt(v) { return new Intl.NumberFormat("pt-BR").format(Number(v || 0)); }
  function msg(tipo, texto) {
    el("mensagens").innerHTML = '<div class="' + tipo + '">' + esc(texto) + "</div>";
  }

  async function api(action, dados) {
    var corpo = Object.assign({ action: action }, dados || {});
    var resp = await fetch(API, {
      method: "POST", credentials: "include", cache: "no-store",
      headers: { "Content-Type": "application/json", "x-csrf-token": sessao.csrf },
      body: JSON.stringify(corpo)
    });
    var texto = await resp.text();
    try { return JSON.parse(texto); } catch (_) { return { ok: false, erro: "Resposta inválida do servidor (" + resp.status + ")" }; }
  }

  function tabela(destino, linhas, colunas) {
    el(destino).innerHTML = (linhas || []).map(function (linha) {
      return "<tr>" + colunas.map(function (c) {
        var valor = typeof c === "function" ? c(linha) : linha[c];
        return "<td>" + (valor === undefined || valor === null ? "—" : valor) + "</td>";
      }).join("") + "</tr>";
    }).join("") || '<tr><td colspan="' + colunas.length + '" class="muted">Nenhum registro.</td></tr>';
  }

  function dataCurta(v) { return esc(String(v || "—").slice(0, 16).replace("T", " ")); }

  async function carregarTudo() {
    var resultados = await Promise.allSettled([
      api("demandas"), api("publicacao_ler"), api("barramento_saude"),
      api("auditoria_listar", { limite: 100 }), api("publicacao_historico", { limite: 100 }),
      api("eventos_listar", { limite: 100 }), api("tokens_web_listar")
    ]);
    var vals = resultados.map(function (r) { return r.status === "fulfilled" ? r.value : { ok: false }; });
    cache.demandas = vals[0].ok ? (vals[0].demandas || []) : [];
    cache.publicacao = vals[1].ok ? vals[1].publicacao : null;
    var saude = vals[2];
    var auditoria = vals[3].ok ? (vals[3].registros || []) : [];
    var historico = vals[4].ok ? (vals[4].registros || []) : [];
    var eventos = vals[5].ok ? (vals[5].eventos || []) : [];
    cache.tokens = vals[6].ok ? (vals[6].tokens || []) : [];

    el("badge-sessao").textContent = "● " + (sessao.usuario || "admin") + " · conectado";
    el("btn-sair").classList.remove("hide");

    var pub = cache.publicacao || {};
    el("pub-atual").innerHTML =
      "<strong>" + esc(pub.nome_demanda || pub.demanda_id || "Nenhuma") + "</strong><br>" +
      "Ativa: " + (pub.ativa ? "sim" : "não") + " · modo: " + esc(pub.modo || "—") + "<br>" +
      "Confecções: " + esc(Array.isArray(pub.confeccoes) ? pub.confeccoes.join(", ") : (pub.confeccoes || "—")) +
      "<br>Atualizado: " + dataCurta(pub.atualizado_em);

    el("saude").innerHTML = saude.ok
      ? "Barramento v" + esc(saude.versao_barramento || "—") + " · Cloud v" + esc(saude.versao_cloud || "—") +
        "<br>Demandas: " + fmt((saude.abas || {}).demandas) + " · Agregados: " + fmt((saude.abas || {}).agregados) +
        "<br>Eventos: " + fmt((saude.abas || {}).eventos) + " · Auditoria: " + fmt((saude.abas || {}).auditoria) +
        "<br>Kanban integrado: " + (saude.integracao_kanban_configurada ? "sim" : "não") +
        "<br>Hora: " + dataCurta(saude.hora)
      : '<span class="erro">' + esc(saude.erro || "indisponível") + "</span>";

    el("kpis-admin").innerHTML = [
      ["Demandas", cache.demandas.length], ["Publicação", pub.ativa ? "Ativa" : "Inativa"],
      ["Tokens", cache.tokens.length], ["Eventos", eventos.length], ["Auditoria", auditoria.length]
    ].map(function (i) {
      return '<div class="kpi"><div class="label">' + esc(i[0]) + '</div><div class="value">' + esc(i[1]) + "</div></div>";
    }).join("");

    tabela("tab-demandas", cache.demandas, ["id", "nome", "fonte", function (d) { return dataCurta(d.atualizado_em); }, "arquivada"]);
    tabela("tab-auditoria", auditoria, [function (r) { return dataCurta(r.data); }, "ator", "acao", "alvo", "detalhe"]);
    tabela("hist-public", historico, [function (r) { return dataCurta(r.data); }, "ator", "acao", "alvo"]);
    tabela("tab-eventos", eventos, [function (r) { return dataCurta(r.atualizado_em); }, "chave", "status", "origem"]);
    tabela("tab-tokens", cache.tokens, ["token", function (t) {
      return esc((t.confeccoes || []).join(", "));
    }, "ativo", function (t) {
      return '<a href="index.html?token=' + encodeURIComponent(t.token) + '">abrir Kanban</a>';
    }, function (t) {
      return '<button class="linkbtn" data-excluir-token="' + esc(t.token) + '">excluir</button>';
    }]);

    var sel = el("pub-demanda");
    var anterior = sel.value;
    sel.innerHTML = cache.demandas.map(function (d) {
      return '<option value="' + esc(d.id) + '">' + esc(d.nome || d.id) + "</option>";
    }).join("");
    if (anterior && cache.demandas.some(function (d) { return d.id === anterior; })) sel.value = anterior;
    else if (pub.demanda_id && cache.demandas.some(function (d) { return d.id === pub.demanda_id; })) sel.value = pub.demanda_id;

    var confs = [];
    if (cache.cards.length) confs = cache.cards.map(function (c) { return c.confeccao; });
    else if (pub.confeccoes && pub.confeccoes.length) confs = pub.confeccoes.slice();
    confs = confs.filter(function (v, i, a) { return a.indexOf(v) === i; }).sort();
    var html = confs.map(function (c) {
      var escolhido = (pub.confeccoes || []).indexOf(c) >= 0;
      return '<option value="' + esc(c) + '"' + (escolhido ? " selected" : "") + ">" + esc(c) + "</option>";
    }).join("");
    el("pub-confs").innerHTML = html;
    el("tok-confs").innerHTML = html;
    el("pub-modo").value = pub.modo || "todas";
    el("pub-notas").value = pub.notas || "";
    el("pub-ativa").checked = pub.ativa !== false;

    document.querySelectorAll("[data-excluir-token]").forEach(function (botao) {
      botao.onclick = async function () {
        if (!confirm("Excluir este token?Os links que o usam deixarão de funcionar.")) return;
        var r = await api("token_web_excluir", { token: botao.dataset.excluirToken });
        if (r.ok) { msg("ok", "Token excluído."); carregarTudo(); } else msg("erro", r.erro || "Falha ao excluir.");
      };
    });
    if (cache.demandas.length) await carregarCards();
  }

  async function carregarCards() {
    var id = el("pub-demanda").value;
    if (!id) return;
    var r = await api("agregado", { demanda_id: id });
    if (r.ok) {
      var payload = r.payload || r;
      cache.cards = C.normalizarPayload(payload).cards;
      var confs = cache.cards.map(function (c) { return c.confeccao; })
        .filter(function (v, i, a) { return a.indexOf(v) === i; }).sort();
      var selecionados = Array.from(el("pub-confs").selectedOptions).map(function (o) { return o.value; });
      var html = confs.map(function (c) {
        return '<option value="' + esc(c) + '"' + (selecionados.indexOf(c) >= 0 ? " selected" : "") + ">" + esc(c) + "</option>";
      }).join("");
      el("pub-confs").innerHTML = html;
      el("tok-confs").innerHTML = html;
    }
  }

  async function entrar() {
    var senha = el("senha").value;
    var r = await fetch(API, {
      method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "login", senha: senha })
    });
    var dados = await r.json().catch(function () { return { ok: false, erro: "Resposta inválida" }; });
    if (dados.ok) {
      sessao.csrf = dados.csrf || "";
      sessao.usuario = dados.usuario || "admin";
      el("login").classList.add("hide");
      el("app").classList.remove("hide");
      msg("ok", "Sessão iniciada com sucesso.");
      carregarTudo();
    } else {
      el("login-erro").innerHTML = '<div class="erro">' + esc(dados.erro || "Falha no login") + "</div>";
    }
  }

  function ligarEventos() {
    el("btn-entrar").onclick = entrar;
    el("senha").addEventListener("keydown", function (e) { if (e.key === "Enter") entrar(); });
    el("btn-sair").onclick = async function () {
      await api("logout");
      sessao.csrf = "";
      el("app").classList.add("hide");
      el("login").classList.remove("hide");
      el("badge-sessao").textContent = "desconectado";
    };
    el("btn-atualizar").onclick = carregarTudo;
    el("btn-sync").onclick = async function () {
      var r = await api("sincronizar_kanban", {});
      if (r.ok) {
        msg("ok", "Kanban sincronizado: " + fmt(r.enviados || 0) + " pedidos enviados e " +
          fmt(r.status_importados || 0) + " status trazidos do Visual Kanban. Atualize a página do Kanban para ver as posições.");
      } else {
        msg("erro", r.erro || "Falha na sincronização.");
      }
      carregarTudo();
    };
    el("pub-demanda").onchange = carregarCards;
    el("pub-modo").onchange = function () {
      el("campo-confs").classList.toggle("hide", el("pub-modo").value !== "selecionadas");
    };
    el("btn-publicar").onclick = async function () {
      var modo = el("pub-modo").value;
      var confs = Array.from(el("pub-confs").selectedOptions).map(function (o) { return o.value; });
      var r = await api("publicacao_salvar", {
        demanda_id: el("pub-demanda").value, modo: modo, confeccoes: confs,
        ativa: el("pub-ativa").checked, notas: el("pub-notas").value,
        publicado_por: sessao.usuario || "admin"
      });
      el("pub-resultado").innerHTML = r.ok
        ? '<div class="ok">Demanda publicada. ' + esc(r.aviso || "") + "</div>"
        : '<div class="erro">' + esc(r.erro || "Falha ao publicar") + "</div>";
      carregarTudo();
    };
    el("btn-despublicar").onclick = async function () {
      var r = await api("publicacao_salvar", { demanda_id: el("pub-demanda").value, modo: "nenhuma", ativa: false });
      el("pub-resultado").innerHTML = r.ok ? '<div class="ok">Publicação desativada.</div>' : '<div class="erro">' + esc(r.erro || "Falha") + "</div>";
      carregarTudo();
    };
    el("btn-tok-salvar").onclick = async function () {
      var confs = Array.from(el("tok-confs").selectedOptions).map(function (o) { return o.value; });
      var r = await api("token_web_salvar", { confeccoes: confs, token: el("tok-token").value.trim() });
      el("tok-resultado").innerHTML = r.ok
        ? '<div class="ok">Token: <code>' + esc(r.token) + "</code></div>"
        : '<div class="erro">' + esc(r.erro || "Falha ao gerar token") + "</div>";
      carregarTudo();
    };
    document.querySelectorAll(".tab").forEach(function (tab) {
      tab.onclick = function () {
        document.querySelectorAll(".tab").forEach(function (t) { t.classList.remove("ativo"); });
        tab.classList.add("ativo");
        ["geral", "publicar", "demandas", "tokens", "eventos", "auditoria"].forEach(function (nome) {
          el("aba-" + nome).classList.toggle("hide", nome !== tab.dataset.aba);
        });
      };
    });
  }

  ligarEventos();
  (async function () {
    var r = await api("sessao");
    if (r.ok) {
      sessao.csrf = r.csrf || "";
      sessao.usuario = r.usuario || "admin";
      el("login").classList.add("hide");
      el("app").classList.remove("hide");
      carregarTudo();
    }
  })();
})();
