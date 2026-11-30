/**
 * KanbanUnificado.gs — GERADO por _shared/gerar_kanban_unificado.py
 * -----------------------------------------------------------------
 * Não edite este arquivo diretamente: edite visual-kanban/appscript/Code.gs
 * e rode o gerador novamente.
 *
 * Cole este arquivo no MESMO projeto do VisualfilCloud.gs + Barramento.gs.
 * Todo identificador de topo tem prefixo vk_/VK_ para evitar colisões.
 * As ações públicas do Kanban usam o prefixo `vk_` (vk_login, vk_enviarkanban,
 * vk_listarpedidos, ...) e são roteadas pelo doGet/doPost do Cloud.
 * Banco: a mesma planilha do Cloud (VK_SPREADSHEET_ID / VF_SPREADSHEET_ID).
 *
 * No editor do Apps Script, execute `vk_setup()` uma vez para criar as abas VK_.
 */

/**
 * ============================================================================
 *  VISUAL KANBAN · API (Google Apps Script)
 * ============================================================================
 *  Banco de dados: Google Sheets.
 *  Consumido por:
 *    - Streamlit "Visualfil" (botão Enviar Kanban)
 *    - Frontend estático (static/index.html)
 *
 *  PRIMEIROS PASSOS
 *    1. Extensões > Apps Script > cole este arquivo.
 *    2. Execute a função `vk_setup()` UMA vez (cria abas, cabeçalhos e admin).
 *    3. Implantar > Nova implantação > Tipo: App da Web
 *         Executar como: Eu
 *         Quem pode acessar: Qualquer pessoa
 *    4. Copie a URL /exec e informe no frontend (engrenagem na tela de login)
 *       e no painel "Enviar Kanban" do Streamlit.
 *
 *  SEGURANÇA
 *    - Senhas NUNCA são gravadas em texto puro (SHA-256 + salt por usuário).
 *    - Sessões têm validade (12h, renovada ao usar) e ficam na aba Sessoes.
 *    - Permissões: Analista (vê tudo, gerencia usuários) / Confecção (só a sua).
 *
 *  VÍNCULO DA CONFECÇÃO (o "cadastro em comum")
 *    Cada confecção recebe um CÓDIGO estável, gerado a partir do nome:
 *        "J.C. MACEDO'S ... CONFECCOES EIRELI"  ->  "J C MACEDO S ... CONFECCOES EIRELI"
 *    O Streamlit envia o nome; a API gera/acha o código e cadastra a confecção
 *    automaticamente. O usuário da confecção é criado apontando para esse código.
 *    Se o nome mudar na planilha de origem, basta adicionar um ALIAS na aba
 *    Confeccoes — o histórico (status e chat) continua vinculado ao mesmo código.
 * ============================================================================
 */

var VK_VERSAO = "1.4.0";

/*
 * BANCO UNIFICADO: este script aponta para a MESMA planilha do Visualfil Cloud.
 * Configure VK_SPREADSHEET_ID (ou VF_SPREADSHEET_ID) com o mesmo ID usado no
 * projeto do Cloud. As abas abaixo são prefixadas com VK_ porque nomes de abas
 * no Google Sheets são case-insensitive: "Usuarios" colidiria com "USUARIOS".
 */
var VK_ABAS = {
  PEDIDOS: "VK_Pedidos",
  USUARIOS: "VK_Usuarios",
  SESSOES: "VK_Sessoes",
  CONFECCOES: "VK_Confeccoes",
  CHAT: "VK_Chat",
  LOG: "VK_Log",
  CONFIG: "VK_Config"
};

var VK_ESQUEMA = {
  VK_Pedidos: [
    "chave", "pedido", "cod_confec", "produto", "qtd", "saldo", "dt_entrega",
    "confeccao", "codigo_confeccao", "marca", "prioridade", "qe",
    "status", "status_em", "status_por", "enviado_em", "dados_json",
    "qtd_pronta", "pronto_parcial_em", "pronto_parcial_por", "qtd_quebra"
  ],
  VK_Usuarios: [
    "user", "nome", "senha_hash", "salt", "perfil", "codigo_confeccao",
    "ativo", "criado_em", "ultimo_login"
  ],
  VK_Sessoes: ["token", "user", "perfil", "codigo_confeccao", "criado_em", "expira_em"],
  VK_Confeccoes: ["codigo", "nome", "aliases", "ativo", "criado_em"],
  VK_Chat: ["id", "codigo_confeccao", "de", "para", "autor_perfil", "mensagem", "data", "lido"],
  VK_Log: ["data", "user", "perfil", "acao", "detalhe"],
  VK_Config: ["chave", "valor"]
};

var VK_STATUS = ["Pendente", "Em andamento", "Pronto", "Entregue"];
var VK_SESSAO_HORAS = 12;
var VK_MAX_LOG = 5000;
var VK_CACHE_MAX_BYTES = 95000;

/* ==========================================================================
 *  NÚCLEO · CACHE E VERSÃO
 *  --------------------------------------------------------------------------
 *  Ler planilha é a parte cara de cada requisição. Sessão, usuários, config e
 *  snapshots de leitura passam pelo CacheService.
 *
 *  A invalidação não apaga chave: a versão entra na própria chave. Quando ela
 *  muda, a chave antiga simplesmente deixa de ser consultada e expira sozinha.
 *
 *    dados_versao    -> muda a cada escrita em Pedidos / Chat / Config
 *    usuarios_versao -> muda a cada escrita em Usuarios / Sessoes
 * ========================================================================== */

var VK_CACHE_TTL = {
  sessao: 300,
  usuarios: 120,
  config: 30,
  resumo: 15,
  pedidos: 10,
  notificacoes: 60,
  naolidas: 10
};

function vk_cache() {
  return CacheService.getScriptCache();
}

/** Lê do cache; se faltar, executa loader(), grava e devolve. */
function vk_cacheLer(chave, ttl, loader) {
  try {
    var bruto = vk_cache().get(chave);
    if (bruto !== null && bruto !== undefined) return JSON.parse(bruto);
  } catch (e) { /* cache indisponível: segue para a planilha */ }

  var valor = loader();
  if (valor !== null && valor !== undefined) {
    try {
      var txt = JSON.stringify(valor);
      // O CacheService recusa valores acima de 100 KB: não tente.
      if (txt && txt.length <= VK_CACHE_MAX_BYTES) vk_cache().put(chave, txt, ttl);
    } catch (e) { /* valor grande ou cache cheio: segue sem cachear */ }
  }
  return valor;
}

function vk_cacheApagar(chaves) {
  try { vk_cache().removeAll(chaves); } catch (e) {}
}

function vk_lerVersao(propriedade) {
  try {
    return PropertiesService.getScriptProperties().getProperty(propriedade) || "0";
  } catch (e) { return "0"; }
}

function vk_bumpVersao(propriedade) {
  var valor = String(new Date().getTime()) + "-" + Math.floor(Math.random() * 1000);
  try { PropertiesService.getScriptProperties().setProperty(propriedade, valor); } catch (e) {}
  return valor;
}

function vk_versaoDados() { return vk_lerVersao("dados_versao"); }
function vk_versaoUsuarios() { return vk_lerVersao("usuarios_versao"); }
function vk_invalidarDados() { vk_bumpVersao("dados_versao"); }
function vk_invalidarUsuarios() { vk_bumpVersao("usuarios_versao"); }

function vk_chaveSessao(token) {
  return "s:" + VK_VERSAO + ":" + vk_versaoUsuarios() + ":" + token;
}

var vk_lockAtivo = false;

/**
 * Serializa escritas. `vk_atualizarOnde` reescreve o intervalo inteiro; sem
 * lock, dois aparelhos marcando leitura ao mesmo tempo podem se sobrescrever.
 * Reentrante dentro da mesma execução.
 */
function vk_comLock(fn) {
  if (vk_lockAtivo) return fn();
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  vk_lockAtivo = true;
  try {
    return fn();
  } finally {
    vk_lockAtivo = false;
    lock.releaseLock();
  }
}

/* ==========================================================================
 *  PLANILHA COMPARTILHADA (banco único)
 * ========================================================================== */

/** Abre a mesma planilha do Visualfil Cloud. Se não houver ID configurado,
 *  mantém o comportamento legado de projeto vinculado. */
function vkPlanilha() {
  var props = PropertiesService.getScriptProperties();
  var id = String(props.getProperty("VK_SPREADSHEET_ID") || props.getProperty("VF_SPREADSHEET_ID") || "").trim();
  var ss = id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
  if (!ss || typeof ss.getSheetByName !== "function") {
    throw new Error(
      "Planilha do Kanban não encontrada. Crie um projeto Apps Script SEPARADO para o " +
      "Code.gs, vincule-o à planilha do Cloud e defina VK_SPREADSHEET_ID com o mesmo ID " +
      "usado no Visualfil Cloud."
    );
  }
  return ss;
}

/* ==========================================================================
 *  SETUP
 * ========================================================================== */

/**
 * Cria/ajusta todas as abas e o usuário administrador padrão.
 * Execute uma única vez no editor do Apps Script.
 */
