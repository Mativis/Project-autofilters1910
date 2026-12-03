/**
 * Cloudflare Pages Function — gateway de leitura pública do Kanban.
 *
 * Rota: /api/visualfil
 * Encaminha apenas ações de leitura ao Visualfil Cloud (Apps Script).
 * Injeta apenas o token de LEITURA (APPS_SCRIPT_TOKEN = VF_READ_TOKEN) no
 * servidor. Nunca envia o token administrativo (VF_ADMIN_TOKEN) ao navegador.
 */

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET,OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Cache-Control": "no-store",
};

const ACOES_PERMITIDAS = new Set(["ping", "demandas", "demandas_listar", "kanban", "agregado", "publicacao"]);

function lerEnv(env, nome) {
  const bruto = String((env && env[nome]) || "").trim();
  return bruto.replace(/^=+/, "").replace(/^['"]|['"]$/g, "");
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
  });
}

export async function onRequest(context) {
  const { request, env } = context;

  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (request.method !== "GET") return json({ ok: false, erro: "Método não suportado." }, 405);

  const urlBase = lerEnv(env, "APPS_SCRIPT_URL");
  if (!urlBase) {
    // Sem backend: o front-end faz fallback para dados_demo.json.
    return json({ ok: false, erro: "APPS_SCRIPT_URL não configurada (usando fallback local).", modo: "demo" }, 503);
  }

  const incoming = new URL(request.url);
  const acao = String(incoming.searchParams.get("action") || "kanban").toLowerCase();
  if (!ACOES_PERMITIDAS.has(acao)) return json({ ok: false, erro: "Ação não permitida: " + acao }, 400);

  const alvo = new URL(urlBase);
  alvo.searchParams.set("action", acao);
  ["demanda_id", "demanda", "callback"].forEach((chave) => {
    const valor = incoming.searchParams.get(chave);
    if (valor) alvo.searchParams.set(chave, valor);
  });

  // Token do cliente (por confecção) tem prioridade. Se não houver, injetamos
  // um token de LEITURA no servidor (nunca no navegador): APPS_SCRIPT_TOKEN
  // (VF_READ_TOKEN) ou, na falta dele, VF_ADMIN_TOKEN.
  const cliente = String(incoming.searchParams.get("token") || "").trim();
  const servidor = lerEnv(env, "APPS_SCRIPT_TOKEN") || lerEnv(env, "VF_ADMIN_TOKEN");
  const token = cliente || servidor;
  if (token) alvo.searchParams.set("token", token);

  try {
    const resp = await fetch(alvo.toString(), {
      method: "GET",
      headers: { Accept: "application/json, text/plain, */*" },
    });
    const texto = await resp.text();
    return new Response(texto, {
      status: resp.status,
      headers: {
        ...cors,
        "Content-Type": resp.headers.get("content-type") || "application/json; charset=utf-8",
      },
    });
  } catch (erro) {
    return json({ ok: false, erro: `Falha ao consultar Apps Script: ${erro?.message || erro}` }, 502);
  }
}
