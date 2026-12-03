"""
Capacidade e compatibilidade por confecção
------------------------------------------
Funções puras usadas pela **Projeção Futuro** para planejar a produção semanal
por confecção. Espelham as regras já usadas em ``projecao_confeccao.py``:

    Produção por confecção.xlsx -> capacidade média semanal realizada
    Pedidos.xlsx                -> retornos já produzidos (Qtd Ret > 0)
    Estoque.xlsx                -> tipo/operação do item (via página)

Compatibilidade com o confeccionado:

    Já produziu -> a confecção já produziu o mesmo código de item;
    Semelhante  -> a confecção produziu item do mesmo tipo e com o mesmo
                   tamanho e/ou a mesma Operação Produtiva;
    Sem histórico -> fallback opcional, apenas quando não há compatível.

Nada aqui altera o comportamento das páginas existentes: a Projeção Futuro
importa estas funções e a Projeção por Confecção continua com o código dela.
"""
from __future__ import annotations

import unicodedata

import numpy as np
import pandas as pd

from nucleo import extrair_tamanho, normalizar_cod, para_texto, preparar_pedidos


# ==================== NORMALIZAÇÃO ====================


def _norm(valor):
    """Maiúsculas, sem acentos e com espaços normalizados (chave de comparação)."""
    if valor is None:
        return ""
    try:
        if pd.isna(valor):
            return ""
    except (TypeError, ValueError):
        pass
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.upper().split())


def _texto_com_padrao(serie, padrao):
    """Texto limpo, trocando vazio por um rótulo padrão."""
    if serie is None:
        return pd.Series(dtype="object")
    texto = para_texto(serie).str.strip()
    return texto.where(texto != "", padrao)


def _coluna(df, nome):
    """Devolve a coluna ou uma série vazia, evitando KeyError em planilhas parciais."""
    if nome in df.columns:
        return df[nome]
    return pd.Series(np.nan, index=df.index)


def _localizar_coluna(df, *nomes):
    mapa = {str(c).strip().lower(): c for c in df.columns}
    for nome in nomes:
        if nome in df.columns:
            return nome
        chave = str(nome).strip().lower()
        if chave in mapa:
            return mapa[chave]
    return None


# ==================== PRODUÇÃO ====================


def preparar_producao(df):
    """Normaliza o histórico de produção e descarta linhas totalizadoras."""
    if df is None:
        return None
    bruto = df.copy()

    producao = pd.DataFrame(index=bruto.index)
    producao["Fornecedor"] = para_texto(_coluna(bruto, "Fornecedor")).str.strip()
    producao["Dt Retorno"] = pd.to_datetime(
        _coluna(bruto, "Dt Retorno"), errors="coerce"
    )
    producao["Codigo"] = _coluna(bruto, "Cód Confec").map(normalizar_cod)
    producao["Item"] = para_texto(_coluna(bruto, "Confeccionado")).str.strip()
    producao["Qtd"] = pd.to_numeric(
        _coluna(bruto, "Qtd Retornada"), errors="coerce"
    ).fillna(0.0)
    producao["Tipo"] = _texto_com_padrao(
        _coluna(bruto, "Tipo Confec."), "Sem tipo"
    )
    producao["Operacao"] = _texto_com_padrao(
        _coluna(bruto, "Ope. Produtiva"), "Sem operação"
    )
    producao["Medida"] = para_texto(_coluna(bruto, "Medida")).str.strip()
    producao["Marca"] = _texto_com_padrao(_coluna(bruto, "Marca"), "Sem Marca")

    validos = (
        (producao["Fornecedor"] != "")
        & (producao["Codigo"] != "")
        & producao["Dt Retorno"].notna()
        & (producao["Qtd"] > 0)
    )
    producao = producao[validos].copy()

    if producao.empty:
        return producao

    producao["Semana"] = producao["Dt Retorno"].dt.to_period("W").dt.start_time
    producao["Tamanho"] = [
        extrair_tamanho(medida) if medida else extrair_tamanho(item)
        for medida, item in zip(producao["Medida"], producao["Item"])
    ]
    producao["FornecedorChave"] = producao["Fornecedor"].map(_norm)
    producao["TipoChave"] = producao["Tipo"].map(_norm)
    producao["OperacaoChave"] = producao["Operacao"].map(_norm)
    producao["TamanhoChave"] = producao["Tamanho"].map(_norm)
    return producao.reset_index(drop=True)


