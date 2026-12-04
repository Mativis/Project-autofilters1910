"""
AnÃ¡lise de SaÃ­da de Produto
---------------------------
LÃª um histÃ³rico de vendas/faturamento (ex.: "Analise de chug do burvis.xlsx"),
analisa a saÃ­da por produto no tempo e cruza com o estoque atual usando um
fator de estoque mÃ©dio ajustÃ¡vel de 30% a 300% (padrÃ£o 110%, mesmo espÃ­rito
do ajuste de Q.E.).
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
    normalizar_cod,
    preparar_estoque,
    template_plotly,
)

st.set_page_config(
    page_title="SaÃ­da de Produto â€” Visualfil",
    page_icon="ðŸšš",
    layout="wide",
    initial_sidebar_state="expanded",
)
aplicar_estilo_comum()


def _norm(texto: str) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return "".join(c for c in sem_acento.lower() if c.isalnum())


def _coluna(frame: pd.DataFrame, *nomes: str) -> str:
    """Encontra uma coluna por alias, ignorando acentos e pontuaÃ§Ã£o."""
    alvos = {_norm(n) for n in nomes}
    for coluna in frame.columns:
        if _norm(coluna) in alvos:
            return coluna
    return ""


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(
        serie.astype(str).str.replace("R$", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False),
        errors="coerce",
    ).fillna(0.0)


def _texto(serie: pd.Series, padrao: str = "") -> pd.Series:
    return serie.map(
        lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else padrao
    )


def _upload(rotulo: str, chave: str, ajuda: str = "") -> bytes | None:
    arquivo = st.sidebar.file_uploader(rotulo, type=["xlsx", "xls"], key=chave, help=ajuda)
    if arquivo is not None:
        st.session_state[f"{chave}_bytes"] = arquivo.getvalue()
    return st.session_state.get(f"{chave}_bytes")


cabecalho(
    "ðŸšš AnÃ¡lise de SaÃ­da de Produto",
    "HistÃ³rico de vendas/faturamento Ã— estoque atual, com estoque mÃ©dio ajustÃ¡vel "
    "(30% a 300%, padrÃ£o 110%).",
)

bytes_vendas = _upload(
    "ðŸ“„ HistÃ³rico de vendas (.xlsx)",
    "saida_vendas",
    "Planilha com Pedido, Produto, DescriÃ§Ã£o, Qtd e Dt. Real SaÃ­da.",
)
bytes_estoque = _upload(
    "ðŸ“¦ Estoque (.xlsx)",
    "saida_estoque",
    "Opcional. Usado para cruzar a saÃ­da com o estoque disponÃ­vel.",
)

if bytes_vendas is None:
    st.info("ðŸ‘† Envie na barra lateral o **histÃ³rico de vendas** para comeÃ§ar.")
    st.stop()

try:
    vendas = pd.read_excel(io.BytesIO(bytes_vendas))
except Exception as erro:
    st.error(f"NÃ£o foi possÃ­vel ler o histÃ³rico: {erro}")
    st.stop()

# ------------------------------------------------------------------ preparo
col_data = _coluna(vendas, "Dt. Real SaÃ­da", "Dt Real Saida", "Data SaÃ­da",
                   "Dt Faturado", "Data Faturamento", "Dt Pedido")
col_qtd = _coluna(vendas, "Qtd", "Quantidade", "Qtd Unid")
col_valor = _coluna(vendas, "R$ Total", "Valor Total", "Total")
col_prod = _coluna(vendas, "Produto", "CÃ³digo Produto", "Cod Produto", "CÃ³d Prod")
col_desc = _coluna(vendas, "DescriÃ§Ã£o", "Descricao", "Item", "Produto DescriÃ§Ã£o")
col_tipo = _coluna(vendas, "Tipo Produto", "Tipo do Produto", "Tipo")
col_marca = _coluna(vendas, "Marca", "Sub-Marca")
col_cliente = _coluna(vendas, "Cliente", "Fantasia")
col_rep = _coluna(vendas, "Representante", "ConfecÃ§Ã£o", "Fornecedor")
col_pedido = _coluna(vendas, "Pedido", "No. Pedido Cli")

base = pd.DataFrame(index=vendas.index)
base["Data"] = pd.to_datetime(vendas[col_data], errors="coerce") if col_data else pd.NaT
base["Qtd"] = _numero(vendas[col_qtd]) if col_qtd else 0.0
base["Receita"] = _numero(vendas[col_valor]) if col_valor else 0.0
base["Codigo"] = _texto(vendas[col_prod], "SEM-CODIGO") if col_prod else "SEM-CODIGO"
base["Descricao"] = _texto(vendas[col_desc], "Sem descriÃ§Ã£o") if col_desc else "Sem descriÃ§Ã£o"
base["Tipo"] = _texto(vendas[col_tipo], "Sem tipo") if col_tipo else "Sem tipo"
base["Marca"] = _texto(vendas[col_marca], "Sem marca") if col_marca else "Sem marca"
base["Cliente"] = _texto(vendas[col_cliente], "Sem cliente") if col_cliente else "Sem cliente"
base["Representante"] = _texto(vendas[col_rep], "Sem representante") if col_rep else "Sem representante"
base["Pedido"] = _texto(vendas[col_pedido], "") if col_pedido else ""

base = base[base["Data"].notna()].copy()
if base.empty:
    st.warning("Nenhuma data de saÃ­da vÃ¡lida foi encontrada na planilha.")
    st.stop()

# ------------------------------------------------------------------ filtros
with st.sidebar:
    st.markdown("---")
    st.header("ðŸ” Filtros")
    marcas = st.multiselect("Marca", sorted(base["Marca"].unique()), default=sorted(base["Marca"].unique()))
    tipos = st.multiselect("Tipo de produto", sorted(base["Tipo"].unique()), default=sorted(base["Tipo"].unique()))
    clientes = st.multiselect("Cliente", sorted(base["Cliente"].unique()), default=sorted(base["Cliente"].unique()))
    representantes = st.multiselect(
        "Representante / confecÃ§Ã£o",
        sorted(base["Representante"].unique()),
        default=sorted(base["Representante"].unique()),
    )
    produtos = st.multiselect(
        "Produto (cÃ³digo)",
        sorted(base["Codigo"].unique()),
        default=sorted(base["Codigo"].unique()),
    )
    st.markdown("---")
    st.header("ðŸ“¦ Estoque mÃ©dio")
    fator = st.slider(
        "Fator de estoque mÃ©dio",
        min_value=30, max_value=300, value=110, step=5, format="%d%%",
        help="Multiplicador aplicado ao estoque atual, no mesmo espÃ­rito do ajuste padrÃ£o de Q.E. (110%).",
    )

df = base[
    base["Marca"].isin(marcas)
    & base["Tipo"].isin(tipos)
    & base["Cliente"].isin(clientes)
    & base["Representante"].isin(representantes)
    & base["Codigo"].isin(produtos)
].copy()

if df.empty:
    st.warning("Nenhuma saÃ­da encontrada com os filtros selecionados.")
    st.stop()

data_min, data_max = df["Data"].min(), df["Data"].max()
periodo = st.sidebar.date_input(
    "PerÃ­odo de saÃ­da",
    value=(data_min.date(), data_max.date()),
    min_value=data_min.date(),
    max_value=data_max.date(),
    format="DD/MM/YYYY",
)
if isinstance(periodo, (tuple, list)) and len(periodo) == 2:
    df = df[(df["Data"].dt.date >= periodo[0]) & (df["Data"].dt.date <= periodo[1])]
if df.empty:
    st.warning("Nenhuma saÃ­da no perÃ­odo selecionado.")
    st.stop()

dias = max(1, (df["Data"].max() - df["Data"].min()).days + 1)

# ------------------------------------------------------------------ estoque
estoque = None
col_estoque_qtd = ""
mapa_cod: dict[str, float] = {}
mapa_desc: dict[str, float] = {}
if bytes_estoque is not None:
    try:
        estoque = preparar_estoque(pd.read_excel(io.BytesIO(bytes_estoque)))
        opcoes = [c for c in ("Saldo 1", "Saldo 2", "Saldo 3", "Saldo 5", "Estoque") if c in estoque.columns]
        if opcoes:
            col_estoque_qtd = st.sidebar.selectbox("Coluna de estoque", opcoes, index=0)
            col_cod_est = "CÃ³d Confec_norm" if "CÃ³d Confec_norm" in estoque.columns else _coluna(estoque, "CÃ³d Confec", "Codigo", "CÃ³digo")
            col_desc_est = _coluna(estoque, "DescriÃ§Ã£o", "Descricao", "Item")
            valores = _numero(estoque[col_estoque_qtd])
            if col_cod_est:
                mapa_cod = valores.groupby(estoque[col_cod_est].map(lambda v: _norm(normalizar_cod(v)))).sum().to_dict()
            if col_desc_est:
                mapa_desc = valores.groupby(estoque[col_desc_est].map(_norm)).sum().to_dict()
        else:
            st.sidebar.warning("Nenhuma coluna de estoque reconhecida.")
    except Exception as erro:
        st.sidebar.error(f"Falha ao ler estoque: {erro}")


def _estoque_de(codigo: str, descricao: str) -> float:
    chave = _norm(normalizar_cod(codigo))
    if chave and chave in mapa_cod:
        return float(mapa_cod[chave])
    chave_desc = _norm(descricao)
    if chave_desc and chave_desc in mapa_desc:
        return float(mapa_desc[chave_desc])
    return 0.0


# ------------------------------------------------------------------- KPIs
total_qtd = float(df["Qtd"].sum())
total_receita = float(df["Receita"].sum())
meddia = total_qtd / dias
kpis = st.columns(6)
kpis[0].metric("PeÃ§as saÃ­das", f"{total_qtd:,.0f}".replace(",", "."))
kpis[1].metric("Receita (R$)", f"{total_receita:,.2f}".replace(",", "."))
kpis[2].metric("Pedidos", df["Pedido"].replace("", np.nan).nunique() or len(df))
kpis[3].metric("Produtos", df["Codigo"].nunique())
kpis[4].metric("PerÃ­odo (dias)", dias)
kpis[5].metric("SaÃ­da mÃ©dia/dia", f"{meddia:,.1f}".replace(",", "."))

# --------------------------------------------------------------- agregado
group_cols = ["Codigo", "Descricao", "Tipo", "Marca"]
agg = {"Qtd": ("Qtd", "sum"), "Receita": ("Receita", "sum")}
if df["Pedido"].ne("").any():
    agg["Pedidos"] = ("Pedido", "nunique")
prod = df.groupby(group_cols, as_index=False).agg(**agg).sort_values("Qtd", ascending=False).copy()

prod["Estoque"] = [_estoque_de(c, d) for c, d in zip(prod["Codigo"], prod["Descricao"])]
prod["Estoque ajustado"] = prod["Estoque"] * fator / 100.0
prod["SaÃ­da/dia"] = prod["Qtd"] / dias
prod["Cobertura (dias)"] = np.where(
    prod["SaÃ­da/dia"] > 0, prod["Estoque ajustado"] / prod["SaÃ­da/dia"], np.nan
)
prod["ProjeÃ§Ã£o 30d"] = prod["SaÃ­da/dia"] * 30
prod["SugestÃ£o de reposiÃ§Ã£o"] = (prod["ProjeÃ§Ã£o 30d"] - prod["Estoque ajustado"]).clip(lower=0)

st.caption(
    f"Estoque ajustado = estoque atual Ã— {fator}% Â· cobertura = estoque ajustado Ã· saÃ­da mÃ©dia diÃ¡ria. "
    "Quando nÃ£o hÃ¡ estoque informado, o ajuste Ã© considerado zero."
)

# ---------------------------------------------------------------- grÃ¡ficos
diario = df.groupby(df["Data"].dt.date, as_index=False).agg(Qtd=("Qtd", "sum"), Receita=("Receita", "sum"))
diario.columns = ["Data", "Qtd", "Receita"]

col1, col2 = st.columns([3, 2])
with col1:
    st.markdown("### SaÃ­da por dia")
    fig = px.bar(diario, x="Data", y="Qtd", labels={"Data": "Data", "Qtd": "PeÃ§as"})
    fig.update_layout(template=template_plotly(), margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")
with col2:
    st.markdown("### Top 15 produtos por saÃ­da")
    top = prod.head(15).sort_values("Qtd")
    fig = px.bar(
        top, x="Qtd", y="Descricao", orientation="h",
        labels={"Qtd": "PeÃ§as", "Descricao": "Produto"},
        text="Qtd",
    )
    fig.update_layout(template=template_plotly(), margin=dict(t=20, l=10))
    st.plotly_chart(fig, width="stretch")

col3, col4 = st.columns(2)
with col3:
    st.markdown("### SaÃ­da por tipo de produto")
    por_tipo = df.groupby("Tipo", as_index=False)["Qtd"].sum().sort_values("Qtd", ascending=False)
    fig = px.pie(por_tipo, values="Qtd", names="Tipo", hole=0.55)
    fig.update_layout(template=template_plotly())
    st.plotly_chart(fig, width="stretch")
with col4:
    st.markdown("### SaÃ­da por marca")
    por_marca = df.groupby("Marca", as_index=False)["Qtd"].sum().sort_values("Qtd", ascending=False)
    fig = px.bar(por_marca, x="Marca", y="Qtd", labels={"Qtd": "PeÃ§as"})
    fig.update_layout(template=template_plotly())
    st.plotly_chart(fig, width="stretch")

# ------------------------------------------------------------------ tabela
st.markdown("### SaÃ­da Ã— estoque por produto")
colunas = [
    "Codigo", "Descricao", "Tipo", "Marca", "Qtd", "Receita",
    "Estoque", "Estoque ajustado", "SaÃ­da/dia", "Cobertura (dias)",
    "ProjeÃ§Ã£o 30d", "SugestÃ£o de reposiÃ§Ã£o",
]
st.dataframe(
    prod[colunas].rename(columns={
        "Codigo": "CÃ³d. produto", "Descricao": "DescriÃ§Ã£o", "Tipo": "Tipo produto",
        "Qtd": "PeÃ§as saÃ­das", "Receita": "R$ total", "Estoque": "Estoque atual",
        "Estoque ajustado": f"Estoque ajustado ({fator}%)", "SaÃ­da/dia": "SaÃ­da/dia",
        "Cobertura (dias)": "Cobertura (dias)", "ProjeÃ§Ã£o 30d": "ProjeÃ§Ã£o 30d",
        "SugestÃ£o de reposiÃ§Ã£o": "SugestÃ£o de reposiÃ§Ã£o",
    }),
    hide_index=True,
    width="stretch",
    height=520,
)

st.download_button(
    "â¤“ Exportar anÃ¡lise (CSV)",
    data=prod[colunas].to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
    file_name="analise_saida_produto.csv",
    mime="text/csv",
)

