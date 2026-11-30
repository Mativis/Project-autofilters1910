"""Validação funcional do admin-api (requer dev_server.mjs em :8513).

Executar:
    node kanban-confeccao-netlify/dev_server.mjs
    python _shared/testes/validar_admin_api.py
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

BASE = "http://localhost:8513/api/admin-api"


def post(body: dict, opener: urllib.request.OpenerDirector | None = None, csrf: str = "", ip: str = ""):
    dados = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-csrf-token": csrf}
    if ip:
        headers["x-forwarded-for"] = ip
    req = urllib.request.Request(BASE, data=dados, method="POST", headers=headers)
    abrir = opener.open if opener else urllib.request.urlopen
    try:
        with abrir(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
    except urllib.error.HTTPError as erro:
        return erro.code, json.loads(erro.read().decode("utf-8")), erro.headers


def main() -> int:
    falhas = []

    status, corpo, _ = post({"action": "publicacao_salvar", "demanda_id": "X"})
    if status != 401:
        falhas.append(f"sessão ausente deveria dar 401, veio {status}")
    print(f"[{'OK' if status == 401 else 'FALHA'}] sessão ausente -> {status}")

    for _ in range(5):
        status, corpo, _ = post({"action": "login", "senha": "errada"}, ip="10.0.0.99")
    if status != 429:
        falhas.append(f"rate limit deveria dar 429 após 5 falhas, veio {status}")
    print(f"[{'OK' if status == 429 else 'FALHA'}] bloqueio por tentativas -> {status}: {corpo.get('erro')}")

    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    status, corpo, _ = post({"action": "login", "senha": "admin"}, opener)
    if status != 200 or not corpo.get("ok"):
        falhas.append("login com senha correta falhou")
    csrf = corpo.get("csrf", "")
    print(f"[{'OK' if status == 200 else 'FALHA'}] login -> {status}, csrf={csrf[:8]}…")

    status, corpo, _ = post({"action": "publicacao_salvar", "demanda_id": "DEM-2026-12"}, opener, csrf="")
    if status != 403:
        falhas.append(f"CSRF ausente deveria dar 403, veio {status}")
    print(f"[{'OK' if status == 403 else 'FALHA'}] CSRF ausente -> {status}")

    status, corpo, _ = post(
        {"action": "publicacao_salvar", "demanda_id": "DEM-2026-12", "modo": "todas", "ativa": True},
        opener, csrf=csrf,
    )
    if status != 200 or not corpo.get("ok"):
        falhas.append("publicação com CSRF válido falhou")
    print(f"[{'OK' if status == 200 else 'FALHA'}] publicação autenticada -> {status}: {corpo.get('publicacao', {}).get('modo')}")

    status, corpo, _ = post({"action": "auditoria_listar"}, opener, csrf=csrf)
    if not any(r.get("acao") == "publicacao_salvar" for r in corpo.get("registros", [])):
        falhas.append("auditoria não registrou a publicação")
    print(f"[{'OK' if not falhas else 'FALHA'}] auditoria -> {len(corpo.get('registros', []))} registros")

    print("\nRESULTADO:", "OK" if not falhas else "FALHAS: " + "; ".join(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
