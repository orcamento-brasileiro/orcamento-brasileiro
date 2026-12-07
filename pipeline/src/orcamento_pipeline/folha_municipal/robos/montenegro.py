"""Robô da "Tabela de remunerações" da Prefeitura de Montenegro (RS), achado em 06/12/2026 no lote G2.

Sem captcha nem login. O site publica por mês um PDF e um CSV "Remuneração Servidores - Prefeitura" em
`/municipio/portal-da-transparencia/servidores/tabela-de-remuneracoes/remuneracao_de_servidores_prefeitura_<mês>_de_
<ano>.csv` (mês por extenso, sem acento: "marco"); há exceções sem o "_de" (abril de 2026), então o robô tenta as
duas formas. Os nomes de 2025 seguem outro padrão e ficam de fora.

O CSV (latin-1, separado por vírgula) tem duas linhas de título antes do cabeçalho CÓDIGO, COLABORADOR, vinculo, CARGO,
Remuneração, 1/3 Férias, Diárias, IRRF, FAP/FAS/INSS e Líquido. O bruto é remuneração + 1/3 de férias + diárias (o
líquido inclui as diárias).
"""

from __future__ import annotations

import csv
import io

from ..comum import sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("montenegro",)
PASTA = "https://www.montenegro.rs.gov.br/municipio/portal-da-transparencia/servidores/tabela-de-remuneracoes/"
NOMES = ("remuneracao_de_servidores_prefeitura_{mes}_de_{ano}.csv", "remuneracao_de_servidores_prefeitura_{mes}_{ano}.csv")
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def ler(corpo: bytes) -> list[dict]:
    rows = list(csv.reader(io.StringIO(corpo.decode("latin-1"))))
    i = next((k for k, r in enumerate(rows) if r and sem_acento(r[0]).upper().startswith("CODIGO")), None)
    if i is None:
        return []
    cab = [sem_acento(c).upper().strip() for c in rows[i]]
    col = {n: cab.index(n) for n in ("COLABORADOR", "CARGO", "REMUNERACAO", "1/3 FERIAS", "DIARIAS", "LIQUIDO") if n in cab}
    out = []
    for r in rows[i + 1:]:
        if len(r) < len(cab) - 1 or not r[col["COLABORADOR"]].strip():
            continue
        g = lambda n: num(r[col[n]]) or 0.0 if n in col else 0.0   # noqa: E731
        out.append({"nome": r[col["COLABORADOR"]].strip(), "cargo": r[col["CARGO"]].strip(),
                    "bruto": round(g("REMUNERACAO") + g("1/3 FERIAS") + g("DIARIAS"), 2), "liquido": g("LIQUIDO")})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)

    def buscar(ano, mes):
        for nome in NOMES:
            url = PASTA + nome.format(mes=MESES[mes - 1], ano=ano)
            st, _, corpo = s.pedir(url)
            if st in (403, 404):
                continue
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            return ler(corpo)
        return []

    return percorrer(orgao, "montenegro", PASTA, meses, buscar)
