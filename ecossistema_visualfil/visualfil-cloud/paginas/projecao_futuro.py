"""
Projeção Futuro
---------------
Planejamento de produção a partir da planilha **Projeção.xlsx**, cruzada com
os arquivos de Pedidos e Estoque já carregados no sistema.
"""

import io
import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from nucleo import (
    aplicar_estilo_comum,
    cabecalho,
    cores_grafico,
    extrair_tamanho,
    fmt_data,
    fmt_num,
    load_excel,
    normalizar_cod,
    para_texto,
    preparar_estoque,
    preparar_pedidos,
    sidebar_arquivos,
    template_plotly,
)
from projecao_capacidade import (
    montar_historico,
    planejar_semanal,
    preparar_pedidos_historico,
    preparar_producao,
    resumo_capacidade,
)

st.set_page_config(
    page_title="Projeção Futuro",
    page_icon="📅",
    layout="wide",
    initial_sidebar_state="expanded",
)

aplicar_estilo_comum()

df_pedidos_raw, df_estoque_raw = sidebar_arquivos()

CHAVES_PROJ = ("projecao_bytes", "projecao_nome", "projecao_sig")

with st.sidebar:
    st.markdown("---")
    st.header("📁 Projeção")
    nome_proj = st.session_state.get("projecao_nome")
    if nome_proj:
        st.markdown(
            f'<div class="db-file-ok">✅ <b>Projeção</b>'
            f'<span class="db-file-name">{nome_proj}</span></div>',
            unsafe_allow_html=True,
        )
        if st.button("🔄 Trocar projeção", key="btn_trocar_proj_pf3"):
            for chave in CHAVES_PROJ:
                st.session_state.pop(chave, None)
            st.rerun()
    else:
        upload = st.file_uploader(
            "Arquivo **Projeção** (.xlsx)",
            type=["xlsx", "xls"],
            key="upload_projecao_pf3",
            help="Planilha com a demanda futura.",
        )
        if upload is not None:
            st.session_state["projecao_bytes"] = upload.getvalue()
            st.session_state["projecao_nome"] = upload.name
            st.rerun()

CHAVES_PRODUCAO = ("producao_conf_bytes", "producao_conf_nome")

with st.sidebar:
    st.markdown("---")
    st.header("🏭 Produção por confecção")
    nome_producao = st.session_state.get("producao_conf_nome")
    if nome_producao:
        st.markdown(
            f'<div class="db-file-ok">✅ <b>Produção por confecção</b><br>'
            f'<span class="db-file-name">{nome_producao}</span></div>',
            unsafe_allow_html=True,
        )
        if st.button("🔄 Trocar produção", key="pf_trocar_producao", width="stretch"):
            for chave in CHAVES_PRODUCAO:
                st.session_state.pop(chave, None)
            st.rerun()
    else:
        upload_producao = st.file_uploader(
            "Arquivo **Produção por confecção** (.xlsx)",
            type=["xlsx", "xls"],
            key="pf_upload_producao",
            help=(
                "Opcional. Usado para diluir a projeção pela capacidade semanal "
                "realizada de cada confecção. Colunas: Fornecedor, Dt Retorno, "
                "Cód Confec, Confeccionado, Qtd Retornada, Tipo Confec., "
                "Ope. Produtiva e Medida."
            ),
        )
        if upload_producao is not None:
            st.session_state["producao_conf_bytes"] = upload_producao.getvalue()
            st.session_state["producao_conf_nome"] = upload_producao.name
            st.rerun()

dados_producao = st.session_state.get("producao_conf_bytes")
producao = None
capacidades = None
historico = None
if dados_producao:
    try:
        producao_bruta = load_excel(dados_producao)
        producao = preparar_producao(producao_bruta)
    except Exception as erro:  # noqa: BLE001
        st.sidebar.warning(f"Não foi possível ler a produção: {erro}")
        producao = None
    if producao is not None and not producao.empty:
        pedidos_hist = preparar_pedidos_historico(df_pedidos_raw)
        historico = montar_historico(producao, pedidos_hist)
    else:
        st.sidebar.warning(
            "A produção não tem retornos válidos (Fornecedor, Dt Retorno, "
            "Cód Confec e Qtd Retornada)."
        )
        producao = None

dados_proj = st.session_state.get("projecao_bytes")
df_proj = None

cabecalho(
    "📅 Projeção Futuro",
    "Planejamento de produção por entregas — "
    f"referência: {date.today().strftime('%d/%m/%Y')}",
)

if not dados_proj:
    st.info("👆 Envie a planilha **Projeção.xlsx** na barra lateral.")
    st.stop()

# ==================== NORMALIZAÇÃO ====================


def localizar_coluna(df, *nomes):
    mapa = {str(c).strip().lower(): c for c in df.columns}
    for nome in nomes:
        if nome in df.columns:
            return nome
        chave = str(nome).strip().lower()
        if chave in mapa:
            return mapa[chave]
    return None


def coluna_texto(df, *nomes, padrao=""):
    coluna = localizar_coluna(df, *nomes)
    if coluna is None:
        return pd.Series([padrao] * len(df), index=df.index, dtype="object")
    return para_texto(df[coluna]).str.strip().replace("", padrao)


def coluna_numero(df, *nomes):
    coluna = localizar_coluna(df, *nomes)
    if coluna is None:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[coluna], errors="coerce")


def coluna_data(df, *nomes):
    coluna = localizar_coluna(df, *nomes)
    if coluna is None:
        return pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    return pd.to_datetime(df[coluna], errors="coerce")


try:
    bruto = load_excel(dados_proj)
except Exception as erro:  # noqa: BLE001
    st.error(f"Não foi possível ler a planilha de Projeção: {erro}")
    st.stop()

if bruto is None or bruto.empty:
    st.warning("A planilha de Projeção está vazia.")
    st.stop()

proj = pd.DataFrame(index=bruto.index)
proj["Pedido"] = coluna_texto(bruto, "Pedido", "Ped Cliente").map(normalizar_cod)
proj["Cód Confec"] = para_texto(coluna_texto(bruto, "Cód Prod", "Cod. Produto", "Cód Confec")).map(normalizar_cod)
proj["Produto"] = coluna_texto(bruto, "Produto", "Descrição", padrao="Sem descrição")
proj["Cliente"] = coluna_texto(bruto, "Cliente", padrao="—")
proj["Marca"] = coluna_texto(bruto, "Marca", padrao="Sem Marca")
proj["Grupo"] = coluna_texto(bruto, "Grupo do Cliente", padrao="Sem Grupo")
proj["Coleção"] = coluna_texto(bruto, "Coleção", padrao="Sem Coleção")
proj["Operação"] = coluna_texto(bruto, "Operação Produtiva", "Ope. produtiva", padrao="Sem Operação")
proj["Status"] = coluna_texto(bruto, "Sts do Pedido", "Status", padrao="Sem Status")
proj["Status Entrega"] = coluna_texto(bruto, "Status da Entrega", padrao="—")
proj["Segmento"] = coluna_texto(bruto, "Segmento", padrao="")
proj["Tipo Projecao"] = coluna_texto(
    bruto, "Tipo do Confeccionado", "Tipo Confec.", "Tipo", padrao=""
)
proj["Qtd"] = coluna_numero(bruto, "Qtd *", "Qtd").fillna(0.0)
proj["Saldo Calc."] = coluna_numero(bruto, "Saldo Calc.").fillna(0.0)
proj["Em Trânsito"] = coluna_numero(bruto, "Em Trânsito").fillna(0.0)
proj["Saldo"] = ((proj["Qtd"] - proj["Saldo Calc."]) - proj["Em Trânsito"]).clip(lower=0)
proj["R$ Total Calc."] = coluna_numero(bruto, "R$ Total Calc.").fillna(0.0)
proj["Dt Agendamento"] = coluna_data(bruto, "Dt. Agendamento", "Dt Agendamento")
proj["Dt Entrega"] = coluna_data(bruto, "Dt Entrega", "Dt. Entrega")
proj["Dt Pedido"] = coluna_data(bruto, "Dt Pedido", "Dt. Pedido")
proj["Data Necessidade"] = (proj["Dt Agendamento"].fillna(proj["Dt Entrega"]).fillna(proj["Dt Pedido"])) - pd.Timedelta(days=5)
proj["Origem da Data"] = np.select([proj["Dt Agendamento"].notna(), proj["Dt Entrega"].notna()], ["Agendamento", "Entrega"], default="Pedido")

