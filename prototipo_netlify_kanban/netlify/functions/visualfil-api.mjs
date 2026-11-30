export default async (request) => {
  const cors = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Cache-Control": "no-store",
  };

  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: cors });
  }

  if (request.method !== "GET") {
    return Response.json({ ok: false, erro: "Método não suportado." }, { status: 405, headers: cors });
  }

  const env = (name) => {
    const fromProcess = String(process.env?.[name] || "").trim();
    if (fromProcess) return fromProcess;
    try {
      const fromNetlify = typeof Netlify !== "undefined" ? String(Netlify.env?.get?.(name) || "").trim() : "";
      return fromNetlify;
    } catch (_) {
      return "";
    }
  };
  const appScriptUrl = env("APPS_SCRIPT_URL").replace(/^=+/, "").trim().replace(/^['"]|['"]$/g, "");
  const serverToken = env("APPS_SCRIPT_TOKEN").replace(/^=+/, "").trim().replace(/^['"]|['"]$/g, "");

  if (!appScriptUrl) {
    return Response.json(
      {
        ok: false,
        erro: "APPS_SCRIPT_URL não configurada nas variáveis de ambiente do Netlify.",
        dica: "Confirme o nome exato APPS_SCRIPT_URL, escopo para Functions/Production, salve e faça Redeploy/Clear cache and deploy.",
      },
      { status: 500, headers: cors }
    );
  }

  const incoming = new URL(request.url);
  const outgoing = new URL(appScriptUrl);

  // Encaminha apenas parâmetros esperados pelo Apps Script.
  for (const key of ["action", "demanda_id", "demanda", "callback"]) {
    const value = incoming.searchParams.get(key);
    if (value) outgoing.searchParams.set(key, value);
  }

  // Segurança: por padrão NÃO injeta token do servidor, para não expor dados admin publicamente.
  // Para uso controlado, defina APPS_SCRIPT_INJECT_SERVER_TOKEN=true e proteja o acesso ao site/endpoint.
  const clientToken = String(incoming.searchParams.get("token") || "").trim();
  const injectServerToken = String(process.env.APPS_SCRIPT_INJECT_SERVER_TOKEN || "").toLowerCase() === "true";
  const token = clientToken || (injectServerToken ? serverToken : "");
  if (token) outgoing.searchParams.set("token", token);

  try {
    const resp = await fetch(outgoing.toString(), {
      method: "GET",
      headers: { Accept: "application/json, text/plain, */*" },
    });
    const text = await resp.text();
    const contentType = resp.headers.get("content-type") || "application/json; charset=utf-8";
    return new Response(text, {
      status: resp.status,
      headers: { ...cors, "Content-Type": contentType },
    });
  } catch (err) {
    return Response.json(
      { ok: false, erro: `Falha ao consultar Apps Script: ${err?.message || err}` },
      { status: 502, headers: cors }
    );
  }
};

export const config = {
  path: "/api/visualfil",
};