function vk_setup() {
  var ss = vkPlanilha();
  Object.keys(VK_ESQUEMA).forEach(function (nome) {
    var sh = ss.getSheetByName(nome) || ss.insertSheet(nome);
    vk_garantirCabecalho(sh, VK_ESQUEMA[nome]);
  });

  // Migração segura de uma instalação antiga do Kanban para as abas VK_.
  // "Usuarios" é ignorado porque na planilha unificada ele colide (case-insensitive)
  // com a aba USUARIOS do Visualfil Cloud — não copiar dados do Cloud para cá.
  [
    ["Pedidos", "VK_Pedidos"], ["Sessoes", "VK_Sessoes"],
    ["Confeccoes", "VK_Confeccoes"], ["Chat", "VK_Chat"],
    ["Log", "VK_Log"], ["Config", "VK_Config"]
  ].forEach(function (par) {
    var antiga = ss.getSheetByName(par[0]);
    var nova = ss.getSheetByName(par[1]);
    if (!antiga || !nova || nova.getLastRow() > 1 || antiga.getLastRow() < 2) return;
    var vals = antiga.getRange(2, 1, antiga.getLastRow() - 1, Math.max(1, antiga.getLastColumn())).getValues();
    nova.getRange(2, 1, vals.length, vals[0].length).setValues(vals);
  });

  // Remove a aba padrão "Página1"/"Sheet1", se estiver vazia
  ["Página1", "Sheet1", "Planilha1"].forEach(function (nome) {
    var sh = ss.getSheetByName(nome);
    if (sh && sh.getLastRow() === 0) ss.deleteSheet(sh);
  });

  // Admin inicial
  var usuarios = vk_lerObjetos(VK_ABAS.USUARIOS);
  if (!usuarios.length) {
    var salt = Utilities.getUuid();
    vk_anexar(VK_ABAS.USUARIOS, {
      user: "admin",
      nome: "Administrador",
      senha_hash: vk_hash("admin123", salt),
      salt: salt,
      perfil: "Analista",
      codigo_confeccao: "",
      ativo: true,
      criado_em: vk_agora(),
      ultimo_login: ""
    });
  }

  vk_setConfig("versao", VK_VERSAO);
  vk_setConfig("ultimo_envio", "");

  var msg = "Setup concluído.\n\nAbas: " + Object.keys(VK_ESQUEMA).join(", ") +
    "\n\nUsuário inicial: admin / admin123" +
    "\nTroque a senha no primeiro acesso.";
  try { SpreadsheetApp.getUi().alert(msg); } catch (e) { Logger.log(msg); }
  return msg;
}

function vk_garantirCabecalho(sh, cabecalho) {
  if (!cabecalho || !cabecalho.length) return;
  var atual = sh.getLastColumn() ? sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0] : [];
  var igual = atual.length >= cabecalho.length &&
    cabecalho.every(function (h, i) { return String(atual[i]) === h; });
  if (!igual) {
    sh.getRange(1, 1, 1, cabecalho.length).setValues([cabecalho]);
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, cabecalho.length)
      .setFontWeight("bold").setBackground("#1e293b").setFontColor("#e2e8f0");
  }
}

/* ==========================================================================
 *  ROTEADOR
 * ========================================================================== */

function vk_doGet(e) {
  return vk_responder(vk_executar(e, "GET"));
}

function vk_doPost(e) {
  return vk_responder(vk_executar(e, "POST"));
}

function vk_executar(e, metodo) {
  var p = {};
  try {
    if (metodo === "POST" && e && e.postData && e.postData.contents) {
      p = JSON.parse(e.postData.contents);
    } else if (e && e.parameter) {
      p = e.parameter;
      if (p.payload) p = JSON.parse(p.payload);
    }
  } catch (err) {
    return { ok: false, erro: "Payload inválido: " + err.message };
  }

  var acao = String(p.action || p.acao || "vk_ping").toLowerCase();
  if (acao.indexOf("vk_") === 0) acao = acao.substring(3);

  try {
    switch (acao) {
      case "ping":
        return {
          ok: true, versao: VK_VERSAO, hora: vk_agora(),
          abas: Object.keys(VK_ESQUEMA).length
        };

      case "login":
        return vk_acaoLogin(p);

      case "logout":
        return vk_acaoLogout(p);

      case "sessao":
        return vk_acaoSessao(p);

      case "trocarsenha":
        return vk_acaoTrocarSenha(p);

      case "enviarkanban":
        return vk_acaoEnviarKanban(p);

      case "listarpedidos":
        return vk_acaoListarPedidos(p);

      case "atualizarstatus":
        return vk_acaoAtualizarStatus(p);

      case "registrarprontoparcial":
        return vk_acaoRegistrarProntoParcial(p);

      case "resumo":
        return vk_acaoResumo(p);

      case "notificacoes":
        return vk_acaoNotificacoes(p);

      case "listarmensagens":
        return vk_acaoListarMensagens(p);

      case "sincronizarchat":
        return vk_acaoSincronizarChat(p);

      case "enviarmensagem":
        return vk_acaoEnviarMensagem(p);

      case "marcarlidas":
        return vk_acaoMarcarLidas(p);

      case "listarusuarios":
        return vk_acaoListarUsuarios(p);

      case "criarusuario":
        return vk_acaoCriarUsuario(p);

      case "atualizarusuario":
        return vk_acaoAtualizarUsuario(p);

      case "excluirusuario":
        return vk_acaoExcluirUsuario(p);

      case "listarconfeccoes":
        return vk_acaoListarConfeccoes(p);

      case "atualizarconfeccao":
        return vk_acaoAtualizarConfeccao(p);

      default:
        return {
          ok: false,
          erro: "Ação não reconhecida: " + acao,
          codigo: "ACAO_DESCONHECIDA"
        };
    }
  } catch (err) {
    return {
      ok: false,
      erro: err && err.message ? err.message : String(err),
      codigo: (err && err.codigo) || "ERRO"
    };
  }
}

