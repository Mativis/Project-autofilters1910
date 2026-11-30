/* Servidor local de validação (não é implantado): serve o site e as functions. */
import http from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const contrato = require("./contrato.js");

const PASTA = new URL(".", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const PORTA = Number(process.env.PORTA || 8513);
const TIPOS = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
};

async function lerCorpo(req) {
  const partes = [];
  for await (const parte of req) partes.push(parte);
  return Buffer.concat(partes);
}

async function chamarFunction(modulo, req, corpo) {
  const { default: handler } = await import(modulo);
  const cabecalhos = {};
  Object.entries(req.headers).forEach(([k, v]) => { if (v) cabecalhos[k] = String(v); });
  const request = new Request("http://localhost:" + PORTA + req.url, {
    method: req.method,
    headers: cabecalhos,
    body: req.method === "POST" ? corpo : undefined,
  });
  return handler(request);
}

const servidor = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, "http://localhost:" + PORTA);
    if (url.pathname.startsWith("/api/visualfil") || url.pathname.includes("visualfil-api")) {
      // Em demo, espelha o estado do admin-api para que a publicação feita no
      // painel apareça imediatamente na página pública.
      if (!process.env.APPS_SCRIPT_URL) {
        const { DEMO_ESTADO } = await import("./netlify/functions/admin-api.mjs");
        const acao = url.searchParams.get("action") || "kanban";
        const pub = DEMO_ESTADO.publicacao;
        const visivel = pub.ativa && pub.modo !== "nenhuma";
        let corpo;
        if (acao === "demandas") corpo = { ok: true, demandas: DEMO_ESTADO.demandas };
        else if (acao === "publicacao") corpo = { ok: true, publicacao: pub, exibir: visivel, perfil: "aberto" };
        else if (!visivel) corpo = { ok: false, erro: "Sem demanda publicada no momento." };
        else {
          const cards = contrato.mesclarEventos(DEMO_ESTADO.agregado.dados.cards || [], DEMO_ESTADO.eventos || []);
          corpo = { ok: true, demanda_id: pub.demanda_id, atualizado_em: DEMO_ESTADO.agregado.atualizado_em,
                    dados: { ...DEMO_ESTADO.agregado.dados, cards }, eventos_aplicados: (DEMO_ESTADO.eventos || []).length };
        }
        res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
        res.end(JSON.stringify(corpo));
        return;
      }
      const resposta = await chamarFunction("./netlify/functions/visualfil-api.mjs", req);
      res.writeHead(resposta.status, Object.fromEntries(resposta.headers));
      res.end(Buffer.from(await resposta.arrayBuffer()));
      return;
    }
    if (url.pathname.startsWith("/api/admin-api") || url.pathname.includes("admin-api")) {
      const corpo = await lerCorpo(req);
      const resposta = await chamarFunction("./netlify/functions/admin-api.mjs", req, corpo);
      res.writeHead(resposta.status, Object.fromEntries(resposta.headers));
      res.end(Buffer.from(await resposta.arrayBuffer()));
      return;
    }
    let caminho = normalize(decodeURIComponent(url.pathname)).replace(/^([/\\])+/, "");
    if (!caminho || caminho === ".") caminho = "index.html";
    const arquivo = join(PASTA, caminho);
    const bytes = await readFile(arquivo);
    res.writeHead(200, { "Content-Type": TIPOS[extname(arquivo)] || "application/octet-stream", "Cache-Control": "no-store" });
    res.end(bytes);
  } catch (erro) {
    res.writeHead(404, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ ok: false, erro: "Não encontrado", detalhe: String(erro?.message || erro) }));
  }
});

servidor.listen(PORTA, () => console.log(`Kanban Netlify (demo) em http://localhost:${PORTA}`));
