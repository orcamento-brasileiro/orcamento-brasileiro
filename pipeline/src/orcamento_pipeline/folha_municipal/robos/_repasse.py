"""Partes comuns dos robôs de empresas que fazem só o site do órgão e mandam a folha para o portal de outra empresa.

Não é um robô (o nome começa com "_"): `robos.carregar` o pula.

- `links(pagina, base)`: os links da página, com o texto de cada um (os `<a href>` e os endereços escritos como texto,
  que alguns sites põem fora de um link).
- `abrir(s, url)`: a página e os endereços por onde passou, seguindo o `<meta http-equiv="refresh">`.
- `repassar(...)`: chama o robô do sistema de destino com o link achado, fica só com os cargos do órgão (prefeito e
  vice na prefeitura, vereadores na Câmara), troca a empresa das linhas pela do site e junta o destino na consulta.
- `tentar(...)`: `repassar` em cada destino achado, na ordem, até um dar certo; se nenhum der, `SemConsulta` com os
  motivos de todos.
"""

from __future__ import annotations

import dataclasses
import html
import re
from typing import Callable, Iterable
from urllib.parse import urljoin, urlsplit

from ..comum import Linha, SemConsulta
from ._mensal import DO_ORGAO

_A = re.compile(r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.S | re.I)
_URL_SOLTA = re.compile(r"(?<![\"'=/\w])(https?://[^\s<>\"']+)")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def links(pagina: str, base: str) -> list[tuple[str, str]]:
    """[(texto, url absoluta)] na ordem da página, sem repetir (texto, url). As âncoras (#) e o javascript: saem."""
    out, vistos = [], set()
    for href, txt in _A.findall(pagina or ""):
        href = html.unescape(href).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        par = (_texto(txt), urljoin(base, href))
        if par not in vistos:
            vistos.add(par)
            out.append(par)
    sem_tags = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", pagina or "", flags=re.S | re.I))
    for u in _URL_SOLTA.findall(html.unescape(sem_tags)):
        par = ("", u.rstrip(".,;)"))
        if par not in vistos:
            vistos.add(par)
            out.append(par)
    return out


_REFRESH = re.compile(r"<meta[^>]+http-equiv=[\"']?refresh[\"']?[^>]*content=[\"']\s*\d+\s*;\s*url=([^\"'>]+)", re.I)


def abrir(s, url: str, saltos: int = 3) -> tuple[str, list[str]]:
    """(página, [endereços visitados]) seguindo o refresh do `<meta>` (alguns sites mandam a transparência assim)."""
    visitados = [url]
    pagina = s.texto(url)
    for _ in range(saltos):
        m = _REFRESH.search(pagina)
        if not m:
            break
        url = urljoin(url, html.unescape(m.group(1)).strip())
        if url in visitados:
            break
        visitados.append(url)
        pagina = s.texto(url)
    return pagina, visitados


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def repassar(orgao: dict, meses: int, url: str, coletar: Callable, nome: str, empresa: str,
             antes: str = "") -> tuple[list[Linha], dict]:
    """Coleta pelo robô de destino (`coletar(orgao, meses)`) com `link=url` e devolve as linhas com a `empresa` do site.

    `antes`: o que explicar no começo da coluna `consulta` (por exemplo, por que o portal original não serviu)."""
    try:
        linhas, resumo = coletar({**orgao, "link": url}, meses)
    except SemConsulta as e:
        raise SemConsulta(f"{antes}{nome} ({url}): {e}") from None
    quero = DO_ORGAO[orgao["orgao"]]
    fora = sum(x.mandato not in quero for x in linhas)
    linhas = [dataclasses.replace(x, empresa=empresa) for x in linhas if x.mandato in quero]
    consulta = f"{antes}{nome} ({url}): {resumo.get('consulta', '')}"
    if fora:
        consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
    return linhas, {**resumo, "consulta": consulta, "cargos": "; ".join(sorted({x.cargo for x in linhas}))}


def tentar(orgao: dict, meses: int, alvos: Iterable[tuple[str, Callable, str]], empresa: str,
           motivos: list[str] | None = None) -> tuple[list[Linha], dict]:
    """`repassar` em cada (url, coletar, nome) até um dar certo; senão `SemConsulta` com todos os motivos."""
    motivos = list(motivos or [])
    vistos = set()
    for url, coletar, nome in alvos:
        if url in vistos:
            continue
        vistos.add(url)
        try:
            return repassar(orgao, meses, url, coletar, nome, empresa)
        except SemConsulta as e:
            motivos.append(str(e))
    raise SemConsulta("; ".join(motivos) or "nenhum link para a folha")