function vk_responder(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

/* ==========================================================================
 *  AÇÕES · AUTENTICAÇÃO
 * ========================================================================== */

function vk_acaoLogin(p) {
  var user = vk_texto(p.user || p.usuario);
  var senha = String(p.senha || "");
  if (!user || !senha) throw vk_erro("Informe usuário e senha.", "CREDENCIAIS");

  var u = vk_buscarUsuario(user);
  if (!u) throw vk_erro("Usuário ou senha inválidos.", "CREDENCIAIS");
  if (!vk_bool(u.ativo)) throw vk_erro("Usuário desativado. Procure o analista.", "INATIVO");
  if (vk_hash(senha, u.salt) !== String(u.senha_hash)) {
    throw vk_erro("Usuário ou senha inválidos.", "CREDENCIAIS");
  }

  vk_limparSessoesVencidas();

  var token = (Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, "");
  var agora = new Date();
  var expira = new Date(agora.getTime() + VK_SESSAO_HORAS * 3600 * 1000);

  vk_anexar(VK_ABAS.SESSOES, {
    token: token,
    user: u.user,
    perfil: u.perfil,
    codigo_confeccao: u.codigo_confeccao || "",
    criado_em: agora,
    expira_em: expira
  });

  vk_atualizarOnde(VK_ABAS.USUARIOS, function (r) { return r.user === u.user; }, { ultimo_login: agora });
  vk_log(u.user, u.perfil, "login", "");

  var conf = vk_buscarConfeccao(u.codigo_confeccao);

  return {
    ok: true,
    token: token,
    expira_em: expira.toISOString(),
    usuario: {
      user: u.user,
      nome: u.nome || u.user,
      perfil: u.perfil,
      codigo_confeccao: u.codigo_confeccao || "",
      nome_confeccao: conf ? conf.nome : ""
    }
  };
}

function vk_acaoLogout(p) {
  var token = vk_texto(p.token);
  if (token) {
    vk_cacheApagar([vk_chaveSessao(token)]);
    vk_excluirOnde(VK_ABAS.SESSOES, function (r) { return r.token === token; });
  }
  return { ok: true };
}

function vk_acaoSessao(p) {
  var s = vk_exigirSessao(p);
  var conf = vk_buscarConfeccao(s.codigo_confeccao);
  return {
    ok: true,
    usuario: {
      user: s.user,
      nome: s.nome || s.user,
      perfil: s.perfil,
      codigo_confeccao: s.codigo_confeccao || "",
      nome_confeccao: conf ? conf.nome : ""
    }
  };
}

function vk_acaoTrocarSenha(p) {
  var s = vk_exigirSessao(p);
  var atual = String(p.senha_atual || "");
  var nova = String(p.nova_senha || "");
  if (nova.length < 6) throw vk_erro("A nova senha deve ter ao menos 6 caracteres.", "VALIDACAO");

  var u = vk_buscarUsuario(s.user);
  if (!u || vk_hash(atual, u.salt) !== String(u.senha_hash)) {
    throw vk_erro("Senha atual incorreta.", "CREDENCIAIS");
  }
  var salt = Utilities.getUuid();
  vk_atualizarOnde(VK_ABAS.USUARIOS, function (r) { return r.user === u.user; },
    { senha_hash: vk_hash(nova, salt), salt: salt });
  vk_excluirOnde(VK_ABAS.SESSOES, function (r) { return r.user === u.user && r.token !== s.token; });
  vk_invalidarUsuarios();
  vk_log(s.user, s.perfil, "trocar_senha", "");
  return { ok: true };
}

/* ==========================================================================
 *  AÇÕES · KANBAN
 * ========================================================================== */

/**
 * Recebe o Kanban do Streamlit.
 * Preserva o status já sinalizado pela confecção (a não ser que resetar_status).
 * Cadastra automaticamente confecções novas e devolve os códigos gerados.
 */
function vk_acaoEnviarKanban(p) {
  var s = p.token ? vk_exigirSessao(p) : vk_loginSemSessao(p.user || p.usuario, p.senha);
  if (s.perfil !== "Analista") throw vk_erro("Apenas analistas podem enviar o Kanban.", "SEM_PERMISSAO");

  var dados = p.dados;
  if (typeof dados === "string") dados = JSON.parse(dados);
  if (!dados || !dados.length) throw vk_erro("Nenhum pedido para enviar.", "VALIDACAO");

  var resetar = vk_bool(p.resetar_status);
  var modo = vk_texto(p.modo || p.modo_envio).toLowerCase();
  var parcial = modo === "parcial" || vk_bool(p.preservar);
  var agora = new Date();
  var existentes = {};
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) { existentes[r.chave] = r; });

  var mapa = vk_mapaConfeccoes();
  var normalizados = [];
  var confsUsadas = {};
  var invalidos = 0;

  dados.forEach(function (item) {
    var pedido = vk_texto(vk_pegar(item, ["pedido", "Pedido", "compra", "Compra"]));
    var cod = vk_texto(vk_pegar(item, ["cod_confec", "Cód Confec", "Cod Confec"]));
    if (!pedido && !cod) { invalidos++; return; }

    var nomeConf = vk_texto(vk_pegar(item, ["confeccao", "Confecção", "Confeccao", "Confecao"])) || "Sem Confecção";
    var codConf = vk_resolverCodigoConfeccao(nomeConf, mapa);
    confsUsadas[codConf] = nomeConf;

    var dataISO = vk_dataISO(vk_pegar(item, ["dt_entrega", "Dt Entrega", "data_entrega"]));
    var compra = vk_texto(vk_pegar(item, ["pedido", "Pedido", "compra", "Compra"]));
    var produto = vk_texto(vk_pegar(item, ["produto", "Confeccionado", "Descrição", "Descricao"]));

    normalizados.push({
      pedido: pedido,
      compra: compra,
      cod_confec: cod,
      produto: produto,
      qtd: vk_numero(vk_pegar(item, ["qtd", "Qtd", "Quantidade"])),
      saldo: vk_numero(vk_pegar(item, ["saldo", "Saldo"])),
      dt_entrega: dataISO,
      confeccao: nomeConf,
      codigo_confeccao: codConf,
      marca: vk_texto(vk_pegar(item, ["marca", "Marca"])),
      prioridade: vk_texto(vk_pegar(item, ["prioridade", "Prioridade"])) || "Baixa",
      qe: vk_numero(vk_pegar(item, ["qe", "Q.E", "QE", "Quantidade Emergencial"])),
      dados_json: vk_jsonResidual(item),
      _ordem: [compra, cod, codConf, produto, dataISO].join("|")
    });
  });

  // Ordena para que a chave (e os sufixos de desempate) sejam estáveis entre envios
  normalizados.sort(function (a, b) { return a._ordem < b._ordem ? -1 : a._ordem > b._ordem ? 1 : 0; });

  var vistos = {};
  var linhas = [];
  var preservados = 0;

  normalizados.forEach(function (n) {
    // A data de entrega NÃO entra na chave: se ela mudar na origem, o status
    // sinalizado pela confecção continua valendo.
    var base = [n.compra, n.cod_confec, n.codigo_confeccao].join("|");
    var chave = base;
    var i = 2;
    while (vistos[chave]) { chave = base + "#" + i; i++; }
    vistos[chave] = true;

    var antigo = existentes[chave];
    var status = "Pendente", statusEm = "", statusPor = "";
    var qtdPronta = 0, qtdQuebra = 0, parcialEm = "", parcialPor = "";
    if (!resetar && antigo) {
      status = antigo.status || "Pendente";
      statusEm = antigo.status_em || "";
      statusPor = antigo.status_por || "";
      qtdPronta = vk_numero(antigo.qtd_pronta);
      qtdQuebra = vk_numero(antigo.qtd_quebra);
      parcialEm = antigo.pronto_parcial_em || "";
      parcialPor = antigo.pronto_parcial_por || "";

      // Se o saldo mudou na origem, a produção anterior não representa mais
      // a produção pendente (provavelmente já foi entregue). Recomeça.
      if (vk_numero(antigo.saldo) !== n.saldo) {
        qtdPronta = 0;
        qtdQuebra = 0;
        parcialEm = "";
        parcialPor = "";
      }
      if (status !== "Pendente") preservados++;
    }

    var saldoAtual = Math.max(0, n.saldo);
    if (status === "Pronto" || status === "Entregue") {
      qtdQuebra = Math.min(Math.max(0, qtdQuebra), saldoAtual);
      qtdPronta = Math.max(0, saldoAtual - qtdQuebra);
      parcialEm = "";
      parcialPor = "";
    } else if (status === "Pendente") {
      qtdPronta = 0;
      qtdQuebra = 0;
      parcialEm = "";
      parcialPor = "";
    } else {
      qtdQuebra = Math.min(Math.max(0, qtdQuebra), saldoAtual);
      qtdPronta = Math.min(Math.max(0, qtdPronta), Math.max(0, saldoAtual - qtdQuebra));
      // Dados antigos podem ter chegado ao saldo sem o status "Pronto";
      // nesse caso o envio apenas regulariza o status.
      if (saldoAtual > 0 && qtdPronta + qtdQuebra >= saldoAtual) {
        status = "Pronto";
        qtdPronta = Math.max(0, saldoAtual - qtdQuebra);
        statusEm = agora;
        statusPor = s.user;
        parcialEm = "";
        parcialPor = "";
      }
    }

    linhas.push({
      chave: chave,
      pedido: n.pedido,
      cod_confec: n.cod_confec,
      produto: n.produto,
      qtd: n.qtd,
      saldo: n.saldo,
      dt_entrega: n.dt_entrega,
      confeccao: n.confeccao,
      codigo_confeccao: n.codigo_confeccao,
      marca: n.marca,
      prioridade: n.prioridade,
      qe: n.qe,
      status: status,
      status_em: statusEm,
      status_por: statusPor,
      enviado_em: agora,
      dados_json: n.dados_json,
      qtd_pronta: qtdPronta,
      pronto_parcial_em: parcialEm,
      pronto_parcial_por: parcialPor,
      qtd_quebra: qtdQuebra
    });
  });

  // No modo parcial, atualiza apenas os pedidos enviados e mantém intactos
  // os demais pedidos já existentes no Visual Kanban. O modo completo continua
  // substituindo o quadro inteiro (e removendo pedidos que saíram da origem).
  var enviados = linhas.length;
  var mantidos = 0;
  if (parcial) {
    Object.keys(existentes).forEach(function (chaveExistente) {
      if (vistos[chaveExistente]) return;
      var antigo = existentes[chaveExistente];
      if (!antigo || !antigo.chave) return;
      if (antigo.status && antigo.status !== "Pendente") preservados++;
      linhas.push(antigo);
      mantidos++;
    });
  }

  vk_substituirLinhas(VK_ABAS.PEDIDOS, linhas);
  vk_setConfig("ultimo_envio", agora.toISOString());
  vk_setConfig("ultimo_envio_por", s.user);
  vk_setConfig("ultimo_envio_total", linhas.length);
  vk_invalidarDados();

  vk_log(s.user, s.perfil, "enviar_kanban", linhas.length + " pedidos · " +
    Object.keys(confsUsadas).length + " confecções" +
    (parcial ? " · " + enviados + " enviados, " + mantidos + " preservados" : "") +
    (resetar ? " · status reiniciados" : ""));

  var porConf = {};
  linhas.forEach(function (l) {
    var k = l.codigo_confeccao;
    if (!porConf[k]) porConf[k] = { codigo: k, nome: l.confeccao, total: 0, pecas: 0 };
    porConf[k].total++;
    porConf[k].pecas += l.saldo || 0;
  });

  return {
    ok: true,
    total: linhas.length,
    total_quadro: linhas.length,
    enviados: enviados,
    preservados_fora: mantidos,
    modo: parcial ? "parcial" : "completo",
    invalidos: invalidos,
    status_preservados: preservados,
    resetado: resetar,
    confeccoes: Object.keys(porConf).map(function (k) { return porConf[k]; })
      .sort(function (a, b) { return a.nome.localeCompare(b.nome); })
  };
}

function vk_nomesConfeccoes() {
  return vk_cacheLer("cn:" + VK_VERSAO + ":" + vk_versaoDados(), VK_CACHE_TTL.resumo, function () {
    var nomes = {};
    vk_lerObjetos(VK_ABAS.CONFECCOES).forEach(function (c) { nomes[c.codigo] = c.nome; });
    return nomes;
  });
}

function vk_acaoListarPedidos(p) {
  var s = vk_exigirSessao(p);
  var filtro = vk_texto(p.codigo_confeccao);
  var escopo = s.perfil === "Confecção"
    ? (s.codigo_confeccao || "SEM-CONFECCAO")
    : (filtro || "ALL");
  var versao = vk_versaoDados();

  // Nada mudou desde a última consulta: resposta de poucos bytes.
  if (vk_texto(p.versao_dados) && vk_texto(p.versao_dados) === versao) {
    return { ok: true, sem_alteracao: true, versao_dados: versao };
  }

  var corpo = vk_cacheLer("p:" + VK_VERSAO + ":" + versao + ":" + escopo,
    VK_CACHE_TTL.pedidos, function () { return vk_montarListaPedidos(s, filtro); });
  corpo.ok = true;
  corpo.versao_dados = versao;
  return corpo;
}