estoque_lookup = {}
if df_estoque_raw is not None:
    est_prep = preparar_estoque(df_estoque_raw)
    for _, row in est_prep.iterrows():
        cod = row.get("Cód Confec_norm", "")
        if cod:
            estoque_lookup[cod] = {
                "Saldo 5": row.get("Saldo 5"),
                "Tec Faz x Confec": row.get('Tec Faz "x" Confec'),
                "Cons. Unitário": row.get("Cons. Unitário"),
                "Tipo": row.get("Tipo Produto"),
                "Operação Estoque": row.get("Operação Produtiva"),
            }
proj["Saldo 5"] = proj["Cód Confec"].map(lambda c: estoque_lookup.get(c, {}).get("Saldo 5"))
proj["Tec Faz x Confec"] = proj["Cód Confec"].map(lambda c: estoque_lookup.get(c, {}).get("Tec Faz x Confec"))
proj["Cons. Unitário"] = proj["Cód Confec"].map(lambda c: estoque_lookup.get(c, {}).get("Cons. Unitário"))
proj["Tipo"] = proj["Cód Confec"].map(lambda c: estoque_lookup.get(c, {}).get("Tipo"))
proj["Operação Estoque"] = proj["Cód Confec"].map(lambda c: estoque_lookup.get(c, {}).get("Operação Estoque"))
proj["Tamanho"] = proj["Produto"].map(extrair_tamanho)
proj["Operacao Confeccao"] = proj["Operação"].where(
    ~proj["Operação"].isin(["", "Sem Operação"]),
    para_texto(proj["Operação Estoque"]).str.strip(),
)
proj["Tipo Confeccao"] = para_texto(proj["Tipo Projecao"]).str.strip()
proj["Tipo Confeccao"] = proj["Tipo Confeccao"].where(
    proj["Tipo Confeccao"] != "", para_texto(proj["Tipo"]).str.strip()
)
proj["Tipo Confeccao"] = proj["Tipo Confeccao"].where(
    proj["Tipo Confeccao"] != "", "Sem tipo"
)
proj["Operacao Confeccao"] = para_texto(proj["Operacao Confeccao"]).str.strip()
proj["Operacao Confeccao"] = proj["Operacao Confeccao"].where(
    proj["Operacao Confeccao"] != "", "Sem operação"
)


proj = proj[(proj["Pedido"].str.strip() != "") & (proj["Cód Confec"].str.strip() != "")]
proj = proj.reset_index(drop=True)
df_proj = proj

# ==================== CRUZAMENTO COM PEDIDOS ====================

proj["Confecções"] = ""
proj["Em Confecção"] = False
proj["Qtd em Produção"] = 0.0
producao_por_codigo = pd.Series(dtype="float64")

df_pedidos = preparar_pedidos(df_pedidos_raw) if df_pedidos_raw is not None else None

if df_pedidos is not None and not df_pedidos.empty:
    ped = df_pedidos.copy()
    col_cod_ped = localizar_coluna(ped, "Cód Confec", "Cod Confec")
    col_conf_ped = localizar_coluna(ped, "Confecção", "Confeccao")
    if col_cod_ped is not None and col_conf_ped is not None:
        codigos_ped = para_texto(ped[col_cod_ped]).map(normalizar_cod)
        nomes_conf = para_texto(ped[col_conf_ped]).str.strip()
        col_saldo_ped = localizar_coluna(ped, "Saldo")
        saldo_ped = pd.to_numeric(ped[col_saldo_ped], errors="coerce").fillna(0.0) if col_saldo_ped else pd.Series(0.0, index=ped.index)
        em_producao = (nomes_conf.str.len() > 0) & (~nomes_conf.str.upper().str.startswith("SEM"))
        if em_producao.any():
            tabela_conf = pd.DataFrame({"codigo": codigos_ped[em_producao], "confecao": nomes_conf[em_producao], "saldo": saldo_ped[em_producao]}).query("codigo != ''").groupby("codigo").agg(Confecções=("confecao", lambda s: ", ".join(sorted(set(s)))), Qtd=("saldo", "sum"))
            producao_por_codigo = tabela_conf["Qtd"]
            proj["Confecções"] = proj["Cód Confec"].map(tabela_conf["Confecções"]).fillna("")
            proj["Qtd em Produção"] = proj["Cód Confec"].map(producao_por_codigo).fillna(0.0).astype(float)
            proj["Em Confecção"] = proj["Confecções"].str.len() > 0

df_proj = proj

if df_pedidos is None and df_proj is None:
    st.info("👆 Envie ao menos o arquivo de **Pedidos** ou **Projeção**.")
    st.stop()

# ==================== FILTROS ====================


def opcoes(coluna):
    return sorted(v for v in proj[coluna].dropna().unique() if str(v).strip())


