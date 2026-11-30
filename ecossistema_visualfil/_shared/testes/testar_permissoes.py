"""Regressão: administrador nunca deve ficar sem páginas por erro de permissão antigo."""
from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path

import streamlit as st

for _logger in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state.session_state_proxy",
):
    logging.getLogger(_logger).setLevel(logging.ERROR)

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "visualfil-cloud"))
import nuvem as cloud  # noqa: E402


class TestPermissoesAdmin(unittest.TestCase):
    def setUp(self):
        st.session_state.clear()

    def test_admin_com_erro_antigo_ainda_ve_todas_as_paginas(self):
        st.session_state[cloud.CHAVE_SESSAO] = {
            "usuario": "admin", "nome": "Administrador", "admin": True,
        }
        st.session_state["vf_permissoes_erro"] = True
        st.session_state["vf_permissoes_cache"] = {}
        for pagina in cloud.PAGINAS:
            self.assertTrue(cloud.pode(pagina), pagina)

    def test_carregar_permissoes_limpa_flag_de_erro(self):
        st.session_state[cloud.CHAVE_SESSAO] = {
            "usuario": "admin", "nome": "Administrador", "admin": True,
        }
        st.session_state["vf_permissoes_erro"] = True
        cloud.carregar_permissoes()
        self.assertNotIn("vf_permissoes_erro", st.session_state)
        self.assertEqual(st.session_state["vf_permissoes_cache"],
                         {p: "total" for p in cloud.PAGINAS})

    def test_logout_limpa_estado_de_permissao(self):
        st.session_state[cloud.CHAVE_SESSAO] = {"usuario": "admin", "admin": True}
        st.session_state["vf_permissoes_erro"] = True
        st.session_state["vf_permissoes_cache"] = {"Painel Online": "total"}
        cloud.logout()
        self.assertNotIn("vf_permissoes_erro", st.session_state)
        self.assertNotIn("vf_permissoes_cache", st.session_state)


if __name__ == "__main__":
    unittest.main()