function vk_montarListaPedidos(s, filtro) {
  var pedidos = vk_pedidosVisiveis(s);

  if (s.perfil === "Analista" && filtro) {
    pedidos = pedidos.filter(function (x) { return x.codigo_confeccao === filtro; });
  }

  var ultimo = vk_getConfig("ultimo_envio");
  var nomes = vk_nomesConfeccoes();

  pedidos = pedidos.map(function (x) {
    var dias = vk_diasAte(x.dt_entrega);
    var saldo = Math.max(0, vk_numero(x.saldo));
    var status = VK_STATUS.indexOf(x.status) >= 0 ? x.status : "Pendente";
    var quebra = Math.min(Math.max(0, vk_numero(x.qtd_quebra)), saldo);
    var pronta = Math.min(Math.max(0, vk_numero(x.qtd_pronta)), Math.max(0, saldo - quebra));
    if (status === "Pronto" || status === "Entregue") pronta = Math.max(0, saldo - quebra);
    return {
      chave: x.chave,
      pedido: x.pedido,
      cod_confec: x.cod_confec,
      produto: x.produto,
      qtd: x.qtd,
      saldo: saldo,
      dt_entrega: x.dt_entrega,
      confeccao: nomes[x.codigo_confeccao] || x.confeccao,
      codigo_confeccao: x.codigo_confeccao,
      marca: x.marca,
      prioridade: x.prioridade,
      qe: x.qe,
      status: status,
      status_em: x.status_em ? vk_iso(x.status_em) : "",
      status_por: x.status_por || "",
      qtd_pronta: pronta,
      qtd_quebra: quebra,
      pronto_parcial_em: x.pronto_parcial_em ? vk_iso(x.pronto_parcial_em) : "",
      pronto_parcial_por: x.pronto_parcial_por || "",
      dias: dias,
      atrasado: dias !== null && dias < 0,
      extras: vk_parseJson(x.dados_json, {})
    };
  });

  return { pedidos: pedidos, total: pedidos.length, ultimo_envio: ultimo };
}

function vk_acaoAtualizarStatus(p) {
  var s = vk_exigirSessao(p);
  var chave = vk_texto(p.chave);
  var novo = vk_texto(p.status);
  if (!chave) throw vk_erro("Pedido não informado.", "VALIDACAO");
  if (VK_STATUS.indexOf(novo) < 0) throw vk_erro("Status inválido: " + novo, "VALIDACAO");

  var alvo = null;
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) { if (r.chave === chave) alvo = r; });
  if (!alvo) throw vk_erro("Pedido não encontrado. Recarregue a página.", "NAO_ENCONTRADO");

  if (s.perfil === "Confecção") {
    if (alvo.codigo_confeccao !== s.codigo_confeccao) {
      throw vk_erro("Você só pode atualizar pedidos da sua confecção.", "SEM_PERMISSAO");
    }
    if (novo === "Entregue") {
      throw vk_erro("A baixa de entrega é feita pelo analista.", "SEM_PERMISSAO");
    }
  }

  var atual = VK_STATUS.indexOf(alvo.status) >= 0 ? alvo.status : "Pendente";
  if (s.perfil !== "Analista" && atual === "Entregue") {
    throw vk_erro("Pedido entregue só pode ser reaberto pelo analista.", "SEM_PERMISSAO");
  }

  var permitidas = {
    "Pendente": ["Em andamento"],
    "Em andamento": ["Pendente", "Pronto"],
    "Pronto": ["Em andamento", "Entregue"],
    "Entregue": ["Pronto"]
  };
  if (s.perfil !== "Analista" && permitidas[atual].indexOf(novo) < 0) {
    throw vk_erro("Transição não permitida: " + atual + " → " + novo, "TRANSICAO");
  }

  var saldo = Math.max(0, vk_numero(alvo.saldo));
  var quebra = Math.min(Math.max(0, vk_numero(alvo.qtd_quebra)), saldo);
  if (novo === "Pendente") quebra = 0;
  var qtdPronta = (novo === "Pronto" || novo === "Entregue")
    ? Math.max(0, saldo - quebra)
    : 0;

  vk_atualizarOnde(VK_ABAS.PEDIDOS, function (r) { return r.chave === chave; }, {
    status: novo,
    status_em: new Date(),
    status_por: s.user,
    qtd_pronta: qtdPronta,
    qtd_quebra: quebra,
    pronto_parcial_em: "",
    pronto_parcial_por: ""
  });
  vk_invalidarDados();
  vk_log(s.user, s.perfil, "status", chave + " → " + novo +
    (quebra ? " · " + quebra + " quebra" : ""));

  return {
    ok: true, chave: chave, status: novo, anterior: atual,
    qtd_pronta: qtdPronta, qtd_quebra: quebra, saldo: saldo
  };
}

/**
 * Registra a produção do pedido: peças prontas e quebra de tecido
 * (peças que não virão por falta de tecido). As quantidades são TOTAIS
 * acumulados, não incrementos. O pedido fica Pronto quando
 * qtd_pronta + qtd_quebra atinge o saldo em aberto.
 */
function vk_acaoRegistrarProntoParcial(p) {
  var s = vk_exigirSessao(p);
  var chave = vk_texto(p.chave);
  if (!chave) throw vk_erro("Pedido não informado.", "VALIDACAO");

  var alvo = null;
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) { if (r.chave === chave) alvo = r; });
  if (!alvo) throw vk_erro("Pedido não encontrado. Recarregue a página.", "NAO_ENCONTRADO");

  if (s.perfil === "Confecção" && alvo.codigo_confeccao !== s.codigo_confeccao) {
    throw vk_erro("Você só pode atualizar pedidos da sua confecção.", "SEM_PERMISSAO");
  }

  var atual = VK_STATUS.indexOf(alvo.status) >= 0 ? alvo.status : "Pendente";
  if (atual !== "Pendente" && atual !== "Em andamento") {
    throw vk_erro("Só é possível registrar produção em pedidos a produzir ou em produção.", "TRANSICAO");
  }

  var saldo = Math.max(0, vk_numero(alvo.saldo));
  if (saldo <= 0) throw vk_erro("Este pedido não tem saldo em aberto.", "VALIDACAO");

  var prontaAtual = Math.min(Math.max(0, vk_numero(alvo.qtd_pronta)), saldo);
  var quebraAtual = Math.min(Math.max(0, vk_numero(alvo.qtd_quebra)), saldo);
  var temPronta = p.qtd_pronta !== null && p.qtd_pronta !== undefined &&
    String(p.qtd_pronta).trim() !== "";
  var temQuebra = p.qtd_quebra !== null && p.qtd_quebra !== undefined &&
    String(p.qtd_quebra).trim() !== "";
  if (!temPronta && !temQuebra) {
    throw vk_erro("Informe a quantidade pronta ou a quebra de tecido.", "VALIDACAO");
  }

  function inteiro(valor, rotulo) {
    var txt = String(valor).trim();
    if (!/^\d+$/.test(txt)) {
      throw vk_erro("Informe uma quantidade inteira de " + rotulo + ".", "VALIDACAO");
    }
    return parseInt(txt, 10);
  }

  var total = temPronta ? inteiro(p.qtd_pronta, "peças prontas") : prontaAtual;
  var quebra = temQuebra ? inteiro(p.qtd_quebra, "peças com quebra de tecido") : quebraAtual;
  if (total + quebra > saldo) {
    throw vk_erro("Peças prontas + quebra de tecido não podem passar do saldo em aberto (" +
      saldo + " un).", "VALIDACAO");
  }

  var completo = total + quebra >= saldo;
  var patch = {
    qtd_pronta: total,
    qtd_quebra: quebra,
    pronto_parcial_em: (total > 0 || quebra > 0) ? new Date() : "",
    pronto_parcial_por: (total > 0 || quebra > 0) ? s.user : ""
  };

  var novoStatus = atual;
  if (completo) {
    novoStatus = "Pronto";
    patch.status = "Pronto";
    patch.status_em = new Date();
    patch.status_por = s.user;
  } else if ((total > 0 || quebra > 0) && atual === "Pendente") {
    novoStatus = "Em andamento";
    patch.status = "Em andamento";
    patch.status_em = new Date();
    patch.status_por = s.user;
  }

  vk_atualizarOnde(VK_ABAS.PEDIDOS, function (r) { return r.chave === chave; }, patch);
  vk_invalidarDados();
  vk_log(s.user, s.perfil, "pronto_parcial",
    chave + " · " + total + "/" + saldo +
    (quebra ? " + " + quebra + " quebra" : "") + (completo ? " (pronto)" : ""));

  return {
    ok: true, chave: chave, status: novoStatus,
    qtd_pronta: total, qtd_quebra: quebra, saldo: saldo, completo: completo
  };
}

function vk_acaoResumo(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var versao = vk_versaoDados();
  if (vk_texto(p.versao_dados) && vk_texto(p.versao_dados) === versao) {
    return { ok: true, sem_alteracao: true, versao_dados: versao };
  }

  var corpo = vk_cacheLer("r:" + VK_VERSAO + ":" + versao, VK_CACHE_TTL.resumo, vk_montarResumo);
  corpo.ok = true;
  corpo.versao_dados = versao;
  return corpo;
}

function vk_montarResumo() {
  var nomes = vk_nomesConfeccoes();

  var mapa = {};
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) {
    var k = r.codigo_confeccao || "SEM-CONFECCAO";
    if (!mapa[k]) {
      mapa[k] = {
        codigo: k, nome: nomes[k] || r.confeccao || k, total: 0, pecas: 0,
        pendente: 0, andamento: 0, pronto: 0, entregue: 0, atrasados: 0,
        parciais: 0, pecas_prontas: 0, pecas_quebra: 0
      };
    }
    var m = mapa[k];
    m.total++;
    m.pecas += Number(r.saldo) || 0;
    var st = VK_STATUS.indexOf(r.status) >= 0 ? r.status : "Pendente";
    if (st === "Pendente") m.pendente++;
    else if (st === "Em andamento") m.andamento++;
    else if (st === "Pronto") m.pronto++;
    else m.entregue++;
    var pronta = Math.max(0, vk_numero(r.qtd_pronta));
    var quebra = Math.max(0, vk_numero(r.qtd_quebra));
    m.pecas_prontas += pronta;
    m.pecas_quebra += quebra;
    if ((pronta > 0 || quebra > 0) && st === "Em andamento") m.parciais++;
    var d = vk_diasAte(r.dt_entrega);
    if (d !== null && d < 0 && st !== "Entregue") m.atrasados++;
  });

  var lista = Object.keys(mapa).map(function (k) { return mapa[k]; })
    .sort(function (a, b) { return a.nome.localeCompare(b.nome); });

  return { confeccoes: lista, ultimo_envio: vk_getConfig("ultimo_envio") };
}

