"""Gera o fallback local (`dados.js` / `dados.json`) no formato do contrato único.

Uso:
    python gerar_dados.py --pedidos "...\\Pedidos.xlsx" --estoque "...\\Estoque.xlsx"

O arquivo gerado é somente para desenvolvimento/offline: não publique dados reais
sem autenticação (use o gateway `/api/visualfil` em produção).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

PAI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAI / "_shared"))
from contrato import cartao_de_registro, data_iso, kpis, numero, texto  # noqa: E402


def _json_default(valor):
    if isinstance(valor, (datetime, date, pd.Timestamp)):
        return valor.isoformat()
    try:
        if pd.isna(valor):
            return None
    except (TypeError, ValueError):
        pass
    return str(valor)


def _coluna(df: pd.DataFrame, *nomes: str) -> str:
    for nome in nomes:
        for coluna in df.columns:
            if str(coluna).strip().lower() == nome.lower():
                return coluna
    return ""


def gerar(pedidos_xlsx: str, estoque_xlsx: str, saida_dir: str) -> dict:
    ped = pd.read_excel(pedidos_xlsx)
    est = pd.read_excel(estoque_xlsx)

    codigo_col = _coluna(est, "Cód Confec", "Cod Confec", "Código")
    saldo2_col = _coluna(est, "Saldo 2", "Saldo2")
    saldos: dict[str, float] = {}
    if codigo_col and saldo2_col:
        for _, linha in est.iterrows():
            chave = texto(linha[codigo_col])
            if chave:
                saldos[chave] = numero(linha[saldo2_col])

    cardinal = {}
    cards = []
    for indice, (_, linha) in enumerate(ped.iterrows()):
        bruto = {str(k).strip(): v for k, v in linha.to_dict().items()}
        codigo = texto(bruto.get("Cód Confec") or bruto.get("Cod Confec"))
        saldo2 = saldos.get(codigo, 0.0)
        # Filtro oficial do Kanban: Saldo 2 negativo (demanda a produzir).
        if saldo2 >= 0:
            continue
        bruto["Saldo 2"] = saldo2
        bruto["dt_entrega"] = data_iso(bruto.get("Dt Entrega"))
        cartao = cartao_de_registro(bruto, indice)
        cartao["qe"] = cartao["qe"] or abs(saldo2)
        chave = cartao["chave"]
        cardinal[chave] = cardinal.get(chave, 0) + 1
        if cardinal[chave] > 1:
            cartao["chave"] = f"{chave}#{cardinal[chave]}"
        cards.append(cartao)

    payload = {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "fonte": {
            "pedidos": Path(pedidos_xlsx).name,
            "estoque": Path(estoque_xlsx).name,
        },
        "kpis": kpis(cards),
        "cards": cards,
        "contrato": "1.0.0",
    }

    destino = Path(saida_dir)
    destino.mkdir(parents=True, exist_ok=True)
    conteudo = json.dumps(payload, ensure_ascii=False, default=_json_default)
    (destino / "dados.json").write_text(conteudo, encoding="utf-8")
    (destino / "dados.js").write_text("window.KANBAN_DADOS = " + conteudo + ";\n", encoding="utf-8")
    print(f"OK: {len(cards)} cards")
    print(f"JSON: {destino / 'dados.json'}")
    print(f"JS:   {destino / 'dados.js'}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pedidos", required=True)
    parser.add_argument("--estoque", required=True)
    parser.add_argument("--saida", default=str(Path(__file__).resolve().parent))
    args = parser.parse_args()
    gerar(args.pedidos, args.estoque, args.saida)


if __name__ == "__main__":
    main()
