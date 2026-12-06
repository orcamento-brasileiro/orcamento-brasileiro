"""Robô da "Remuneração de Agentes Públicos" dos sites com `/transparencia/lista-folha/...`, achado em 06/12/2026 na
Prefeitura e na Câmara de Jaciara (MT), no lote G2 (os dois sites são do mesmo fornecedor).

Sem captcha nem login. A lista do ano (`/transparencia/lista-folha/pessoal/26/Remuneracao-de-Agentes-Publicos/0/0/
<ano>/`) traz um link por folha (`exibir-folha/0/<id>/Folha-de-Pagamento-Mensal---Setembro2026/`; também há
"Complementar", "Ferias" e "Adiantamento-13"). O id não segue o mês: sai da lista. A Prefeitura põe o link no `href`, a
Câmara no `onclick` de cada linha.

A folha é uma tabela HTML (latin-1) com uma linha por pessoa e 12 células: nome, lotação, CPF, cargo, rendimentos
(fixo, eventual, férias, total), descontos (previdência, IRRF, outros) e o rendimento líquido. O robô lê só nome,
cargo, total e líquido, e só das folhas "Mensal": o CPF, que vem inteiro, não é lido nem guardado.
"""

from __future__ import annotations

import html
import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("lista-folha",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_LISTA = re.compile(r"^(.*?/transparencia/lista-folha/.+?/\d+/\d+/)(\d{4})/?$")
_FOLHA = re.compile(r"exibir-folha/\d+/(\d+)/([^/'\"\s]+)/")
_TITULO = re.compile(r"MENSAL-+([A-Z]+?)(\d{4})$")
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)


def modelo(link: str) -> str:
    """O endereço da lista do ano, com {ano}."""
    m = _LISTA.match((link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é a lista de folhas do ano (/transparencia/lista-folha/.../<ano>/): {link}")
    return m.group(1) + "{ano}/"


def folhas(texto: str, base: str) -> dict[tuple[int, int], list[str]]:
    out: dict[tuple[int, int], list[str]] = {}
    vistos = set()
    for fid, titulo in _FOLHA.findall(texto):
        t = _TITULO.search(sem_acento(titulo).upper())
        if not t or t.group(1) not in MESES or fid in vistos:
            continue
        vistos.add(fid)
        url = urllib.parse.urljoin(base, f"/transparencia/exibir-folha/0/{fid}/{titulo}/")
        out.setdefault((int(t.group(2)), MESES.index(t.group(1)) + 1), []).append(url)
    return out


def ler(texto: str) -> list[dict]:
    out = []
    for tr in _TR.findall(texto):
        tds = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in _TD.findall(tr)]
        if len(tds) != 12 or not tds[0]:
            continue
        out.append({"nome": tds[0], "cargo": tds[3], "bruto": tds[7], "liquido": tds[11], "situacao": tds[1]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    m = modelo(orgao.get("link") or "")
    por_ano: dict[int, dict[tuple[int, int], list[str]]] = {}

    def buscar(ano, mes):
        if ano not in por_ano:
            url = m.format(ano=ano)
            st, _, corpo = s.pedir(url)
            if st >= 400 and st != 404:
                raise ConnectionError(f"{url}: {st}")
            por_ano[ano] = folhas(corpo.decode("latin-1"), url) if st < 400 else {}
        regs = []
        for url in por_ano[ano].get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            regs += ler(corpo.decode("latin-1"))
        return regs

    return percorrer(orgao, "lista-folha", m.format(ano="<ano>"), meses, buscar)