/* ==========================================================================
 *  AÇÕES · ALERTAS E CHAT
 * ========================================================================== */

function vk_acaoNotificacoes(p) {
  var s = vk_exigirSessao(p);
  var escopo = s.perfil === "Confecção" ? (s.codigo_confeccao || "SEM") : "ALL";
  var chave = "n:" + VK_VERSAO + ":" + vk_versaoDados() + ":" + vk_hojeISO() + ":" + escopo;

  var corpo = vk_cacheLer(chave, VK_CACHE_TTL.notificacoes, function () {
    return vk_montarNotificacoes(s);
  });
  corpo.ok = true;
  return corpo;
}

function vk_montarNotificacoes(s) {
  var pedidos = vk_pedidosVisiveis(s);
  var hoje = vk_hojeISO();
  var alertas = [];

  pedidos.forEach(function (r) {
    var st = VK_STATUS.indexOf(r.status) >= 0 ? r.status : "Pendente";
    if (st === "Entregue") return;

    var d = vk_diasAte(r.dt_entrega);
    var base = {
      chave: r.chave,
      pedido: r.pedido,
      cod_confec: r.cod_confec,
      confeccao: r.confeccao,
      codigo_confeccao: r.codigo_confeccao,
      dt_entrega: r.dt_entrega,
      status: st,
      dias: d
    };

    if (d !== null && d < 0 && st !== "Pronto") {
      alertas.push(vk_alerta("atrasado", 3, base,
        "Atrasado há " + Math.abs(d) + " dia(s)", "Entrega em " + vk_dataBR(r.dt_entrega)));
    } else if (d !== null && d <= 3 && st !== "Pronto") {
      alertas.push(vk_alerta("vence", 2, base,
        d === 0 ? "Entrega hoje" : "Entrega em " + d + " dia(s)",
        "Previsto para " + vk_dataBR(r.dt_entrega)));
    }
    if (String(r.prioridade) === "Alta" && st === "Pendente") {
      alertas.push(vk_alerta("prioridade", 1, base,
        "Prioridade alta ainda não iniciada", "Inicie a produção deste pedido"));
    }
    if (!r.codigo_confeccao || r.codigo_confeccao === "SEM-CONFECCAO") {
      alertas.push(vk_alerta("sem_confeccao", 1, base,
        "Pedido sem confecção vinculada", "Cadastre a confecção para direcionar o pedido"));
    }
  });

  alertas.sort(function (a, b) {
    if (b.severidade !== a.severidade) return b.severidade - a.severidade;
    return (a.dias === null ? 999 : a.dias) - (b.dias === null ? 999 : b.dias);
  });

  var por = vk_naoLidasPorCache(s);
  var naoLidas = Object.keys(por).reduce(function (t, k) { return t + por[k]; }, 0);

  return {
    alertas: alertas.slice(0, 300),
    total: alertas.length,
    nao_lidas: naoLidas,
    nao_lidas_por: por,
    ultimo_envio: vk_getConfig("ultimo_envio"),
    hoje: hoje
  };
}

function vk_alerta(tipo, severidade, base, titulo, detalhe) {
  var o = { tipo: tipo, severidade: severidade, titulo: titulo, detalhe: detalhe };
  Object.keys(base).forEach(function (k) { o[k] = base[k]; });
  return o;
}

function vk_acaoListarMensagens(p) {
  var s = vk_exigirSessao(p);
  var codigo = s.perfil === "Confecção" ? s.codigo_confeccao : vk_texto(p.codigo_confeccao);
  if (!codigo) throw vk_erro("Selecione uma confecção.", "VALIDACAO");

  var msgs = vk_lerObjetos(VK_ABAS.CHAT)
    .filter(function (r) { return r.codigo_confeccao === codigo; })
    .map(function (r) {
      return {
        id: r.id,
        de: r.de,
        para: r.para,
        autor_perfil: r.autor_perfil,
        mensagem: r.mensagem,
        data: r.data ? vk_iso(r.data) : "",
        lido: vk_bool(r.lido)
      };
    })
    .sort(function (a, b) { return a.data < b.data ? -1 : a.data > b.data ? 1 : 0; });

  var nomes = vk_mapaNomes();
  msgs.forEach(function (m) { m.de_nome = nomes[m.de] || m.de; });

  return { ok: true, mensagens: msgs.slice(-300), codigo_confeccao: codigo };
}

function vk_acaoEnviarMensagem(p) {
  var s = vk_exigirSessao(p);
  var codigo = s.perfil === "Confecção" ? s.codigo_confeccao : vk_texto(p.codigo_confeccao);
  var msg = String(p.mensagem || "").trim();
  if (!codigo) throw vk_erro("Selecione uma confecção.", "VALIDACAO");
  if (!msg) throw vk_erro("Mensagem vazia.", "VALIDACAO");
  if (msg.length > 2000) throw vk_erro("Mensagem muito longa (máx. 2000).", "VALIDACAO");

  var id = String(new Date().getTime()) + "-" + Math.floor(Math.random() * 10000);
  vk_anexar(VK_ABAS.CHAT, {
    id: id,
    codigo_confeccao: codigo,
    de: s.user,
    para: s.perfil === "Analista" ? codigo : "Analista",
    autor_perfil: s.perfil,
    mensagem: msg,
    data: new Date(),
    lido: false
  });
  vk_invalidarDados();
  vk_log(s.user, s.perfil, "chat", codigo);

  return { ok: true, id: id, data: new Date().toISOString() };
}

function vk_marcarLidasThread(s, codigo) {
  if (!codigo) return 0;
  return vk_atualizarOnde(VK_ABAS.CHAT, function (r) {
    var minha = s.perfil === "Confecção"
      ? r.autor_perfil !== "Confecção"
      : r.autor_perfil === "Confecção";
    return r.codigo_confeccao === codigo && minha && !vk_bool(r.lido);
  }, { lido: true });
}

function vk_acaoMarcarLidas(p) {
  var s = vk_exigirSessao(p);
  var codigo = s.perfil === "Confecção" ? s.codigo_confeccao : vk_texto(p.codigo_confeccao);
  var n = vk_marcarLidasThread(s, codigo);
  if (n) vk_invalidarDados();
  return { ok: true, marcadas: n };
}

/**
 * Sincronização do chat em UMA chamada.
 *
 * O cliente guarda a última linha lida e pede só o delta. A aba Chat é
 * append-only, então a posição da linha é um cursor estável (o id não é,
 * porque é timestamp + aleatório e a ordenação é pela data).
 *
 * `desde_linha` é o número da linha de DADOS (1 = primeira após o cabeçalho).
 * Ausente/0, planilha encolhida ou linha inválida -> carga completa (300).
 */
function vk_acaoSincronizarChat(p) {
  var s = vk_exigirSessao(p);
  var codigo = s.perfil === "Confecção" ? s.codigo_confeccao : vk_texto(p.codigo_confeccao);
  if (!codigo) throw vk_erro("Selecione uma confecção.", "VALIDACAO");

  var sh = vk_aba(VK_ABAS.CHAT);
  var total = Math.max(0, sh.getLastRow() - 1);

  var desde = parseInt(p.desde_linha, 10);
  var totalCli = parseInt(p.total_linhas, 10);
  var limite = parseInt(p.limite, 10);
  if (!(limite > 0)) limite = 100;
  limite = Math.min(limite, 300);

  var completo = !(desde >= 1) || isNaN(desde) || desde > total;
  // Planilha editada à mão (linha removida): o cursor do cliente não vale mais.
  if (!isNaN(totalCli) && totalCli > total) completo = true;

  var inicio, fim;
  if (completo) {
    inicio = Math.max(1, total - 299);
    fim = total;
  } else {
    inicio = desde + 1;
    fim = Math.min(total, inicio + limite - 1);
  }

  var cab = VK_ESQUEMA[VK_ABAS.CHAT];
  var linhas = [];
  if (total > 0 && fim >= inicio) {
    linhas = sh.getRange(inicio + 1, 1, fim - inicio + 1, cab.length).getValues();
  }

  var nomes = vk_mapaNomes();
  var idxLido = cab.indexOf("lido");
  var marcar = [];
  var mensagens = [];

  linhas.forEach(function (linha, i) {
    if (linha.join("") === "") return;
    var o = {};
    cab.forEach(function (h, j) { o[h] = linha[j]; });
    if (o.codigo_confeccao !== codigo) return;

    var lido = vk_bool(o.lido);
    mensagens.push({
      id: o.id,
      de: o.de,
      de_nome: nomes[o.de] || o.de,
      para: o.para,
      autor_perfil: o.autor_perfil,
      mensagem: o.mensagem,
      data: o.data ? vk_iso(o.data) : "",
      lido: lido,
      linha: inicio + i
    });
    if (!lido) marcar.push(i);
  });

  // Badge antes de marcar: depois do bump de versão esta leitura sairia do cache.
  var por = vk_naoLidasPorCache(s);
  var marcadas = 0;

  if (vk_bool(p.marcar_lidas)) {
    if (completo) {
      // Carga completa é rara (abrir a conversa): aproveita e marca tudo,
      // inclusive mensagens antigas fora da janela de 300.
      marcadas = vk_marcarLidasThread(s, codigo);
      if (marcadas) {
        mensagens.forEach(function (m) {
          if (s.perfil === "Confecção" ? m.autor_perfil !== "Confecção"
            : m.autor_perfil === "Confecção") m.lido = true;
        });
      }
    } else if (marcar.length && idxLido >= 0) {
      // Só os blocos contíguos: nunca reescreve a aba inteira.
      marcadas = vk_comLock(function () {
        var n = 0;
        var i = 0;
        while (i < marcar.length) {
          var ini = marcar[i];
          var fimi = ini;
          while (i + 1 < marcar.length && marcar[i + 1] === fimi + 1) {
            i++;
            fimi = marcar[i];
          }
          var bloco = [];
          for (var r = ini; r <= fimi; r++) bloco.push([true]);
          sh.getRange(inicio + ini + 1, idxLido + 1, bloco.length, 1).setValues(bloco);
          n += bloco.length;
          i++;
        }
        return n;
      });
      if (marcadas) {
        mensagens.forEach(function (m) {
          if (!m.lido && marcar.indexOf(m.linha - inicio) >= 0) m.lido = true;
        });
      }
    }
    if (marcadas) vk_invalidarDados();
  }

  if (marcadas && por[codigo]) {
    por[codigo] = Math.max(0, por[codigo] - marcadas);
  }
  var naoLidas = Object.keys(por).reduce(function (t, k) { return t + por[k]; }, 0);

  return {
    ok: true,
    codigo_confeccao: codigo,
    modo: completo ? "completo" : "incremental",
    cursor: { ultima_linha: fim, total_linhas: total },
    mensagens: mensagens,
    tem_mais: !completo && fim < total,
    marcadas: marcadas,
    nao_lidas: naoLidas,
    nao_lidas_por: por,
    servidor_em: new Date().toISOString()
  };
}