with st.sidebar:
    st.markdown("---")
    st.header("🔍 Filtros da Projeção")
    st.caption(
        "Saldo em aberto = Qtd* − Saldo Calc. − Em Trânsito. "
        "A necessidade líquida desconta o que já está em produção."
    )

    # ---------- Escopo: o que entra no planejamento ----------
    with st.expander("🎯 Escopo da demanda", expanded=True):
        somente_abertos = st.checkbox(
            "Somente com necessidade de material (Saldo > 0)",
            value=True, key="pf_abertos",
            help="Filtra itens cujo saldo em aberto é maior que zero.",
        )
        somente_com_data = st.checkbox(
            "Somente com data de agendamento ou entrega",
            value=True, key="pf_com_data",
        )
        desconsiderar_atrasados = st.checkbox(
            "Desconsiderar atrasados",
            value=False, key="pf_desc_atrasados",
            help="Remove itens cuja data de necessidade já passou.",
        )
        busca_cliente = st.text_input(
            "Buscar cliente", value="", key="pf_busca",
        )
        filtros = {}
        for rotulo, coluna in (
            ("Status", "Status"), ("Marca", "Marca"),
            ("Operação Produtiva", "Operação"),
            ("Grupo do Cliente", "Grupo"), ("Coleção", "Coleção"),
        ):
            valores = opcoes(coluna)
            if 1 < len(valores) <= 200:
                filtros[coluna] = st.multiselect(
                    rotulo, valores, default=valores, key=f"pf_flt_{coluna}"
                )

    # ---------- Datas: quando a demanda é necessária ----------
    with st.expander("📅 Datas e horizonte", expanded=False):
        inicio = st.date_input(
            "Início do planejamento", value=date.today(), key="pf_inicio",
        )
        data_nec_de = st.date_input("Necessidade de", value=None, key="pf_nec_de")
        data_nec_ate = st.date_input("Necessidade até", value=None, key="pf_nec_ate")

    # ---------- Execução: como a demanda é distribuída ----------
    with st.expander("⚙️ Regras de planejamento", expanded=False):
        descontar_producao = st.checkbox(
            "Descontar produção já em confecção",
            value=True, key="pf_desc_prod",
            help="Abate a quantidade em produção da necessidade de cada item.",
        )
        qtd_min_item_pf = st.number_input(
            "Qtd mínima por item (un.)",
            min_value=0, max_value=100000, value=100, step=10, key="pf_qtd_min",
            help="Itens abaixo desse total são exibidos em lista separada.",
        )

        semanas_distribuir = 4
        intervalo_semanas = 1
        capacidade_entrega = 23000.0
        pct_cameba = 25.0
        capacidade_cameba = capacidade_entrega * (pct_cameba / 100.0)
        planejar_conf = False
        permitir_sem_historico = False
        janela_conf = None

        if producao is not None and not producao.empty:
            planejar_conf = st.checkbox(
                "Distribuir por confecção (capacidade semanal)",
                value=True, key="pf_plan_conf",
                help=(
                    "Dilui cada item nas semanas usando como teto a produção "
                    "semanal realizada das confecções compatíveis."
                ),
            )
        if planejar_conf:
            semanas_disponiveis = int(producao["Semana"].nunique())
            chave_janela = "pf_janela_conf_" + str(hash(dados_producao) & 0xFFFFFFFF)
            valor_janela = st.session_state.get(
                chave_janela, max(1, min(8, semanas_disponiveis))
            )
            valor_janela = max(1, min(int(valor_janela), semanas_disponiveis))
            if chave_janela in st.session_state:
                st.session_state[chave_janela] = valor_janela
            kwargs_janela = dict(
                min_value=1,
                max_value=max(1, semanas_disponiveis),
                step=1,
                key=chave_janela,
                disabled=semanas_disponiveis <= 1,
                help=(
                    "A capacidade semanal média usa apenas as últimas N semanas "
                    f"observadas. O arquivo tem {semanas_disponiveis} semana(s)."
                ),
            )
            if chave_janela not in st.session_state:
                kwargs_janela["value"] = valor_janela
            janela_conf = st.number_input(
                "Semanas de histórico para a capacidade", **kwargs_janela
            )
            permitir_sem_historico = st.checkbox(
                "Usar confecção sem histórico como último recurso",
                value=False, key="pf_sem_historico",
                help=(
                    "Quando nenhuma confecção já produziu item compatível, "
                    "distribui entre todas as confecções com capacidade."
                ),
            )
            capacidades = resumo_capacidade(producao, int(janela_conf))
            if capacidades.empty or float(capacidades["CapacidadeSemanal"].sum()) <= 0:
                st.warning("A produção carregada não tem capacidade semanal válida.")
                planejar_conf = False
        if not planejar_conf:
            if producao is None or producao.empty:
                st.caption(
                    "Envie **Produção por confecção** na barra lateral para "
                    "planejar pela capacidade semanal real."
                )
            semanas_distribuir = st.number_input(
                "Semanas para distribuir a demanda",
                min_value=1, max_value=52, value=4, step=1, key="pf_semanas_dist",
                help="Cada item é dividido em N partes iguais ao longo das semanas.",
            )
            intervalo_semanas = st.number_input(
                "Intervalo mínimo entre entregas (semanas)",
                min_value=1, max_value=8, value=1, step=1, key="pf_intervalo",
            )
            capacidade_entrega = st.number_input(
                "Capacidade por entrega (un.)",
                min_value=1000, max_value=100000, value=23000, step=1000, key="pf_cap",
            )
            pct_cameba = st.number_input(
                "Limite CAMEBA por entrega (%)",
                min_value=1, max_value=100, value=25, step=1, key="pf_pct",
            )
        desconsiderar_sem_tecido = st.checkbox(
            "Desconsiderar itens sem tecido disponível",
            value=False, key="pf_desc_tecido",
            help="Exige Saldo 5 suficiente para a necessidade planejada.",
        )

# ==================== PREPARAÇÃO DO DF ====================

df = proj.copy()
if somente_abertos:
    df = df[df["Saldo"] > 0]
if somente_com_data:
    df = df[df["Dt Agendamento"].notna() | df["Dt Entrega"].notna()]
if desconsiderar_atrasados:
    hoje_ref = pd.Timestamp(inicio) if inicio else pd.Timestamp(date.today())
    df = df[df["Data Necessidade"] >= hoje_ref]
if data_nec_de is not None:
    df = df[df["Data Necessidade"] >= pd.Timestamp(data_nec_de)]
if data_nec_ate is not None:
    df = df[df["Data Necessidade"] <= pd.Timestamp(data_nec_ate)]
for coluna, selecionados in filtros.items():
    if selecionados:
        df = df[df[coluna].isin(selecionados)]
if busca_cliente.strip():
    df = df[df["Cliente"].str.contains(busca_cliente.strip(), case=False, na=False)]
if desconsiderar_sem_tecido:
    def _tem_tecido(row):
        s5 = row.get("Saldo 5")
        cons = row.get("Cons. Unitário")
        nec = row.get("Necessidade", row.get("Saldo", 0))
        if pd.isna(s5):
            return False
        if pd.isna(cons) or cons == 0:
            return True
        return float(s5) >= float(nec) * float(cons)
    df = df[df.apply(_tem_tecido, axis=1)]

if df.empty:
    st.warning("Nenhum item encontrado com os filtros selecionados.")
    st.stop()

# ==================== NECESSIDADE LÍQUIDA ====================

df = df.sort_values(["Cód Confec", "Data Necessidade", "Pedido"], kind="stable").reset_index(drop=True)
df["Produção Disponível"] = df["Cód Confec"].map(producao_por_codigo).fillna(0.0).astype(float)
acumulado_antes = df.groupby("Cód Confec")["Saldo"].cumsum() - df["Saldo"]
df["Coberto pela Produção"] = np.minimum((df["Produção Disponível"] - acumulado_antes).clip(lower=0), df["Saldo"])
df["Necessidade"] = (df["Saldo"] - df["Coberto pela Produção"]).clip(lower=0)

if descontar_producao:
    df = df[df["Necessidade"] > 0].copy()
else:
    df["Necessidade"] = df["Saldo"]

if df.empty:
    st.info("Toda a demanda filtrada já está coberta por pedidos em produção.")
    st.stop()

# ==================== SEPARA ITENS PEQUENOS (< min) ====================

totais_por_item = df.groupby("Cód Confec")["Necessidade"].sum()
limite_min = qtd_min_item_pf if qtd_min_item_pf else 100
itens_pequenos_cod = set(totais_por_item[totais_por_item < float(limite_min)].index)
df_pequenos = df[df["Cód Confec"].isin(itens_pequenos_cod)].copy()
df = df[~df["Cód Confec"].isin(itens_pequenos_cod)].copy()

if df.empty and df_pequenos.empty:
    st.warning("Nenhum item encontrado com os filtros selecionados.")
    st.stop()

lotes_ordenados = []
resumo = None
entregas_atrasadas = 0

# ==================== PLANEJAMENTO POR SEMANAS ====================

