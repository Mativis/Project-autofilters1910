"""Gera `KanbanUnificado.gs` a partir do `Code.gs` do Visual Kanban.

O arquivo gerado vai para o MESMO projeto Apps Script do VisualfilCloud.gs.
Todas as funções/variáveis de topo recebem prefixo (vk_/VK_) para não colidir
com o Cloud (_aba, _texto, _numero, doGet, doPost, ...). As ações públicas são
prefixadas com `vk_` e roteadas pelo Cloud.

Uso:
    python _shared/gerar_kanban_unificado.py
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ORIGEM = RAIZ / "visual-kanban" / "appscript" / "Code.gs"
DESTINO = RAIZ / "visualfil-cloud" / "appscript" / "KanbanUnificado.gs"

CABECALHO = """/**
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

"""


def gerar() -> Path:
    texto = ORIGEM.read_text(encoding="utf-8")

    funcoes = re.findall(r"^function\s+([A-Za-z_$][\w$]*)\s*\(", texto, re.M)
    variaveis = re.findall(r"^var\s+([A-Za-z_$][\w$]*)\s*=", texto, re.M)
    nomes = sorted(
        {n for n in funcoes + variaveis if not n.lower().startswith("vk")},
        key=len, reverse=True,
    )

    for nome in nomes:
        if nome.startswith("_"):
            # _executar -> vk_executar (evita vk__executar)
            prefixo = "vk"
        else:
            prefixo = "vk_" if nome in funcoes else "VK_"
        texto = re.sub(r"\b" + re.escape(nome) + r"\b", prefixo + nome, texto)

    antigo = 'var acao = String(p.action || p.acao || "ping").toLowerCase();'
    novo = (
        'var acao = String(p.action || p.acao || "vk_ping").toLowerCase();\n'
        '  if (acao.indexOf("vk_") === 0) acao = acao.substring(3);'
    )
    if antigo not in texto:
        raise RuntimeError("Não encontrei o roteador de ações no Code.gs.")
    texto = texto.replace(antigo, novo, 1)

    DESTINO.write_text(CABECALHO + texto, encoding="utf-8")
    print(f"Gerado {DESTINO.relative_to(RAIZ)} ({len(texto)} bytes, {len(nomes)} identificadores prefixados)")
    return DESTINO


if __name__ == "__main__":
    gerar()
