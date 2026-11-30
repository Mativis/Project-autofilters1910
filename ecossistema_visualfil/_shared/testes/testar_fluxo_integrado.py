"""Teste ponta a ponta do fluxo Cloud -> Kanban -> Netlify -> Cloud (modo demo).

Executar: python -m unittest discover -s ecossistema_visualfil/_shared/testes -v
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
os.environ["VISUALFIL_DEMO"] = "1"
for pasta in ("visualfil-cloud", "visual-kanban", "_shared"):
    sys.path.insert(0, str(RAIZ / pasta))

import barramento  # noqa: E402
import ponte  # noqa: E402
from contrato import decisao_publicacao, kpis, mesclar_eventos, normalizar_payload  # noqa: E402


class TestFluxoIntegrado(unittest.TestCase):
    def test_ciclo_completo(self):
        # 1) Analista publica uma demanda para duas confecções no Cloud.
        pub = barramento.publicacao_salvar(
            "DEM-2026-12", "selecionadas", ["Confecção A", "Confecção C"],
            True, "Validação integrada", "analista.teste",
        )
        self.assertTrue(pub["ok"], pub)
        self.assertEqual(pub["publicacao"]["modo"], "selecionadas")

        # 2) Cloud prepara o agregado com eventos já aplicados.
        payload = barramento.carregar_agregado("DEM-2026-12")
        self.assertTrue(payload["ok"], payload)
        cards_cloud = normalizar_payload(payload)["cards"]
        self.assertGreater(len(cards_cloud), 0)

        # 3) Kanban recebe a mesma demanda publicada e aplica a regra de exibição.
        ponte.estado()["agregado"] = payload
        cards_kanban = ponte.receber_demanda()
        self.assertEqual([c["chave"] for c in cards_kanban], [c["chave"] for c in cards_cloud])
        self.assertTrue(decisao_publicacao(pub["publicacao"], "Confecção A")["exibir"])
        self.assertFalse(decisao_publicacao(pub["publicacao"], "Confecção B")["exibir"])

        # 4) Confecção movimenta um cartão no Kanban e publica o evento.
        alvo = cards_kanban[0]
        ponte.registrar_local(alvo["chave"], "Pronto", 100, 0)
        envio = ponte.publicar_status(alvo["chave"], "Pronto", origem="Confecção A")
        self.assertTrue(envio["ok"], envio)
        self.assertEqual(envio["modo"], "demo")

        # 5) O evento chega ao Cloud e é mesclado no payload lido pelo Netlify.
        evento = envio["evento"]
        salvo = barramento.kanban_evento_salvar([evento], origem="visual-kanban")
        self.assertTrue(salvo["ok"], salvo)
        self.assertTrue(any(e["chave"] == alvo["chave"] for e in barramento.eventos_listar()))
        payload_netlify = barramento.carregar_agregado("DEM-2026-12")
        mesclado = mesclar_eventos(normalizar_payload(payload_netlify)["cards"], barramento.eventos_listar())
        cartao = next(c for c in mesclado if c["chave"] == alvo["chave"])
        self.assertEqual(cartao["status"], "Pronto")

        # 6) KPIs oficiais são os mesmos nos três sistemas.
        self.assertEqual(kpis(mesclado)["total"], len(cards_cloud))
        self.assertEqual(kpis(mesclado)["confeccoes"], len({c["confeccao"] for c in mesclado}))

        # 7) Auditoria registra publicação e eventos.
        acoes = [r["acao"] for r in barramento.auditoria_listar(50)]
        self.assertIn("publicacao_salvar", acoes)
        self.assertIn("kanban_evento_salvar", acoes)


if __name__ == "__main__":
    unittest.main()
