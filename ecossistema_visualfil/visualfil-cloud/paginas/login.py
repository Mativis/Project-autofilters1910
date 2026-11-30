"""
Login do Visualfil Cloud
------------------------
Tela de autenticação contra o backend online (Google Sheets / Apps Script).
"""
import streamlit as st

import nuvem as cloud
import barramento

st.set_page_config(page_title="Entrar — Visualfil", page_icon="🔐", layout="centered")
st.title("🔐 Visualfil — Acesso")

if cloud.logado():
    u = cloud.usuario_atual()
    st.success(f"Conectado como **{u.get('nome', u.get('usuario'))}**"
               + (" · administrador" if u.get("admin") else ""))
    if st.button("Sair"):
        cloud.logout()
        st.rerun()
else:
    st.caption(
        "A URL do Web App vem somente dos secrets da plataforma (`vfcloud_url`) "
        "e não é exibida. Informe suas credenciais abaixo."
    )
    with st.form("form_login"):
        col1, col2 = st.columns(2)
        with col1:
            usuario = st.text_input("Usuário", value=cloud.credenciais()[0])
        with col2:
            senha = st.text_input("Senha", value=cloud.credenciais()[1], type="password")
        entrar = st.form_submit_button("Entrar", width="stretch")

    if entrar:
        try:
            if barramento.modo_demo():
                # Sem backend: qualquer credencial é aceita apenas para navegação local.
                st.session_state[cloud.CHAVE_SESSAO] = {
                    "usuario": usuario or "demo", "nome": usuario or "Usuário demo", "admin": True,
                }
                st.session_state["vf_permissoes_cache"] = {p: "total" for p in cloud.PAGINAS}
                st.success("Modo demo: login simulado.")
                st.rerun()
            resultado = cloud.login(usuario, senha)
            if resultado.get("ok"):
                cloud.carregar_permissoes()
                st.success("Login efetuado!")
                st.rerun()
            else:
                st.error(resultado.get("erro", "Falha no login."))
        except Exception:
            # Não mostra a URL do Web App em mensagens de erro.
            st.error("Não foi possível conectar. Verifique `vfcloud_url` nos secrets da plataforma.")

    with st.expander("Primeira instalação (admin)"):
        st.caption(
            "Publique `appscript/VisualfilCloud.gs` como App da Web e execute "
            "`inicializar()` no editor do Apps Script para criar as planilhas "
            "e o usuário admin (padrão: admin/admin)."
        )
