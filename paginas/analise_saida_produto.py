"""
Análise de Saída de Produto
---------------------------
Lê o histórico de vendas/faturamento (ex.: "Analise de chug do burvis.xlsx"),
mostra a saída de produtos no tempo e cruza com o estoque atual.

Estoque médio = saída média diária do produto × N dias, com N ajustável na
barra lateral (mesmo espírito do fator de Q.E. do Kanban).
"""
from __future__ import annotations

import io
import unicodedata

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from nucleo import (
    aplicar_estilo_comum,
    cabecalho,
    fmt_num,
    normalizar_cod,
    preparar_estoque,
    template_plotly,
)

st.set_page_config(
    page_title="Saída de Produto — Visualfil",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)
aplicar_estilo_comum()


# ------------------------------------------------------------------ helpers
def _norm(texto) -> str:
    """Remove acentos e pontuação para comparar nomes/valores de colunas."""
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return "".join(c for c in sem_acento.lower() if c.isalnum())


def _coluna(frame: pd.DataFrame, *nomes: str) -> str:
    """Localiza uma coluna por alias, ignorando acentos e pontuação."""
    alvos = {_norm(n) for n in nomes}
    for coluna in frame.columns:
        if _norm(coluna) in alvos:
            return coluna
    return ""


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(
        serie.astype(str)
        .str.replace("R$", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False),
        errors="coerce",
    ).fillna(0.0)


def _texto(serie: pd.Series, padrao: str = "") -> pd.Series:
    return serie.map(
        lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else padrao
    )


def _codigo(valor) -> str:
    """Código de produto sem casas decimais (23032.0 -> '23032')."""
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    return texto


def _upload(rotulo: str, chave: str, ajuda: str = ""):
    arquivo = st.sidebar.file_uploader(
        rotulo, type=["xlsx", "xls", "csv"], key=chave, help=ajuda
    )
    if arquivo is not None:
        st.session_state[f"{chave}_bytes"] = arquivo.getvalue()
    return st.session_state.get(f"{chave}_bytes")


def _ler(bytes_arquivo: bytes, nome: str = "") -> pd.DataFrame:
    extensao = nome.lower().rsplit(".", 1)[-1] if "." in nome else "xlsx"
    if extensao == "csv":
        return pd.read_csv(io.BytesIO(bytes_arquivo), sep=None, engine="python")
    return pd.read_excel(io.BytesIO(bytes_arquivo))


# ------------------------------------------------------------------ interface
cabecalho(
    "🚚 Análise de Saída de Produto",
    "Histórico de faturamento × estoque atual, com estoque médio calculado "
    "pela saída média do produto em N dias (N ajustável).",
)

bytes_vendas = _upload(
    "📄 Histórico de vendas (.xlsx/.csv)",
    "saida_vendas",
    "Planilha com Produto, Descrição, Qtd e Dt. Real Saída.",
)
bytes_estoque = _upload(
    "📦 Estoque (.xlsx/.csv)",
    "saida_estoque",
    "Opcional.Usado para cruzar a saída com o estoque disponível (Saldo 2 por padrão).",
)

if bytes_vendas is None:
    st.info("👆 Envie o **histórico de vendas** na barra lateral para começar.")
    st.stop()

try:
    vendas = _ler(bytes_vendas)
except Exception as erro:
    st.error(f"Não foi possível ler o histórico: {erro}")
    st.stop()

# ------------------------------------------------------------------ preparo
col_data = _coluna(
    vendas, "Dt. Real Saída", "Dt Real Saida", "Data de Saída", "Data Saída",
    "Dt Faturado", "Data Faturamento", "Dt Pedido",
)
col_qtd = _coluna(vendas, "Qtd", "Quantidade", "Qtd Unid")
col_valor = _coluna(vendas, "R$ Total", "Valor Total", "Total")
col_prod = _coluna(vendas, "Produto", "Código Produto", "Cod Produto", "Cód Prod")
col_desc = _coluna(vendas, "Descrição", "Descricao", "Item", "Produto Descrição")
col_tipo = _coluna(vendas, "Tipo Produto", "Tipo do Produto", "Tipo")
col_marca = _coluna(vendas, "Marca", "Sub-Marca")
col_cliente = _coluna(vendas, "Cliente", "Fantasia")
col_rep = _coluna(vendas, "Representante", "Confecção", "Fornecedor")
col_pedido = _coluna(vendas, "Pedido", "No. Pedido Cli")

