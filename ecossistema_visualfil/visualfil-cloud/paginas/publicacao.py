"""
Publicação — ponto de amarração do ecossistema.

Aqui o analista escolhe QUAL demanda será exibida pelo Kanban de Confecção
(Netlify), para QUAIS confecções, sincroniza o quadro com o Visual Kanban e
acompanha eventos/auditoria do barramento.
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

import barramento
import nuvem as cloud
from contrato import decisao_publicacao, normalizar_payload, normalizar_status

st.set_page_config(page_title="Publicação — Visualfil", page_icon="📢", layout="wide")

if not cloud.logado():
    st.warning("Faça login para acessar a publicação.")
    st.stop()

st.title("📢 Publicação para confecções")
st.caption(
    "Uma única demanda ativa por vez. O que você publica aqui chega ao "
    "**Visual Kanban** (sincronização de pedidos) e ao **Kanban Netlify** "
    "(leitura por token de confecção)."
)

# ---------------------------------------------------------------- saúde
with st.expander("🩺 Saúde da integração", expanded=False):
    try:
        saude = barramento.saude()
        col1, col2, col3 = st.columns(3)
        col1.metric("Modo", "Demo" if saude.get("modo") == "demo" else "Produção")
        col2.metric("Versão do barramento", saude.get("versao_barramento", "—"))
        col3.metric("Kanban configurado", "Sim" if saude.get("integracao_kanban_configurada") else "Não")
        st.json(saude.get("abas", {}))
    except Exception as erro:
        st.error(f"Falha ao consultar saúde: {erro}")

demandas = barramento.demandas()
pub = (barramento.publicacao_ler() or {}).get("publicacao") or {}

aba_publicar, aba_sync, aba_eventos, aba_auditoria = st.tabs(
    ["📣 Publicar demanda", "🔄 Sincronizar Kanban", "📨 Eventos recebidos", "🧾 Auditoria"]
)

with aba_publicar:
    st.markdown("### Demanda ativa")
    if pub.get("demanda_id"):
        st.success(
            f"**{pub.get('nome_demanda') or pub.get('demanda_id')}** · "
            f"modo **{pub.get('modo')}** · atualizado em {pub.get('atualizado_em', '—')}"
        )
    else:
        st.info("Nenhuma demanda publicada até o momento.")

    if not demandas:
        st.warning("Cadastre uma demanda no módulo Cloud antes de publicar.")
    else:
        opcoes = {f"{d['nome']}  ({d['id']})": d["id"] for d in demandas}
        with st.form("form_publicacao", clear_on_submit=False):
            escolha = st.selectbox("Demanda", list(opcoes), key="pub_demanda")
            modo = st.radio(
                "Quem deve ver esta demanda?",
                ("todas", "selecionadas", "nenhuma"),
                horizontal=True,
                help="Use 'selecionadas' para escolher confecções específicas na página da Netlify.",
            )
            nomes: list[str] = []
            try:
                payload = barramento.carregar_agregado(opcoes[escolha])
                cards = normalizar_payload(payload).get("cards", [])
                nomes = sorted({c["confeccao"] for c in cards})
            except Exception:
                cards, nomes = [], []
            selecionadas = (
                st.multiselect("Confecções autorizadas", nomes, default=pub.get("confeccoes") or [])
                if modo == "selecionadas" else []
            )
            ativa = st.checkbox("Publicação ativa", value=True)
            notas = st.text_area("Notas para as confecções", value=pub.get("notas", ""), height=80)
            enviar = st.form_submit_button("📢 Publicar demanda", type="primary")

        if enviar:
            resultado = barramento.publicacao_salvar(
                opcoes[escolha], modo, selecionadas, ativa, notas,
                str(cloud.usuario_atual().get("usuario", "admin")),
            )
            if resultado.get("ok"):
                st.success("Demanda publicada e sincronizada com o barramento.")
                if resultado.get("token_leitura"):
                    st.info(f"Token de leitura para as confecções selecionadas: `{resultado['token_leitura']}`")
                st.rerun()
            else:
                st.error(resultado.get("erro", "Falha ao publicar."))

        if cards:
            st.markdown("#### Prévia do que cada confecção verá")
            alvos = selecionadas or (nomes if modo == "todas" else [])
            preview = []
            for nome in alvos:
                decisao = decisao_publicacao(pub, nome)
                subset = [c for c in cards if c["confeccao"] == nome]
                preview.append({
                    "Confecção": nome,
                    "Código": __import__("contrato").codigo_confeccao(nome),
                    "Cartões": len(subset),
                    "Exibe (publicação atual)": "Sim" if decisao["exibir"] else "Não",
                    "Q.E.": sum(c["qe"] for c in subset),
                })
            if preview:
                st.dataframe(pd.DataFrame(preview), hide_index=True, width="stretch")
            st.caption(
                "A prévia acima usa a publicação **atual**. Após publicar, todas as confecções "
                "autorizadas passam a exibir a nova demanda."
            )

with aba_sync:
    st.markdown("### Enviar o quadro ao Visual Kanban")
    st.caption(
        "Converte os cartões da demanda publicada para o formato do Visual Kanban "
        "(`enviarkanban`, modo parcial por padrão), preservando status já sinalizados."
    )
    col_a, col_b = st.columns([2, 1])
    with col_a:
        did = st.selectbox(
            "Demanda a sincronizar",
            list(opcoes) if demandas else [],
            key="sync_demanda",
            index=([list(opcoes).index(k) for k in opcoes if opcoes[k] == pub.get("demanda_id")] or [0])[0]
            if demandas else 0,
        )
    with col_b:
        modo_sync = st.selectbox("Modo", ["parcial", "completo"], index=0)
    if st.button("🔄 Sincronizar agora", type="primary"):
        with st.spinner("Sincronizando com o Visual Kanban…"):
            try:
                res = barramento.sincronizar_kanban(opcoes[did] if demandas else "", modo_sync)
                if res.get("ok"):
                    kb = res.get("resposta_kanban") or {}
                    st.success(
                        f"✅ {res.get('enviados', 0)} pedidos enviados · "
                        f"{len(kb.get('confeccoes') or [])} confecções no Kanban."
                    )
                    st.json(kb if len(json.dumps(kb)) < 1500 else {"resumo": "resposta extensa"})
                else:
                    st.error(res.get("erro", "Falha na sincronização."))
            except Exception as erro:
                st.error(str(erro))

with aba_eventos:
    st.markdown("### Status sinalizados pelas confecções")
    eventos = barramento.eventos_listar()
    if eventos:
        tabela = pd.DataFrame([
            {"Chave": e.get("chave"), "Status": normalizar_status(e.get("status")),
             "Origem": e.get("origem", "visual-kanban"), "Quando": e.get("atualizado_em", "")}
            for e in eventos
        ])
        st.dataframe(tabela, hide_index=True, width="stretch")
    else:
        st.info("Nenhum evento recebido ainda.")
    if st.button("📨 Registrar evento de teste"):
        cards = normalizar_payload(barramento.carregar_agregado(pub.get("demanda_id", ""))).get("cards", [])
        if cards:
            chave = cards[0]["chave"]
            res = barramento.kanban_evento_salvar([{
                "chave": chave, "status": "Em andamento", "origem": "painel-publicacao",
            }])
            st.success(f"Evento registrado: {res}") if res.get("ok") else st.error(str(res))
            st.rerun()
        else:
            st.warning("Sem cartões na demanda publicada.")

with aba_auditoria:
    st.markdown("### Histórico de publicações e sincronizações")
    registros = barramento.auditoria_listar(200)
    if registros:
        st.dataframe(pd.DataFrame(registros), hide_index=True, width="stretch", height=420)
    else:
        st.info("Sem registros de auditoria.")
