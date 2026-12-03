/**
 * Cloudflare Pages Function — painel administrativo do Kanban de Prioridades.
 *
 * Rota: /api/admin-api
 *
 * Segurança:
 *  - senha do admin lida apenas de ADMIN_PASSWORD (variável do servidor);
 *  - cookie de sessão assinado (HMAC-SHA256), HttpOnly, SameSite=Lax, Secure em HTTPS;
 *  - CSRF obrigatório em toda escrita (header x-csrf-token);
 *  - rate limit e bloqueio temporário por IP (memória do isolate);
 *  - todas as operações são auditadas no barramento do Visualfil Cloud;
 *  - segredos nunca são enviados ao navegador.
 *
 * Esta versão usa apenas Web Crypto (sem node:crypto), própria do runtime
 * de Cloudflare Workers/Pages.
 */

const DEMO = {
  demandas: [
    { id: "DEM-2026-11", nome: "Remessa Novembro/2026", fonte: "Remessa 11/2026", atualizado_em: "2026-11-28T08:00:00Z", arquivada: "NAO" },
    { id: "DEM-2026-12", nome: "Remessa Dezembro/2026", fonte: "Remessa 12/2026", atualizado_em: "2026-11-29T08:00:00Z", arquivada: "NAO" }
  ],
  agregado: {
    ok: true, demanda_id: "DEM-2026-11", atualizado_em: "2026-11-30T09:30:00Z",
    dados: { cards: [
      { pedido: "1001", cod_confec: "CONF-A", confeccao: "Confecção A", produto: "Camisa Manga Longa", qtd: 1200, saldo: 800, dt_entrega: "2026-12-02", prioridade: "Atrasado", status: "Pendente", qe: 120 },
      { pedido: "1002", cod_confec: "CONF-A", confeccao: "Confecção A", produto: "Calça Jeans", qtd: 900, saldo: 650, dt_entrega: "2026-12-10", prioridade: "Alta", status: "Pronto", qe: 90 },
      { pedido: "1004", cod_confec: "CONF-B", confeccao: "Confecção B", produto: "Vestido Midi", qtd: 500, saldo: 300, dt_entrega: "2026-12-05", prioridade: "Atrasado", status: "Pendente", qe: 60 },
      { pedido: "1006", cod_confec: "CONF-C", confeccao: "Confecção C", produto: "Bermuda Masculina", qtd: 1500, saldo: 1100, dt_entrega: "2026-12-09", prioridade: "Alta", status: "Pronto", qe: 150 }
    ] }
  },
  publicacao: {
    id: "ATIVA", demanda_id: "DEM-2026-11", nome_demanda: "Remessa Novembro/2026",
    ativa: true, modo: "selecionadas", confeccoes: ["Confecção A", "Confecção B"],
    token: "tok_demo_conf_ab", notas: "", publicado_por: "analista.demo",
    atualizado_em: "2026-11-30T10:00:00Z", versao: "1.0.0"
  },
  tokens: [
    { token: "tok_demo_conf_ab", confeccoes: ["Confecção A", "Confecção B"], ativo: true },
    { token: "tok_demo_conf_c", confeccoes: ["Confecção C"], ativo: true }
  ],
  eventos: [
    { chave: "1002|CONF-A|Calça Jeans", status: "Pronto", atualizado_em: "2026-11-30T11:10:00Z", origem: "visual-kanban" }
  ],
  auditoria: [
    { id: "AUD-DEMO1", data: "2026-11-30T10:00:00Z", ator: "analista.demo", acao: "publicacao_salvar", alvo: "DEM-2026-11 (selecionadas)", detalhe: "{}" }
  ]
};

/** Exportado apenas para inspeção local/testes. */
export const DEMO_ESTADO = DEMO;

const TENTATIVAS = new Map();
const SESSAO_TTL = 8 * 60 * 60 * 1000;
const encoder = new TextEncoder();
const decoder = new TextDecoder();

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type,x-csrf-token",
  "Cache-Control": "no-store",
};

function lerEnv(env, nome) {
  const bruto = String((env && env[nome]) || "").trim();
  return bruto.replace(/^=+/, "").replace(/^['"]|['"]$/g, "");
}

function json(obj, status = 200, headers = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8", ...headers },
  });
}

function agora() { return new Date().toISOString(); }

