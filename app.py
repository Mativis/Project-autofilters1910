"""
Sistema Visualfil — ponto de entrada
------------------------------------
Agora com usuários e persistência online (Google Sheets / Apps Script):
  - 🔐 Entrar: autenticação;
  - ☁️ Painel Online: leitura dos XLSX salvos por demanda + análise salva;
  - ⚙️ Administração: usuários, permissões, demandas e XLSX (somente admin);
  - páginas clássicas (Kanban, Dashboards, Estoque, Projeções, All for One).

Os arquivos enviados na barra lateral continuam disponíveis em todas as
páginas clássicas — envie uma única vez.
"""
import streamlit as st

from kanban_confeccao import pagina_kanban
import nuvem as cloud
import barramento

st.set_page_config(
    page_title="Visualfil",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Modo demo: sem backend configurado, entra como administrador para validar visualmente.
if barramento.modo_demo() and not cloud.logado():
    st.session_state[cloud.CHAVE_SESSAO] = {
        "usuario": "demo", "nome": "Usuário demo", "admin": True,
    }
    st.session_state["vf_permissoes_cache"] = {p: "total" for p in cloud.PAGINAS}

if not cloud.logado():
    pagina = st.navigation([st.Page("paginas/login.py", title="Entrar", icon="🔐", default=True)])
    pagina.run()
    st.stop()

if barramento.modo_demo() or cloud.eh_admin():
    # Admin (ou demo) sempre enxerga todas as páginas.
    st.session_state["vf_permissoes_cache"] = {p: "total" for p in cloud.PAGINAS}
    st.session_state.pop("vf_permissoes_erro", None)
else:
    cloud.carregar_permissoes()

# Cada página só aparece para quem tem nível >= visualização nela.
# Sem nenhuma regra cadastrada, cloud.pode() devolve True (comportamento legado).
itens = [
    ("Online", "Painel Online", "paginas/painel_online.py", "☁️", True),
    ("Operação", "Kanban de Confecção", pagina_kanban, "📋", False),
    ("Análise", "Dashboards de Pedidos", "paginas/dashboards.py", "📊", False),
    ("Análise", "Análise de Estoque", "paginas/analise_estoque.py", "📦", False),
    ("Análise", "Saída de Produto", "paginas/analise_saida_produto.py", "🚚", False),
    ("Projeção", "Projeção Futuro", "paginas/projecao_futuro.py", "📅", False),
    ("Projeção", "Projeção por Confecção", "paginas/projecao_confeccao.py", "🏭", False),
    ("Integração", "All for One", "paginas/all_for_one.py", "🎯", False),
    ("Integração", "Publicação", "paginas/publicacao.py", "📤", False),
]