function vk_naoLidas(s) {
  var mapa = vk_naoLidasPor(s);
  return Object.keys(mapa).reduce(function (total, k) { return total + mapa[k]; }, 0);
}

function vk_naoLidasPorCache(s) {
  var escopo = s.perfil === "Confecção"
    ? "C:" + (s.codigo_confeccao || "")
    : "A";
  return vk_cacheLer("nl:" + VK_VERSAO + ":" + vk_versaoDados() + ":" + escopo,
    VK_CACHE_TTL.naolidas, function () { return vk_naoLidasPor(s); });
}

/** Mensagens não lidas agrupadas por código de confecção (usado no chat). */
function vk_naoLidasPor(s) {
  var mapa = {};
  vk_lerObjetos(VK_ABAS.CHAT).forEach(function (r) {
    if (vk_bool(r.lido)) return;
    var minha = s.perfil === "Confecção"
      ? (r.codigo_confeccao === s.codigo_confeccao && r.autor_perfil !== "Confecção")
      : (r.autor_perfil === "Confecção");
    if (minha) {
      var k = r.codigo_confeccao || "SEM-CONFECCAO";
      mapa[k] = (mapa[k] || 0) + 1;
    }
  });
  return mapa;
}

/* ==========================================================================
 *  AÇÕES · ADMINISTRAÇÃO (Analista)
 * ========================================================================== */

function vk_acaoListarUsuarios(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var nomes = {};
  vk_lerObjetos(VK_ABAS.CONFECCOES).forEach(function (c) { nomes[c.codigo] = c.nome; });

  var usuarios = vk_lerObjetos(VK_ABAS.USUARIOS).map(function (u) {
    return {
      user: u.user,
      nome: u.nome || u.user,
      perfil: u.perfil,
      codigo_confeccao: u.codigo_confeccao || "",
      nome_confeccao: nomes[u.codigo_confeccao] || "",
      ativo: vk_bool(u.ativo),
      criado_em: u.criado_em ? vk_iso(u.criado_em) : "",
      ultimo_login: u.ultimo_login ? vk_iso(u.ultimo_login) : ""
    };
  }).sort(function (a, b) {
    if (a.perfil !== b.perfil) return a.perfil === "Analista" ? -1 : 1;
    return String(a.nome).localeCompare(String(b.nome));
  });

  return { ok: true, usuarios: usuarios };
}

function vk_acaoCriarUsuario(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var user = vk_texto(p.user).toLowerCase();
  var senha = String(p.senha || "");
  var perfil = vk_texto(p.perfil);
  var codigo = vk_texto(p.codigo_confeccao);

  if (!/^[a-z0-9._-]{3,40}$/.test(user)) throw vk_erro("Usuário inválido (3-40 caracteres: a-z 0-9 . _ -).", "VALIDACAO");
  if (senha.length < 6) throw vk_erro("Senha deve ter ao menos 6 caracteres.", "VALIDACAO");
  if (["Analista", "Confecção"].indexOf(perfil) < 0) throw vk_erro("Perfil inválido.", "VALIDACAO");
  if (perfil === "Confecção" && !codigo) throw vk_erro("Selecione a confecção do usuário.", "VALIDACAO");
  if (vk_buscarUsuario(user)) throw vk_erro("Já existe um usuário com esse login.", "DUPLICADO");

  var salt = Utilities.getUuid();
  vk_anexar(VK_ABAS.USUARIOS, {
    user: user,
    nome: vk_texto(p.nome) || user,
    senha_hash: vk_hash(senha, salt),
    salt: salt,
    perfil: perfil,
    codigo_confeccao: perfil === "Confecção" ? codigo : "",
    ativo: true,
    criado_em: new Date(),
    ultimo_login: ""
  });
  vk_invalidarUsuarios();
  vk_log(s.user, s.perfil, "criar_usuario", user + " (" + perfil + ")");

  return { ok: true, user: user };
}

function vk_acaoAtualizarUsuario(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var user = vk_texto(p.user).toLowerCase();
  var alvo = vk_buscarUsuario(user);
  if (!alvo) throw vk_erro("Usuário não encontrado.", "NAO_ENCONTRADO");

  var patch = {};
  if (p.nome !== undefined) patch.nome = vk_texto(p.nome) || user;
  if (p.perfil !== undefined) {
    if (["Analista", "Confecção"].indexOf(p.perfil) < 0) throw vk_erro("Perfil inválido.", "VALIDACAO");
    patch.perfil = p.perfil;
  }
  if (p.codigo_confeccao !== undefined) patch.codigo_confeccao = vk_texto(p.codigo_confeccao);
  if (p.ativo !== undefined) patch.ativo = vk_bool(p.ativo);
  if (p.senha) {
    if (String(p.senha).length < 6) throw vk_erro("Senha deve ter ao menos 6 caracteres.", "VALIDACAO");
    var salt = Utilities.getUuid();
    patch.salt = salt;
    patch.senha_hash = vk_hash(String(p.senha), salt);
  }

  if (patch.perfil === "Analista") patch.codigo_confeccao = "";
  if (patch.perfil === "Confecção" && !(patch.codigo_confeccao || alvo.codigo_confeccao)) {
    throw vk_erro("Selecione a confecção do usuário.", "VALIDACAO");
  }

  vk_atualizarOnde(VK_ABAS.USUARIOS, function (r) { return r.user === user; }, patch);

  if (patch.ativo === false || patch.senha) {
    vk_excluirOnde(VK_ABAS.SESSOES, function (r) { return r.user === user; });
  }
  vk_invalidarUsuarios();
  vk_log(s.user, s.perfil, "atualizar_usuario", user);

  return { ok: true };
}

function vk_acaoExcluirUsuario(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var user = vk_texto(p.user).toLowerCase();
  if (user === s.user) throw vk_erro("Você não pode excluir o próprio usuário.", "VALIDACAO");
  if (user === "admin") throw vk_erro("O usuário admin não pode ser excluído.", "VALIDACAO");
  if (!vk_buscarUsuario(user)) throw vk_erro("Usuário não encontrado.", "NAO_ENCONTRADO");

  vk_excluirOnde(VK_ABAS.USUARIOS, function (r) { return r.user === user; });
  vk_excluirOnde(VK_ABAS.SESSOES, function (r) { return r.user === user; });
  vk_invalidarUsuarios();
  vk_log(s.user, s.perfil, "excluir_usuario", user);

  return { ok: true };
}

function vk_acaoListarConfeccoes(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var contagem = {};
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) {
    var k = r.codigo_confeccao || "";
    contagem[k] = (contagem[k] || 0) + 1;
  });

  var lista = vk_lerObjetos(VK_ABAS.CONFECCOES).map(function (c) {
    return {
      codigo: c.codigo,
      nome: c.nome,
      aliases: c.aliases || "",
      ativo: vk_bool(c.ativo),
      pedidos: contagem[c.codigo] || 0,
      criado_em: c.criado_em ? vk_iso(c.criado_em) : ""
    };
  }).sort(function (a, b) { return String(a.nome).localeCompare(String(b.nome)); });

  // Inclui códigos presentes nos pedidos mas ausentes no cadastro
  var cadastrados = {};
  lista.forEach(function (c) { cadastrados[c.codigo] = true; });
  vk_lerObjetos(VK_ABAS.PEDIDOS).forEach(function (r) {
    var k = r.codigo_confeccao;
    if (k && !cadastrados[k]) {
      cadastrados[k] = true;
      lista.push({
        codigo: k, nome: r.confeccao || k, aliases: "", ativo: true,
        pedidos: contagem[k] || 0, criado_em: ""
      });
    }
  });

  return { ok: true, confeccoes: lista };
}

