"""Diagnóstico ponta a ponta da publicação do Kanban de Prioridades.

Uso:
    python _shared/testes/diagnostico.py --url URL_EXEC --token VF_ADMIN_TOKEN [--site URL_NETLIFY]

Percorre, em ordem:
  1. vk_info                    → módulo KanbanUnificado está no projeto?
  2. barramento_saude           → barramento responde com o token?
  3. publicacao_ler             → qual demanda está publicada?
  4. demandas_admin             → a demanda publicada existe/está ativa?
  5. agregado_admin             → o agregado tem cards e stamp válido?
  6. /api/visualfil (opcional)  → o gateway da Netlify devolve publicação/kanban?
"""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request


def post(url: str, corpo: dict) -> dict:
    dados = json.dumps(corpo).encode("utf-8")
    req = urllib.request.Request(
        url, data=dados, method="POST", headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        texto = resp.read().decode("utf-8")
    try:
        return json.loads(texto)
    except ValueError:
        return {"ok": False, "erro": f"Resposta não-JSON: {texto[:200]}"}


def curto(obj, limite=900) -> str:
    texto = json.dumps(obj, ensure_ascii=False)
    return texto if len(texto) <= limite else texto[:limite] + "…"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="URL /exec do Apps Script")
    ap.add_argument("--token", required=True, help="VF_ADMIN_TOKEN")
    ap.add_argument("--site", default="", help="URL base da Netlify (opcional)")
    args = ap.parse_args()

    token = args.token.strip()
    url = args.url.strip()
    resultados: list[tuple[str, dict]] = []

    def checar(nome: str, acao: str, **extra) -> dict:
        try:
            r = post(url, {"action": acao, "token": token, **extra})
        except Exception as erro:
            r = {"ok": False, "erro": f"falha de rede/HTTP: {erro}"}
        resultados.append((nome, r))
        print(f"\n[{nome}] {curto(r)}")
        return r

    print("=" * 78)
    print("DIAGNÓSTICO DO KANBAN DE PRIORIDADES")
    print("=" * 78)

    info = checar("1. vk_info", "vk_info")
    checar("2. barramento_saude", "barramento_saude")
    pub_resp = checar("3. publicacao_ler", "publicacao_ler")
    demandas = checar("4. demandas_admin", "demandas_admin")

    pub = pub_resp.get("publicacao") or {}
    demanda_id = str(pub.get("demanda_id") or "")
    cards = []
    if demanda_id:
        agg = checar("5. agregado_admin", "agregado_admin", demanda_id=demanda_id)
        payload = agg.get("payload") or {}
        cards = (payload.get("dados") or {}).get("cards") or []
        print(f"   cards no agregado: {len(cards)}")
    else:
        resultados.append(("5. agregado_admin", {"ok": False, "erro": "sem demanda publicada"}))
        print("\n[5. agregado_admin] sem demanda publicada")

    if args.site:
        base = args.site.rstrip("/")
        for nome, params in (
            ("6a. gateway publicacao", {"action": "publicacao"}),
            ("6b. gateway kanban", {"action": "kanban", "demanda_id": demanda_id}),
        ):
            alvo = base + "/api/visualfil?" + urllib.parse.urlencode(params)
            try:
                r = get(alvo)
            except Exception as erro:
                r = {"ok": False, "erro": f"falha de rede/HTTP: {erro}"}
            resultados.append((nome, r))
            print(f"\n[{nome}] {curto(r)}")

    print("\n" + "=" * 78)
    print("VEREDITO")
    print("=" * 78)

    if not info.get("ok") or info.get("modulo") != "KanbanUnificado":
        print("✗ Módulo KanbanUnificado não está ativo. Cole KanbanUnificado.gs e publique NOVA VERSÃO.")
        return
    if not pub_resp.get("ok"):
        print("✗ Barramento não respondeu à leitura da publicação. Confira VF_ADMIN_TOKEN (deve ser igual no Cloud e na Netlify) e se Barramento.gs está no projeto/publicado.")
        return
    if not pub.get("ativa") or not demanda_id or pub.get("modo") == "nenhuma":
        print("✗ Não há demanda publicada ou a publicação está inativa. Publique novamente no painel Admin.")
        return
    if pub.get("modo") == "selecionadas" and not pub.get("confeccoes"):
        print("✗ Publicação em modo 'selecionadas' sem confecções. Marque as confecções e publique de novo.")
        return
    if not any((d or {}).get("id") == demanda_id for d in (demandas.get("demandas") or [])):
        print("✗ A demanda publicada não está na lista de ativas (pode estar arquivada ou excluída).")
        return
    agg = next((r for n, r in resultados if n.startswith("5.")), {})
    if not agg.get("ok") or not cards:
        print("✗ Agregado da demanda inválido/vazio: " + str(agg.get("erro") or "sem cards"))
        print("  → No Visualfil Cloud: Painel Online → selecione a demanda → 🔄 Atualizar dados (regrava o agregado). Depois publique de novo.")
        return
    site_itens = [(n, r) for n, r in resultados if n.startswith("6")]
    if site_itens and any(not r.get("ok") for _, r in site_itens):
        for nome, r in site_itens:
            if not r.get("ok"):
                print(f"✗ Gateway falhou ({nome}): {r.get('erro')}")
        print("  → Confira APPS_SCRIPT_URL/VF_ADMIN_TOKEN na Netlify, remova APPS_SCRIPT_INJECT_SERVER_TOKEN e redeploy com Clear cache.")
        return
    print(f"✓ Tudo OK: demanda '{pub.get('nome_demanda') or demanda_id}' publicada com {len(cards)} cartões. Se a página ainda mostrar dados de exemplo, limpe o cache do navegador e faça redeploy da Netlify.")


if __name__ == "__main__":
    main()
