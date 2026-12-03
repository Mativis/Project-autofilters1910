#!/usr/bin/env node
/**
 * Envia as variáveis do .dev.vars (ou .env) para a Cloudflare Pages como Secrets.
 *
 * Uso:
 *   node scripts/push-secrets.mjs
 *   node scripts/push-secrets.mjs --env=preview
 *   node scripts/push-secrets.mjs --file=.env --project=visualfil-kanban
 *   node scripts/push-secrets.mjs --dry-run
 */

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import process from "node:process";

const ARGS = process.argv.slice(2);
const REQUIRED = ["APPS_SCRIPT_URL", "APPS_SCRIPT_TOKEN", "VF_ADMIN_TOKEN", "ADMIN_PASSWORD"];
const OPTIONAL = ["ADMIN_SESSION_SECRET", "ADMIN_USER"];
const PLACEHOLDERS = [
  "SEU_DEPLOY_ID",
  "cole-o-valor-de-vf-read-token-aqui",
  "cole-o-valor-de-vf_read_token-aqui",
  "troque-esta-senha-forte",
  "um-segredo-diferente-da-senha",
];

function arg(nome, padrao) {
  const prefixo = `--${nome}=`;
  const encontrado = ARGS.find((item) => item.startsWith(prefixo));
  return encontrado ? encontrado.slice(prefixo.length) : padrao;
}

function flag(nome) {
  return ARGS.includes(`--${nome}`);
}

function falhar(mensagem) {
  console.error(`\n❌ ${mensagem}\n`);
  process.exit(1);
}

function parseDotenv(texto) {
  const valores = {};
  for (const linhaBruta of texto.split(/\r?\n/)) {
    let linha = linhaBruta.trim();
    if (!linha || linha.startsWith("#")) continue;
    if (linha.startsWith("export ")) linha = linha.slice(7).trim();
    const igual = linha.indexOf("=");
    if (igual === -1) continue;
    const chave = linha.slice(0, igual).trim();
    let valor = linha.slice(igual + 1).trim();
    const entreAspas =
      (valor.startsWith('"') && valor.endsWith('"')) ||
      (valor.startsWith("'") && valor.endsWith("'"));
    if (entreAspas) {
      valor = valor.slice(1, -1);
    } else {
      const comentario = valor.search(/\s+#/);
      if (comentario !== -1) valor = valor.slice(0, comentario).trim();
    }
    valores[chave] = valor;
  }
  return valores;
}

function nomeDoProjeto() {
  const arquivoWrangler = ["wrangler.toml", "wrangler.jsonc", "wrangler.json"].find((nome) =>
    existsSync(nome),
  );
  if (arquivoWrangler) {
    const texto = readFileSync(arquivoWrangler, "utf8");
    const encontrado = arquivoWrangler.endsWith(".toml")
      ? texto.match(/^\s*name\s*=\s*"([^"]+)"/m)
      : texto.match(/"name"\s*:\s*"([^"]+)"/);
    if (encontrado) return encontrado[1];
  }
  return "visualfil-kanban";
}

const ambiente = arg("env", "production");
if (!["production", "preview"].includes(ambiente)) {
  falhar(`Ambiente inválido: "${ambiente}". Use --env=production ou --env=preview.`);
}

const projeto = arg("project", nomeDoProjeto());
const arquivo = arg("file", existsSync(".dev.vars") ? ".dev.vars" : ".env");
const dryRun = flag("dry-run");

if (!existsSync(arquivo)) {
  falhar(
    `Arquivo de variáveis não encontrado: ${arquivo}\n` +
      "Copie .dev.vars.example para .dev.vars e preencha antes de enviar.",
  );
}

const valores = parseDotenv(readFileSync(arquivo, "utf8"));
const faltando = REQUIRED.filter((chave) => !valores[chave] || !valores[chave].trim());
if (faltando.length) {
  falhar(
    `Variáveis obrigatórias ausentes ou vazias em ${arquivo}:\n` +
      faltando.map((chave) => `  - ${chave}`).join("\n"),
  );
}

const comPlaceholder = Object.entries(valores)
  .filter(([, valor]) =>
    PLACEHOLDERS.some((marcador) => valor.toLowerCase().includes(marcador.toLowerCase())),
  )
  .map(([chave]) => chave);
if (comPlaceholder.length) {
  falhar(
    `Ainda há valores de exemplo em ${arquivo}:\n` +
      comPlaceholder.map((chave) => `  - ${chave}`).join("\n") +
      "\nSubstitua pelos valores reais antes de enviar.",
  );
}

if (!valores.ADMIN_SESSION_SECRET) {
  console.warn(
    "⚠️  ADMIN_SESSION_SECRET não informado; a sessão usará um segredo derivado da senha.\n" +
      "   Recomendado definir um segredo aleatório e diferente de ADMIN_PASSWORD.\n",
  );
}

const payload = Object.fromEntries(
  Object.entries(valores)
    .filter(([chave, valor]) => chave && valor && valor.trim())
    .map(([chave, valor]) => [chave, valor.trim()]),
);

console.log(`🔐 Projeto: ${projeto}`);
console.log(`📦 Ambiente: ${ambiente}`);
console.log(`📄 Arquivo: ${arquivo}`);
console.log(`🔑 Variáveis: ${Object.keys(payload).join(", ")}`);

const npx = process.platform === "win32" ? "npx.cmd" : "npx";
const comando = [
  "wrangler@latest",
  "pages",
  "secret",
  "bulk",
  "<arquivo-temporario>",
  `--project-name=${projeto}`,
  `--env=${ambiente}`,
];

if (dryRun) {
  console.log("\n🧪 Dry-run: nada foi enviado.");
  console.log(`   Comando: ${npx} ${comando.join(" ")}`);
  process.exit(0);
}

const temporario = join(tmpdir(), `visualfil-secrets-${Date.now()}-${process.pid}.json`);
try {
  writeFileSync(temporario, JSON.stringify(payload, null, 2), { encoding: "utf8", mode: 0o600 });
  const resultado = spawnSync(
    npx,
    [
      "wrangler@latest",
      "pages",
      "secret",
      "bulk",
      temporario,
      `--project-name=${projeto}`,
      `--env=${ambiente}`,
    ],
    { stdio: "inherit", shell: process.platform === "win32" },
  );

  if (resultado.error) {
    falhar(`Não foi possível executar o Wrangler: ${resultado.error.message}`);
  }
  if (resultado.status !== 0) {
    falhar(`O Wrangler terminou com código ${resultado.status}.`);
  }

  console.log(
    `\n✅ ${Object.keys(payload).length} variáveis enviadas para a Cloudflare (${ambiente}).\n` +
      "   A Cloudflare agora gerencia os valores em Settings → Variables and Secrets.\n" +
      "   Para atualizar, edite o arquivo e rode este comando novamente.",
  );
} finally {
  if (existsSync(temporario)) {
    try {
      unlinkSync(temporario);
    } catch {
      // O arquivo temporário contém segredos; se não puder ser removido, avise.
      console.warn(`⚠️  Não foi possível remover o arquivo temporário: ${temporario}`);
    }
  }
}
