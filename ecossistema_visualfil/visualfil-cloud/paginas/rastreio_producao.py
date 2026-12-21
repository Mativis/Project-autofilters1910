"""
Rastreio de Produção
--------------------
Visão de "quem vai produzir cada item da Projeção".

Não é uma projeção de compras nem um planejamento futuro: a página cruza os
itens da planilha de Projeção com os pedidos de compra já emitidos (arquivo
de Pedidos) e mostra, para cada pedido do cliente:

    Pedido 78930 - Cliente: Leroy Merlin
        Item '0001' - Pedido de compra '66044' - 15 unidades - Confecção ABC

A quantidade emergencial (Q.E.) usa exatamente a mesma régua do Kanban de
Confecção: |Saldo 2 do Estoque| × fator, calculada uma vez por código e
entregue ao pedido de compra mais antigo, limitada ao saldo aberto da OC.

Cada item consome uma OC por vez, da mais antiga para a mais recente, e cada
linha discrimina a quantidade pedida na OC da quantidade alocada no pedido.
Os itens também podem ser agrupados pela data considerada, com expandir para
ver os pedidos afetados e suas confecções/OCs.
"""

from __future__ import annotations

import html
import io
from datetime import date

import numpy as np
import pandas as pd
import streamlit as st

from nucleo import (
    aplicar_estilo_comum,
    calcular_prioridade,
    calcular_qe,
    extrair_tamanho,
    fmt_compra,
    fmt_data,
    fmt_num,
    load_excel,
    normalizar_cod,
    para_texto,
    preparar_estoque,
    preparar_pedidos,
    saldo2_por_codigo,
    sidebar_arquivos,
    tema_escuro,
)
from rastreabilidade import (
    BUCKETS_RASTREABILIDADE,
    CORES_RASTREABILIDADE,
    SEM_CLASSIFICACAO,
    classe_rastreabilidade,
    classificar_rastreabilidade,
)

