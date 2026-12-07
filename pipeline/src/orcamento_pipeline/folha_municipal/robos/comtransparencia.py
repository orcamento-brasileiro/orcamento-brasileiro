"""Robô do portal ComTransparência (`<cidade>.comtransparencia.com.br/servidor/`, Django), achado em 05/12/2026 na
Prefeitura de Bernardo Sayão (TO).

Sem captcha nem login: `GET /servidor/?btn_exportar_dados=csv` devolve a folha do mês mais recente em CSV (UTF-8 com
BOM, ";"): ID, Matricula, Servidor, Dt. Admissao, Cargo, Lotacao, Vinculo, Rendimentos, Descontos, Liquido, Ano,
Mes (ponto decimal). Sem CPF. Os filtros de ano e mês da página não mudam o resultado (nem no CSV nem na tela, em
05/12/2026): o robô só consegue o mês mais recente (cada coleta troca o mês guardado pelo mais novo).
"""

from __future__ import annotations

import csv
import io
import urllib.parse
from collections import defaultdict

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:comtransparencia.com.br",)


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("comtransparencia.com.br"):
        raise SemConsulta(f"o link não é do ComTransparência: {link}")
    return f"https://{u.netloc}/servidor/"


def ler(corpo: bytes) -> dict[tuple[int, int], list[dict]]:
    out = defaultdict(list)
    for r in csv.DictReader(io.StringIO(corpo.decode("utf-8-sig", "replace")), delimiter=";"):
        try:
            chave = (int(r.get("Ano") or 0), int(r.get("Mes") or 0))
        except ValueError:
            continue
        out[chave].append({"nome": r.get("Servidor"), "cargo": r.get("Cargo"), "bruto": r.get("Rendimentos"),
                           "liquido": r.get("Liquido"), "situacao": r.get("Vinculo") or ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = raiz(orgao["link"])
    s = s or Sessao()
    st, _, corpo = s.pedir(url + "?btn_exportar_dados=csv")
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    por_mes = ler(corpo)
    return percorrer(orgao, "outra:comtransparencia.com.br", url, meses, lambda a, m: por_mes.get((a, m)))