if not df.empty:
    hoje_ref = pd.Timestamp(inicio) if inicio else pd.Timestamp(date.today())
    df["Data Necessidade"] = df["Data Necessidade"].fillna(hoje_ref)
    df["Data Base"] = df["Data Necessidade"].where(df["Data Necessidade"] >= hoje_ref, hoje_ref)
    df["Semana Demanda"] = df["Data Base"].dt.normalize() - pd.to_timedelta(df["Data Base"].dt.day_of_week, unit="D")
    df["_is_cameba"] = df["Segmento"].astype(str).str.strip().str.upper() == "CAMEBA"
    df["CAMEBA"] = df["_is_cameba"]
    entregas = []

    if planejar_conf and producao is not None and not producao.empty and capacidades is not None:
        # ---------- Planejamento por capacidade semanal da confecção ----------
        df_plano = df.reset_index(drop=True).copy()
        df_plano["Tipo"] = para_texto(df_plano["Tipo Confeccao"]).str.strip().replace("", "Sem tipo")
        df_plano["Operacao"] = para_texto(df_plano["Operacao Confeccao"]).str.strip().replace("", "Sem operação")
        df_plano["Tamanho"] = para_texto(df_plano["Tamanho"]).str.strip().replace("", "Sem tamanho")

        alocacoes, nao_alocadas = planejar_semanal(
            df_plano,
            historico,
            capacidades,
            inicio=hoje_ref,
            permitir_sem_historico=permitir_sem_historico,
        )

        if nao_alocadas:
            with st.expander(
                f"⚠️ {len(nao_alocadas)} linha(s) sem alocação por confecção",
                expanded=False,
            ):
                st.caption(
                    "Itens sem confecção compatível com capacidade semanal ou com "
                    "capacidade insuficiente no horizonte. Eles não entram no plano."
                )
                st.dataframe(
                    pd.DataFrame(nao_alocadas).drop(columns=["idx"], errors="ignore"),
                    width="stretch",
                    hide_index=True,
                )

        if alocacoes:
            grupos = {}
            for alocacao in alocacoes:
                grupos.setdefault(
                    (alocacao["semana"], alocacao["chave"]), []
                ).append(alocacao)

            entregas = []
            linhas_plan = []
            for ei, ((semana, _chave), itens) in enumerate(
                sorted(grupos.items(), key=lambda item: (item[0][0], item[0][1]))
            ):
                confeccao = str(itens[0]["conf"])
                semana = pd.Timestamp(semana)
                lote = (
                    f"Entrega {ei + 1:02d} · "
                    f"{semana.strftime('%d/%m/%Y')} · {confeccao}"
                )
                atrasada = any(bool(item["atrasada"]) for item in itens)
                chunks = []
                for item in itens:
                    base = df_plano.loc[int(item["idx"])]
                    chunks.append(
                        {
                            "qty": float(item["qty"]),
                            "is_cameba": bool(base.get("_is_cameba", False)),
                            "orders": pd.DataFrame([base]),
                        }
                    )
                    necessidade_linha = float(base.get("Necessidade") or 0.0)
                    fator = (
                        float(item["qty"]) / necessidade_linha
                        if necessidade_linha > 1e-9
                        else 0.0
                    )

                    def _escalar(coluna):
                        valor = base.get(coluna, 0.0)
                        try:
                            numero = float(valor)
                        except (TypeError, ValueError):
                            return 0.0
                        return numero * fator if np.isfinite(numero) else 0.0

                    linhas_plan.append(
                        {
                            "EntregaID": ei,
                            "Chegada Material": semana,
                            "Entrega Atrasada": atrasada,
                            "Chunk Qty": float(item["qty"]),
                            "Chunk": "",
                            "Pedido": base.get("Pedido", ""),
                            "Cód Confec": base.get("Cód Confec", ""),
                            "Produto": base.get("Produto", ""),
                            "Cliente": base.get("Cliente", ""),
                            "Marca": base.get("Marca", ""),
                            "Operação": base.get("Operação", ""),
                            "Qtd": _escalar("Qtd"),
                            "Saldo Calc.": _escalar("Saldo Calc."),
                            "Em Trânsito": _escalar("Em Trânsito"),
                            "Saldo": _escalar("Saldo"),
                            "Coberto pela Produção": _escalar("Coberto pela Produção"),
                            "Necessidade": float(item["qty"]),
                            "CAMEBA": bool(base.get("_is_cameba", False)),
                            "Data Necessidade": item["prazo"],
                            "Origem da Data": base.get("Origem da Data", ""),
                            "Em Confecção": base.get("Em Confecção", False),
                            "Confecções": base.get("Confecções", ""),
                            "Segmento": base.get("Segmento", ""),
                            "Saldo 5": base.get("Saldo 5"),
                            "Tec Faz x Confec": base.get('Tec Faz "x" Confec'),
                            "Cons. Unitário": base.get("Cons. Unitário"),
                            "Confecção": confeccao,
                            "Categoria Compat.": item["categoria"],
                            "Capacidade Semanal": float(item["capacidade"]),
                            "Lote": lote,
                        }
                    )
                entregas.append(
                    {
                        "chunks": chunks,
                        "week": semana,
                        "total": sum(chunk["qty"] for chunk in chunks),
                        "cameba": sum(
                            chunk["qty"] for chunk in chunks if chunk["is_cameba"]
                        ),
                        "agendada": semana,
                        "atrasada": atrasada,
                        "lote": lote,
                        "conf": confeccao,
                    }
                )

            df = pd.DataFrame(linhas_plan)
            entregas_atrasadas = sum(1 for entrega in entregas if entrega["atrasada"])
            if df.empty:
                st.warning(
                    "A capacidade semanal das confecções não permitiu alocar a "
                    "demanda selecionada."
                )
        else:
            st.warning(
                "Não foi possível alocar a demanda nas confecções compatíveis. "
                "Verifique o histórico de produção e a janela de capacidade."
            )
            df = pd.DataFrame()
    else:
        capacidade_entrega = float(capacidade_entrega)
        capacidade_cameba = capacidade_entrega * (float(pct_cameba) / 100.0)
        intervalo = pd.Timedelta(weeks=int(intervalo_semanas))
        N_SEMANAS = max(1, int(semanas_distribuir))

        # Cada item é dividido em N_SEMANAS partes iguais
        chunks = []
        for cod, grupo in df.groupby("Cód Confec"):
            total = float(grupo["Necessidade"].sum())
            num_chunks = min(N_SEMANAS, max(1, int(total)))
            if num_chunks < 1:
                num_chunks = 1
            base = int(total) // num_chunks
            resto = int(total) % num_chunks
            sizes = [base + (1 if i < resto else 0) for i in range(num_chunks)]
            semana = grupo["Semana Demanda"].iloc[0]
            for ci in range(num_chunks):
                # Pedidos apenas no primeiro chunk (referência); demais são continuação
                orders = grupo.copy() if ci == 0 else pd.DataFrame(columns=grupo.columns)
                chunks.append({
                    "cod": cod,
                    "produto": str(grupo["Produto"].iloc[0]),
                    "is_cameba": bool(grupo["CAMEBA"].iloc[0]),
                    "qty": float(sizes[ci]),
                    "chunk_idx": ci + 1,
                    "total_chunks": num_chunks,
                    "orders": orders,
                    "week": semana,
                })

        # Empacotamento por semana: respeita capacidade total e limite CAMEBA
        entregas = []
        for semana in sorted(df["Semana Demanda"].dropna().unique()):
            chunks_semana = [c for c in chunks if c["week"] == semana]
            chunks_semana.sort(key=lambda c: c["qty"], reverse=True)
            for chunk in chunks_semana:
                colocado = False
                for entrega in entregas:
                    if entrega["week"] != semana:
                        continue
                    if (entrega["total"] + chunk["qty"] <= capacidade_entrega and
                            (not chunk["is_cameba"] or entrega["cameba"] + chunk["qty"] <= capacidade_cameba)):
                        entrega["chunks"].append(chunk)
                        entrega["total"] += chunk["qty"]
                        if chunk["is_cameba"]:
                            entrega["cameba"] += chunk["qty"]
                        colocado = True
                        break
                if not colocado:
                    entregas.append({"chunks": [chunk], "week": semana, "total": chunk["qty"],
                                     "cameba": chunk["qty"] if chunk["is_cameba"] else 0.0})

        # Agendamento com intervalo mínimo, sem ultrapassar a data de necessidade
        prev = None
        entregas_atrasadas = 0
        for entrega in entregas:
            candidato = pd.Timestamp(entrega["week"])
            if prev is not None and candidato < prev + intervalo:
                candidato = prev + intervalo
            prazos = [c["orders"]["Data Necessidade"].min() for c in entrega["chunks"] if not c["orders"].empty]
            prazo_raw = pd.Timestamp(min(prazos)) if prazos else pd.Timestamp(hoje_ref)
            prazo = max(prazo_raw, pd.Timestamp(entrega["week"]), pd.Timestamp(hoje_ref))
            entrega["prazo"] = prazo
            if candidato > prazo:
                entrega["atrasada"] = True
                entregas_atrasadas += 1
            else:
                entrega["atrasada"] = False
            entrega["agendada"] = candidato
            prev = candidato

        # Reconstrói df (nível de pedido + continuação)
        linhas_plan = []
        for chunk in chunks:
            ei = next(i for i, e in enumerate(entregas) if chunk in e["chunks"])
            entrega = entregas[ei]
            if chunk["orders"].empty:
                linhas_plan.append({
                    "EntregaID": ei, "Chegada Material": entrega["agendada"], "Entrega Atrasada": entrega["atrasada"],
                    "Chunk Qty": chunk["qty"], "Chunk": f"{chunk['chunk_idx']}/{chunk['total_chunks']}",
                    "Pedido": "(continuação)", "Cód Confec": chunk["cod"], "Produto": chunk["produto"],
                    "Cliente": "", "Marca": "", "Operação": "", "Qtd": 0, "Saldo Calc.": 0, "Em Trânsito": 0,
                    "Saldo": 0, "Coberto pela Produção": 0, "Necessidade": chunk["qty"],
                    "CAMEBA": chunk["is_cameba"], "Data Necessidade": entrega["agendada"],
                    "Origem da Data": "", "Em Confecção": False, "Confecções": "",
                    "Segmento": "", "Saldo 5": None, "Tec Faz x Confec": None, "Cons. Unitário": None,
                })
            else:
                for _, row in chunk["orders"].iterrows():
                    linhas_plan.append({
                        "EntregaID": ei, "Chegada Material": entrega["agendada"], "Entrega Atrasada": entrega["atrasada"],
                        "Chunk Qty": chunk["qty"], "Chunk": f"{chunk['chunk_idx']}/{chunk['total_chunks']}",
                        "Pedido": row["Pedido"], "Cód Confec": chunk["cod"], "Produto": chunk["produto"],
                        "Cliente": row["Cliente"], "Marca": row["Marca"], "Operação": row["Operação"],
                        "Qtd": row["Qtd"], "Saldo Calc.": row["Saldo Calc."], "Em Trânsito": row["Em Trânsito"],
                        "Saldo": row["Saldo"], "Coberto pela Produção": row["Coberto pela Produção"],
                        "Necessidade": row["Necessidade"], "CAMEBA": bool(row["CAMEBA"]) if "CAMEBA" in row.index else False,
                        "Data Necessidade": row["Data Necessidade"], "Origem da Data": row["Origem da Data"],
                        "Em Confecção": row["Em Confecção"], "Confecções": row["Confecções"],
                        "Segmento": row["Segmento"],
                        "Saldo 5": row.get("Saldo 5"), "Tec Faz x Confec": row.get('Tec Faz "x" Confec'), "Cons. Unitário": row.get("Cons. Unitário"),
                    })
        df = pd.DataFrame(linhas_plan)
        df["CAMEBA"] = df["CAMEBA"].astype(bool)
    if not df.empty and "Lote" not in df.columns:
        df["Lote"] = df["Chegada Material"].map({c: f"Entrega {i+1:02d} · {pd.Timestamp(c).strftime('%d/%m/%Y')}" for i, c in enumerate(sorted(df["Chegada Material"].dropna().unique()))}).fillna("Sem data")
    lotes_ordenados = entregas

