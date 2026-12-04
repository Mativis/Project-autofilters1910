"""Valida a página de saída de produto com a planilha histórica real."""
from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[2]
PLANILHA = Path(r"C:\Users\User\Downloads\CONSIDERAÇÕES\Analise de chug do burvis.xlsx")


@unittest.skipUnless(PLANILHA.exists(), "planilha histórica não disponível nesta máquina")
class TestPaginaSaida(unittest.TestCase):
    def test_renderiza_com_historico(self):
        at = AppTest.from_file(str(RAIZ.parent / "paginas" / "analise_saida_produto.py"), default_timeout=120)
        at.run()
        self.assertFalse(at.exception, at.exception)

        uploader = at.file_uploader(key="saida_vendas")
        self.assertIsNotNone(uploader, "uploader de histórico não encontrado")
        uploader.set_value([(PLANILHA.name, PLANILHA.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
        at.run()

        self.assertFalse(at.exception, at.exception)
        self.assertGreaterEqual(len(at.metric), 6)
        self.assertGreater(len(at.dataframe), 0)
        colunas = list(at.dataframe[0].value.columns)
        self.assertTrue(any("Estoque ajustado" in str(c) for c in colunas), colunas)
        self.assertTrue(any("reposi" in str(c) for c in colunas), colunas)


if __name__ == "__main__":
    unittest.main()
