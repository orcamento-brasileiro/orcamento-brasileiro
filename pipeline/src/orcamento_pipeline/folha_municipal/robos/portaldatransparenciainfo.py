"""Robô do portal `<cidade>.portaldatransparencia.info/servidores/`, achado em 05/12/2026 na Prefeitura de Alpercata (MG).

Sem captcha nem login: `POST /servidores/` com favorecido, funcao (trecho do cargo), consultar=1 e acao=e traz a
tabela Matrícula, Nome, Função, Lotação, Vínculo, Salário e Referência ("10/2026"). Só há o mês mais recente; não
há líquido nem CPF. O robô pede "prefeito" (traz o prefeito e o vice) ou "vereador".
"""

from __future__ import annotations

import re
import urllib.parse
from collections import defaultdict

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:portaldatransparencia.info",)
BUSCA = {"prefeitura": "prefeito", "camara": "vereador"}


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("portaldatransparencia.info"):
        raise SemConsulta(f"o link não é do portaldatransparencia.info: {link}")
    return f"https://{u.netloc}/servidores/"


def ler(pagina: str) -> dict[tuple[int, int], list[dict]]:
    out = defaultdict(list)
    for c in linhas(pagina):
        m = re.fullmatch(r"(\d{1,2})/(\d{4})", c[-1]) if len(c) >= 7 else None
        if m:
            out[(int(m.group(2)), int(m.group(1)))].append(
                {"nome": c[1], "cargo": c[2], "bruto": c[5], "liquido": None, "situacao": c[4]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = raiz(orgao["link"])
    s = s or Sessao()
    por_mes = ler(s.texto(url, {"favorecido": "", "funcao": BUSCA[orgao["orgao"]], "consultar": "1", "acao": "e"}))
    return percorrer(orgao, "outra:portaldatransparencia.info", url, meses, lambda a, m: por_mes.get((a, m)))