# ==================== KPIs ====================

st.markdown("### 📈 Visão Geral do Planejamento")

st.caption(f"📄 **{len(df_proj) if df_proj is not None else 0}** linhas lidas da planilha de Projeção. Após os filtros: **{len(df) if not df.empty else 0}** itens.")

qtd_total = float(df["Qtd"].sum()) if not df.empty else 0.0
saldo_total = float(df["Saldo"].sum()) if not df.empty else 0.0
coberto_total = float(df["Coberto pela Produção"].sum()) if not df.empty else 0.0
necessidade_total = float(df["Chunk Qty"].sum()) if (not df.empty and "Chunk Qty" in df.columns) else (float(df["Necessidade"].sum()) if not df.empty else 0.0)
em_conf_itens = int(df["Em Confecção"].sum()) if not df.empty else 0
n_lotes = df["Lote"].nunique() if not df.empty else 0
primeira = pd.Timestamp(df["Chegada Material"].min()) if not df.empty else pd.NaT
ultima = pd.Timestamp(df["Chegada Material"].max()) if not df.empty else pd.NaT
entregas_atrasadas = entregas_atrasadas if "entregas_atrasadas" in dir() else 0

colunas_kpi = st.columns(4)
with colunas_kpi[0]:
    with st.container(border=True):
        st.metric("🧾 Itens", fmt_num(df["Cód Confec"].nunique() if not df.empty else 0), help="Itens únicos na projeção")
with colunas_kpi[1]:
    with st.container(border=True):
        st.metric("📦 Qtd Pedida", fmt_num(qtd_total))
with colunas_kpi[2]:
    with st.container(border=True):
        st.metric("💰 Saldo em Aberto", fmt_num(saldo_total), help="((Qtd* - Saldo Calc.) - Em Trânsito)")
with colunas_kpi[3]:
    with st.container(border=True):
        st.metric("🎯 Necessidade Líquida", fmt_num(necessidade_total), help="Saldo em aberto menos a produção já em andamento")
colunas_kpi2 = st.columns(3)
with colunas_kpi2[0]:
    with st.container(border=True):
        st.metric("🏭 Já em Produção", fmt_num(coberto_total))
with colunas_kpi2[1]:
    with st.container(border=True):
        st.metric("📅 Entregas", fmt_num(n_lotes), help=("Entregas semanais por confecção" if planejar_conf else f"Intervalo mínimo de {intervalo_semanas} semana(s)"))
with colunas_kpi2[2]:
    with st.container(border=True):
        periodo = f"{primeira.strftime('%d/%m/%y')} → {ultima.strftime('%d/%m/%y')}" if pd.notna(primeira) and pd.notna(ultima) else "—"
        st.metric("🗓️ Horizonte", periodo)
if pd.notna(primeira) and pd.notna(ultima):
    st.caption(f"🗓️ Horizonte planejado: **{primeira.strftime('%d/%m/%Y')}** → **{ultima.strftime('%d/%m/%Y')}** · {em_conf_itens} itens já possuem confecção definida.")
    if "Saldo 5" in df.columns:
        def _sem_tecido(row):
            s5 = row.get("Saldo 5")
            cons = row.get("Cons. Unitário")
            nec = row.get("Necessidade", 0)
            if pd.isna(s5):
                return True
            if pd.isna(cons) or cons == 0:
                return False
            return float(s5) < float(nec) * float(cons)
        n_sem_tecido = int(df.apply(_sem_tecido, axis=1).sum())
        if n_sem_tecido > 0:
            st.warning(f"⚠️ {n_sem_tecido} item(ns) sem tecido suficiente para a necessidade planejada.")