def resumo_capacidade(producao, semanas_janela=None):
    """Capacidade média semanal por confecção, opcionalmente nas últimas semanas."""
    vazio = pd.DataFrame(
        columns=[
            "Fornecedor",
            "Semanas",
            "ProducaoTotal",
            "CapacidadeSemanal",
            "MelhorSemana",
            "UltimaSemana",
            "Tipos",
            "FornecedorChave",
        ]
    )
    if producao is None or producao.empty:
        return vazio

    semanas = sorted(producao["Semana"].dropna().unique())
    base = producao
    if semanas_janela and len(semanas) > int(semanas_janela):
        base = producao[producao["Semana"] >= semanas[-int(semanas_janela)]]

    semanal = (
        base.groupby(["Fornecedor", "Semana"], as_index=False)
        .agg(Qtd=("Qtd", "sum"), Itens=("Codigo", "nunique"))
        .reset_index(drop=True)
    )
    resumo = (
        semanal.groupby("Fornecedor", as_index=False)
        .agg(
            Semanas=("Semana", "nunique"),
            ProducaoTotal=("Qtd", "sum"),
            CapacidadeSemanal=("Qtd", "mean"),
            MelhorSemana=("Qtd", "max"),
            UltimaSemana=("Semana", "max"),
            Itens=("Itens", "sum"),
        )
        .reset_index(drop=True)
    )

    tipos = (
        base.groupby("Fornecedor")["Tipo"]
        .apply(lambda serie: ", ".join(sorted({str(v) for v in serie if str(v).strip()})))
        .rename("Tipos")
    )
    resumo = resumo.merge(tipos, on="Fornecedor", how="left")
    resumo["Tipos"] = resumo["Tipos"].fillna("—")
    resumo["FornecedorChave"] = resumo["Fornecedor"].map(_norm)
    return resumo.sort_values("CapacidadeSemanal", ascending=False).reset_index(drop=True)


def preparar_pedidos_historico(df):
    """Pedidos preparados com os campos usados no histórico de compatibilidade."""
    if df is None:
        return None
    pedidos = preparar_pedidos(df)
    if pedidos is None:
        return None
    pedidos = pedidos.copy()

    pedidos["QtdRet"] = pd.to_numeric(
        _coluna(pedidos, "Qtd Ret"), errors="coerce"
    ).fillna(0.0)

    coluna_tipo = _localizar_coluna(
        pedidos, "Tipo do Confeccionado", "Tipo Confec.", "Tipo"
    )
    pedidos["Tipo"] = (
        _texto_com_padrao(pedidos[coluna_tipo], "Sem tipo")
        if coluna_tipo
        else "Sem tipo"
    )
    coluna_operacao = _localizar_coluna(
        pedidos, "Ope. produtiva", "Ope. Produtiva", "Operação Produtiva"
    )
    pedidos["Operacao"] = (
        _texto_com_padrao(pedidos[coluna_operacao], "Sem operação")
        if coluna_operacao
        else "Sem operação"
    )
    pedidos["Tamanho"] = pedidos["Confeccionado"].map(extrair_tamanho)
    return pedidos


def montar_historico(producao, pedidos=None):
    """Histórico combinado de itens já produzidos (produção + Qtd Ret > 0)."""
    colunas = [
        "Fornecedor",
        "Codigo",
        "Item",
        "Tipo",
        "Operacao",
        "Tamanho",
        "Qtd",
        "Origem",
    ]
    partes = []

    if producao is not None and not producao.empty:
        partes.append(
            producao[
                ["Fornecedor", "Codigo", "Item", "Tipo", "Operacao", "Tamanho", "Qtd"]
            ].assign(Origem="Produção")
        )

    if pedidos is not None and not pedidos.empty and "QtdRet" in pedidos.columns:
        retornados = pedidos[pedidos["QtdRet"] > 0]
        if not retornados.empty:
            partes.append(
                pd.DataFrame(
                    {
                        "Fornecedor": retornados["Confecção"],
                        "Codigo": retornados["Cód Confec"],
                        "Item": retornados["Confeccionado"],
                        "Tipo": retornados["Tipo"],
                        "Operacao": retornados["Operacao"],
                        "Tamanho": retornados["Tamanho"],
                        "Qtd": retornados["QtdRet"],
                        "Origem": "Pedidos (Qtd Ret > 0)",
                    }
                )
            )

    if not partes:
        return pd.DataFrame(columns=colunas)

    historico = pd.concat(partes, ignore_index=True)
    historico["Fornecedor"] = para_texto(historico["Fornecedor"]).str.strip()
    historico["Codigo"] = historico["Codigo"].map(normalizar_cod)
    historico["Qtd"] = pd.to_numeric(historico["Qtd"], errors="coerce").fillna(0.0)
    for coluna in ("Item", "Tipo", "Operacao", "Tamanho"):
        historico[coluna] = para_texto(historico[coluna]).str.strip()

    historico = historico[
        (historico["Fornecedor"] != "")
        & (historico["Codigo"] != "")
        & (historico["Qtd"] > 0)
    ].copy()

    historico["FornecedorChave"] = historico["Fornecedor"].map(_norm)
    historico["TipoChave"] = historico["Tipo"].map(_norm)
    historico["OperacaoChave"] = historico["Operacao"].map(_norm)
    historico["TamanhoChave"] = historico["Tamanho"].map(_norm)
    return historico.reset_index(drop=True)


