/* Executa os mesmos casos de teste do contrato na implementação JavaScript. */
const fs = require("fs");
const path = require("path");
const C = require(path.join(__dirname, "..", "contrato.js"));
const casos = JSON.parse(fs.readFileSync(path.join(__dirname, "casos.json"), "utf8"));

const saida = {
  codigo_confeccao: casos.codigo_confeccao.map((c) => C.codigoConfeccao(c.entrada)),
  normalizar_status: casos.normalizar_status.map((c) => C.normalizarStatus(c.entrada)),
  normalizar_prioridade: casos.normalizar_prioridade.map((c) => C.normalizarPrioridade(c.entrada)),
  data_iso: casos.data_iso.map((c) => C.dataIso(c.entrada)),
  numero: casos.numero.map((c) => C.numero(c.entrada)),
  decisao_publicacao: casos.decisao_publicacao.map((c) => C.decisaoPublicacao(c.publicacao, c.confeccao, c.token)),
  payload: C.normalizarPayload(casos.payload.entrada),
  eventos: C.mesclarEventos(casos.eventos.cards, casos.eventos.eventos),
};
process.stdout.write(JSON.stringify(saida));