st.set_page_config(
    page_title="Rastreio de Produção",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

aplicar_estilo_comum()

# ==================== DESIGN SYSTEM DA PÁGINA ====================

css_extra = """
<style>
    .rp-hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 55%, #a855f7 100%);
        color: #fff;
        padding: 1.6rem 2rem;
        border-radius: 18px;
        margin-bottom: 1.1rem;
        box-shadow: 0 18px 45px -22px rgba(99, 102, 241, 0.85);
    }
    .rp-hero::after {
        content: '';
        position: absolute;
        right: -60px;
        top: -110px;
        width: 300px;
        height: 300px;
        border-radius: 50%;
        background: radial-gradient(circle, rgba(255,255,255,0.18) 0%, transparent 70%);
    }
    .rp-hero h1 { margin: 0; font-size: 1.85rem; font-weight: 800; letter-spacing: -0.02em; }
    .rp-hero p { margin: 0.45rem 0 0; font-size: 0.92rem; opacity: 0.94; max-width: 900px; }
    .rp-hero-chips { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 1rem; }
    .rp-hero-chip {
        display: inline-flex; align-items: center; gap: 0.4rem;
        background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.28);
        border-radius: 999px; padding: 0.3rem 0.8rem; font-size: 0.76rem; font-weight: 650;
    }
    .rp-hero-dot { width: 8px; height: 8px; border-radius: 50%; background: #fff; display: inline-block; }

    .rp-order {
        background: var(--db-surface, #fff);
        border: 1px solid var(--db-border, #e2e8f0);
        border-radius: 14px;
        padding: 0.9rem 1rem 1rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .rp-order-head {
        display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.5rem 0.9rem;
        padding-bottom: 0.65rem; margin-bottom: 0.7rem;
        border-bottom: 1px solid var(--db-border, #e2e8f0);
    }
    .rp-order-title { font-size: 1.05rem; font-weight: 800; color: var(--db-text, #0f172a); }
    .rp-order-cliente { font-size: 0.85rem; color: var(--db-text-soft, #64748b); }
    .rp-meta {
        display: inline-flex; align-items: center; gap: 0.3rem;
        background: var(--db-chip, #f1f5f9); border: 1px solid var(--db-border, #e2e8f0);
        border-radius: 999px; padding: 0.2rem 0.65rem;
        font-size: 0.72rem; font-weight: 650; color: var(--db-text-soft, #475569);
    }
    .rp-items { display: grid; gap: 0.65rem; }
    .rp-item {
        border-left: 3px solid var(--db-accent, #6366f1);
        background: var(--db-surface-2, #f8fafc);
        border-radius: 0 10px 10px 0;
        padding: 0.7rem 0.85rem;
    }
    .rp-item-head {
        display: flex; flex-wrap: wrap; align-items: center; gap: 0.45rem 0.7rem;
        margin-bottom: 0.45rem;
    }
    .rp-cod {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 0.78rem; font-weight: 800; letter-spacing: 0.02em;
        background: var(--db-accent, #6366f1); color: #fff;
        border-radius: 6px; padding: 0.15rem 0.5rem;
    }
    .rp-desc { font-size: 0.86rem; font-weight: 700; color: var(--db-text, #0f172a); }
    .rp-saldo { font-size: 0.73rem; color: var(--db-text-soft, #64748b); margin-left: auto; }
    .rp-linhas { display: grid; gap: 0.35rem; }
    .rp-linha {
        display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem 0.6rem;
        background: var(--db-surface, #fff);
        border: 1px solid var(--db-border, #e2e8f0);
        border-radius: 8px; padding: 0.42rem 0.65rem;
        font-size: 0.82rem;
    }
    .rp-linha.rp-sem {
        border-style: dashed;
        border-color: rgba(245, 158, 11, 0.55);
        background: rgba(245, 158, 11, 0.06);
    }
    .rp-linha-label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--db-text-soft, #64748b); font-weight: 700; }
    .rp-linha-val { font-weight: 700; color: var(--db-text, #0f172a); }
    .rp-linha-qtd { font-variant-numeric: tabular-nums; font-weight: 800; color: var(--db-accent, #4f46e5); }
    .rp-conf {
        display: inline-flex; align-items: center; gap: 0.35rem;
        background: rgba(99, 102, 241, 0.10); border: 1px solid rgba(99, 102, 241, 0.28);
        color: #4338ca; border-radius: 999px; padding: 0.16rem 0.6rem;
        font-size: 0.76rem; font-weight: 700;
    }
    .rp-conf.sem {
        background: rgba(245, 158, 11, 0.12); border-color: rgba(245, 158, 11, 0.4); color: #92400e;
    }
    .rp-qe {
        background: rgba(251, 191, 36, 0.16); border: 1px solid rgba(251, 191, 36, 0.45);
        color: #92400e; border-radius: 999px; padding: 0.15rem 0.6rem;
        font-size: 0.73rem; font-weight: 800;
    }
    .rp-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
    .rp-dot.envio { background: #667eea; }
    .rp-dot.producao { background: #ef6c00; }
    .rp-dot.saldo { background: #2e7d32; }
    .rp-dot.sem { background: #9e9e9e; }
    .rp-etapa { font-size: 0.75rem; color: var(--db-text-soft, #64748b); font-weight: 650; white-space: nowrap; }
    .rp-legend {
        display: flex; gap: 0.45rem; flex-wrap: wrap; margin: 0.2rem 0 1rem;
    }
    .rp-legend span {
        display: inline-flex; align-items: center; gap: 0.35rem;
        font-size: 0.73rem; color: var(--db-text-soft, #64748b); font-weight: 650;
    }
    .rp-vazio {
        text-align: center; padding: 2.5rem 1rem; color: var(--db-text-soft, #64748b);
        border: 1px dashed var(--db-border, #cbd5e1); border-radius: 14px;
        background: var(--db-surface, #fff);
    }
    .rp-data-titulo {
        font-size: 0.78rem; font-weight: 800; text-transform: uppercase;
        letter-spacing: 0.05em; color: var(--db-text-soft, #64748b);
        margin: 0.75rem 0 0.4rem;
    }
    .rp-nota {
        font-size: 0.8rem; color: var(--db-text-soft, #64748b);
        background: var(--db-surface, #fff); border: 1px solid var(--db-border, #e2e8f0);
        border-left: 3px solid var(--db-accent, #6366f1);
        border-radius: 10px; padding: 0.75rem 1rem; margin: 0.8rem 0;
    }
    [data-testid="stExpander"] summary { font-weight: 700; }
</style>
"""
if tema_escuro():
    css_extra = css_extra.replace("#4338ca;", "#a5b4fc;").replace("#92400e;", "#fcd34d;")
st.markdown(css_extra, unsafe_allow_html=True)

# ==================== UPLOADS COMPARTILHADOS ====================

df_pedidos_raw, df_estoque_raw = sidebar_arquivos()

CHAVES_PROJ = ("projecao_bytes", "projecao_nome", "projecao_sig")

with st.sidebar:
    st.markdown("---")
    st.header("📁 Projeção")
    nome_proj = st.session_state.get("projecao_nome")
    if nome_proj:
        st.markdown(
            '<div class="db-file-ok">✅ <b>Projeção</b>'
            f'<span class="db-file-name">{html.escape(str(nome_proj))}</span></div>',
            unsafe_allow_html=True,
        )
        if st.button("🔄 Trocar projeção", key="rp_trocar_proj", width="stretch"):
            for chave in CHAVES_PROJ:
                st.session_state.pop(chave, None)
            st.rerun()
    else:
        upload_proj = st.file_uploader(
            "Arquivo **Projeção** (.xlsx)",
            type=["xlsx", "xls"],
            key="rp_upload_proj",
            help="A mesma planilha usada em Projeção Futuro / por Confecção.",
        )
        if upload_proj is not None:
            dados = upload_proj.getvalue()
            st.session_state["projecao_bytes"] = dados
            st.session_state["projecao_nome"] = upload_proj.name
            st.session_state["projecao_sig"] = (upload_proj.name, len(dados))
            st.rerun()

    st.markdown("---")
    st.header("🚨 Q.E. (Kanban)")
    fator_urgencia = st.number_input(
        "Fator de urgência",
        min_value=1.0,
        max_value=3.0,
        value=1.10,
        step=0.05,
        format="%.2f",
        key="rp_fator_qe",
        help=(
            "Q.E. = |Saldo 2 do Estoque| × fator, calculada uma vez por código e "
            "entregue primeiro ao pedido de compra mais antigo, sem ultrapassar "
            "o Saldo aberto da OC."
        ),
    )

dados_proj = st.session_state.get("projecao_bytes")

st.markdown(
    '<div class="rp-hero">'
    "<h1>🧭 Rastreio de Produção</h1>"
    "<p>Os pedidos da <b>Projeção</b> e onde cada item está sendo produzido — "
    "pedido de compra, quantidade e confecção, com a mesma regra de Q.E. do Kanban.</p>"
    '<div class="rp-hero-chips">'
    '<span class="rp-hero-chip"><span class="rp-hero-dot"></span>Sem intenção de compra</span>'
    '<span class="rp-hero-chip">📦 Itens vinculados por código</span>'
    '<span class="rp-hero-chip">🚨 Q.E. na OC mais antiga</span>'
    "</div></div>",
    unsafe_allow_html=True,
)

if not dados_proj:
    st.info("👆 Envie a planilha **Projeção** na barra lateral para começar.")
    st.stop()

# ==================== NORMALIZAÇÃO DA PROJEÇÃO ====================


def _coluna(df: pd.DataFrame, *nomes: str) -> pd.Series | None:
    mapa = {str(c).strip().lower(): c for c in df.columns}
    for nome in nomes:
        if nome in df.columns:
            return df[nome]
        chave = str(nome).strip().lower()
        if chave in mapa:
            return df[mapa[chave]]
    return None


def _texto(df: pd.DataFrame, *nomes: str, padrao: str = "") -> pd.Series:
    coluna = _coluna(df, *nomes)
    if coluna is None:
        return pd.Series([padrao] * len(df), index=df.index, dtype="object")
    return para_texto(coluna).str.strip().replace("", padrao)


def _numero(df: pd.DataFrame, *nomes: str) -> pd.Series:
    coluna = _coluna(df, *nomes)
    if coluna is None:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(coluna, errors="coerce")


def _data(df: pd.DataFrame, *nomes: str) -> pd.Series:
    coluna = _coluna(df, *nomes)
    if coluna is None:
        return pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    return pd.to_datetime(coluna, errors="coerce")


try:
    bruto = load_excel(dados_proj)
except Exception as erro:  # noqa: BLE001
    st.error(f"Não foi possível ler a planilha de Projeção: {erro}")
    st.stop()

if bruto is None or bruto.empty:
    st.warning("A planilha de Projeção está vazia.")
    st.stop()

proj = pd.DataFrame(index=bruto.index)
proj["Pedido"] = _texto(bruto, "Pedido", "Ped Cliente").map(normalizar_cod)
proj["Pedido Cliente"] = _texto(bruto, "Ped Cliente", "Pedido")
proj["Cliente"] = _texto(bruto, "Cliente", padrao="Sem cliente")
proj["Cliente Resumo"] = proj["Cliente"].str.split("|").str[0].str.strip()
proj["_cod"] = _texto(
    bruto, "Cód Prod", "Cod. Produto", "Cód Confec", "Cod Confec", "Código"
).map(normalizar_cod)
proj["Cód Confec"] = proj["_cod"]
proj["Produto"] = _texto(bruto, "Produto", "Descrição", padrao="Sem descrição")
proj["Tamanho"] = proj["Produto"].map(extrair_tamanho)
proj["Marca"] = _texto(bruto, "Marca", padrao="Sem Marca")
proj["Grupo"] = _texto(bruto, "Grupo do Cliente", padrao="Sem Grupo")
proj["Coleção"] = _texto(bruto, "Coleção", padrao="Sem Coleção")
proj["Operação"] = _texto(
    bruto, "Operação Produtiva", "Ope. produtiva", padrao="Sem Operação"
)
proj["Status"] = _texto(bruto, "Sts do Pedido", "Status", padrao="Sem Status")
proj["Status Entrega"] = _texto(bruto, "Status da Entrega", padrao="—")
proj["Segmento"] = _texto(bruto, "Segmento", padrao="Sem Segmento")
proj["Qtd"] = _numero(bruto, "Qtd *", "Qtd").fillna(0.0)
proj["Saldo Calc."] = _numero(bruto, "Saldo Calc.").fillna(0.0)
proj["Em Trânsito"] = _numero(bruto, "Em Trânsito").fillna(0.0)
proj["Saldo"] = (proj["Qtd"] - proj["Saldo Calc."] - proj["Em Trânsito"]).clip(lower=0)
proj["R$ Total Calc."] = _numero(bruto, "R$ Total Calc.").fillna(0.0)
proj["Dt Entrega"] = _data(bruto, "Dt Entrega", "Dt. Entrega")
proj["Dt Agendamento"] = _data(bruto, "Dt. Agendamento", "Dt Agendamento")
proj["Dt Pedido"] = _data(bruto, "Dt Pedido", "Dt. Pedido")

# A planilha de Projeção tem duas datas. O usuário escolhe qual delas é a
# "data principal": ela orienta filtros, ordenação e exibição. Se a escolhida
# estiver vazia na linha, usa a outra como fallback.
with st.sidebar:
    with st.expander("📅 Data considerada", expanded=True):
        data_ref = st.segmented_control(
            "Usar como data principal",
            options=("Dt Entrega", "Dt Agendamento"),
            selection_mode="single",
            default="Dt Entrega",
            key="rp_data_ref",
            help=(
                "Dt Entrega ou Dt Agendamento da Projeção. A escolha vale para "
                "filtros, ordem dos pedidos e exibição."
            ),
        )

data_ref = data_ref or "Dt Entrega"
rotulo_data = "Entrega" if data_ref == "Dt Entrega" else "Agendamento"
chave_data = "Data Considerada"

proj[chave_data] = (
    proj["Dt Entrega"].fillna(proj["Dt Agendamento"])
    if data_ref == "Dt Entrega"
    else proj["Dt Agendamento"].fillna(proj["Dt Entrega"])
).fillna(proj["Dt Pedido"])

proj["Data Necessidade"] = proj[chave_data] - pd.Timedelta(days=5)

proj = proj[(proj["Pedido"] != "") & (proj["_cod"] != "")].reset_index(drop=True)

if proj.empty:
    st.warning("A planilha de Projeção não tem pedidos com código de item válido.")
    st.stop()

# ==================== PEDIDOS DE COMPRA + Q.E. ====================

ped = preparar_pedidos(df_pedidos_raw) if df_pedidos_raw is not None else None
mapa_saldo2: dict[str, float] = {}
if df_estoque_raw is not None:
    try:
        estoque = preparar_estoque(df_estoque_raw)
        if estoque is not None and "Saldo 2" in estoque.columns:
            mapa_saldo2 = saldo2_por_codigo(estoque)
    except Exception as erro:  # noqa: BLE001
        st.sidebar.warning(f"Não foi possível ler o Estoque para a Q.E.: {erro}")

colunas_aloc = [
    "Compra",
    "Confecção Produção",
    "Produto Pedido",
    "Qtd Pedido",
    "Saldo Pedido",
    "Q.E Pedido",
    "Dt Emissao OC",
    "Dt Entrega Pedido",
    "Prioridade Pedido",
    "Status Pedido",
    "Etapa",
    "Marca Pedido",
    "Qtd Retornada",
]

# Data considerada da projeção por item (para a coluna Prioridade exibida).
data_por_codigo = proj.groupby("_cod")[chave_data].min()

if ped is not None and not ped.empty:
    ped = ped.copy()
    ped["Classificacao"] = ped["Status"].map(classificar_rastreabilidade)
    ped["_cod"] = ped["Cód Confec"].map(normalizar_cod)
    ped["Prioridade"] = ped["_cod"].map(data_por_codigo).map(calcular_prioridade)

    # A Q.E. é calculada uma vez por código e vai toda para o pedido de compra
    # mais antigo; só passa para o próximo quando o saldo dele se esgota.
    ped["Q.E"] = 0
    for codigo, grupo in ped.groupby("_cod", sort=False):
        total = calcular_qe(
            mapa_saldo2.get(codigo),
            pd.to_numeric(grupo["Saldo"], errors="coerce").fillna(0).sum(),
            fator_urgencia,
        )
        restante = int(total)
        if restante <= 0:
            continue
        ordem = grupo.sort_values(
            ["Dt Emissao", "Dt Entrega", "Compra"],
            kind="stable",
            na_position="last",
        )
        for indice in ordem.index:
            if restante <= 0:
                break
            capacidade = pd.to_numeric(ped.at[indice, "Saldo"], errors="coerce")
            capacidade = int(capacidade) if pd.notna(capacidade) else 0
            quantidade = min(restante, capacidade)
            if quantidade <= 0:
                continue
            ped.at[indice, "Q.E"] = quantidade
            restante -= quantidade

    ped = ped[ped["_cod"] != ""].copy()
    ped["Compra"] = ped["Compra"].map(fmt_compra).replace("—", "")
    aloc = ped[
        [
            "_cod",
            "Compra",
            "Confecção",
            "Confeccionado",
            "Qtd",
            "Saldo",
            "Q.E",
            "Dt Emissao",
            "Dt Entrega",
            "Prioridade",
            "Status",
            "Classificacao",
            "Marca",
            "Qtd Ret",
        ]
    ].rename(
        columns={
            "Confecção": "Confecção Produção",
            "Confeccionado": "Produto Pedido",
            "Qtd": "Qtd Pedido",
            "Saldo": "Saldo Pedido",
            "Q.E": "Q.E Pedido",
            "Dt Emissao": "Dt Emissao OC",
            "Dt Entrega": "Dt Entrega Pedido",
            "Prioridade": "Prioridade Pedido",
            "Status": "Status Pedido",
            "Classificacao": "Etapa",
            "Marca": "Marca Pedido",
            "Qtd Ret": "Qtd Retornada",
        }
    )
else:
    aloc = pd.DataFrame(columns=["_cod"] + colunas_aloc)

if ped is None or ped.empty:
    st.sidebar.warning(
        "Sem arquivo de **Pedidos**: os itens aparecem como 'Sem confecção'."
    )
if not mapa_saldo2:
    st.sidebar.caption("Sem **Estoque** com Saldo 2 válido: a Q.E. será zero.")

# Cada item consome UM pedido de compra por vez, do mais antigo para o mais
# recente (Dt Emissão da OC). Quando o saldo da OC mais antiga acaba, passa para
# a seguinte — nunca rateamos a mesma necessidade entre várias OCs em paralelo.
COLS_OC = [coluna for coluna in aloc.columns if coluna != "_cod"]


def _registro_sem_oc(linha: pd.Series, unidades: float) -> dict:
    registro = linha.to_dict()
    registro.update(
        {
            "Compra": "",
            "Confecção Produção": "Sem confecção",
            "Produto Pedido": "",
            "Qtd Pedido": 0.0,
            "Saldo Pedido": 0.0,
            "Q.E Pedido": 0,
            "Dt Emissao OC": pd.NaT,
            "Dt Entrega Pedido": pd.NaT,
            "Prioridade Pedido": "—",
            "Status Pedido": "",
            "Etapa": "Sem produção",
            "Marca Pedido": "",
            "Qtd Retornada": 0.0,
            "Unidades": float(unidades),
            "Q.E": 0,
            "Tem Produção": False,
            "Finalizado": False,
        }
    )
    return registro


registros: list[dict] = []

for codigo, proj_cod in proj.groupby("_cod", sort=False):
    ocs = aloc[aloc["_cod"] == codigo].copy()
    ocs["_saldo"] = pd.to_numeric(ocs["Saldo Pedido"], errors="coerce").fillna(0.0)
    ocs["_qe"] = pd.to_numeric(ocs["Q.E Pedido"], errors="coerce").fillna(0.0)
    ocs = ocs.sort_values(
        ["Dt Emissao OC", "Dt Entrega Pedido", "Compra"],
        kind="stable",
        na_position="last",
    ).reset_index(drop=True)

    ordem_proj = proj_cod.sort_values(
        [chave_data, "Pedido"], kind="stable", na_position="last"
    )

    if ocs.empty:
        for _, linha in ordem_proj.iterrows():
            registros.append(_registro_sem_oc(linha, linha["Saldo"]))
        continue

    indice_oc = 0
    for _, linha in ordem_proj.iterrows():
        necessidade = float(linha["Saldo"])

        # Pedido já fechado na projeção: mantém a OC mais antiga só como
        # referência, sem consumir unidades nem Q.E.
        if necessidade <= 1e-9:
            oc = ocs.iloc[0]
            registro = linha.to_dict()
            registro.update(oc[COLS_OC].to_dict())
            registro.update(
                {
                    "Unidades": 0.0,
                    "Q.E": 0,
                    "Tem Produção": True,
                    "Finalizado": float(oc["Saldo Pedido"] or 0) <= 0,
                }
            )
            registros.append(registro)
            continue

        while necessidade > 1e-9 and indice_oc < len(ocs):
            disponivel = float(ocs.at[indice_oc, "_saldo"])
            if disponivel <= 1e-9:
                indice_oc += 1
                continue

            oc = ocs.iloc[indice_oc]
            alocada = min(necessidade, disponivel)
            qe_linha = min(alocada, float(ocs.at[indice_oc, "_qe"]))

            registro = linha.to_dict()
            registro.update(oc[COLS_OC].to_dict())
            registro.update(
                {
                    "Unidades": alocada,
                    "Q.E": int(round(qe_linha)),
                    "Tem Produção": True,
                    "Finalizado": float(oc["Saldo Pedido"] or 0) <= 0,
                }
            )
            registros.append(registro)

            ocs.at[indice_oc, "_saldo"] = disponivel - alocada
            ocs.at[indice_oc, "_qe"] = max(0.0, float(ocs.at[indice_oc, "_qe"]) - qe_linha)
            necessidade -= alocada
            if ocs.at[indice_oc, "_saldo"] <= 1e-9:
                indice_oc += 1

        if necessidade > 1e-9:
            registros.append(_registro_sem_oc(linha, necessidade))

base = pd.DataFrame(registros)

base["Compra"] = base["Compra"].fillna("").astype(str)
base["Q.E"] = pd.to_numeric(base["Q.E"], errors="coerce").fillna(0).astype(int)
base["Saldo Pedido"] = pd.to_numeric(base["Saldo Pedido"], errors="coerce").fillna(0.0)
base["Qtd Pedido"] = pd.to_numeric(base["Qtd Pedido"], errors="coerce").fillna(0.0)
base["Unidades"] = pd.to_numeric(base["Unidades"], errors="coerce").fillna(0.0)
base["Finalizado"] = base["Finalizado"].fillna(False).astype(bool)
base["Tem Produção"] = (
    base["Tem Produção"].fillna(False).astype(bool)
    & (base["Compra"].str.strip() != "")
)
base["Etapa"] = base["Etapa"].fillna("Sem produção")
base["Prioridade Pedido"] = base["Prioridade Pedido"].fillna("—")
base["Status Pedido"] = base["Status Pedido"].fillna("")
base["Confecção Produção"] = base["Confecção Produção"].fillna("Sem confecção")

sem_producao = ~base["Tem Produção"]
base.loc[sem_producao, "Confecção Produção"] = "Sem confecção"
base.loc[sem_producao, "Etapa"] = "Sem produção"

base_completa = base.copy()

# ==================== FILTROS ====================


def _opcoes(coluna: str) -> list[str]:
    return sorted(
        str(v).strip()
        for v in base_completa[coluna].dropna().unique()
        if str(v).strip()
    )


with st.sidebar:
    st.markdown("---")
    st.header("🔍 Filtros do rastreio")

    with st.expander("🧾 Pedidos e clientes", expanded=True):
        clientes_sel = st.multiselect(
            "Cliente",
            options=_opcoes("Cliente Resumo"),
            key="rp_clientes",
            help="Filtra pelo nome do cliente na planilha de Projeção.",
        )
        status_sel = st.multiselect(
            "Status do pedido (Projeção)",
            options=_opcoes("Status"),
            key="rp_status",
        )
        status_entrega_sel = st.multiselect(
            "Status da entrega",
            options=_opcoes("Status Entrega"),
            key="rp_status_entrega",
        )

    with st.expander("📦 Itens e produção", expanded=False):
        prod_sel = st.multiselect("Confecção", options=_opcoes("Confecção Produção"), key="rp_conf")
        etapas_sel = st.multiselect(
            "Etapa do pedido de compra",
            options=list(BUCKETS_RASTREABILIDADE) + [SEM_CLASSIFICACAO, "Sem produção"],
            key="rp_etapas",
        )
        marcas_sel = st.multiselect("Marca", options=_opcoes("Marca"), key="rp_marcas")
        operacoes_sel = st.multiselect(
            "Operação produtiva", options=_opcoes("Operação"), key="rp_operacoes"
        )
        colecoes_sel = st.multiselect("Coleção", options=_opcoes("Coleção"), key="rp_colecoes")

    with st.expander("📅 Datas e escopo", expanded=False):
        entrega_de = st.date_input(
            f"{rotulo_data} — a partir de", value=None, key="rp_data_de"
        )
        entrega_ate = st.date_input(
            f"{rotulo_data} — até", value=None, key="rp_data_ate"
        )
        somente_agendados = st.checkbox(
            "Somente com Dt Agendamento preenchida",
            value=False,
            key="rp_agendados",
        )
        somente_saldo = st.checkbox(
            "Somente itens com saldo em aberto (Saldo > 0)",
            value=True,
            key="rp_saldo",
        )
        somente_com_producao = st.checkbox(
            "Somente itens com pedido de compra",
            value=False,
            key="rp_com_producao",
        )
        somente_sem_producao = st.checkbox(
            "Somente itens sem confecção definida",
            value=False,
            key="rp_sem_producao",
        )
        incluir_finalizados = st.checkbox(
            "Incluir pedidos de compra com saldo zerado",
            value=False,
            key="rp_finalizados",
            help="Por padrão, mostra apenas o que ainda está em aberto na confecção.",
        )
        somente_qe = st.checkbox(
            "Somente itens com Q.E. > 0", value=False, key="rp_qe_positivo"
        )

busca = st.text_input(
    "🔎 Buscar pedido, cliente, item, pedido de compra ou confecção",
    value="",
    key="rp_busca",
    placeholder="Ex.: 78930 · Leroy · 66044 · Confecção ABC",
)

df = base.copy()

if somente_saldo:
    df = df[df["Saldo"] > 0]
if not incluir_finalizados:
    df = df[~df["Finalizado"]]
if somente_com_producao:
    df = df[df["Tem Produção"]]
if somente_sem_producao:
    df = df[~df["Tem Produção"]]
if somente_qe:
    df = df[df["Q.E"] > 0]
if somente_agendados:
    df = df[df["Dt Agendamento"].notna()]
if clientes_sel:
    df = df[df["Cliente Resumo"].isin(clientes_sel)]
if status_sel:
    df = df[df["Status"].isin(status_sel)]
if status_entrega_sel:
    df = df[df["Status Entrega"].isin(status_entrega_sel)]
if prod_sel:
    df = df[df["Confecção Produção"].isin(prod_sel)]
if etapas_sel:
    df = df[df["Etapa"].isin(etapas_sel)]
if marcas_sel:
    df = df[df["Marca"].isin(marcas_sel)]
if operacoes_sel:
    df = df[df["Operação"].isin(operacoes_sel)]
if colecoes_sel:
    df = df[df["Coleção"].isin(colecoes_sel)]
if entrega_de is not None:
    df = df[df[chave_data] >= pd.Timestamp(entrega_de)]
if entrega_ate is not None:
    df = df[df[chave_data] <= pd.Timestamp(entrega_ate) + pd.Timedelta(days=1)]

if busca.strip():
    termo = busca.strip().casefold()
    colunas_busca = [
        "Pedido",
        "Pedido Cliente",
        "Cliente",
        "Cód Confec",
        "Produto",
        "Compra",
        "Confecção Produção",
        "Marca",
    ]
    mascara = pd.Series(False, index=df.index)
    for coluna in colunas_busca:
        mascara |= (
            df[coluna]
            .astype("string")
            .fillna("")
            .str.casefold()
            .str.contains(termo, regex=False, na=False)
        )
    df = df[mascara]

if df.empty:
    st.markdown(
        '<div class="rp-vazio"><h3>Nenhum item encontrado</h3>'
        "<p>Ajuste os filtros ou a busca para ver o rastreio da produção.</p></div>",
        unsafe_allow_html=True,
    )
    st.stop()

df = df.sort_values(
    [chave_data, "Pedido", "Cód Confec"], kind="stable", na_position="last"
).reset_index(drop=True)

# ==================== KPIs ====================

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Pedidos", fmt_num(df["Pedido"].nunique()))
k2.metric("Itens", fmt_num(df.groupby(["Pedido", "Cód Confec"]).ngroups))
k3.metric("Unidades alocadas", fmt_num(df["Unidades"].sum()))
k4.metric("🚨 Q.E. total", fmt_num(df["Q.E"].sum()))
k5.metric("Confecções", fmt_num(df.loc[df["Tem Produção"], "Confecção Produção"].nunique()))
k6.metric(
    "Sem confecção",
    fmt_num(df.loc[~df["Tem Produção"], ["Pedido", "Cód Confec"]].drop_duplicates().shape[0]),
)

st.markdown(
    '<div class="rp-legend">'
    + "".join(
        f'<span><span class="rp-dot {classe_rastreabilidade(etapa)}"></span>{html.escape(etapa)}</span>'
        for etapa in BUCKETS_RASTREABILIDADE
    )
    + '<span><span class="rp-dot sem"></span>Sem confecção</span>'
    + "</div>",
    unsafe_allow_html=True,
)

# ==================== RENDERIZAÇÃO HTML ====================


def _esc(valor) -> str:
    return html.escape(str(valor) if valor is not None and not pd.isna(valor) else "")


def _qtd_txt(valor) -> str:
    """Quantidade legível: frações pequenas viram '0,4 un.' em vez de '0 un.'."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "—"
    if 0 < numero < 1:
        return f"{numero:.1f}".replace(".", ",") + " un."
    return f"{fmt_num(numero)} un."


def _linha_html(row: pd.Series, mostrar_pedido: bool = False) -> str:
    tem = bool(row["Tem Produção"])
    qe = int(row["Q.E"])
    etapa = str(row["Etapa"])
    dot = classe_rastreabilidade(etapa) if tem else "sem"
    conf_cls = "" if tem else " sem"
    pedido_html = (
        f'<span class="rp-linha-label">Pedido</span> '
        f'<span class="rp-linha-val">{_esc(row["Pedido"])}</span>'
        if mostrar_pedido
        else ""
    )
    compra = _esc(row["Compra"]) if tem else "—"
    pedida = _qtd_txt(row["Qtd Pedido"]) if tem else "—"
    saldo_oc = _qtd_txt(row["Saldo Pedido"]) if tem else "—"
    qe_html = f'<span class="rp-qe" title="Quantidade Emergencial">Q.E. {fmt_num(qe)}</span>' if qe > 0 else ""
    entrega = fmt_data(row["Dt Entrega Pedido"]) if tem and pd.notna(row["Dt Entrega Pedido"]) else "—"
    return (
        f'<div class="rp-linha{"" if tem else " rp-sem"}">'
        + pedido_html
        + '<span class="rp-linha-label">Ped. compra</span> '
        + f'<span class="rp-linha-val">{compra}</span>'
        + '<span class="rp-linha-label">Qtd. pedida</span> '
        + f'<span class="rp-linha-val">{pedida}</span>'
        + '<span class="rp-linha-label">Saldo OC</span> '
        + f'<span class="rp-linha-val">{saldo_oc}</span>'
        + '<span class="rp-linha-label">Qtd.</span> '
        + f'<span class="rp-linha-qtd">{_qtd_txt(row["Unidades"])}</span>'
        + f'<span class="rp-conf{conf_cls}">{_esc(row["Confecção Produção"])}</span>'
        + qe_html
        + f'<span class="rp-etapa"><span class="rp-dot {dot}"></span> {_esc(etapa)}</span>'
        + (f'<span class="rp-linha-label">Entrega</span> <span class="rp-linha-val">{entrega}</span>' if tem else "")
        + "</div>"
    )


def _html_pedido(pedido: str, grupo: pd.DataFrame) -> str:
    meta = grupo.iloc[0]
    n_itens = grupo["Cód Confec"].nunique()
    unidades = grupo["Unidades"].sum()
    qe = grupo["Q.E"].sum()
    confs = grupo.loc[grupo["Tem Produção"], "Confecção Produção"].nunique()
    cliente = _esc(meta["Cliente"])
    cliente_curto = _esc(meta["Cliente Resumo"])
    ped_cli = _esc(meta["Pedido Cliente"]) if meta["Pedido Cliente"] else "—"
    data_esc = (
        f"{rotulo_data}: {fmt_data(meta[chave_data])}"
        if pd.notna(meta.get(chave_data))
        else f"{rotulo_data}: —"
    )

    itens_html = []
    for cod, item in grupo.groupby("Cód Confec", sort=False):
        dados = item.iloc[0]
        linhas = "".join(_linha_html(r) for _, r in item.iterrows())
        desc = _esc(dados["Produto"])
        tam = _esc(dados["Tamanho"]) if dados["Tamanho"] else ""
        tam_html = f' <span class="rp-meta">Tam. {tam}</span>' if tam else ""
        itens_html.append(
            '<div class="rp-item">'
            '<div class="rp-item-head">'
            f'<span class="rp-cod">{_esc(cod)}</span>'
            f'<span class="rp-desc">{desc}</span>'
            + tam_html
            + f'<span class="rp-saldo">Saldo na projeção: {fmt_num(dados["Saldo"])} un.</span>'
            + "</div>"
            f'<div class="rp-linhas">{linhas}</div>'
            "</div>"
        )

    return (
        '<div class="rp-order">'
        '<div class="rp-order-head">'
        f'<span class="rp-order-title">Pedido {_esc(pedido)}</span>'
        f'<span class="rp-order-cliente" title="{cliente}">Cliente: {cliente_curto}</span>'
        f'<span class="rp-meta">Ped. cliente {ped_cli}</span>'
        f'<span class="rp-meta">📅 {_esc(data_esc)}</span>'
        f'<span class="rp-meta">{n_itens} item(ns)</span>'
        f'<span class="rp-meta">{fmt_num(unidades)} un.</span>'
        f'<span class="rp-meta">{confs} confecção(ões)</span>'
        + (f'<span class="rp-meta">🚨 Q.E. {fmt_num(qe)}</span>' if qe > 0 else "")
        + "</div>"
        f'<div class="rp-items">{"".join(itens_html)}</div>'
        "</div>"
    )


def _html_confeccao(confeccao: str, grupo: pd.DataFrame) -> str:
    n_pedidos = grupo["Pedido"].nunique()
    unidades = grupo["Unidades"].sum()
    qe = grupo["Q.E"].sum()
    linhas = "".join(_linha_html(r, mostrar_pedido=True) for _, r in grupo.iterrows())
    return (
        '<div class="rp-order">'
        '<div class="rp-order-head">'
        f'<span class="rp-order-title">🏭 {_esc(confeccao)}</span>'
        f'<span class="rp-meta">{n_pedidos} pedido(s)</span>'
        f'<span class="rp-meta">{fmt_num(unidades)} un.</span>'
        + (f'<span class="rp-meta">🚨 Q.E. {fmt_num(qe)}</span>' if qe > 0 else "")
        + "</div>"
        f'<div class="rp-linhas">{linhas}</div>'
        "</div>"
    )


def _html_data(data_rotulo: str, grupo: pd.DataFrame) -> str:
    """Resumo dos itens de uma data e, abaixo, os pedidos afetados."""
    n_pedidos = grupo["Pedido"].nunique()
    n_itens = grupo["Cód Confec"].nunique()
    unidades = grupo["Unidades"].sum()
    qe = grupo["Q.E"].sum()
    confs = grupo.loc[grupo["Tem Produção"], "Confecção Produção"].nunique()

    itens_html = []
    for cod, item in grupo.groupby("Cód Confec", sort=False):
        dados = item.iloc[0]
        un = item["Unidades"].sum()
        qe_item = item["Q.E"].sum()
        conf_item = item.loc[item["Tem Produção"], "Confecção Produção"].nunique()
        desc = _esc(dados["Produto"])
        itens_html.append(
            '<div class="rp-item">'
            '<div class="rp-item-head">'
            f'<span class="rp-cod">{_esc(cod)}</span>'
            f'<span class="rp-desc">{desc}</span>'
            f'<span class="rp-meta">{fmt_num(un)} un.</span>'
            + (f'<span class="rp-meta">{conf_item} confecção(ões)</span>' if conf_item else "")
            + (f'<span class="rp-meta">🚨 Q.E. {fmt_num(qe_item)}</span>' if qe_item > 0 else "")
            + "</div></div>"
        )

    pedidos_html = []
    for pedido, sub in grupo.groupby("Pedido", sort=False):
        pedidos_html.append(_html_pedido(pedido, sub))

    return (
        '<div class="rp-order">'
        '<div class="rp-order-head">'
        f'<span class="rp-order-title">📅 {_esc(data_rotulo)}</span>'
        f'<span class="rp-meta">{n_pedidos} pedido(s)</span>'
        f'<span class="rp-meta">{n_itens} item(ns)</span>'
        f'<span class="rp-meta">{fmt_num(unidades)} un.</span>'
        f'<span class="rp-meta">{confs} confecção(ões)</span>'
        + (f'<span class="rp-meta">🚨 Q.E. {fmt_num(qe)}</span>' if qe > 0 else "")
        + "</div>"
        '<div class="rp-data-titulo">Itens nesta data</div>'
        f'<div class="rp-items">{"".join(itens_html)}</div>'
        '<div class="rp-data-titulo">Pedidos afetados</div>'
        f'<div class="rp-items">{"".join(pedidos_html)}</div>'
        "</div>"
    )


# ==================== ABAS ====================

expandir_todos = st.toggle(
    "Expandir todos os agrupamentos", value=False, key="rp_expandir"
)

ordens = (
    df.groupby("Pedido", sort=False)
    .agg(entrega=(chave_data, "min"), unidades=("Unidades", "sum"))
    .sort_values(["entrega", "unidades"], ascending=[True, False], na_position="last")
)

limite = st.session_state.setdefault("rp_limite", 40)

tab_pedidos, tab_data, tab_conf, tab_tabela = st.tabs(
    [
        f"🧾 Por pedido ({df['Pedido'].nunique()})",
        "📅 Por data ("
        f"{df[chave_data].nunique(dropna=True) + int(df[chave_data].isna().any())}"
        ")",
        f"🏭 Por confecção ({df.loc[df['Tem Produção'], 'Confecção Produção'].nunique()})",
        "📊 Tabela e exportação",
    ]
)

with tab_pedidos:
    st.caption(
        "Cada pedido da Projeção com seus itens e, abaixo de cada item, "
        "os pedidos de compra que estão produzindo — exatamente no formato solicitado."
    )
    selecionadas = ordens.index[:limite]
    for pedido in selecionadas:
        grupo = df[df["Pedido"] == pedido]
        with st.expander(
            f"Pedido {pedido} · {grupo.iloc[0]['Cliente Resumo']} · "
            f"{grupo['Cód Confec'].nunique()} item(ns) · {fmt_num(grupo['Unidades'].sum())} un.",
            expanded=expandir_todos,
        ):
            st.markdown(_html_pedido(pedido, grupo), unsafe_allow_html=True)

    if limite < len(ordens):
        if st.button("➕ Mostrar mais pedidos", key="rp_mais", width="stretch"):
            st.session_state["rp_limite"] = limite + 40
            st.rerun()
        st.caption(f"Exibindo {len(selecionadas)} de {len(ordens)} pedidos.")
    else:
        st.caption(f"Todos os {len(ordens)} pedidos estão exibidos.")

with tab_data:
    st.caption(
        f"Itens agrupados pela **{rotulo_data}** considerada. Abra uma data para ver "
        "os itens daquele dia e, em seguida, os pedidos afetados com confecção e pedido de compra."
    )
    dados_data = df.copy()
    sem_data = pd.Timestamp.max
    dados_data["_data_grupo"] = dados_data[chave_data].fillna(sem_data)
    for data_grupo, grupo in dados_data.groupby("_data_grupo", sort=True):
        rotulo_grupo = "Sem data" if data_grupo == sem_data else fmt_data(data_grupo)
        with st.expander(
            f"{rotulo_grupo} · {grupo['Pedido'].nunique()} pedido(s) · "
            f"{grupo['Cód Confec'].nunique()} item(ns) · "
            f"{fmt_num(grupo['Unidades'].sum())} un.",
            expanded=expandir_todos,
        ):
            st.markdown(_html_data(rotulo_grupo, grupo), unsafe_allow_html=True)

with tab_conf:
    st.caption(
        "A mesma informação agrupada por confecção — útil para conferir a carga "
        "de cada fornecedor e identificar itens ainda sem destino."
    )
    confs = sorted(df["Confecção Produção"].unique(), key=lambda s: (s == "Sem confecção", str(s)))
    for conf in confs:
        grupo = df[df["Confecção Produção"] == conf]
        with st.expander(
            f"{conf} · {grupo['Pedido'].nunique()} pedido(s) · "
            f"{fmt_num(grupo['Unidades'].sum())} un.",
            expanded=expandir_todos,
        ):
            st.markdown(_html_confeccao(conf, grupo), unsafe_allow_html=True)

with tab_tabela:
    colunas_tabela = {
        "Pedido": "Pedido",
        "Pedido Cliente": "Ped. cliente",
        "Cliente Resumo": "Cliente",
        "Cód Confec": "Item",
        "Produto": "Produto",
        "Compra": "Pedido de compra",
        "Dt Emissao OC": "Emissão OC",
        "Qtd Pedido": "Qtd. pedida (OC)",
        "Saldo Pedido": "Saldo OC",
        "Confecção Produção": "Confecção",
        "Unidades": "Unidades",
        "Q.E": "Q.E.",
        "Etapa": "Etapa",
        "Status Pedido": "Status OC",
        "Prioridade Pedido": "Prioridade",
        chave_data: f"Data considerada ({rotulo_data})",
        "Dt Entrega": "Dt entrega (projeção)",
        "Dt Agendamento": "Dt agendamento (projeção)",
        "Dt Entrega Pedido": "Entrega (OC)",
        "Saldo": "Saldo projeção",
        "Marca": "Marca",
        "Operação": "Operação",
    }
    tabela = df[[c for c in colunas_tabela if c in df.columns]].rename(columns=colunas_tabela)

    st.dataframe(
        tabela,
        hide_index=True,
        width="stretch",
        column_config={
            "Qtd. pedida (OC)": st.column_config.NumberColumn(
                "Qtd. pedida (OC)", format="%.2f"
            ),
            "Saldo OC": st.column_config.NumberColumn("Saldo OC", format="%.2f"),
            "Unidades": st.column_config.NumberColumn("Unidades", format="%.2f"),
            "Q.E.": st.column_config.NumberColumn("Q.E.", format="%d"),
            "Saldo projeção": st.column_config.NumberColumn("Saldo projeção", format="%d"),
            f"Data considerada ({rotulo_data})": st.column_config.DateColumn(
                f"Data considerada ({rotulo_data})", format="DD/MM/YYYY"
            ),
            "Dt entrega (projeção)": st.column_config.DateColumn(
                "Dt entrega (projeção)", format="DD/MM/YYYY"
            ),
            "Dt agendamento (projeção)": st.column_config.DateColumn(
                "Dt agendamento (projeção)", format="DD/MM/YYYY"
            ),
            "Entrega (OC)": st.column_config.DateColumn("Entrega (OC)", format="DD/MM/YYYY"),
        },
    )

    csv = tabela.to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig").encode("utf-8-sig")
    st.download_button(
        "⬇️ Baixar CSV",
        data=csv,
        file_name="rastreio_producao.csv",
        mime="text/csv",
        key="rp_csv",
    )

    # Resumo para Excel: uma aba com o rastreio e outra com o total por confecção.
    resumo_conf = (
        df.groupby("Confecção Produção", as_index=False)
        .agg(
            Pedidos=("Pedido", "nunique"),
            Itens=("Cód Confec", "nunique"),
            Unidades=("Unidades", "sum"),
            **{"Q.E.": ("Q.E", "sum")},
        )
        .sort_values("Unidades", ascending=False)
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
        tabela.to_excel(writer, sheet_name="Rastreio", index=False)
        resumo_conf.to_excel(writer, sheet_name="Por confecção", index=False)
        for nome, larguras in (
            (
                "Rastreio",
                [
                    12, 16, 30, 12, 45, 16, 16, 14, 14, 35, 12, 10, 20,
                    20, 14, 18, 18, 20, 16, 16, 18, 20,
                ],
            ),
            ("Por confecção", [42, 12, 12, 14, 12]),
        ):
            planilha = writer.sheets[nome]
            planilha.freeze_panes(1, 0)
            planilha.autofilter(0, 0, len(tabela if nome == "Rastreio" else resumo_conf), len(larguras) - 1)
            for i, largura in enumerate(larguras):
                planilha.set_column(i, i, largura)
    st.download_button(
        "⬇️ Baixar Excel (2 abas)",
        data=buf.getvalue(),
        file_name="rastreio_producao.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="rp_xlsx",
    )

# ==================== REGRAS ====================

with st.expander("ℹ️ Como o rastreio é montado", expanded=False):
    st.markdown(
        f"""
        1. Os itens vêm da planilha de **Projeção** (pedido, cliente, código do item e saldo em aberto).
        2. A **data considerada** é escolhida na barra lateral entre **Dt Entrega** e
           **Dt Agendamento**; se a escolhida estiver vazia, usa a outra. Ela define filtros,
           ordenação e exibição.
        3. Cada item consome **um pedido de compra por vez**, do mais antigo para o mais
           recente (`Dt Emissão`). Quando o saldo da OC mais antiga acaba, passa para a
           seguinte — a necessidade nunca é dividida entre várias OCs ao mesmo tempo.
        4. Cada linha mostra a **Qtd. pedida** (quantidade original da OC), o **Saldo OC** e a
           **Qtd.** efetivamente alocada naquele pedido da projeção.
        5. Quando não há pedido de compra disponível para o saldo restante, ele aparece como
           **Sem confecção** — é o ponto a ser verificado com o planejamento.
        6. A **Q.E.** segue a régua do Kanban: `|Saldo 2| × {fator_urgencia:.2f}`, calculada uma
           única vez por código e entregue primeiro ao pedido de compra mais antigo, limitada
           ao saldo aberto da OC.
        7. A aba **Por data** agrupa os itens pela data considerada e permite expandir cada
           data para ver os pedidos afetados, com confecção e pedido de compra.
        8. Esta tela **não sugere compras** e não altera os arquivos — ela apenas mostra quem
           já vai produzir cada item da projeção.
        """,
        unsafe_allow_html=False,
    )