# ==================== COMPATIBILIDADE ====================


def indexar_historico(historico):
    """Pré-indexa o histórico por código e por tipo (evita varrer tudo por item)."""
    if historico is None or historico.empty:
        return {}, {}
    por_codigo = {
        codigo: grupo for codigo, grupo in historico.groupby("Codigo", sort=False)
    }
    por_tipo = {
        tipo: grupo for tipo, grupo in historico.groupby("TipoChave", sort=False)
    }
    return por_codigo, por_tipo


def candidatos_conf(
    item,
    historico,
    capacidades,
    permitir_sem_historico=False,
    indice=None,
):
    """Confecções compatíveis com um item, com a capacidade semanal de cada uma.

    ``item`` precisa de ``Codigo``, ``Tipo``, ``Tamanho`` e ``Operacao``.
    Só entram confecções com capacidade semanal > 0 (sem capacidade não há teto).
    """
    if capacidades is None or capacidades.empty:
        return []

    cap_map = {}
    for _, registro in capacidades.iterrows():
        chave = registro.get("FornecedorChave") or _norm(registro.get("Fornecedor"))
        try:
            capacidade = float(registro.get("CapacidadeSemanal") or 0)
        except (TypeError, ValueError):
            capacidade = 0.0
        if not chave or not np.isfinite(capacidade) or capacidade <= 0:
            continue
        cap_map[chave] = {
            "Confecção": str(registro.get("Fornecedor") or ""),
            "Capacidade": capacidade,
        }

    if not cap_map:
        return []

    codigo = normalizar_cod(item.get("Codigo"))
    tipo_chave = _norm(item.get("Tipo"))
    tamanho_chave = _norm(item.get("Tamanho"))
    operacao_chave = _norm(item.get("Operacao"))

    candidatos = {}

    if historico is not None and not historico.empty:
        if indice is None:
            indice = indexar_historico(historico)
        por_codigo, por_tipo = indice
        vazio = historico.iloc[0:0]
        exatos = por_codigo.get(codigo, vazio) if codigo else vazio
        for confeccao, grupo in exatos.groupby("Fornecedor"):
            chave = _norm(confeccao)
            if chave not in cap_map:
                continue
            candidatos[chave] = {
                "Confecção": cap_map[chave]["Confecção"] or confeccao,
                "Chave": chave,
                "Capacidade": cap_map[chave]["Capacidade"],
                "Tier": 0,
                "Categoria": "Já produziu",
                "Score": 3,
                "Motivo": "Código já produzido por esta confecção",
                "Qtd histórico": float(grupo["Qtd"].sum()),
            }

        base = por_tipo.get(tipo_chave, vazio) if tipo_chave else vazio
        for confeccao, grupo in base.groupby("Fornecedor"):
            chave = _norm(confeccao)
            if chave in candidatos or chave not in cap_map:
                continue
            mesma_medida = tamanho_chave not in (
                "",
                "SEM TAMANHO",
            ) and bool((grupo["TamanhoChave"] == tamanho_chave).any())
            mesma_operacao = operacao_chave not in (
                "",
                "SEM OPERACAO",
            ) and bool((grupo["OperacaoChave"] == operacao_chave).any())
            if not (mesma_medida or mesma_operacao):
                continue
            if mesma_medida and mesma_operacao:
                score, motivo = 2, "Mesmo tipo + mesmo tamanho + mesma operação"
            elif mesma_medida:
                score, motivo = 1, "Mesmo tipo + mesmo tamanho"
            else:
                score, motivo = 1, "Mesmo tipo + mesma operação"
            candidatos[chave] = {
                "Confecção": cap_map[chave]["Confecção"] or confeccao,
                "Chave": chave,
                "Capacidade": cap_map[chave]["Capacidade"],
                "Tier": 1,
                "Categoria": "Semelhante",
                "Score": score,
                "Motivo": motivo,
                "Qtd histórico": float(grupo["Qtd"].sum()),
            }

    if not candidatos and permitir_sem_historico:
        for chave, info in cap_map.items():
            candidatos[chave] = {
                "Confecção": info["Confecção"],
                "Chave": chave,
                "Capacidade": info["Capacidade"],
                "Tier": 2,
                "Categoria": "Sem histórico",
                "Score": 0,
                "Motivo": "Fallback: sem histórico compatível",
                "Qtd histórico": 0.0,
            }

    return sorted(
        candidatos.values(),
        key=lambda c: (-c["Score"], -c["Capacidade"], -c["Qtd histórico"], c["Confecção"]),
    )


