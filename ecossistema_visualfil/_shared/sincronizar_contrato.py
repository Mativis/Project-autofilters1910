"""Copia o contrato canônico para os três sistemas e verifica o hash das cópias.

Uso:
    python _shared/sincronizar_contrato.py            # aplica
    python _shared/sincronizar_contrato.py --check    # só valida
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PY = RAIZ / "_shared" / "contrato.py"
JS = RAIZ / "_shared" / "contrato.js"

COPIAS_PY = [RAIZ / "visualfil-cloud" / "contrato.py", RAIZ / "visual-kanban" / "contrato.py"]
COPIAS_JS = [
    RAIZ / "kanban-confeccao-netlify" / "contrato.js",
    RAIZ / "visual-kanban" / "static" / "js" / "contrato.js",
]


def sha(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()[:16]


def main(check: bool) -> int:
    erros = []
    for origem, copias in ((PY, COPIAS_PY), (JS, COPIAS_JS)):
        for destino in copias:
            if check:
                ok = destino.exists() and sha(origem) == sha(destino)
                print(f"{'OK ' if ok else 'DIVERGENTE'} {destino.relative_to(RAIZ)}")
                if not ok:
                    erros.append(str(destino))
            else:
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(origem, destino)
                print(f"Sincronizado {destino.relative_to(RAIZ)}")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