base = pd.DataFrame(index=vendas.index)
base["Data"] = pd.to_datetime(vendas[col_data], errors="coerce") if col_data else pd.NaT
base["Qtd"] = _numero(vendas[col_qtd]) if col_qtd else 0.0
base["Receita"] = _numero(vendas[col_valor]) if col_valor else 0.0
base["Codigo"] = vendas[col_prod].map(_codigo) if col_prod else ""
base["Descricao"] = _texto(vendas[col_desc], "Sem descrição") if col_desc else "Sem descrição"
base["Tipo"] = _texto(vendas[col_tipo], "Sem tipo") if col_tipo else "Sem tipo"
base["Marca"] = _texto(vendas[col_marca], "Sem marca") if col_marca else "Sem marca"
base["Cliente"] = _texto(vendas[col_cliente], "Sem cliente") if col_cliente else "Sem cliente"
base["Representante"] = _texto(vendas[col_rep], "Sem representante") if col_rep else "Sem representante"
base["Pedido"] = vendas[col_pedido].map(_codigo) if col_pedido else ""

base = base[base["Data"].notna()].copy()
if base.empty:
    st.warning("Nenhuma data de saída válida encontrada na planilha.")
    st.stop()

# ------------------------------------------------------------------ filtros
with st.sidebar:
    st.markdown("---")
    st.header("🔍 Filtros")
    marcas = sorted(base["Marca"].unique())
    tipos = sorted(base["Tipo"].unique())
    clientes = sorted(base["Cliente"].unique())
    reps = sorted(base["Representante"].unique())
    produtos = sorted(z for z in base["Codigo"].unique() if z)

    marca_sel = st.multiselect("Marca", marcas, default=marcas)
    tipo_sel = st.multiselect("Tipo de produto", tipos, default=tipos)
    cliente_sel = st.multiselect("Cliente", clientes, default=clientes)
    rep_sel = st.multiselect("Representante / confecção", reps, default=reps)
    prod_sel = st.multiselect("Produto (código)", produtos, default=produtos)

    st.markdown("---")
    st.header("📅 Período")
    d_min, d_max = base["Data"].min().date(), base["Data"].max().date()
    periodo = st.date_input(
        "Datas de saída", value=(d_min, d_max),
        min_value=d_min, max_value=d_max, format="DD/MM/YYYY",
    )
    if not isinstance(periodo, (tuple, list)) or len(periodo) != 2:
        st.stop()
    inicio, fim = periodo

    st.markdown("---")
    st.header("📦 Estoque médio")
    janela = st.slider(
        "Janela de saída (N dias)",
        min_value=7, max_value=365, value=30, step=1, key="saida_janela",
        help=(
            "Estoque médio = saída média diária do produto × N dias. "
            "É o mesmo espírito do fator de Q.E., mas aplicado à demanda: "
            "quantas peças o produto costuma sair em N dias."
        ),
    )

df = base[
    base["Marca"].isin(marca_sel)
    & base["Tipo"].isin(tipo_sel)
    & base["Cliente"].isin(cliente_sel)
    & base["Representante"].isin(rep_sel)
    & base["Codigo"].isin(prod_sel)
    & (base["Data"].dt.date >= inicio)
    & (base["Data"].dt.date <= fim)
].copy()

if df.empty:
    st.warning("Nenhuma saída encontrada com os filtros/período selecionados.")
    st.stop()

dias = max(1, (pd.Timestamp(fim) - pd.Timestamp(inicio)).days + 1)