# ==================== PLANEJAMENTO SEMANAL ====================


def _segunda(data):
    ts = pd.Timestamp(data)
    if ts.tzinfo is not None:
        ts = ts.tz_localize(None)
    ts = ts.normalize()
    return ts - pd.Timedelta(days=int(ts.dayofweek))


def _distribuir_proporcional(qtd, candidatos, uso, semana):
    """Distribui ``qtd`` proporcional à capacidade, respeitando o saldo de cada uma."""
    disponivel = {}
    for candidato in candidatos:
        chave = candidato["Chave"]
        livre = max(
            0.0,
            float(candidato["Capacidade"]) - float(uso.get((chave, semana), 0.0)),
        )
        if livre > 1e-9:
            disponivel[chave] = livre

    if not disponivel or qtd <= 1e-9:
        return {}

    qtd = min(float(qtd), sum(disponivel.values()))
    alocado = {chave: 0.0 for chave in disponivel}
    restante = qtd

    while restante > 1e-9:
        ativos = [
            c
            for c in candidatos
            if c["Chave"] in disponivel
            and disponivel[c["Chave"]] - alocado[c["Chave"]] > 1e-9
        ]
        if not ativos:
            break
        pesos = {c["Chave"]: float(c["Capacidade"]) for c in ativos}
        peso_total = sum(pesos.values())
        if peso_total <= 0:
            pesos = {c["Chave"]: 1.0 for c in ativos}
            peso_total = float(len(ativos))

        alocado_agora = 0.0
        for candidato in ativos:
            chave = candidato["Chave"]
            bruto = restante * pesos[chave] / peso_total
            livre = disponivel[chave] - alocado[chave]
            quantidade = min(bruto, livre)
            if quantidade > 0:
                alocado[chave] += quantidade
                alocado_agora += quantidade
        restante -= alocado_agora
        if alocado_agora <= 1e-9:
            break

    return {chave: valor for chave, valor in alocado.items() if valor > 1e-9}