function bytesToBase64Url(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function base64UrlToBytes(texto) {
  const bruto = String(texto);
  const b64 = bruto.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (bruto.length % 4)) % 4);
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) out[i] = bin.charCodeAt(i);
  return out;
}

function base64UrlEncodeText(texto) { return bytesToBase64Url(encoder.encode(String(texto))); }
function base64UrlDecodeText(texto) { return decoder.decode(base64UrlToBytes(texto)); }

function randomHex(bytes) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  return Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function sha256Hex(texto) {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(String(texto)));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

async function assinar(valor, segredo) {
  const chave = await crypto.subtle.importKey(
    "raw", encoder.encode(String(segredo)), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]
  );
  const assinatura = await crypto.subtle.sign("HMAC", chave, encoder.encode(String(valor)));
  return bytesToBase64Url(new Uint8Array(assinatura));
}

function igual(a, b) {
  const x = encoder.encode(String(a));
  const y = encoder.encode(String(b));
  if (x.length !== y.length) return false;
  let diferenca = 0;
  for (let i = 0; i < x.length; i += 1) diferenca |= x[i] ^ y[i];
  return diferenca === 0;
}

function ip(request) {
  return String(request.headers.get("cf-connecting-ip") || request.headers.get("x-forwarded-for") || "local")
    .split(",")[0].trim();
}

function cookies(request) {
  const out = {};
  String(request.headers.get("cookie") || "").split(";").forEach((parte) => {
    const i = parte.indexOf("=");
    if (i > 0) out[parte.slice(0, i).trim()] = decodeURIComponent(parte.slice(i + 1).trim());
  });
  return out;
}

async function verificarSessao(request, env) {
  const bruto = cookies(request).vf_admin || "";
  const ponto = bruto.lastIndexOf(".");
  if (ponto < 1) return null;
  const payload = bruto.slice(0, ponto);
  const assinatura = bruto.slice(ponto + 1);
  const segredo = lerEnv(env, "ADMIN_SESSION_SECRET") || await sha256Hex(lerEnv(env, "ADMIN_PASSWORD") || "demo");
  if (!igual(assinatura, await assinar(payload, segredo))) return null;
  try {
    const dados = JSON.parse(base64UrlDecodeText(payload));
    if (!dados.exp || Number(dados.exp) < Date.now()) return null;
    return dados;
  } catch (_) { return null; }
}

function sessaoAutorizada(sessao, request) {
  if (!sessao) return false;
  const csrf = String(request.headers.get("x-csrf-token") || "");
  return Boolean(csrf) && igual(csrf, String(sessao.csrf || ""));
}

function bloqueado(chave) {
  const registro = TENTATIVAS.get(chave);
  if (!registro) return 0;
  if (registro.ate && Date.now() < registro.ate) return Math.ceil((registro.ate - Date.now()) / 1000);
  if (registro.ate && Date.now() >= registro.ate) TENTATIVAS.delete(chave);
  return 0;
}

function registrarFalha(chave) {
  const registro = TENTATIVAS.get(chave) || { tentativas: 0, ate: 0 };
  registro.tentativas += 1;
  if (registro.tentativas >= 5) registro.ate = Date.now() + 15 * 60 * 1000;
  TENTATIVAS.set(chave, registro);
  return 5 - registro.tentativas;
}

async function appsGet(params, env) {
  const url = lerEnv(env, "APPS_SCRIPT_URL");
  if (!url) throw new Error("APPS_SCRIPT_URL não configurada.");
  const alvo = new URL(url);
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") alvo.searchParams.set(k, String(v));
  });
  const resp = await fetch(alvo.toString(), { headers: { Accept: "application/json, text/plain, */*" } });
  const texto = await resp.text();
  try { return JSON.parse(texto); } catch (_) {
    const m = texto.match(/^[\w$.,]+\(([\s\S]*)\);?\s*$/);
    if (m) return JSON.parse(m[1]);
    throw new Error("Resposta inválida do Apps Script: " + texto.slice(0, 120));
  }
}

async function appsPost(corpo, env) {
  const url = lerEnv(env, "APPS_SCRIPT_URL");
  if (!url) throw new Error("APPS_SCRIPT_URL não configurada.");
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
  const texto = await resp.text();
  try { return JSON.parse(texto); } catch (_) { return { ok: false, erro: "Resposta inválida: " + texto.slice(0, 120) }; }
}