function vk_acaoAtualizarConfeccao(p) {
  var s = vk_exigirSessao(p);
  if (s.perfil !== "Analista") throw vk_erro("Sem permissão.", "SEM_PERMISSAO");

  var codigo = vk_texto(p.codigo);
  if (!codigo) throw vk_erro("Informe o código da confecção.", "VALIDACAO");

  var patch = {};
  if (p.nome !== undefined) patch.nome = vk_texto(p.nome);
  if (p.aliases !== undefined) patch.aliases = vk_texto(p.aliases);
  if (p.ativo !== undefined) patch.ativo = vk_bool(p.ativo);

  var existe = false;
  vk_lerObjetos(VK_ABAS.CONFECCOES).forEach(function (c) { if (c.codigo === codigo) existe = true; });

  if (!existe) {
    vk_anexar(VK_ABAS.CONFECCOES, {
      codigo: codigo,
      nome: patch.nome || codigo,
      aliases: patch.aliases || "",
      ativo: patch.ativo !== undefined ? patch.ativo : true,
      criado_em: new Date()
    });
  } else {
    vk_atualizarOnde(VK_ABAS.CONFECCOES, function (c) { return c.codigo === codigo; }, patch);
  }

  // Renomeia pedidos existentes
  if (patch.nome) {
    vk_atualizarOnde(VK_ABAS.PEDIDOS, function (r) { return r.codigo_confeccao === codigo; },
      { confeccao: patch.nome });
  }

  vk_invalidarDados();
  vk_log(s.user, s.perfil, "atualizar_confeccao", codigo);
  return { ok: true, codigo: codigo };
}

/* ==========================================================================
 *  NÚCLEO · VÍNCULO DE CONFECÇÃO
 * ========================================================================== */

/**
 * Gera o código estável da confecção.
 * "J.C. MACEDO'S INDÚSTRIA" -> "J C MACEDO S INDUSTRIA"
 */
function vk_gerarCodigoConfeccao(nome) {
  var s = vk_semAcento(nome).toUpperCase();
  s = s.replace(/[^A-Z0-9]+/g, " ").replace(/\s+/g, " ").trim();
  if (!s) return "SEM-CONFECCAO";
  return s.replace(/ /g, "-").substring(0, 60);
}

function vk_semAcento(txt) {
  var mapa = {
    "Á": "A", "À": "A", "Ã": "A", "Â": "A", "Ä": "A",
    "É": "E", "È": "E", "Ê": "E", "Ë": "E",
    "Í": "I", "Ì": "I", "Î": "I", "Ï": "I",
    "Ó": "O", "Ò": "O", "Õ": "O", "Ô": "O", "Ö": "O",
    "Ú": "U", "Ù": "U", "Û": "U", "Ü": "U",
    "Ç": "C", "Ñ": "N",
    "á": "a", "à": "a", "ã": "a", "â": "a", "ä": "a",
    "é": "e", "è": "e", "ê": "e", "ë": "e",
    "í": "i", "ì": "i", "î": "i", "ï": "i",
    "ó": "o", "ò": "o", "õ": "o", "ô": "o", "ö": "o",
    "ú": "u", "ù": "u", "û": "u", "ü": "u",
    "ç": "c", "ñ": "n"
  };
  return String(txt || "").replace(/[^\u0000-\u007E]/g, function (ch) {
    return mapa[ch] !== undefined ? mapa[ch] : ch;
  });
}

function vk_resolverCodigoConfeccao(nome, mapa) {
  var chave = vk_chaveNome(nome);
  if (mapa.porNome[chave]) return mapa.porNome[chave];

  var codigo = vk_gerarCodigoConfeccao(nome);
  var existente = mapa.porCodigo[codigo];

  if (!existente) {
    vk_anexar(VK_ABAS.CONFECCOES, {
      codigo: codigo,
      nome: nome,
      aliases: "",
      ativo: true,
      criado_em: new Date()
    });
    mapa.porCodigo[codigo] = { codigo: codigo, nome: nome, aliases: "" };
  } else if (!mapa.porCodigo[codigo].nome) {
    mapa.porCodigo[codigo].nome = nome;
    vk_atualizarOnde(VK_ABAS.CONFECCOES, function (c) { return c.codigo === codigo; }, { nome: nome });
  }

  mapa.porNome[chave] = codigo;
  return codigo;
}

function vk_mapaConfeccoes() {
  var mapa = { porNome: {}, porCodigo: {} };
  vk_lerObjetos(VK_ABAS.CONFECCOES).forEach(function (c) {
    var item = { codigo: c.codigo, nome: c.nome, aliases: c.aliases || "" };
    mapa.porCodigo[c.codigo] = item;
    mapa.porNome[vk_chaveNome(c.nome)] = c.codigo;
    if (c.aliases) {
      String(c.aliases).split("|").forEach(function (a) {
        if (vk_texto(a)) mapa.porNome[vk_chaveNome(a)] = c.codigo;
      });
    }
  });
  return mapa;
}

function vk_chaveNome(nome) {
  return vk_semAcento(nome).toUpperCase().replace(/[^A-Z0-9]/g, "");
}

function vk_buscarConfeccao(codigo) {
  if (!codigo) return null;
  var achou = null;
  vk_lerObjetos(VK_ABAS.CONFECCOES).forEach(function (c) { if (c.codigo === codigo) achou = c; });
  return achou;
}

/* ==========================================================================
 *  NÚCLEO · SESSÃO E PERMISSÕES
 * ========================================================================== */

function vk_exigirSessao(p) {
  var token = vk_texto(p && p.token);
  if (!token) throw vk_erro("Sessão ausente. Faça login.", "SESSAO_INVALIDA");

  var s = vk_cacheLer(vk_chaveSessao(token), VK_CACHE_TTL.sessao, function () {
    var achou = null;
    vk_lerObjetos(VK_ABAS.SESSOES).forEach(function (r) { if (r.token === token) achou = r; });
    if (!achou) return null;

    var expira = achou.expira_em instanceof Date ? achou.expira_em : new Date(achou.expira_em);
    var ms = expira && !isNaN(expira.getTime()) ? expira.getTime() : 0;
    if (!ms || ms < new Date().getTime()) return null;

    var u = vk_buscarUsuarioAtivo(achou.user);
    if (!u || !u.ativo) return null;

    // Renovação deslizante (só grava se faltar menos de 6h)
    if (ms - new Date().getTime() < 6 * 3600 * 1000) {
      var nova = new Date(new Date().getTime() + VK_SESSAO_HORAS * 3600 * 1000);
      vk_atualizarOnde(VK_ABAS.SESSOES, function (r) { return r.token === token; },
        { expira_em: nova });
      ms = nova.getTime();
    }

    return {
      token: token,
      user: u.user,
      nome: u.nome || u.user,
      perfil: u.perfil,
      codigo_confeccao: u.codigo_confeccao || "",
      expira_em: ms
    };
  });

  // A sessão pode ter vencido depois de entrar no cache.
  if (!s || !s.expira_em || s.expira_em < new Date().getTime()) {
    vk_cacheApagar([vk_chaveSessao(token)]);
    throw vk_erro("Sessão expirada. Faça login novamente.", "SESSAO_INVALIDA");
  }
  return s;
}

function vk_loginSemSessao(user, senha) {
  var u = vk_buscarUsuario(vk_texto(user));
  if (!u || !vk_bool(u.ativo) || vk_hash(String(senha || ""), u.salt) !== String(u.senha_hash)) {
    throw vk_erro("Usuário ou senha inválidos.", "CREDENCIAIS");
  }
  return {
    user: u.user,
    nome: u.nome || u.user,
    perfil: u.perfil,
    codigo_confeccao: u.codigo_confeccao || ""
  };
}

function vk_mapaUsuarios() {
  return vk_cacheLer("u:" + VK_VERSAO + ":" + vk_versaoUsuarios(), VK_CACHE_TTL.usuarios, function () {
    var mapa = {};
    vk_lerObjetos(VK_ABAS.USUARIOS).forEach(function (r) {
      mapa[String(r.user).toLowerCase()] = {
        user: r.user,
        nome: r.nome || r.user,
        perfil: r.perfil,
        codigo_confeccao: r.codigo_confeccao || "",
        ativo: vk_bool(r.ativo)
      };
    });
    return mapa;
  });
}

/** Usuário (sem hash/salt) para validar sessão sem reler a aba. */
function vk_buscarUsuarioAtivo(user) {
  var mapa = vk_mapaUsuarios();
  return mapa[String(user || "").toLowerCase()] || null;
}

/** user -> nome de exibição, usado no chat e no resumo. */
function vk_mapaNomes() {
  var mapa = vk_mapaUsuarios();
  var nomes = {};
  Object.keys(mapa).forEach(function (k) { nomes[mapa[k].user] = mapa[k].nome; });
  return nomes;
}

function vk_buscarUsuario(user) {
  var alvo = null;
  var busca = vk_texto(user).toLowerCase();
  vk_lerObjetos(VK_ABAS.USUARIOS).forEach(function (r) {
    if (String(r.user).toLowerCase() === busca) alvo = r;
  });
  return alvo;
}

function vk_limparSessoesVencidas() {
  var agora = new Date().getTime();
  vk_excluirOnde(VK_ABAS.SESSOES, function (r) {
    var exp = r.expira_em instanceof Date ? r.expira_em : new Date(r.expira_em);
    return !exp || isNaN(exp.getTime()) || exp.getTime() < agora;
  });
}

