"""Robô do portal da transparência da Prefeitura de Mossoró (RN): prefeiturademossoro.com.br/transparencia/recursos-humanos.

Sem captcha nem login (achado em 05/12/2026):
1. `GET` da página abre a sessão e traz o `_token` (Laravel) e os anos (2023 em diante).
2. `POST` do formulário (`_token`, `active_tab=gastos`, `mes`, `ano`, `search`=trecho de nome, lotação, cargo ou
   função) devolve a página com `var registros = [...]`: NOME, CARGO, FUNCAO, LOTACAO, FOLHA ("MENSAL"), PROVENTOS,
   TOTAL_LIQUIDO e outros campos. O robô busca "PREFEIT" (o prefeito e o vice, quando há) e fica só com a folha mensal.
ATENÇÃO: cada registro traz o CPF completo. O robô não lê esse campo (só copia nome, cargo, folha e valores) e nada
dele vai para o disco ou para a tela. A Câmara de Mossoró não está neste portal.
"""

from __future__ import annotations

import json
import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:prefeiturademossoro.com.br",)
URL = "https://prefeiturademossoro.com.br/transparencia/recursos-humanos"


def registros(pagina: str) -> list[dict]:
    """Só os campos que o robô usa; o CPF fica para trás aqui."""
    m = re.search(r"var registros\s*=\s*(\[.*?\]);", pagina, re.S)
    if not m:
        return []
    out = []
    for r in json.loads(m.group(1)):
        folha = str(r.get("FOLHA") or "").strip().upper()
        if folha and folha != "MENSAL":
            continue
        cargo = str(r.get("CARGO") or "").strip()
        funcao = str(r.get("FUNCAO") or "").strip()
        out.append({"nome": r.get("NOME"), "cargo": cargo if re.search(r"PREFEIT", cargo, re.I) else funcao or cargo,
                    "bruto": r.get("PROVENTOS"), "liquido": r.get("TOTAL_LIQUIDO"),
                    "situacao": str(r.get("SITUACAO") or "").strip()})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Mossoró não tem a folha da Câmara")
    s = s or Sessao()
    pagina = s.texto(URL)
    tok = re.search(r'name="_token"\s+value="([^"]+)"', pagina)
    if not tok:
        raise SemConsulta(f"sem o formulário de servidores em {URL}")
    anos = {int(a) for a in re.findall(r'<option value="(\d{4})"', pagina)}

    def buscar(ano, mes):
        if anos and ano not in anos:
            return []
        return registros(s.texto(URL, {"_token": tok.group(1), "active_tab": "gastos", "mes": str(mes),
                                       "ano": str(ano), "search": "PREFEIT"}))

    return percorrer(orgao, "outra:prefeiturademossoro.com.br", URL, meses, buscar)
