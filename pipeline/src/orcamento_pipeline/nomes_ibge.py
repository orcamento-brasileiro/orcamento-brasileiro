"""O nome oficial de cada município, pelo código do IBGE.

As bases do governo escrevem a mesma cidade de vários jeitos ("Minador do Negrao", "Sao Thome das Letras"). Quando a
linha já tem o código, o nome que vai para a tela sai daqui, e não da base. A lista é a cópia versionada da API de
localidades do IBGE (a mesma da folha municipal; `folha-municipal mapa` a baixa).
"""

from __future__ import annotations

import json

from . import cidades as c

LISTA = c.RAIZ / "pipeline" / "referencia" / "folha-municipal" / "municipios-ibge.json"


def nomes_ibge() -> dict[str, str]:
    """{código de 7 dígitos: nome oficial}."""
    return {str(m["ibge"]): m["nome"] for m in json.loads(LISTA.read_text(encoding="utf-8"))}
