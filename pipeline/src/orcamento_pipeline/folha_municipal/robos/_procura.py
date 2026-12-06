"""Partes comuns dos robôs de empresas que só fazem o site e mandam a folha para o portal de outra empresa.

Não é um robô (o nome começa com "_"): `robos.carregar` o pula.

Como o robô da Softcam (`softcam.py`): o robô acha, no site do órgão, o endereço do portal onde está a folha e passa
a coleta ao robô desse portal, com esse endereço no lugar do `link`. As linhas voltam com a empresa do robô que
repassou, e só ficam os cargos do órgão (prefeito e vice na prefeitura, vereadores na Câmara).

- `links(pagina, base)`: todos os endereços de uma página (href, src de iframe, `abrePopTelaInteira('...')`,
  `window.open('...')` e o `meta refresh`).
- `sistema(url)`: qual robô lê aquele endereço (Betha, CittaWeb, Fator, IM Publicações), ou "".
- `repassar(orgao, meses, url, empresa)`: chama esse robô e ajusta as linhas.
- `procurar(comecos)`: anda pelas páginas do site (as que falam de folha, pessoal ou transparência) até achar um
  endereço que um robô lê, seguindo também redirecionamentos HTTP.
"""

from __future__ import annotations

import dataclasses
import html
import re
import urllib.error
import urllib.request
from typing import Callable
from urllib.parse import urljoin, urlsplit

from ..comum import UA, Linha, SemConsulta, sem_acento
from ._mensal import DO_ORGAO

_HREF = re.compile(r"""(?:href|src)\s*=\s*["']([^"'#][^"']*)["']""", re.I)
_JS = re.compile(r"""(?:abrePopTelaInteira|window\.open)\(\s*['"]([^'"]+)['"]""", re.I)
_REFRESH = re.compile(r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]*content=["'][^"']*?url=([^"'>\s]+)""", re.I)


def refresh(pagina: str, base: str) -> str | None:
    """O destino de um `<meta http-equiv="refresh" ... url=...>`, se a página tiver um."""
    m = _REFRESH.search(pagina or "")
    return urljoin(base, html.unescape(m.group(1)).strip()) if m else None


def links(pagina: str, base: str) -> list[str]:
    out = []
    for rx in (_REFRESH, _JS, _HREF):
        for m in rx.finditer(pagina or ""):
            u = html.unescape(m.group(1)).strip()
            if u.lower().startswith(("javascript:", "mailto:", "tel:")):
                continue
            u = urljoin(base, u)
            if u not in out:
                out.append(u)
    return out


def sistema(url: str) -> str:
    """Qual robô lê o endereço: "betha", "cittaweb", "fator", "impublicacoes" ou ""."""
    p = urlsplit(url)
    host = p.netloc.lower().split(":")[0]
    if host == "transparencia.betha.cloud" and "#/" in url:
        return "betha"
    if host.endswith("cittaweb.com.br"):
        return "cittaweb"
    if host.endswith("fatorsistemas.com.br") and "id=" in p.query:
        return "fator"
    if host.endswith("impublicacoes.org") and "id=" in p.query:
        return "impublicacoes"
    return ""


NOMES = {"betha": "Betha", "cittaweb": "CittaWeb", "fator": "Fator Sistemas", "impublicacoes": "IM Publicações"}


def robos() -> dict:
    from . import betha, cittaweb, fator, impublicacoes
    return {"betha": betha.coletar, "cittaweb": cittaweb.coletar, "fator": fator.coletar,
            "impublicacoes": impublicacoes.coletar}


def repassar(orgao: dict, meses: int, url: str, empresa: str, robos_: dict | None = None
             ) -> tuple[list[Linha], dict]:
    """Coleta pelo robô do sistema de `url`; as linhas saem com `empresa` e só com os cargos do órgão."""
    qual = sistema(url)
    robos_ = robos_ or robos()
    if qual not in robos_:
        raise SemConsulta(f"a folha está em outro sistema ({urlsplit(url).netloc}), que nenhum robô lê")
    try:
        linhas, resumo = robos_[qual]({**orgao, "link": url}, meses)
    except SemConsulta as e:
        raise SemConsulta(f"{NOMES[qual]} ({url}): {e}") from None
    quero = DO_ORGAO[orgao["orgao"]]
    fora = sum(x.mandato not in quero for x in linhas)
    linhas = [dataclasses.replace(x, empresa=empresa) for x in linhas if x.mandato in quero]
    consulta = f"{NOMES[qual]} ({url}): {resumo.get('consulta', '')}"
    if fora:
        consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
    return linhas, {**resumo, "consulta": consulta, "cargos": "; ".join(sorted({x.cargo for x in linhas}))}


def abrir(url: str, tempo: int = 60) -> tuple[str, str]:
    """(endereço final, depois dos redirecionamentos, e o HTML) de uma página."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=tempo) as r:
            return r.geturl(), r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        raise ConnectionError(f"{url}: {e}") from None


_ANCORA = re.compile(r"""<a[^>]*href\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a>""", re.I | re.S)


def pistas(pagina: str, base: str) -> list[str]:
    """Os links do mesmo site cujo texto ou endereço falam de folha, pessoal ou transparência (folha primeiro)."""
    host = urlsplit(base).netloc
    out: dict[str, int] = {}
    for h, t in _ANCORA.findall(pagina or ""):
        u = urljoin(base, html.unescape(h).strip())
        if urlsplit(u).netloc != host:
            continue
        alvo = sem_acento(re.sub(r"<[^>]+>", " ", t) + " " + u)
        nota = 0 if "FOLHA" in alvo else 1 if ("PESSOAL" in alvo or "SERVIDOR" in alvo) else \
            2 if "TRANSPAREN" in alvo else None
        if nota is not None and nota < out.get(u, 9):
            out[u] = nota
    return sorted(out, key=out.get)


def procurar(comecos: list[str], max_paginas: int = 12,
             abrir_: Callable[[str], tuple[str, str]] | None = None) -> tuple[str | None, list[str]]:
    """(primeiro endereço que um robô lê, páginas vistas), andando pelas pistas a partir de `comecos`."""
    abrir_ = abrir_ or abrir
    fila = [u if "://" in u else "https://" + u for u in comecos if u]
    vistos: list[str] = []
    while fila and len(vistos) < max_paginas:
        u = fila.pop(0)
        if u in vistos:
            continue
        vistos.append(u)
        if sistema(u):
            return u, vistos
        try:
            final, pagina = abrir_(u)
        except ConnectionError:
            continue
        achados = [d for d in [final] + links(pagina, final) if sistema(d)]
        if achados:
            return next((d for d in achados if "FOLHA" in sem_acento(d)), achados[0]), vistos
        fila += [x for x in pistas(pagina, final) if x not in vistos and x not in fila]
        fila.sort(key=lambda x: 0 if "FOLHA" in sem_acento(x) else 1)
    return None, vistos
