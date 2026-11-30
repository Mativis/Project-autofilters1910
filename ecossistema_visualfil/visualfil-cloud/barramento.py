"""
Cliente Python do barramento do ecossistema Visualfil.

Fala com as actions adicionadas em `appscript/Barramento.gs` usando as
credenciais já existentes em `nuvem.py` (admin do Cloud) ou um token de
servidor. Quando não há backend configurado, usa `dados_demo.json` — isso
permite validar visualmente os três sistemas sem publicar o Apps Script.
"""
from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import nuvem as cloud
except ImportError:  # pragma: no cover - uso isolado em testes
    cloud = None

try:
    from contrato import normalizar_payload, normalizar_status
except ImportError:  # pragma: no cover
    normalizar_payload = normalizar_status = None

ARQUIVO_DEMO = Path(__file__).with_name("dados_demo.json")


def _agora() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _demo_inicial() -> dict:
    return json.loads(ARQUIVO_DEMO.read_text(encoding="utf-8"))


# Estado volátil do modo demo (compartilhado pelas páginas do mesmo processo).
DEMO: dict = _demo_inicial()


def modo_demo() -> bool:
    if os.getenv("VISUALFIL_DEMO", "").lower() in {"1", "true", "sim", "yes"}:
        return True
    if cloud is not None:
        try:
            return not bool(cloud.url())
        except Exception:
            return True
    return True


def _chamar(action: str, **kwargs: Any) -> dict:
    if cloud is None:
        raise RuntimeError("Cliente Cloud indisponível.")
    kwargs.setdefault("usuario", "")
    kwargs.setdefault("senha", "")
    return cloud.call(action, timeout=kwargs.pop("timeout", 120), **kwargs)


# ---------------------------------------------------------------- demandas

def demandas() -> list[dict]:
    if modo_demo():
        return [d for d in DEMO["demandas"] if str(d.get("arquivada", "")).upper() != "SIM"]
    return cloud.demandas()


def carregar_agregado(demanda_id: str) -> dict:
    """Devolve o payload bruto do agregado (já com eventos aplicados no modo demo)."""
    if modo_demo():
        dados = copy.deepcopy(DEMO["agregado"])
        if not demanda_id or dados.get("demanda_id") != demanda_id:
            alt = [d for d in DEMO["demandas"] if d["id"] == demanda_id]
            if not alt:
                return {"ok": False, "erro": "Demanda não encontrada no modo demo."}
        eventos = evento_aplicar(dados, DEMO.get("eventos", []))
        dados.setdefault("dados", {})["eventos_aplicados"] = eventos
        return dados
    resposta = _chamar("agregado_ler", demanda_id=demanda_id, timeout=180)
    if resposta.get("ok"):
        payload = {"ok": True, "demanda_id": demanda_id, "dados": resposta.get("dados", {}),
                   "atualizado_em": resposta.get("atualizado_em", "")}
        payload["dados"]["eventos_aplicados"] = evento_aplicar(payload, DEMO.get("eventos", []))
        return payload
    return resposta


def evento_aplicar(payload: dict, eventos: list[dict]) -> int:
    """Aplica eventos locais aos cartões (o backend já faz o mesmo no GET)."""
    vencedores: dict[str, dict] = {}
    for ev in eventos:
        chave = str(ev.get("chave", ""))
        if not chave:
            continue
        anterior = vencedores.get(chave)
        if anterior is None or str(ev.get("atualizado_em", "")) >= str(anterior.get("atualizado_em", "")):
            vencedores[chave] = ev
    alvos = []
    if isinstance(payload.get("dados"), dict) and isinstance(payload["dados"].get("cards"), list):
        alvos.append(payload["dados"]["cards"])
    if isinstance(payload.get("cards"), list):
        alvos.append(payload["cards"])
    aplicados = 0
    for cards in alvos:
        for cartao in cards:
            ev = vencedores.get(str(cartao.get("chave", "")))
            if not ev:
                continue
            cartao["status"] = normalizar_status(ev.get("status")) if normalizar_status else ev.get("status")
            cartao["status_atualizado_em"] = ev.get("atualizado_em", "")
            cartao["status_origem"] = ev.get("origem", "visual-kanban")
            aplicados += 1
    return aplicados


# ------------------------------------------------------------- publicação

def publicacao_ler() -> dict:
    if modo_demo():
        pub = copy.deepcopy(DEMO.get("publicacao") or {})
        pub.setdefault("ativa", False)
        pub.setdefault("modo", "nenhuma")
        pub.setdefault("confeccoes", [])
        pub.setdefault("demanda_id", "")
        return {"ok": True, "publicacao": pub}
    return _chamar("publicacao_ler")