function vk_pedidosVisiveis(s) {
  var todos = vk_lerObjetos(VK_ABAS.PEDIDOS);
  if (s.perfil === "Confecção") {
    return todos.filter(function (r) { return r.codigo_confeccao === s.codigo_confeccao; });
  }
  return todos;
}

/* ==========================================================================
 *  NÚCLEO · PLANILHA
 * ========================================================================== */

function vk_aba(nome) {
  var ss = vkPlanilha();
  var sh = ss.getSheetByName(nome);
  if (!sh) {
    sh = ss.insertSheet(nome);
    // Aba nova: cria o cabeçalho uma única vez.
    if (VK_ESQUEMA[nome]) vk_garantirCabecalho(sh, VK_ESQUEMA[nome]);
  } else if (VK_ESQUEMA[nome] && sh.getLastColumn() < VK_ESQUEMA[nome].length) {
    // Planilha antiga que ganhou coluna nova (ex.: qtd_quebra). getLastColumn
    // é metadado barato; a leitura da faixa só acontece quando falta coluna.
    vk_garantirCabecalho(sh, VK_ESQUEMA[nome]);
  }
  return sh;
}

function vk_lerObjetos(nome) {
  var sh = vk_aba(nome);
  if (!sh || typeof sh.getLastRow !== "function") {
    throw new Error(
      "Conflito de funções: o Code.gs está no MESMO projeto Apps Script do VisualfilCloud.gs " +
      "(ambos definem vk_aba). Use projetos separados — um para o Cloud, outro para o Kanban — " +
      "apontando ambos para a mesma planilha via VK_SPREADSHEET_ID."
    );
  }
  var ultima = sh.getLastRow();
  if (ultima < 2) return [];
  var cab = VK_ESQUEMA[nome] || sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
  var valores = sh.getRange(2, 1, ultima - 1, cab.length).getValues();
  var vazia = true;
  var out = valores.map(function (linha) {
    var o = {};
    cab.forEach(function (h, i) { o[h] = linha[i]; });
    if (linha.join("") !== "") vazia = false;
    return o;
  });
  return vazia ? [] : out;
}

function vk_anexar(nome, obj) {
  return vk_comLock(function () {
    var sh = vk_aba(nome);
    var cab = VK_ESQUEMA[nome];
    sh.appendRow(cab.map(function (h) { return obj[h] !== undefined ? obj[h] : ""; }));
  });
}

function vk_atualizarOnde(nome, filtro, patch) {
  return vk_comLock(function () {
    var sh = vk_aba(nome);
    var cab = VK_ESQUEMA[nome] || sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
    var ultima = sh.getLastRow();
    if (ultima < 2) return 0;

    var valores = sh.getRange(2, 1, ultima - 1, cab.length).getValues();
    var alterados = 0;

    valores.forEach(function (linha, i) {
      var o = {};
      cab.forEach(function (h, j) { o[h] = linha[j]; });
      if (!filtro(o)) return;
      Object.keys(patch).forEach(function (k) {
        var j = cab.indexOf(k);
        if (j >= 0) linha[j] = patch[k];
      });
      alterados++;
    });

    if (alterados) sh.getRange(2, 1, valores.length, cab.length).setValues(valores);
    return alterados;
  });
}

function vk_excluirOnde(nome, filtro) {
  return vk_comLock(function () {
    var sh = vk_aba(nome);
    var cab = VK_ESQUEMA[nome];
    var ultima = sh.getLastRow();
    if (ultima < 2) return 0;

    var valores = sh.getRange(2, 1, ultima - 1, cab.length).getValues();
    var mantidas = [];
    valores.forEach(function (linha) {
      var o = {};
      cab.forEach(function (h, i) { o[h] = linha[i]; });
      if (!filtro(o) && linha.join("") !== "") mantidas.push(linha);
    });

    var removidas = valores.length - mantidas.length;
    if (!removidas) return 0;

    sh.getRange(2, 1, valores.length, cab.length).clearContent();
    if (mantidas.length) sh.getRange(2, 1, mantidas.length, cab.length).setValues(mantidas);
    return removidas;
  });
}

function vk_substituirLinhas(nome, linhas) {
  return vk_comLock(function () {
    var sh = vk_aba(nome);
    var cab = VK_ESQUEMA[nome];
    var ultima = sh.getLastRow();
    if (ultima > 1) sh.getRange(2, 1, ultima - 1, cab.length).clearContent();
    if (!linhas.length) return;

    var valores = linhas.map(function (o) {
      return cab.map(function (h) { return o[h] !== undefined ? o[h] : ""; });
    });
    sh.getRange(2, 1, valores.length, cab.length).setValues(valores);
  });
}

function vk_mapaConfig() {
  return vk_cacheLer("cfg:" + VK_VERSAO + ":" + vk_versaoDados(), VK_CACHE_TTL.config, function () {
    var mapa = {};
    vk_lerObjetos(VK_ABAS.CONFIG).forEach(function (r) { mapa[r.chave] = r.valor; });
    return mapa;
  });
}

function vk_getConfig(chave) {
  var valor = vk_mapaConfig()[chave];
  return valor === "" || valor === null || valor === undefined ? "" : String(valor);
}

function vk_setConfig(chave, valor) {
  var existe = false;
  vk_atualizarOnde(VK_ABAS.CONFIG, function (r) {
    if (r.chave === chave) { existe = true; return true; }
    return false;
  }, { valor: valor });
  if (!existe) vk_anexar(VK_ABAS.CONFIG, { chave: chave, valor: valor });
  // Config entra na chave dos snapshots: sem o bump, o resumo continuaria
  // anunciando o "último envio" anterior.
  vk_invalidarDados();
}

function vk_log(user, perfil, acao, detalhe) {
  vk_anexar(VK_ABAS.LOG, {
    data: new Date(),
    user: user,
    perfil: perfil,
    acao: acao,
    detalhe: detalhe
  });
  var sh = vk_aba(VK_ABAS.LOG);
  if (sh.getLastRow() > VK_MAX_LOG) {
    sh.deleteRows(2, Math.min(1000, sh.getLastRow() - VK_MAX_LOG + 1000));
  }
}

/* ==========================================================================
 *  NÚCLEO · UTILITÁRIOS
 * ========================================================================== */

function vk_hash(senha, salt) {
  var bytes = Utilities.computeDigest(
    Utilities.DigestAlgorithm.SHA_256,
    String(salt) + "::" + String(senha),
    Utilities.Charset.UTF_8
  );
  return bytes.map(function (b) {
    var v = (b & 0xFF).toString(16);
    return v.length === 1 ? "0" + v : v;
  }).join("");
}

function vk_erro(mensagem, codigo) {
  return { message: mensagem, codigo: codigo || "ERRO" };
}

function vk_pegar(obj, chaves) {
  for (var i = 0; i < chaves.length; i++) {
    var v = obj[chaves[i]];
    if (v !== undefined && v !== null && v !== "") return v;
  }
  return "";
}

function vk_texto(v) {
  return v === null || v === undefined ? "" : String(v).trim();
}

function vk_numero(v) {
  if (v === null || v === undefined || v === "") return 0;
  if (typeof v === "number") return isNaN(v) ? 0 : v;
  var s = String(v).trim().replace(/[R$\s]/g, "");
  if (s.indexOf(",") >= 0 && s.indexOf(".") >= 0) {
    s = s.replace(/\./g, "").replace(",", ".");
  } else if (s.indexOf(",") >= 0) {
    s = s.replace(",", ".");
  }
  var n = Number(s);
  return isNaN(n) ? 0 : n;
}

function vk_bool(v) {
  return v === true || v === "true" || v === "TRUE" || v === "Sim" || v === "SIM" ||
    v === 1 || v === "1" || v === "verdadeiro";
}

function vk_jsonResidual(item) {
  try { return JSON.stringify(item); } catch (e) { return "{}"; }
}

function vk_parseJson(txt, padrao) {
  try { return JSON.parse(txt); } catch (e) { return padrao; }
}

function vk_agora() {
  return vk_iso(new Date()) + " " + Utilities.formatDate(new Date(), vk_tz(), "HH:mm:ss");
}

function vk_tz() {
  try { return vkPlanilha().getSpreadsheetTimeZone(); }
  catch (e) { return Session.getScriptTimeZone(); }
}

function vk_hojeISO() {
  return Utilities.formatDate(new Date(), vk_tz(), "yyyy-MM-dd");
}

function vk_iso(v) {
  if (!v) return "";
  if (Object.prototype.toString.call(v) === "[object Date]") {
    if (isNaN(v.getTime())) return "";
    return v.toISOString();
  }
  return String(v);
}

function vk_dataISO(v) {
  if (!v) return "";
  if (Object.prototype.toString.call(v) === "[object Date]") {
    if (isNaN(v.getTime())) return "";
    return Utilities.formatDate(v, vk_tz(), "yyyy-MM-dd");
  }
  var s = String(v).trim();
  var m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})/);
  if (m) {
    var ano = m[3].length === 2 ? "20" + m[3] : m[3];
    return ano + "-" + vk_pad(m[2]) + "-" + vk_pad(m[1]);
  }
  m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (m) return m[1] + "-" + vk_pad(m[2]) + "-" + vk_pad(m[3]);
  return "";
}

function vk_dataBR(iso) {
  if (!iso) return "";
  var m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? m[3] + "/" + m[2] + "/" + m[1] : String(iso);
}

function vk_diasAte(iso) {
  if (!iso) return null;
  var m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return null;
  var alvo = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).getTime();
  var hoje = new Date(vk_hojeISO().replace(/-/g, "/")).getTime();
  return Math.round((alvo - hoje) / 86400000);
}

function vk_pad(n) {
  n = String(n);
  return n.length === 1 ? "0" + n : n;
}
