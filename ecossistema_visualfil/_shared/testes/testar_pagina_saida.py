"""Valida a página de saída de produto com a planilha histórica real."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[2]
PLANILHA = Path(r"C:\Users\User\Downloads\CONSIDERAÇÕES\Analise de chug do burvis.xlsx")


@unittest.skipUnless(PLANILHA.exists(), "planilha histórica não disponível nesta máquina")
class TestPaginaSaida(unittest.TestCase):
    def _app(self) -> AppTest:
        at = AppTest.from_file(
            str(RAIZ.parent / "paginas" / "analise_saida_produto.py"),
            default_timeout=120,
        )
        at.run()
        self.assertFalse(at.exception, at.exception)
        return at

    def _enviar(self, at: AppTest, chave: str, caminho: Path) -> None:
        uploader = at.file_uploader(key=chave)
        self.assertIsNotNone(uploader, f"uploader {chave} não encontrado")
        uploader.set_value([(
            caminho.name,
            caminho.read_bytes(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )])
        at.run()

    def test_renderiza_com_historico(self):
        at = self._app()
        self._enviar(at, "saida_vendas", PLANILHA)

        self.assertFalse(at.exception, at.exception)
        self.assertGreaterEqual(len(at.metric), 4)
        self.assertGreater(len(at.dataframe), 0)
        colunas = list(at.dataframe[0].value.columns)
        self.assertTrue(any("Estoque" in str(c) for c in colunas), colunas)
        self.assertTrue(any("Situa" in str(c) for c in colunas), colunas)

    def test_cruza_com_estoque_e_janela_n_dias(self):
        historico = pd.read_excel(PLANILHA)
        col_prod = next(c for c in historico.columns if "Produto" in str(c))
        col_desc = next(c for c in historico.columns if "Descri" in str(c))
        amostra = (
            historico[[col_prod, col_desc]]
            .dropna()
            .drop_duplicates()
            .head(30)
        )
        estoque = pd.DataFrame({
            "Cód Confec": amostra[col_prod].astype(str),
            "Descrição": amostra[col_desc].astype(str),
            "Saldo 2": 10,
            'Teto Faz "x" Confec': "SIM",
        })

        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "estoque_teste.xlsx"
            estoque.to_excel(caminho, index=False)

            at = self._app()
            self._enviar(at, "saida_vendas", PLANILHA)
            self._enviar(at, "saida_estoque", caminho)

            self.assertFalse(at.exception, at.exception)
            colunas = list(at.dataframe[0].value.columns)
            col_medio = next(c for c in colunas if "Estoque médio" in str(c))
            self.assertTrue(any("Cobertura" in str(c) for c in colunas), colunas)
            self.assertIn('Teto Faz "x" Confec', colunas, colunas)

            # Com N=30 (padrão), estoque médio = saída média mensal.
            tabela = at.dataframe[0].value
            self.assertTrue(
                (tabela[col_medio].round(6) == tabela["Saída/mês"].round(6)).all()
            )

            # Alterar o slider para N=7 deve reduzir o estoque médio.
            at.slider(key="saida_janela").set_value(7)
            at.run()
            self.assertFalse(at.exception, at.exception)
            tabela7 = at.dataframe[0].value
            col_medio7 = next(c for c in tabela7.columns if "Estoque médio" in str(c))
            self.assertLess(
                float(tabela7[col_medio7].sum()),
                float(tabela[col_medio].sum()),
            )
            self.assertIn("(7d)", col_medio7)


if __name__ == "__main__":
    unittest.main()