def publicacao_salvar(demanda_id: str, modo: str = "todas", confeccoes: list[str] | None = None,
                      ativa: bool = True, notas: str = "", publicado_por: str = "") -> dict:
    confs = [str(c).strip() for c in (confeccoes or []) if str(c).strip()]
    if modo not in ("todas", "selecionadas", "nenhuma"):
        return {"ok": False, "erro": "Modo de publicação inválido."}
    if modo == "selecionadas" and not confs:
        return {"ok": False, "erro": "Escolha ao menos uma confecção."}
    if modo_demo():
        demanda = next((d for d in DEMO["demandas"] if d["id"] == demanda_id), None)
        if not demanda:
            return {"ok": False, "erro": "Demanda não encontrada."}
        DEMO["publicacao"] = {
            "id": "ATIVA", "demanda_id": demanda_id, "nome_demanda": demanda["nome"],
            "ativa": bool(ativa), "modo": modo, "confeccoes": confs,
            "token": "tok_demo_conf_ab" if confs else "", "notas": notas,
            "publicado_por": publicado_por or "demo", "atualizado_em": _agora(), "versao": "1.0.0",
        }
        _auditar_demo("publicacao_salvar", f"{demanda_id} ({modo})", {"confeccoes": confs, "ativa": ativa})
        return {"ok": True, "publicacao": DEMO["publicacao"]}
    return _chamar("publicacao_salvar", demanda_id=demanda_id, modo=modo, confeccoes=confs,
                   ativa=ativa, notas=notas, publicado_por=publicado_por)


# ---------------------------------------------------------------- eventos

def kanban_evento_salvar(eventos: list[dict], origem: str = "visualfil-cloud") -> dict:
    if modo_demo():
        salvos = 0
        for ev in eventos:
            for atual in DEMO["eventos"]:
                if str(atual.get("chave")) == str(ev.get("chave")):
                    atual.update(ev)
                    break
            else:
                DEMO["eventos"].append(dict(ev))
            salvos += 1
        _auditar_demo("kanban_evento_salvar", f"{salvos} evento(s)", {"salvos": salvos})
        return {"ok": True, "recebidos": len(eventos), "salvos": salvos, "ignorados": 0}
    return _chamar("kanban_evento_salvar", eventos=eventos, origem=origem)


def eventos_listar(limite: int = 200) -> list[dict]:
    if modo_demo():
        evs = sorted(DEMO.get("eventos", []), key=lambda e: str(e.get("atualizado_em", "")), reverse=True)
        return evs[:limite]
    return _chamar("eventos_listar", limite=limite).get("eventos", [])


def sincronizar_kanban(demanda_id: str = "", modo: str = "parcial") -> dict:
    if modo_demo():
        payload = carregar_agregado(demanda_id or DEMO["publicacao"]["demanda_id"])
        cards = payload.get("dados", {}).get("cards", [])
        _auditar_demo("sincronizar_kanban", demanda_id, {"enviados": len(cards), "modo": modo, "ok": True})
        return {"ok": True, "demanda_id": demanda_id, "enviados": len(cards), "modo": modo,
                "resposta_kanban": {"ok": True, "total": len(cards), "modo": modo}}
    kwargs = {"modo": modo}
    if demanda_id:
        kwargs["demanda_id"] = demanda_id
    return _chamar("sincronizar_kanban", **kwargs)


# -------------------------------------------------------------- auditoria

def _auditar_demo(acao: str, alvo: str, detalhe: Any) -> None:
    DEMO.setdefault("auditoria", []).insert(0, {
        "id": "AUD-" + str(len(DEMO.setdefault("auditoria", [])) + 1),
        "data": _agora(), "ator": "demo", "acao": acao, "alvo": alvo,
        "detalhe": json.dumps(detalhe, ensure_ascii=False), "ip": "",
    })


def auditoria_listar(limite: int = 200, historico_publicacao: bool = False) -> list[dict]:
    if modo_demo():
        itens = DEMO.get("auditoria", [])
        if historico_publicacao:
            itens = [i for i in itens if str(i.get("acao", "")).startswith("publicacao")]
        return itens[:limite]
    acao = "publicacao_historico" if historico_publicacao else "auditoria_listar"
    return _chamar(acao, limite=limite).get("registros", [])


def saude() -> dict:
    if modo_demo():
        return {
            "ok": True, "modo": "demo", "versao_barramento": "1.0.0", "hora": _agora(),
            "abas": {"demandas": len(DEMO["demandas"]), "agregados": 1,
                     "publicacoes": 1, "eventos": len(DEMO["eventos"]),
                     "auditoria": len(DEMO["auditoria"])},
            "publicacao": DEMO.get("publicacao"), "integracao_kanban_configurada": True,
        }
    return _chamar("barramento_saude")
