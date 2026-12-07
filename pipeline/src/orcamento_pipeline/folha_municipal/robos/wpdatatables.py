"""Robô das tabelas "Salários Servidores MM/AAAA" (wpDataTables) do site da Câmara de Serra dos Aimorés (MG), achado
em 06/12/2026 no lote G2: https://cmsa.mg.gov.br/folha-de-pagamento-<ano>/ (2025 em /folha-de-pagamento-2025-2/).

Sem captcha nem login. A página de cada ano tem uma aba por mês, com o título "Salários Servidores MM/AAAA" e a
tabela logo depois (Matrícula, wdt_ID, Mês/ano, Nome, CPF mascarado, Cargo, Valor). O robô usa o mês do título (a
coluna Mês/ano da fonte vem errada em alguns meses) e não lê o CPF.

A tabela tem um valor só. Ele muda de vereador para vereador no mesmo mês (de 2.642,10 a 4.933,78 em 01/2026), então
é o líquido; o bruto fica vazio. Em 2025 alguns valores vêm com a vírgula no lugar errado ("45.947.000,00"); valor
acima de R$ 100 mil fica vazio.
"""

from __future__ import annotations

import html
import re

from ..comum import sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("wpdatatables-folha",)
_TITULO = re.compile(r"<h2[^>]*wdt-table-title[^>]*>\s*Sal[áa]rios Servidores (\d{2})/(\d{4})\s*</h2>(.*?</table>)", re.S)
_LINHA = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CEL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)


def _txt(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def tabelas(pagina: str) -> dict[tuple[int, int], list[dict]]:
    out: dict[tuple[int, int], list[dict]] = {}
    for mes, ano, tabela in _TITULO.findall(pagina):
        linhas = [[_txt(c) for c in _CEL.findall(tr)] for tr in _LINHA.findall(tabela)]
        cab = next((l for l in linhas if any(sem_acento(c).upper() == "NOME" for c in l)), None)
        if not cab:
            continue
        cab = [sem_acento(c).upper() for c in cab]
        i_nome, i_cargo, i_valor = cab.index("NOME"), cab.index("CARGO"), cab.index("VALOR")
        regs = out.setdefault((int(ano), int(mes)), [])
        for l in linhas:
            if len(l) != len(cab) or l == linhas[0] and sem_acento(l[i_nome]).upper() == "NOME":
                continue
            v = num(l[i_valor])
            regs.append({"nome": l[i_nome], "cargo": l[i_cargo], "bruto": None,
                         "liquido": v if v is not None and v < 100_000 else None})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    link = (orgao.get("link") or "").strip()
    raiz = re.sub(r"/folha-de-pagamento-.*$", "/", link)
    por_ano: dict[int, dict] = {}

    def buscar(ano, mes):
        if ano not in por_ano:
            por_ano[ano] = {}
            for url in (f"{raiz}folha-de-pagamento-{ano}/", f"{raiz}folha-de-pagamento-{ano}-2/"):
                st, _, corpo = s.pedir(url)
                if st == 404:
                    continue
                if st >= 400:
                    raise ConnectionError(f"{url}: {st}")
                t = tabelas(corpo.decode("utf-8", "replace"))
                if t:
                    por_ano[ano] = t
                    break
        return por_ano[ano].get((ano, mes), [])

    return percorrer(orgao, "wpdatatables-folha", link, meses, buscar)
