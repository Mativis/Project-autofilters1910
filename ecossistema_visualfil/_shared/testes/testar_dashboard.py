"""Garante que o filtro de operação produtiva existe nas duas cópias do dashboard."""
from __future__ import annotations

import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


class TestFiltroOperacao(unittest.TestCase):
    def test_filtro_presente_nas_duas_copias(self):
        for caminho in (
            RAIZ.parent / "paginas" / "dashboards.py",
            RAIZ / "visualfil-cloud" / "paginas" / "dashboards.py",
        ):
            with self.subTest(caminho=caminho):
                texto = caminho.read_text(encoding="utf-8")
                self.assertIn('"Operação produtiva"', texto)
                self.assertIn("_coluna_operacao", texto)
                self.assertIn('df = df[df["Operação"].isin(operacoes_sel)]', texto)
                self.assertIn("Ope. produtiva", texto)
                self.assertIn('"Tipo do confeccionado"', texto)
                self.assertIn("_coluna_tipo_confec", texto)
                self.assertIn('df = df[df["Tipo Confeccionado"].isin(tipos_confec_sel)]', texto)
                self.assertIn("Tipo do Confeccionado", texto)


if __name__ == "__main__":
    unittest.main()
