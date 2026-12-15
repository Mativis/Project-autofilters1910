"""
Contrato único do ecossistema Visualfil (fonte canônica em Python).

Todos os três sistemas — Visualfil Cloud, Visual Kanban e o painel Netlify —
usam exatamente as mesmas regras de normalização. A versão JavaScript
(`contrato.js`) é o espelho deste arquivo; `testes/testar_contrato.py`
valida que as duas implementações produzem o mesmo resultado para os mesmos
casos de teste.

Não adicione regra de negócio aqui sem replicar em `contrato.js`.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any, Iterable

VERSAO_CONTRATO = "1.0.0"

STATUS = ("Pendente", "Em andamento", "Pronto", "Entregue")
PRIORIDADES = ("Atrasado", "Alta", "Média", "Baixa")
NIVEIS_PUBLICACAO = ("todas", "selecionadas", "nenhuma")

CAMPOS_CARTAO = (
    "chave", "pedido", "cod_confec", "confeccao", "produto", "qtd", "saldo",
    "dt_entrega", "prioridade", "status", "marca", "qe", "atualizado_em",
)


def sem_acento(texto: Any) -> str:
    """Remove acentos sem alterar caracteres ASCII especiais (ex.: apóstrofo)."""
    bruto = str(texto or "")
    decomposto = unicodedata.normalize("NFKD", bruto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def codigo_confeccao(nome: Any) -> str:
    """Código estável de vínculo — idêntico ao de Code.gs e integracao_kanban_visual.py."""
    texto = sem_acento(nome).upper()
    texto = re.sub(r"[^A-Z0-9]+", " ", texto).strip()
    texto = re.sub(r"\s+", " ", texto)
    if not texto:
        return "SEM-CONFECCAO"
    return texto.replace(" ", "-")[:60]


def chave_cartao(pedido: Any, codigo: Any, produto: Any = "", indice: int | str = "") -> str:
    """Chave primária estável do cartão em todos os sistemas."""
    partes = [str(pedido or "").strip(), str(codigo or "").strip(), str(produto or "").strip()]
    chave = "|".join(p for p in partes if p)
    if not chave:
        chave = f"sem-id-{indice}"
    return chave[:180]


def texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor != valor:  # NaN
        return ""
    s = str(valor).strip()
    return "" if s.lower() in {"nan", "nat", "none", "undefined"} else s


def numero(valor: Any) -> float:
    if valor is None or isinstance(valor, bool):
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor) if valor == valor else 0.0
    s = texto(valor).replace("R$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def data_iso(valor: Any) -> str:
    """Normaliza datas para AAAA-MM-DD (formato do contrato)."""
    if valor is None or texto(valor) == "":
        return ""
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d")
    if isinstance(valor, date):
        return valor.isoformat()
    s = texto(valor)
    achado = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if achado:
        return f"{achado.group(1)}-{int(achado.group(2)):02d}-{int(achado.group(3)):02d}"
    achado = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", s)
    if achado:
        dia, mes, ano = achado.group(1), achado.group(2), achado.group(3)
        if len(ano) == 2:
            ano = "20" + ano
        return f"{ano}-{int(mes):02d}-{int(dia):02d}"
    return ""


def primeiro(registro: Any, nomes: Iterable[str], padrao: Any = "") -> Any:
    """Primeiro valor não vazio entre vários nomes de coluna (alias)."""
    for nome in nomes:
        try:
            if nome not in registro:
                continue
            valor = registro[nome]
        except (TypeError, KeyError, IndexError):
            continue
        if texto(valor):
            return valor
    return padrao


def normalizar_status(valor: Any) -> str:
    s = sem_acento(texto(valor)).strip().title()
    mapa = {
        "A Produzir": "Pendente",
        "Aproduzir": "Pendente",
        "Em Producao": "Em andamento",
        "Em Andamento": "Em andamento",
        "Em Produção": "Em andamento",
        "Pronto": "Pronto",
        "Entregue": "Entregue",
        "Pendente": "Pendente",
    }
    return mapa.get(s, "Pendente")


def normalizar_prioridade(valor: Any) -> str:
    s = sem_acento(texto(valor)).strip().title()
    mapa = {
        "Atrasado": "Atrasado", "Alta": "Alta", "Media": "Média",
        "Média": "Média", "Baixa": "Baixa", "Urgente": "Alta",
    }
    return mapa.get(s, "Baixa")


def cartao_de_registro(registro: dict, indice: int | str = 0) -> dict:
    """Converte um registro cru (de qualquer origem) no cartão canônico."""
    pedido = texto(primeiro(registro, ("pedido", "Pedido", "Compra", "compra")))
    codigo = texto(primeiro(registro, ("cod_confec", "Cód Confec", "Cod Confec", "codigo", "Código")))
    confeccao = texto(primeiro(registro, ("confeccao", "Confecção", "Confeccao", "fornecedor"))) or "Sem Confecção"
    produto = texto(primeiro(registro, ("produto", "Confeccionado", "item", "Item")))
    return {
        "chave": texto(registro.get("chave")) or chave_cartao(pedido, codigo, produto, indice),
        "pedido": pedido,
        "cod_confec": codigo or codigo_confeccao(confeccao),
        "confeccao": confeccao,
        "produto": produto,
        "qtd": numero(primeiro(registro, ("qtd", "Qtd", "quantidade"))),
        "saldo": numero(primeiro(registro, ("saldo", "Saldo", "saldo2", "Saldo 2"))),
        "dt_entrega": data_iso(primeiro(registro, ("dt_entrega", "Dt Entrega", "Data Entrega"))),
        "prioridade": normalizar_prioridade(primeiro(registro, ("prioridade", "Prioridade"), "Baixa")),
        "status": normalizar_status(primeiro(registro, ("status", "Status"), "Pendente")),
        "marca": texto(primeiro(registro, ("marca", "Marca"))),
        "qe": numero(primeiro(registro, ("qe", "Q.E", "QE", "Quantidade Emergencial"))),
        "atualizado_em": texto(registro.get("atualizado_em")),
        "extras": {
            k: v for k, v in dict(registro).items()
            if k not in CAMPOS_CARTAO and not str(k).startswith("_")
        },
    }


def normalizar_payload(payload: dict) -> dict:
    """Normaliza a pré-agregação publicada pelo Cloud para o contrato único."""
    payload = payload if isinstance(payload, dict) else {}
    dados = payload.get("dados") if isinstance(payload.get("dados"), dict) else payload
    brutos = dados.get("cards")
    if brutos is None:
        brutos = dados.get("pedidos") or dados.get("kanban") or []
    if isinstance(brutos, dict):
        brutos = list(brutos.values())
    cards = [cartao_de_registro(r, i) for i, r in enumerate(brutos or []) if isinstance(r, dict)]
    return {
        "contrato": VERSAO_CONTRATO,
        "demanda_id": texto(payload.get("demanda_id") or dados.get("demanda_id")),
        "atualizado_em": texto(payload.get("atualizado_em") or dados.get("atualizado_em")),
        "origem": texto(payload.get("origem") or dados.get("origem") or "visualfil-cloud"),
        "cards": cards,
        "confeccoes": sorted({c["confeccao"] for c in cards}),
    }


def decisao_publicacao(publicacao: dict | None, confeccao: str, token: str = "") -> dict:
    """
    Decide se uma confecição deve ver a demanda publicada.

    Regras (idênticas em Python e JS):
      - sem publicação ativa -> não exibe;
      - modo 'nenhuma' -> não exibe;
      - modo 'todas' -> exibe;
      - modo 'selecionadas' -> exibe somente se a confecção estiver na lista;
      - comparacao por `codigo_confeccao` (aceita nome ou código na lista).
    """
    pub = publicacao if isinstance(publicacao, dict) else {}
    ativa = str(pub.get("ativa", pub.get("ativo", "SIM"))).upper() not in {"NAO", "N", "FALSE", "0", ""}
    if not ativa:
        return {"exibir": False, "motivo": "publicacao-inativa"}
    modo = str(pub.get("modo", "todas")).strip().lower()
    if modo == "nenhuma":
        return {"exibir": False, "motivo": "modo-nenhuma"}
    if modo == "todas":
        return {"exibir": True, "motivo": "modo-todas"}
    alvos = pub.get("confeccoes") or []
    if isinstance(alvos, str):
        alvos = [a for a in alvos.split(",") if a.strip()]
    alvos_codigos = {codigo_confeccao(a) for a in alvos}
    if codigo_confeccao(confeccao) in alvos_codigos:
        return {"exibir": True, "motivo": "selecionada"}
    if token and texto(pub.get("token")) == texto(token) and modo == "selecionadas":
        return {"exibir": True, "motivo": "token-autorizado"}
    return {"exibir": False, "motivo": "fora-da-selecao"}


def evento_status(chave: str, status: str, **extra: Any) -> dict:
    """Cria um evento de mudança de status (forma canônica do barramento)."""
    chave = texto(chave)
    if not chave:
        raise ValueError("Evento sem chave do cartão.")
    status = normalizar_status(status)
    if status not in STATUS:
        raise ValueError(f"Status inválido: {status}")
    evento = {
        "tipo": "status",
        "chave": chave,
        "status": status,
        "atualizado_em": texto(extra.pop("atualizado_em", "")) or datetime.utcnow().isoformat() + "Z",
    }
    evento.update({k: v for k, v in extra.items() if v not in (None, "")})
    return evento


def mesclar_eventos(cards: list[dict], eventos: list[dict]) -> list[dict]:
    """Aplica eventos aos cartões (último evento por chave vence)."""
    vencedores: dict[str, dict] = {}
    for ev in eventos or []:
        if not isinstance(ev, dict) or texto(ev.get("chave")) == "":
            continue
        chave = texto(ev["chave"])
        anterior = vencedores.get(chave)
        if anterior is None or texto(ev.get("atualizado_em")) >= texto(anterior.get("atualizado_em")):
            vencedores[chave] = ev
    resultado = []
    for cartao in cards or []:
        copia = dict(cartao)
        ev = vencedores.get(texto(copia.get("chave")))
        if ev and texto(ev.get("status")):
            copia["status"] = normalizar_status(ev["status"])
            copia["atualizado_em"] = texto(ev.get("atualizado_em")) or copia.get("atualizado_em", "")
        resultado.append(copia)
    return resultado


def kpis(cards: list[dict]) -> dict:
    """KPIs oficiais do quadro (mesmos nomes no Cloud, Kanban e Netlify)."""
    total = len(cards)
    return {
        "total": total,
        "confeccoes": len({c["confeccao"] for c in cards}),
        "pendente": sum(1 for c in cards if c["status"] == "Pendente"),
        "em_andamento": sum(1 for c in cards if c["status"] == "Em andamento"),
        "pronto": sum(1 for c in cards if c["status"] == "Pronto"),
        "entregue": sum(1 for c in cards if c["status"] == "Entregue"),
        "saldo": round(sum(c["saldo"] for c in cards), 2),
        "qe": round(sum(c["qe"] for c in cards), 2),
        "atrasados": sum(1 for c in cards if c["prioridade"] == "Atrasado"),
    }
