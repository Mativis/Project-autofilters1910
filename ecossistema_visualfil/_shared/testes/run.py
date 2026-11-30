r"""Atalho para rodar o diagnóstico do Kanban de Prioridades.

Uso (token não fica gravado no arquivo):

    $env:VF_ADMIN_TOKEN = 'SEU_TOKEN'
    python ecossistema_visualfil\_shared\testes\run.py

Se VF_ADMIN_TOKEN não estiver no ambiente, o script pede o token de forma oculta.
Para usar outra URL/site:

    $env:DIAG_URL  = 'https://script.google.com/macros/s/SEU_ID/exec'
    $env:DIAG_SITE = 'https://seu-site.netlify.app'
    python ecossistema_visualfil\_shared\testes\run.py
"""
from __future__ import annotations

import getpass
import os
import runpy
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

URL = os.getenv(
    "DIAG_URL",
    "https://script.google.com/macros/s/AKfycbwlLB2x9esud8bZJBJ3KiAqGPtmtJsBICVDzqrR8BQbhKwqM99yERFLs60BCX3QX6YI_w/exec",
)
SITE = os.getenv("DIAG_SITE", "https://firstfac.netlify.app")
TOKEN = (
    os.getenv("VF_ADMIN_TOKEN")
    or os.getenv("DIAG_TOKEN")
    or getpass.getpass("VF_ADMIN_TOKEN: ")
).strip()

if not TOKEN:
    print("ERRO: token vazio.")
    raise SystemExit(1)

sys.argv = [
    str(Path(__file__).with_name("diagnostico.py")),
    "--url", URL,
    "--token", TOKEN,
    "--site", SITE,
]
runpy.run_path(sys.argv[0], run_name="__main__")
