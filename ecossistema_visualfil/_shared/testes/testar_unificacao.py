"""Valida o projeto Apps Script único (Cloud + Kanban com prefixos vk_)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "_shared"))

import gerar_kanban_unificado  # noqa: E402


class TestUnificacao(unittest.TestCase):
    def test_arquivo_gerado_esta_atualizado(self):
        conteudo = gerar_kanban_unificado.DESTINO.read_text(encoding="utf-8")
        funcoes = gerar_kanban_unificado.re.findall(
            r"^function\s+([A-Za-z_$][\w$]*)\s*\(", conteudo, gerar_kanban_unificado.re.M
        )
        self.assertIn("vk_executar", funcoes)
        self.assertIn("vk_responder", funcoes)
        self.assertIn("vk_setup", funcoes)
        self.assertNotIn("_aba", funcoes)  # não pode colidir com o Cloud
        self.assertIn("function vk_executar(", conteudo)
        self.assertIn("function vk_responder(", conteudo)
        self.assertIn("var VK_ABAS", conteudo)
        self.assertIn('if (acao.indexOf("vk_") === 0)', conteudo)

    def test_cloud_roteia_acoes_vk(self):
        cloud = (RAIZ / "visualfil-cloud" / "appscript" / "VisualfilCloud.gs").read_text(encoding="utf-8")
        self.assertIn("acao.indexOf('vk_')", cloud)
        self.assertIn("vk_responder(vk_executar(", cloud)
        self.assertIn("JSON.parse(p.payload) || {}).action", cloud)
        self.assertIn("acao === 'vk_info'", cloud)

    def test_clientes_usam_prefixo(self):
        integracao = (RAIZ / "visualfil-cloud" / "integracao_kanban_visual.py").read_text(encoding="utf-8")
        self.assertIn('"vk_enviarkanban"', integracao)
        self.assertIn('"vk_ping"', integracao)
        barramento = (RAIZ / "visualfil-cloud" / "appscript" / "Barramento.gs").read_text(encoding="utf-8")
        self.assertIn("action: 'vk_enviarkanban'", barramento)
        vk_client = (RAIZ / "visual-kanban" / "vk_client.py").read_text(encoding="utf-8")
        self.assertIn('f"vk_{action}"', vk_client)
        core = (RAIZ / "visual-kanban" / "static" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertIn('"vk_" + String(action)', core)
        legado = (RAIZ / "visual-kanban" / "streamlit_integration" / "enviar_kanban.py").read_text(encoding="utf-8")
        self.assertIn('"vk_enviarkanban"', legado)
        self.assertIn('"vk_ping"', legado)

    def test_admin_usa_barramento_com_token_de_servidor(self):
        admin = (RAIZ / "kanban-confeccao-netlify" / "netlify" / "functions" / "admin-api.mjs").read_text(encoding="utf-8")
        self.assertIn('action: "demandas_admin"', admin)
        self.assertIn('action: "agregado_admin"', admin)
        self.assertNotIn('action: "saude"', admin)
        barramento = (RAIZ / "visualfil-cloud" / "appscript" / "Barramento.gs").read_text(encoding="utf-8")
        self.assertIn("demandas_admin: 1", barramento)
        self.assertIn("agregado_admin: 1", barramento)
        self.assertIn("token_web_salvar: 1", barramento)
        self.assertNotIn("ACOES_TOKEN", admin)
        self.assertNotIn("VF_ADMIN_SENHA", admin)
        front = (RAIZ / "kanban-confeccao-netlify" / "admin.js").read_text(encoding="utf-8")
        self.assertIn("status_importados", front)
        self.assertIn("function _barramentoSalvarEventos", barramento)
        self.assertIn("action: 'listarpedidos'", barramento)


if __name__ == "__main__":
    unittest.main()