if entregas_atrasadas:
    st.warning(f"⚠️ {entregas_atrasadas} entrega(s) marcada(s) como atrasada(s) em relação à data de necessidade.")

# ==================== GRÁFICOS ====================

st.markdown("### 📊 Entregas Planejadas")

if not df.empty:
    resumo = pd.DataFrame([{"Lote": e.get("lote", f"Entrega {i+1:02d} · {pd.Timestamp(e['agendada']).strftime('%d/%m/%Y')}"), "Confecção": e.get("conf", ""), "Chegada": e["agendada"], "Itens": len(e["chunks"]), "Necessidade": sum(c["qty"] for c in e["chunks"]), "CAMEBA": sum(c["qty"] for c in e["chunks"] if c["is_cameba"]), "Atrasada": e["atrasada"]} for i, e in enumerate(entregas)]).sort_values("Chegada")

    with st.container(border=True):
        figura = go.Figure()
        figura.add_bar(x=resumo["Lote"], y=resumo["Necessidade"], name="Necessidade líquida", marker_color="#6366f1")
        figura.update_layout(template=template_plotly(), barmode="group", height=400, title="Necessidade por entrega", xaxis_title="", yaxis_title="Unidades", legend=dict(orientation="h", y=1.12), margin=dict(t=70, l=10, r=10, b=10))
        st.plotly_chart(figura, width="stretch")

    with st.expander("📊 Gráficos detalhados", expanded=False):
        g1, g2 = st.columns(2)
        with g1:
            with st.container(border=True):
                por_operacao = df.groupby("Operação").agg(Necessidade=("Necessidade", "sum")).sort_values("Necessidade", ascending=False).reset_index()
                if len(por_operacao) > 7:
                    resto = por_operacao.iloc[7:]["Necessidade"].sum()
                    por_operacao = pd.concat([por_operacao.iloc[:7], pd.DataFrame([{"Operação": "Outros", "Necessidade": resto}])], ignore_index=True)
                pizza = go.Figure(go.Pie(labels=por_operacao["Operação"], values=por_operacao["Necessidade"], hole=0.55, marker=dict(colors=cores_grafico()), textinfo="percent"))
                pizza.update_layout(template=template_plotly(), height=360, title="Necessidade por operação", showlegend=True, legend=dict(orientation="v", font=dict(size=10)), margin=dict(t=60, l=10, r=10, b=10))
                st.plotly_chart(pizza, width="stretch")
        with g2:
            with st.container(border=True):
                top_ops = df["Operação"].value_counts().head(6).index.tolist()
                composicao = df.copy()
                composicao["Operação (agrupada)"] = np.where(composicao["Operação"].isin(top_ops), composicao["Operação"], "Outras")
                tabela_comp = composicao.pivot_table(index="Lote", columns="Operação (agrupada)", values="Necessidade", aggfunc="sum", fill_value=0).reindex(resumo["Lote"]).reset_index()
                ordem_ops = [c for c in tabela_comp.columns if c != "Lote"]
                figura_comp = go.Figure()
                for indice, operacao in enumerate(ordem_ops):
                    figura_comp.add_bar(x=tabela_comp["Lote"], y=tabela_comp[operacao], name=str(operacao), marker_color=cores_grafico()[indice % len(cores_grafico())])
                figura_comp.update_layout(template=template_plotly(), barmode="stack", height=360, title="Composição por operação", xaxis_title="", yaxis_title="Unidades", legend=dict(orientation="h", y=-0.25, font=dict(size=9)), margin=dict(t=60, l=10, r=10, b=10))
                st.plotly_chart(figura_comp, width="stretch")

    st.markdown("### 🗓️ Planejamento por Lote")
    with st.container(border=True):
        st.dataframe(resumo.rename(columns={"Lote": "Lote", "Chegada": "Chegada do material", "Itens": "Itens", "Necessidade": "Necessidade líquida", "CAMEBA": "CAMEBA (un.)"}).assign(**{"Chegada do material": lambda d: d["Chegada do material"].map(fmt_data)}), width="stretch", hide_index=True)

    if planejar_conf and "Confecção" in df.columns:
        st.markdown("### 🏭 Carga semanal por confecção")
        carga = (
            df.groupby(["Confecção", "Chegada Material"], as_index=False)
            .agg(
                Itens=("Cód Confec", "nunique"),
                Planejado=("Chunk Qty", "sum"),
                Capacidade=("Capacidade Semanal", "max"),
                Atrasada=("Entrega Atrasada", "max"),
            )
            .sort_values(["Chegada Material", "Confecção"])
        )
        carga["Ocupação %"] = np.where(
            carga["Capacidade"] > 0,
            carga["Planejado"] / carga["Capacidade"] * 100.0,
            np.nan,
        )
        st.caption(
            "Ocupação = quantidade planejada ÷ capacidade semanal média da "
            "confecção. Cada linha é uma entrega semanal."
        )
        with st.container(border=True):
            st.dataframe(
                carga.assign(
                    **{
                        "Chegada Material": lambda d: d["Chegada Material"].map(fmt_data),
                    }
                ),
                width="stretch",
                hide_index=True,
                column_config={
                    "Planejado": st.column_config.NumberColumn("Planejado", format="%.0f"),
                    "Capacidade": st.column_config.NumberColumn("Capacidade", format="%.0f"),
                    "Ocupação %": st.column_config.NumberColumn("Ocupação %", format="%.1f%%"),
                },
            )

# ==================== DETALHAMENTO POR ENTREGA ====================

st.markdown("### 📋 Detalhamento por Entrega e Item")

if not df.empty:
    lotes_disponiveis = df["Lote"].unique().tolist()
    selecao_lotes = st.multiselect("Filtrar por entrega", lotes_disponiveis, default=lotes_disponiveis, key="filtro_lotes")
    detalhe = df[df["Lote"].isin(selecao_lotes)] if selecao_lotes else df
    if detalhe.empty:
        st.info("Nenhum item selecionado.")
    else:
        entregas_ordenadas = detalhe.groupby("Lote", sort=False)["Chegada Material"].first().sort_values().index.tolist()
        for lote in entregas_ordenadas:
            bloco = detalhe[detalhe["Lote"] == lote].copy()
            chegada = bloco["Chegada Material"].iloc[0]
            n_itens = bloco["Cód Confec"].nunique()
            total_un = float(bloco["Chunk Qty"].sum()) if "Chunk Qty" in bloco.columns else float(bloco["Necessidade"].sum())
            atrasada = bool(bloco["Entrega Atrasada"].iloc[0]) if "Entrega Atrasada" in bloco.columns else False
            titulo = f"{lote}  ·  {n_itens} item(ns)  ·  {fmt_num(total_un)} unidades" + ("  ⚠️ atrasada" if atrasada else "")
            with st.expander(titulo, expanded=False):
                for cod, grupo in bloco.groupby("Cód Confec", sort=False):
                    produto = str(grupo["Produto"].iloc[0])
                    if "Confecção" in grupo.columns and "Chunk Qty" in grupo.columns:
                        total_item = float(grupo["Chunk Qty"].sum())
                    else:
                        total_item = float(grupo["Chunk Qty"].iloc[0]) if "Chunk Qty" in grupo.columns else float(grupo["Necessidade"].sum())
                    chunk_label = str(grupo["Chunk"].iloc[0]) if "Chunk" in grupo.columns else ""
                    total_chunks = int(chunk_label.split("/")[-1]) if "/" in chunk_label else 1
                    part_info = f" (parte {chunk_label})" if total_chunks > 1 else ""
                    cameba = bool(grupo["CAMEBA"].iloc[0]) if "CAMEBA" in grupo.columns else False
                    categoria = ""
                    if "Categoria Compat." in grupo.columns:
                        categorias = sorted(set(str(v) for v in grupo["Categoria Compat."] if str(v).strip()))
                        if categorias:
                            categoria = " · " + ", ".join(categorias)
                    st.markdown(f"**Item `{cod}` — {produto} — {fmt_num(total_item)} unidades{part_info}**" + ("  (CAMEBA)" if cameba else "") + categoria)
                    s5 = grupo["Saldo 5"].iloc[0] if "Saldo 5" in grupo.columns else None
                    cons = grupo["Cons. Unitário"].iloc[0] if "Cons. Unitário" in grupo.columns else None
                    if pd.notna(s5):
                        tec_nec = float(total_item) * float(cons) if pd.notna(cons) and cons else 0.0
                        status = "✅" if (pd.isna(cons) or cons == 0 or float(s5) >= tec_nec) else "⚠️ sem tecido suficiente"
                        st.caption(f"🧵 Tecido: disponível {fmt_num(s5)} | necessário {fmt_num(tec_nec)} {status}")
                    linhas_pedido = []
                    for _, row in grupo.sort_values("Data Necessidade").iterrows():
                        if str(row["Pedido"]) == "(continuação)":
                            linhas_pedido.append(f"- *(continuação — {fmt_num(row['Necessidade'])} un)*")
                        else:
                            linhas_pedido.append(f"- Pedido **{row['Pedido']}** — {fmt_num(row['Necessidade'])} un — necessidade {fmt_data(row['Data Necessidade'])} ({row['Origem da Data']})")
                    st.markdown("\n".join(linhas_pedido))
                    st.markdown("")