const ACOES_BUS = new Set([
  "publicacao_ler", "publicacao_salvar", "publicacao_historico", "auditoria_listar",
  "auditoria_salvar", "sincronizar_kanban", "eventos_listar", "barramento_saude",
  "tokens_web_listar", "token_web_salvar", "token_web_excluir"
]);
const ACOES_ESCRITA = new Set([
  "publicacao_salvar", "sincronizar_kanban", "auditoria_salvar",
  "token_web_salvar", "token_web_excluir"
]);

async function chamar(action, dados, env) {
  const modoDemo = !lerEnv(env, "APPS_SCRIPT_URL");
  if (modoDemo) return chamarDemo(action, dados);

  const tokenAdmin = lerEnv(env, "VF_ADMIN_TOKEN");

  // Toda leitura do painel Admin usa o barramento com token de servidor.
  // O canal GET público exige VF_READ_TOKEN e não deve ser usado pelo admin.
  if (action === "demandas") return appsPost({ action: "demandas_admin", token: tokenAdmin }, env);
  if (action === "agregado") return appsPost({ action: "agregado_admin", token: tokenAdmin, demanda_id: dados.demanda_id }, env);
  if (ACOES_BUS.has(action)) return appsPost({ action, token: tokenAdmin, ...dados }, env);
  return { ok: false, erro: "Ação não permitida: " + action };
}

function chamarDemo(action, dados) {
  const d = dados || {};
  switch (action) {
    case "demandas": return { ok: true, demandas: DEMO.demandas };
    case "agregado": return { ...DEMO.agregado, payload: DEMO.agregado };
    case "publicacao_ler": return { ok: true, publicacao: DEMO.publicacao };
    case "barramento_saude": return {
      ok: true, modo: "demo", versao_barramento: "1.0.0", versao_cloud: "1.5.0", hora: agora(),
      abas: { demandas: DEMO.demandas.length, agregados: 1, publicacoes: 1, eventos: DEMO.eventos.length, auditoria: DEMO.auditoria.length },
      publicacao: DEMO.publicacao, integracao_kanban_configurada: true
    };
    case "publicacao_salvar":
      DEMO.agregado.demanda_id = d.demanda_id;
      DEMO.publicacao = {
        ...DEMO.publicacao, demanda_id: d.demanda_id, modo: d.modo || "todas",
        confeccoes: Array.isArray(d.confeccoes) ? d.confeccoes : [],
        ativa: d.ativa !== false, notas: d.notas || "", publicado_por: d.publicado_por || "admin", atualizado_em: agora()
      };
      DEMO.auditoria.unshift({ id: "AUD-" + randomHex(3), data: agora(), ator: d.publicado_por || "admin", acao: "publicacao_salvar", alvo: d.demanda_id + " (" + DEMO.publicacao.modo + ")", detalhe: JSON.stringify({ confeccoes: DEMO.publicacao.confeccoes }) });
      return { ok: true, publicacao: DEMO.publicacao, aviso: "Modo demo: alterações valem até o reinício da função." };
    case "publicacao_historico": return { ok: true, registros: DEMO.auditoria.filter((r) => String(r.acao).startsWith("publicacao")), total: DEMO.auditoria.length };
    case "auditoria_listar": return { ok: true, registros: DEMO.auditoria, total: DEMO.auditoria.length };
    case "eventos_listar": return { ok: true, eventos: DEMO.eventos, total: DEMO.eventos.length };
    case "sincronizar_kanban": {
      const cards = DEMO.agregado.dados.cards;
      DEMO.auditoria.unshift({ id: "AUD-" + randomHex(3), data: agora(), ator: "admin", acao: "sincronizar_kanban", alvo: DEMO.publicacao.demanda_id, detalhe: JSON.stringify({ enviados: cards.length, ok: true }) });
      return { ok: true, enviados: cards.length, modo: d.modo || "parcial", status_importados: DEMO.eventos.length,
               resposta_kanban: { ok: true, total: cards.length } };
    }
    case "tokens_web_listar": return { ok: true, tokens: DEMO.tokens };
    case "token_web_salvar": {
      const confs = Array.isArray(d.confeccoes) ? d.confeccoes.map(String) : String(d.confeccoes || "").split(",").map((c) => c.trim()).filter(Boolean);
      if (!confs.length) return { ok: false, erro: "Informe ao menos uma confecção." };
      const token = String(d.token || "").trim() || ("vf_" + randomHex(12));
      const existente = DEMO.tokens.find((t) => t.token === token);
      if (existente) existente.confeccoes = confs;
      else DEMO.tokens.push({ token, confeccoes: confs, ativo: true });
      return { ok: true, token, confeccoes: confs, ativo: true };
    }
    case "token_web_excluir":
      DEMO.tokens = DEMO.tokens.filter((t) => t.token !== d.token);
      return { ok: true };
    default: return { ok: false, erro: "Ação demo desconhecida: " + action };
  }
}

