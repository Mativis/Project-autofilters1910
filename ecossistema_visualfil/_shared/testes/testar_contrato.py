"""Garante que contrato.py e contrato.js produzem exatamente o mesmo resultado.

Executar: python -m unittest discover -s ecossistema_visualfil/_shared/testes -v
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

import contrato  # noqa: E402

CASOS = json.loads((AQUI / "casos.json").read_text(encoding="utf-8"))


def _campos(cartao: dict) -> dict:
    return {k: cartao[k] for k in (
        "chave", "pedido", "cod_confec", "confeccao", "produto", "qtd", "saldo",
        "dt_entrega", "prioridade", "status", "marca", "qe",
    )}


def _esperado_payload() -> dict:
    p = CASOS["payload"]["esperado"]
    return {
        "demanda_id": p["demanda_id"],
        "atualizado_em": p["atualizado_em"],
        "cards": p["cards"],
    }


class TestContratoPython(unittest.TestCase):
    def test_normalizacoes(self):
        fn = {
            "codigo_confeccao": contrato.codigo_confeccao,
            "normalizar_status": contrato.normalizar_status,
            "normalizar_prioridade": contrato.normalizar_prioridade,
            "data_iso": contrato.data_iso,
            "numero": contrato.numero,
        }
        for nome, funcao in fn.items():
            for caso in CASOS[nome]:
                with self.subTest(nome=nome, entrada=caso["entrada"]):
                    resultado = funcao(caso["entrada"])
                    esperado = caso["esperado"]
                    if nome == "numero" and isinstance(esperado, float):
                        self.assertAlmostEqual(resultado, esperado, places=2)
                    else:
                        self.assertEqual(resultado, esperado)

    def test_decisao_publicacao(self):
        for caso in CASOS["decisao_publicacao"]:
            with self.subTest(entrada=caso):
                self.assertEqual(
                    contrato.decisao_publicacao(caso["publicacao"], caso["confeccao"], caso["token"]),
                    caso["esperado"],
                )

    def test_payload(self):
        normalizado = contrato.normalizar_payload(CASOS["payload"]["entrada"])
        resumo = {
            "demanda_id": normalizado["demanda_id"],
            "atualizado_em": normalizado["atualizado_em"],
            "cards": [_campos(c) for c in normalizado["cards"]],
        }
        self.assertEqual(resumo, _esperado_payload())

    def test_eventos(self):
        resultado = contrato.mesclar_eventos(CASOS["eventos"]["cards"], CASOS["eventos"]["eventos"])
        resumo = [{k: c[k] for k in ("chave", "status", "atualizado_em")} for c in resultado]
        self.assertEqual(resumo, CASOS["eventos"]["esperado"])

    def test_kpis(self):
        cards = contrato.normalizar_payload(CASOS["payload"]["entrada"])["cards"]
        self.assertEqual(contrato.kpis(cards)["total"], 2)
        self.assertEqual(contrato.kpis(cards)["confeccoes"], 2)
        self.assertEqual(contrato.kpis(cards)["atrasados"], 1)


@unittest.skipUnless(__import__("shutil").which("node"), "Node.js não disponível")
class TestEspelhoJavaScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = json.loads(subprocess.check_output(
            ["node", str(AQUI / "verificar_js.js")], encoding="utf-8",
        ))

    def test_python_e_js_sao_identicos(self):
        js = self.js
        self.assertEqual(js["codigo_confeccao"], [c["esperado"] for c in CASOS["codigo_confeccao"]])
        self.assertEqual(js["normalizar_status"], [c["esperado"] for c in CASOS["normalizar_status"]])
        self.assertEqual(js["normalizar_prioridade"], [c["esperado"] for c in CASOS["normalizar_prioridade"]])
        self.assertEqual(js["data_iso"], [c["esperado"] for c in CASOS["data_iso"]])
        self.assertEqual(js["numero"], [c["esperado"] for c in CASOS["numero"]])
        self.assertEqual(js["decisao_publicacao"], [c["esperado"] for c in CASOS["decisao_publicacao"]])

        esperado = _esperado_payload()
        self.assertEqual(js["payload"]["demanda_id"], esperado["demanda_id"])
        self.assertEqual(js["payload"]["atualizado_em"], esperado["atualizado_em"])
        self.assertEqual(len(js["payload"]["cards"]), len(esperado["cards"]))
        for real, desejado in zip(js["payload"]["cards"], esperado["cards"]):
            for chave, valor in desejado.items():
                self.assertEqual(real[chave], valor, chave)

        self.assertEqual(
            [{k: c[k] for k in ("chave", "status", "atualizado_em")} for c in js["eventos"]],
            CASOS["eventos"]["esperado"],
        )


if __name__ == "__main__":
    unittest.main()