# ==================== ITENS PEQUENOS (< min) ====================

if not df_pequenos.empty:
    st.markdown("### 📌 Itens com Necessidade < 100 (exibidos separadamente)")
    with st.container(border=True):
        resumo_peq = df_pequenos.groupby("Cód Confec", sort=False).agg(Produto=("Produto", "first"), Pedidos=("Pedido", "count"), Necessidade=("Necessidade", "sum")).reset_index().sort_values("Necessidade", ascending=False)
        st.dataframe(resumo_peq.rename(columns={"Cód Confec": "Cód Confec", "Necessidade": "Necessidade total"}), width="stretch", hide_index=True, height=300)

# ==================== TECIDO SUGERIDO ====================

st.markdown("### 🧵 Tecido Sugerido")

df_estoque_pf = preparar_estoque(df_estoque_raw) if df_estoque_raw is not None else None
tecido_rows = []
if df_estoque_pf is not None:
    codigos_proj = set(df["Cód Confec"].tolist()) if not df.empty else set()
    for _, row in df_estoque_pf.iterrows():
        cod = row.get("Cód Confec_norm", "")
        if cod not in codigos_proj:
            continue
        saldo5 = row.get("Saldo 5", np.nan)
        if pd.isna(saldo5) or saldo5 >= 0:
            continue
        tec_faz = row.get('Tec Faz "x" Confec', np.nan)
        cons = row.get("Cons. Unitário", np.nan)
        if pd.isna(tec_faz):
            tec_faz = 0
        calc = float(saldo5) + float(tec_faz)
        tecido = 0.0
        if calc < 0:
            tecido = (abs(calc) * 1.10) * (float(cons) if pd.notna(cons) else 0.0)
        if tecido > 0:
            tecido_rows.append({"Cód Confec": cod, "Descrição": str(row.get("Descrição", "") or ""), "Marca": str(row.get("Marca", "Sem Marca") or "Sem Marca"), "Saldo 5": saldo5, "Tec Faz x Confec": tec_faz, "Cons. Unitário": cons, "Tecido Sugerido (m)": round(tecido, 3)})

tecido_pf = pd.DataFrame(tecido_rows)
if tecido_pf.empty:
    st.info("Não há itens com sugestão de tecido (Saldo 5 < 0) nos códigos da projeção.")
else:
    t1, t2, t3 = st.columns(3)
    with t1:
        with st.container(border=True):
            st.metric("Itens com sugestão", fmt_num(len(tecido_pf)))
    with t2:
        with st.container(border=True):
            st.metric("Total Tecido Sugerido (m)", f"{tecido_pf['Tecido Sugerido (m)'].sum():,.3f}".replace(",", "X").replace(".", ",").replace("X", "."))
    with t3:
        with st.container(border=True):
            st.metric("Códigos únicos", fmt_num(tecido_pf["Cód Confec"].nunique()))
    with st.container(border=True):
        st.dataframe(tecido_pf.sort_values("Tecido Sugerido (m)", ascending=False).style.format({"Saldo 5": "{:,.0f}", "Tec Faz x Confec": "{:,.0f}", "Cons. Unitário": "{:,.4f}", "Tecido Sugerido (m)": "{:,.3f}"}), width="stretch", hide_index=True, height=300)

# ==================== CLASSIFICAÇÃO DOS PEDIDOS (FATURAMENTO) ====================

def _classificar_pedidos_projecao(df):
    """Classifica cada pedido em: Pronto para faturar, Faturamento parcial ou Pedidos em demanda.

    - Pronto para faturar: todos os itens do pedido têm Saldo Calc. = Qtd *.
    - Faturamento parcial: ao menos 1 item completo (Saldo Calc. = Qtd *) e a soma
      do R$ Total Calc. dos itens completos > R$ 3.000,00.
    - Pedidos em demanda: pedido não completo, mas com Saldo Calc. > 0.
    """
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return pd.DataFrame()
    if "Pedido" not in df.columns or "Saldo Calc." not in df.columns:
        return pd.DataFrame()

    d = df.copy()
    if "Qtd" in d.columns:
        d["_qtd"] = pd.to_numeric(d["Qtd"], errors="coerce").fillna(0.0)
    elif "Qtd *" in d.columns:
        d["_qtd"] = pd.to_numeric(d["Qtd *"], errors="coerce").fillna(0.0)
    else:
        return pd.DataFrame()
    d["_saldo"] = pd.to_numeric(d["Saldo Calc."], errors="coerce").fillna(0.0)
    if "R$ Total Calc." in d.columns:
        d["_valor"] = pd.to_numeric(d["R$ Total Calc."], errors="coerce").fillna(0.0)
    else:
        d["_valor"] = 0.0
    d["_completo"] = (d["_saldo"] - d["_qtd"]).abs() < 1e-6

    linhas = []
    for pedido, g in d.groupby("Pedido", sort=False):
        n_itens = len(g)
        n_comp = int(g["_completo"].sum())
        todos = n_itens > 0 and n_comp == n_itens
        valor_comp = float(g.loc[g["_completo"], "_valor"].sum())
        tem_comp = n_comp > 0
        saldo_tot = float(g["_saldo"].sum())
        tem_saldo = saldo_tot > 0
        if todos:
            classe = "Pronto para faturar"
        elif tem_comp and valor_comp > 3000.0:
            classe = "Faturamento parcial"
        elif (not todos) and tem_saldo:
            classe = "Pedidos em demanda"
        else:
            classe = "Sem demanda"
        cliente = ""
        if "Cliente" in g.columns and len(g):
            cliente = str(g["Cliente"].iloc[0])
        linhas.append({
            "Pedido": pedido,
            "Cliente": cliente,
            "Itens": n_itens,
            "Itens completos": n_comp,
            "Valor completo (R$)": valor_comp,
            "Saldo Calc. total": saldo_tot,
            "Classificação": classe,
        })
    return pd.DataFrame(linhas)


