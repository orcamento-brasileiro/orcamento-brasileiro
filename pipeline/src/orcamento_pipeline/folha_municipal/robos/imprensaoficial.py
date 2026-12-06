"""Robô da Imprensa Oficial Municipal (imprensaoficialmunicipal.com.br): portais da transparência de prefeituras e
Câmaras de São Paulo.

A empresa faz o diário oficial e a página de entrada do portal. A consulta de servidores é a do SCPI da Fiorilli
(ASP.NET, `.../transparencia/Servidores.aspx`), que já tem robô, e este robô passa a coleta a ele:
- Santo Expedito: o próprio link do PNTP já é o SCPI (`ProcessaDados('LnkServidores')`, `Servidores.ASPX`);
- Icém: a página de entrada é própria (`/pessoal` → `/pagina/servidores`), e a de servidores abre o SCPI num iframe
  em outra porta (`https://transparencia.icem.sp.gov.br:5655/transparencia/?AcessoIndividual=LnkServidores`);
- Getulina (Câmara): o link é o SCPI numa porta própria (5656), que não responde a quem está fora da rede do órgão
  (o pedido expira): fica `erro`.

O robô procura o SCPI no link e, se não achar, nas páginas de pessoal/servidores do mesmo site (até duas voltas),
seguindo links e iframes.
"""

from __future__ import annotations

import html
import re
from urllib.parse import urljoin, urlsplit

from ..comum import SemConsulta
from . import fiorilli
from ._repasse import repassar

EMPRESAS = ("outra:imprensaoficialmunicipal.com.br",)
EMPRESA = "imprensaoficial"
_SCPI = re.compile(r"LnkServidores|Servidores\.aspx", re.I)
_PESSOAL = re.compile(r"pessoal|servidor", re.I)


def scpi(url: str, pagina: str) -> str | None:
    """O endereço do SCPI da Fiorilli, se a página for ele ou o abrir (link ou iframe)."""
    for alvo in re.findall(r'(?:src|href)="([^"]*AcessoIndividual=LnkServidores[^"]*)"', pagina, re.I):
        return urljoin(url, html.unescape(alvo))
    if re.search(r"ProcessaDados\(\s*(?:'|&#39;)LnkServidores", pagina) or re.search(r'id="gridPessoal"', pagina):
        return url
    return None


def achar(link: str, sessao: fiorilli.Sessao, voltas: int = 2) -> str | None:
    vistos, fila = set(), [link]
    for _ in range(voltas + 1):
        proxima = []
        for url in fila:
            if url in vistos:
                continue
            vistos.add(url)
            try:
                st, p = sessao.pedir(url, tentativas=1, tempo=40)
            except ConnectionError:
                continue
            if st >= 400:
                continue
            achado = scpi(sessao.url_final or url, p)
            if achado:
                return achado
            host = urlsplit(url).netloc
            for h in re.findall(r'(?:href|src)="([^"#]+)"', p):
                alvo = urljoin(url, html.unescape(h))
                if urlsplit(alvo).netloc == host and _PESSOAL.search(urlsplit(alvo).path):
                    proxima.append(alvo)
        fila = proxima
    return None


def coletar(orgao: dict, meses: int, sessao: fiorilli.Sessao | None = None) -> tuple[list, dict]:
    link = (orgao.get("link") or "").strip()
    if not link:
        raise SemConsulta("órgão sem link")
    sessao = sessao or fiorilli.Sessao()
    alvo = achar(link, sessao)
    if not alvo:
        st = None
        try:
            st, _ = sessao.pedir(link, tentativas=1, tempo=40)
        except ConnectionError as e:
            raise ConnectionError(f"o portal não responde ({link}): {e}") from None
        raise SemConsulta(f"o portal ({link}, {st}) não leva à consulta de servidores do SCPI da Fiorilli")
    return repassar(orgao, meses, alvo, fiorilli.coletar, "SCPI da Fiorilli", EMPRESA)