# ------------------------------------------------------------------ estoque
mapa_cod: dict[str, float] = {}
mapa_desc: dict[str, float] = {}
mapa_tec_cod: dict[str, str] = {}
mapa_tec_desc: dict[str, str] = {}
col_estoque_usada = ""
avisos: list[str] = []

if bytes_estoque is not None:
    try:
        est = preparar_estoque(_ler(bytes_estoque))
        candidatas = [
            c for c in ("Saldo 2", "Saldo 1", "Saldo 3", "Saldo 5", "Estoque")
            if c in est.columns
        ]
        if candidatas:
            col_estoque_usada = st.sidebar.selectbox(
                "Coluna de estoque", candidatas, index=0
            )
            valores = _numero(est[col_estoque_usada])
            col_cod_est = _coluna(
                est, "Cód Confec", "Cod Confec", "Código", "Codigo",
                "Cód Produto", "Cód. Produto", "Cod Produto", "Produto", "SKU",
            )
            if col_cod_est:
                mapa_cod = (
                    valores.groupby(est[col_cod_est].map(normalizar_cod))
                    .sum().to_dict()
                )
            col_desc = _coluna(est, "Descrição", "Descricao", "Item")
            if col_desc:
                mapa_desc = (
                    valores.groupby(est[col_desc].map(_norm)).sum().to_dict()
                )
            col_tec = _coluna(
                est, 'Teto Faz "x" Confec', 'Tec Faz "x" Confec',
                "Teto Faz x Confec", "Tec Faz x Confec",
            )
            if col_tec:
                tec = est[col_tec].map(
                    lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else ""
                )
                if col_cod_est:
                    mapa_tec_cod = (
                        tec.groupby(est[col_cod_est].map(normalizar_cod))
                        .first().to_dict()
                    )
                if col_desc:
                    mapa_tec_desc = (
                        tec.groupby(est[col_desc].map(_norm)).first().to_dict()
                    )
        else:
            avisos.append("Estoque sem coluna Saldo 1/2/3/5 ou Estoque reconhecida.")
    except Exception as erro:
        avisos.append(f"Falha ao ler estoque: {erro}")
else:
    avisos.append("Envie o estoque para cruzar com as saídas.")


def _estoque_de(codigo: str, descricao: str) -> float:
    chave = str(normalizar_cod(codigo) or "").strip()
    if chave and chave in mapa_cod:
        return float(mapa_cod[chave])
    chave_desc = _norm(descricao)
    if chave_desc and chave_desc in mapa_desc:
        return float(mapa_desc[chave_desc])
    return 0.0


def _teto_de(codigo: str, descricao: str) -> str:
    chave = str(normalizar_cod(codigo) or "").strip()
    if chave and chave in mapa_tec_cod:
        return str(mapa_tec_cod[chave] or "")
    chave_desc = _norm(descricao)
    if chave_desc and chave_desc in mapa_tec_desc:
        return str(mapa_tec_desc[chave_desc] or "")
    return ""


# ------------------------------------------------------------------- agregado
group_cols = ["Codigo", "Descricao", "Tipo", "Marca"]
agg = {
    "Qtd": ("Qtd", "sum"),
    "Receita": ("Receita", "sum"),
    "Linhas": ("Qtd", "size"),
}
if df["Pedido"].ne("").any():
    agg["Pedidos"] = ("Pedido", "nunique")

prod = (
    df.groupby(group_cols, as_index=False)
    .agg(**agg)
    .sort_values("Qtd", ascending=False)
    .copy()
)

prod["Estoque atual"] = [
    _estoque_de(c, d) for c, d in zip(prod["Codigo"], prod["Descricao"])
]
teto_produto = pd.Series(
    [_teto_de(c, d) for c, d in zip(prod["Codigo"], prod["Descricao"])],
    index=prod.index,
).replace("", pd.NA)
prod['Teto Faz "x" Confec'] = (
    pd.to_numeric(teto_produto, errors="coerce")
    .map(lambda valor: np.floor(valor) if pd.notna(valor) else pd.NA)
    .astype("Int64")
)
prod["Saída/dia"] = prod["Qtd"] / dias
# Estoque médio = média de saída diária do produto projetada em N dias.
prod["Estoque médio"] = prod["Saída/dia"] * janela
prod["Saída/mês"] = prod["Saída/dia"] * 30.0
prod["Cobertura (dias)"] = np.where(
    prod["Saída/dia"] > 0, prod["Estoque atual"] / prod["Saída/dia"], np.nan
)
prod["Cobertura (N dias)"] = np.where(
    prod["Estoque médio"] > 0, prod["Estoque atual"] / prod["Estoque médio"], np.nan
)
prod["Saldo vs. estoque médio"] = prod["Estoque atual"] - prod["Estoque médio"]