def planejar_semanal(
    demanda,
    historico,
    capacidades,
    inicio,
    permitir_sem_historico=False,
    max_semanas_extra=52,
):
    """Dilui a necessidade de cada linha nas semanas, por confecção compatível.

    - processa primeiro as datas de necessidade mais urgentes;
    - em cada semana, divide a quantidade-alvo proporcionalmente à capacidade
      de todas as confecções compatíveis, respeitando o teto de cada uma;
    - se não couber até a semana de necessidade, continua nas semanas seguintes
      marcando ``atrasada=True``;
    - devolve ``(alocacoes, nao_alocadas)``.
    """
    alocacoes = []
    nao_alocadas = []

    if demanda is None or demanda.empty:
        return alocacoes, nao_alocadas

    def _quantidade(valor):
        try:
            numero = float(valor or 0)
        except (TypeError, ValueError):
            return 0.0
        return numero if np.isfinite(numero) else 0.0

    if capacidades is None or capacidades.empty:
        for idx, row in demanda.iterrows():
            quantidade = _quantidade(row.get("Necessidade"))
            if quantidade > 1e-9:
                nao_alocadas.append(
                    {
                        "idx": idx,
                        "Pedido": row.get("Pedido", ""),
                        "Cód Confec": row.get("Cód Confec", ""),
                        "Produto": row.get("Produto", ""),
                        "Quantidade": quantidade,
                        "Motivo": "Sem produção por confecção carregada",
                    }
                )
        return alocacoes, nao_alocadas

    inicio_ts = _segunda(inicio)
    uso = {}
    indice_historico = indexar_historico(historico)

    trabalho = demanda.reset_index(drop=True).copy()
    trabalho["_ordem"] = np.arange(len(trabalho))
    if "Codigo" not in trabalho.columns:
        trabalho["Codigo"] = (
            trabalho["Cód Confec"].map(normalizar_cod)
            if "Cód Confec" in trabalho.columns
            else ""
        )
    if "Tamanho" not in trabalho.columns:
        trabalho["Tamanho"] = (
            trabalho["Produto"].map(extrair_tamanho)
            if "Produto" in trabalho.columns
            else "Sem tamanho"
        )
    if "Tipo" not in trabalho.columns:
        trabalho["Tipo"] = ""
    if "Operacao" not in trabalho.columns:
        trabalho["Operacao"] = trabalho.get("Operação", "")
    if "Data Necessidade" not in trabalho.columns:
        trabalho["Data Necessidade"] = inicio_ts

    trabalho = trabalho.sort_values(
        ["Data Necessidade", "Codigo", "_ordem"], na_position="last"
    )

    for idx, row in trabalho.iterrows():
        quantidade = _quantidade(row.get("Necessidade"))
        if quantidade <= 1e-9:
            continue

        prazo = row.get("Data Necessidade")
        if prazo is None or pd.isna(prazo):
            prazo = inicio_ts
        prazo = pd.Timestamp(prazo)
        if prazo.tzinfo is not None:
            prazo = prazo.tz_localize(None)
        prazo = prazo.normalize()
        semana_prazo = _segunda(prazo)
        semana_limite = max(semana_prazo, inicio_ts)

        item = {
            "Codigo": row.get("Codigo") or normalizar_cod(row.get("Cód Confec")),
            "Tipo": row.get("Tipo"),
            "Tamanho": row.get("Tamanho"),
            "Operacao": row.get("Operacao") or row.get("Operação"),
        }
        candidatos = candidatos_conf(
            item,
            historico,
            capacidades,
            permitir_sem_historico,
            indice=indice_historico,
        )
        if not candidatos:
            nao_alocadas.append(
                {
                    "idx": idx,
                    "Pedido": row.get("Pedido", ""),
                    "Cód Confec": row.get("Cód Confec", ""),
                    "Produto": row.get("Produto", ""),
                    "Quantidade": quantidade,
                    "Motivo": "Sem confecção compatível com capacidade semanal",
                }
            )
            continue

        semanas = []
        semana = inicio_ts
        while semana <= semana_limite:
            semanas.append(semana)
            semana += pd.Timedelta(weeks=1)
        if not semanas:
            semanas = [inicio_ts]

        restante = quantidade

        def _alocar_na_semana(semana_alvo, alvo_semana):
            """Aloca até ``alvo_semana`` na semana, proporcional à capacidade."""
            nonlocal restante
            if restante <= 1e-9 or alvo_semana <= 1e-9:
                return 0.0

            disponivel = sum(
                max(
                    0.0,
                    float(c["Capacidade"])
                    - float(uso.get((c["Chave"], semana_alvo), 0.0)),
                )
                for c in candidatos
            )
            if disponivel <= 1e-9:
                return 0.0

            pedaco = min(alvo_semana, disponivel, restante)
            partes = _distribuir_proporcional(
                pedaco, candidatos, uso, semana_alvo
            )
            if not partes:
                return 0.0

            total = 0.0
            for chave, qtd in partes.items():
                candidato = next(c for c in candidatos if c["Chave"] == chave)
                uso[(chave, semana_alvo)] = (
                    uso.get((chave, semana_alvo), 0.0) + qtd
                )
                alocacoes.append(
                    {
                        "idx": idx,
                        "semana": semana_alvo,
                        "conf": candidato["Confecção"],
                        "chave": chave,
                        "qty": qtd,
                        "categoria": candidato["Categoria"],
                        "tier": candidato["Tier"],
                        "prazo": prazo,
                        "semana_prazo": semana_prazo,
                        "atrasada": semana_alvo > semana_prazo,
                        "capacidade": candidato["Capacidade"],
                    }
                )
                total += qtd
            restante -= total
            return total

        # 1) dilui da semana atual até a semana de necessidade
        for posicao, semana_alvo in enumerate(semanas):
            if restante <= 1e-9:
                break
            semanas_restantes = len(semanas) - posicao
            alvo_semana = restante / semanas_restantes
            _alocar_na_semana(semana_alvo, alvo_semana)

        # 2) se não coube até o prazo, continua nas semanas seguintes (atrasado)
        semana_alvo = semana_limite + pd.Timedelta(weeks=1)
        extra = 0
        while restante > 1e-9 and extra < int(max_semanas_extra):
            _alocar_na_semana(semana_alvo, restante)
            semana_alvo += pd.Timedelta(weeks=1)
            extra += 1

        if restante > 1e-9:
            nao_alocadas.append(
                {
                    "idx": idx,
                    "Pedido": row.get("Pedido", ""),
                    "Cód Confec": row.get("Cód Confec", ""),
                    "Produto": row.get("Produto", ""),
                    "Quantidade": restante,
                    "Motivo": "Capacidade compatível insuficiente no horizonte",
                }
            )

    return alocacoes, nao_alocadas