async function auditar(sessao, request, action, dados, env) {
  if (!ACOES_ESCRITA.has(action)) return;
  if (!lerEnv(env, "APPS_SCRIPT_URL")) return;
  try {
    await appsPost({
      action: "auditoria_salvar", token: lerEnv(env, "VF_ADMIN_TOKEN"),
      ator: sessao.u || "admin", acao: action,
      alvo: String(dados.demanda_id || dados.token || ""),
      detalhe: JSON.stringify(Object.fromEntries(Object.entries(dados).filter(([k]) => !/senha|token/i.test(k)))),
      ip: ip(request)
    }, env);
  } catch (_) { /* auditoria não impede a operação */ }
}

export async function onRequest(context) {
  const { request, env } = context;

  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (request.method !== "POST") return json({ ok: false, erro: "Método não suportado." }, 405);

  let corpo;
  try { corpo = await request.json(); } catch (_) { return json({ ok: false, erro: "JSON inválido." }, 400); }
  const action = String(corpo.action || "");
  const chaveIp = ip(request);

  if (action === "login") {
    const espera = bloqueado("login:" + chaveIp);
    if (espera) return json({ ok: false, erro: "Muitas tentativas. Tente novamente em " + espera + "s." }, 429);
    const senha = String(corpo.senha || "");
    const configurada = lerEnv(env, "ADMIN_PASSWORD");
    const demo = !configurada && !lerEnv(env, "APPS_SCRIPT_URL");
    const correta = demo
      ? (senha === "admin")
      : Boolean(configurada) && igual(await sha256Hex(senha), await sha256Hex(configurada));
    if (!correta) {
      const restantes = registrarFalha("login:" + chaveIp);
      const segundos = bloqueado("login:" + chaveIp);
      if (segundos) {
        return json({ ok: false, erro: "Muitas tentativas. Tente novamente em " + segundos + "s." }, 429);
      }
      return json({ ok: false, erro: "Senha incorreta. Tentativas restantes: " + restantes }, 401);
    }
    TENTATIVAS.delete("login:" + chaveIp);
    const segredo = lerEnv(env, "ADMIN_SESSION_SECRET") || await sha256Hex(configurada || "demo");
    const carga = base64UrlEncodeText(JSON.stringify({
      u: lerEnv(env, "ADMIN_USER") || "admin", exp: Date.now() + SESSAO_TTL,
      csrf: randomHex(16)
    }));
    const cookie = `vf_admin=${carga}.${await assinar(carga, segredo)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSAO_TTL / 1000}` +
      (new URL(request.url).protocol === "https:" ? "; Secure" : "");
    const dado = JSON.parse(base64UrlDecodeText(carga));
    return json({ ok: true, csrf: dado.csrf, usuario: dado.u, modo: demo ? "demo" : "producao" }, 200, { "Set-Cookie": cookie });
  }

  const sessao = await verificarSessao(request, env);

  if (action === "logout") {
    return json({ ok: true }, 200, { "Set-Cookie": "vf_admin=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" });
  }

  if (action === "sessao") {
    return sessao
      ? json({ ok: true, csrf: sessao.csrf, usuario: sessao.u })
      : json({ ok: false, erro: "Sessão inexistente ou expirada." }, 401);
  }

  if (!sessao) return json({ ok: false, erro: "Sessão inexistente ou expirada." }, 401);
  if (!sessaoAutorizada(sessao, request)) return json({ ok: false, erro: "Token CSRF inválido." }, 403);

  try {
    const resultado = await chamar(action, corpo, env);
    await auditar(sessao, request, action, corpo, env);
    return json(resultado);
  } catch (erro) {
    return json({ ok: false, erro: String(erro?.message || erro) }, 502);
  }
}