st.markdown("### 📋 Classificação dos Pedidos (Faturamento)")
classif_df = _classificar_pedidos_projecao(proj)
if classif_df.empty:
    st.info("Sem dados suficientes para classificar os pedidos.")
else:
    resumo_classif = (
        classif_df.groupby("Classificação", as_index=False)
        .agg(
            Pedidos=("Pedido", "count"),
            **{"Itens completos": ("Itens completos", "sum")},
            **{"Valor completo (R$)": ("Valor completo (R$)", "sum")},
            **{"Saldo Calc. total": ("Saldo Calc. total", "sum")},
        )
        .sort_values("Pedidos", ascending=False)
    )
    st.dataframe(
        resumo_classif,
        width="stretch",
        hide_index=True,
        column_config={
            "Valor completo (R$)": st.column_config.NumberColumn(
                "Valor completo (R$)", format="R$ %.2f"
            ),
            "Saldo Calc. total": st.column_config.NumberColumn(
                "Saldo Calc. total", format="%.0f"
            ),
        },
    )

    classes_disp = sorted(classif_df["Classificação"].unique().tolist())
    sel_classes = st.multiselect(
        "Filtrar por classificação",
        options=classes_disp,
        default=classes_disp,
        key="pf_classif_sel",
    )
    view_classif = (
        classif_df[classif_df["Classificação"].isin(sel_classes)]
        if sel_classes
        else classif_df
    )
    st.dataframe(
        view_classif.sort_values(["Classificação", "Pedido"]),
        width="stretch",
        hide_index=True,
        column_config={
            "Valor completo (R$)": st.column_config.NumberColumn(
                "Valor completo (R$)", format="R$ %.2f"
            ),
            "Saldo Calc. total": st.column_config.NumberColumn(
                "Saldo Calc. total", format="%.0f"
            ),
        },
    )

# ==================== COMPRA SUGERIDA ====================

st.markdown("### 🛒 Compra Sugerida (Reposição de Estoque)")

compra_rows = []
if df_estoque_pf is not None:
    codigos_proj = set(df["Cód Confec"].tolist()) if not df.empty else set()
    for _, row in df_estoque_pf.iterrows():
        cod = row.get("Cód Confec_norm", "")
        if cod not in codigos_proj:
            continue
        saldo5 = row.get("Saldo 5", np.nan)
        if pd.isna(saldo5) or saldo5 >= 0:
            continue
        tec_faz = row.get('Tec Faz "x" Confec', np.nan)
        if pd.isna(tec_faz):
            tec_faz = 0
        compra = math.ceil(min(abs(saldo5) * 1.10, tec_faz) if tec_faz else abs(saldo5) * 1.10)
        if compra > 0:
            compra_rows.append({"Cód Confec": cod, "Descrição": str(row.get("Descrição", "") or ""), "Marca": str(row.get("Marca", "Sem Marca") or "Sem Marca"), "Saldo 5": saldo5, "Tec Faz x Confec": tec_faz, "Compra Sugerida": compra})

compra_pf = pd.DataFrame(compra_rows)
if compra_pf.empty:
    st.info("Não há itens com compra sugerida (Saldo 5 < 0) nos códigos da projeção.")
else:
    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.metric("Itens com compra sugerida", fmt_num(len(compra_pf)))
    with c2:
        with st.container(border=True):
            st.metric("Total Compra Sugerida", fmt_num(compra_pf["Compra Sugerida"].sum()))
    with st.container(border=True):
        st.dataframe(compra_pf.sort_values("Compra Sugerida", ascending=False).style.format({"Saldo 5": "{:,.0f}", "Tec Faz x Confec": "{:,.0f}", "Compra Sugerida": "{:,.0f}"}), width="stretch", hide_index=True, height=300)

# ==================== EXPORTAÇÃO ====================

st.markdown("### 📥 Exportar")

buffer = io.BytesIO()
with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
    df.to_excel(writer, index=False, sheet_name="Demanda")
    if lotes_ordenados:
        resumo_export = resumo.copy()
        resumo_export["Chegada"] = resumo_export["Chegada"].dt.strftime("%d/%m/%Y")
        resumo_export.to_excel(writer, index=False, sheet_name="Resumo por Lote")
    if "carga" in globals() and isinstance(carga, pd.DataFrame) and not carga.empty:
        carga_export = carga.copy()
        carga_export["Chegada Material"] = carga_export["Chegada Material"].dt.strftime("%d/%m/%Y")
        carga_export.to_excel(writer, index=False, sheet_name="Carga Semanal")
    if "tecido_pf" in globals() and not tecido_pf.empty:
        tecido_pf.to_excel(writer, index=False, sheet_name="Tecido Sugerido")
    if "compra_pf" in globals() and not compra_pf.empty:
        compra_pf.to_excel(writer, index=False, sheet_name="Compra Sugerida")
    if not df_pequenos.empty:
        df_pequenos.to_excel(writer, index=False, sheet_name="Itens < 100")

c1e, c2e = st.columns(2)
with c1e:
    st.download_button("📥 Baixar CSV — Planejamento", data=df.to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig"), file_name=f"projecao_futuro_{date.today().strftime('%Y-%m-%d')}.csv", mime="text/csv", width="stretch")
with c2e:
    st.download_button("📊 Baixar Excel — Projeção completa", data=buffer.getvalue(), file_name=f"projecao_futuro_{date.today().strftime('%Y-%m-%d')}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")

# ==================== COMO É CALCULADO ====================

with st.expander("ℹ️ Como o planejamento é calculado", expanded=False):
    if planejar_conf:
        st.markdown(f"""
1. **Data de necessidade** de cada item: `Dt. Agendamento` → se vazia, `Dt Entrega` → se vazia, `Dt Pedido`, antecipada 5 dias.
2. O **saldo em aberto** é calculado por `((Qtd* - Saldo Calc.) - Em Trânsito)`.
3. A **necessidade líquida** desconta, por código, o saldo dos pedidos que já possuem confecção.
4. Itens com necessidade total < **{qtd_min_item_pf or 100}** são exibidos separadamente.
5. A **capacidade semanal** de cada confecção é a média produzida nas últimas **{int(janela_conf or 0)}** semana(s) do arquivo de produção.
6. Cada item é diluído da **semana atual até a data de necessidade**, dividindo a quantidade **proporcionalmente à capacidade semanal** das confecções compatíveis.
7. Compatibilidade: **Já produziu** (mesmo código) e **Semelhante** (mesmo tipo e mesmo tamanho e/ou mesma operação produtiva).
8. Quando a capacidade não cobre o prazo, a quantidade continua nas semanas seguintes e a entrega é marcada como **atrasada**.
""")
    else:
        st.markdown(f"""
1. **Data de necessidade** de cada item: `Dt. Agendamento` → se vazia, `Dt Entrega` → se vazia, `Dt Pedido`, antecipada 5 dias.
2. O **saldo em aberto** é calculado por `((Qtd* - Saldo Calc.) - Em Trânsito)`.
3. A **necessidade líquida** desconta, por código, o saldo dos pedidos que já possuem confecção.
4. Itens com necessidade total < **{qtd_min_item_pf or 100}** são exibidos separadamente.
5. Cada item é distribuído em **{semanas_distribuir}** semanas (quantidade por parte = total ÷ {semanas_distribuir}).
6. Cada **entrega** respeita **{int(capacidade_entrega):,} unidades** no total e no máximo **{int(capacidade_cameba):,} unidades** ({int(pct_cameba)}%) para CAMEBA.
7. As entregas são agendadas para **não ultrapassar a data de necessidade** e espaçadas pelo intervalo mínimo.
""")