tem_estoque = bool(mapa_cod or mapa_desc)
if tem_estoque:
    razao = np.where(
        prod["Estoque médio"] > 0,
        prod["Estoque atual"] / prod["Estoque médio"],
        np.inf,
    )
    prod["Situação"] = np.select(
        [
            prod["Estoque médio"] <= 0,
            prod["Estoque atual"] <= 0,
            razao < 0.5,
            razao < 0.8,
            razao <= 1.2,
        ],
        ["Sem saída", "Sem estoque", "Crítico", "Abaixo", "Adequado"],
        default="Acima",
    )
else:
    prod["Situação"] = "Estoque não informado"

# Filtro de situação (depende do estoque, por isso fica após o agregado).
with st.sidebar:
    st.markdown("---")
    st.header("🎯 Situação")
    ordem_situacoes = [
        "Crítico", "Abaixo", "Adequado", "Acima",
        "Sem estoque", "Sem saída", "Estoque não informado",
    ]
    presentes = [s for s in ordem_situacoes if s in set(prod["Situação"])]
    situacao_sel = st.multiselect(
        "Situação do estoque", presentes, default=presentes,
        key="saida_situacao",
        help="Filtra os produtos pela relação entre estoque atual e estoque médio.",
    )
    # Ao mudar N, algumas situações podem deixar de existir: mantém só as válidas.
    situacao_sel = [s for s in situacao_sel if s in presentes] or presentes

prod = prod[prod["Situação"].isin(situacao_sel)].copy()
if prod.empty:
    st.warning("Nenhum produto com a situação selecionada.")
    st.stop()
df = df[df["Codigo"].isin(set(prod["Codigo"]))].copy()

if avisos:
    st.caption("⚠️ " + " · ".join(avisos))
if col_estoque_usada:
    encontrados = int((prod["Estoque atual"] > 0).sum())
    st.caption(
        f"Estoque médio = saída média diária × {janela} dias "
        "(mesmo espírito do ajuste de Q.E.). "
        f"Cobertura = estoque atual ÷ saída média diária. "
        f"Produtos com estoque encontrado: {encontrados} de {len(prod)}."
    )

# ------------------------------------------------------------------- KPIs
total_qtd = float(df["Qtd"].sum())
total_receita = float(df["Receita"].sum())
kpis = st.columns(4)
kpis[0].metric("Peças saídas", fmt_num(total_qtd))
kpis[1].metric("Receita (R$)", fmt_num(total_receita))
kpis[2].metric("Produtos com saída", prod["Codigo"].nunique())
kpis[3].metric("Saída média/dia", fmt_num(total_qtd / dias))

if tem_estoque:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Estoque médio total ({janela}d)", fmt_num(prod["Estoque médio"].sum()))
    c2.metric(
        "Itens críticos",
        int((prod["Situação"] == "Crítico").sum()),
    )
    c3.metric(
        "Itens abaixo",
        int((prod["Situação"] == "Abaixo").sum()),
    )
    c4.metric(
        "Itens sem estoque",
        int((prod["Situação"] == "Sem estoque").sum()),
    )

st.markdown("---")

# --------------------------------------------------------------- gráficos
diario = (
    df.groupby(df["Data"].dt.date, as_index=False)
    .agg(Qtd=("Qtd", "sum"), Receita=("Receita", "sum"))
    .rename(columns={"Data": "Data"})
)

col1, col2 = st.columns([3, 2])
with col1:
    st.markdown("### 🚚 Saída por dia")
    fig = px.bar(diario, x="Data", y="Qtd", labels={"Data": "Data", "Qtd": "Peças"})
    fig.update_layout(template=template_plotly(), margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
with col2:
    st.markdown("### 🔥 Top 15 produtos por saída")
    top = prod.head(15).sort_values("Qtd")
    fig = px.bar(
        top, x="Qtd", y="Descricao", orientation="h",
        labels={"Qtd": "Peças", "Descricao": "Produto"}, text="Qtd",
    )
    fig.update_layout(template=template_plotly(), margin=dict(t=20, l=10))
    st.plotly_chart(fig, width="stretch")

col3, col4 = st.columns(2)
with col3:
    st.markdown("### 🧵 Saída por tipo de produto")
    por_tipo = df.groupby("Tipo", as_index=False)["Qtd"].sum().sort_values("Qtd", ascending=False)
    fig = px.pie(por_tipo, values="Qtd", names="Tipo", hole=0.55)
    fig.update_layout(template=template_plotly())
    st.plotly_chart(fig, width="stretch")
with col4:
    st.markdown("### 🏷️ Saída por marca")
    por_marca = df.groupby("Marca", as_index=False)["Qtd"].sum().sort_values("Qtd", ascending=False)
    fig = px.bar(por_marca, x="Marca", y="Qtd", labels={"Qtd": "Peças"})
    fig.update_layout(template=template_plotly())
    st.plotly_chart(fig, width="stretch")

if tem_estoque:
    st.markdown(f"### ⚖️ Estoque atual × estoque médio ({janela}d) — top 20")
    comp = prod.head(20).sort_values("Qtd", ascending=True)
    fig = px.bar(
        comp, x=["Estoque atual", "Estoque médio"], y="Descricao",
        orientation="h", barmode="group",
        labels={"value": "Peças", "variable": "Base"},
    )
    fig.update_layout(template=template_plotly(), margin=dict(t=20, l=10))
    st.plotly_chart(fig, width="stretch")

st.markdown("---")

# ------------------------------------------------------------------ tabela
st.markdown("### 📋 Saída × estoque por produto")
col_medio = f"Estoque médio ({janela}d)"
tabela = prod.rename(
    columns={
        "Codigo": "Cód. produto",
        "Descricao": "Descrição",
        "Tipo": "Tipo produto",
        "Qtd": "Peças saídas",
        "Receita": "R$ total",
        "Linhas": "Linhas",
        "Pedidos": "Pedidos",
        'Teto Faz "x" Confec': 'Teto Faz "x" Confec',
        "Saída/dia": "Saída/dia",
        "Saída/mês": "Saída/mês",
        "Estoque médio": col_medio,
        "Cobertura (dias)": "Cobertura (dias)",
        "Cobertura (N dias)": "Cobertura (N)",
        "Saldo vs. estoque médio": "Saldo vs. média",
    }
)
colunas = [c for c in [
    "Cód. produto", "Descrição", "Tipo produto", "Marca", "Peças saídas",
    "Receita", "Pedidos", "Estoque atual", col_medio, "Saída/mês",
    "Cobertura (dias)", "Cobertura (N)", "Saldo vs. média", 'Teto Faz "x" Confec',
    "Situação",
] if c in tabela.columns]

st.dataframe(
    tabela[colunas].style.format({
        "Receita": "{:,.2f}",
        "Estoque atual": "{:,.0f}",
        col_medio: "{:,.0f}",
        "Saída/dia": "{:,.1f}",
        "Saída/mês": "{:,.0f}",
        "Cobertura (dias)": "{:,.0f}",
        "Cobertura (N)": "{:,.2f}",
        "Saldo vs. média": "{:+,.0f}",
    }),
    hide_index=True,
    width="stretch",
    height=520,
)

st.download_button(
    "⤓ Exportar análise (CSV)",
    data=tabela[colunas].to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
    file_name="analise_saida_produto.csv",
    mime="text/csv",
)

