"""Robô do "Portal Transparência" com a lista de servidores por vínculo e uma página por pessoa
(`/PortalTransparencia/Servidores?vinculo=eletivo` e `/PortalTransparencia/Servidores/Detalhe/<id>`), achado em
06/12/2026 na Câmara de Vale do Anari (RO), no lote G2.

Sem captcha nem login. A lista dos eletivos traz nome, função/cargo ("VEREADOR", "PRESIDENTE", "1º SECRETÁRIO"...),
vínculo, admissão, exoneração, situação e o link da pessoa (id de 24 dígitos hexadecimais); páginas com `&page=N`.
A página da pessoa tem a tabela "Dados Financeiros" com Competência (MM/AAAA), Vencimentos, Descontos e Líquido de
todos os meses. Vencimentos é o bruto.

No lote G2 este robô se chamava `servidoresdetalhe`; ao juntar os ramos (06/12/2026) virou `servidoresvinculo`, porque o
lote F tinha outro robô com o mesmo nome (Jacaré dos Homens, AL). A empresa no orgaos.csv continua `servidores-detalhe`.

O endereço é por pessoa, não por mês: o robô lê todos os eleitos uma vez e monta os meses. Na Câmara, função da Mesa
sem "VEREADOR" vira "VEREADOR (<função>)".
"""

from __future__ import annotations

import html
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("servidores-detalhe",)
LISTA = "/PortalTransparencia/Servidores?vinculo=eletivo"
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
_PESSOA = re.compile(r'href="(/PortalTransparencia/Servidores/Detalhe/[0-9a-fA-F]+)"')
_COMP = re.compile(r"^(\d{2})/(\d{4})$")
PAGINAS = 20


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def _celulas(tr: str) -> list[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in _TD.findall(tr)]


def eleitos(texto: str) -> list[tuple[str, str, str]]:
    """[(nome, cargo, caminho da página)] dos que têm vínculo eletivo."""
    out = []
    for tr in _TR.findall(texto):
        c, p = _celulas(tr), _PESSOA.search(tr)
        if p and len(c) >= 3 and "ELETIV" in c[2].upper():
            out.append((c[0], c[1], p.group(1)))
    return out


def meses_da_pessoa(texto: str) -> dict[tuple[int, int], tuple[str, str]]:
    """(ano, mês) -> (vencimentos, líquido), da tabela de dados financeiros."""
    out = {}
    for tr in _TR.findall(texto):
        c = _celulas(tr)
        m = _COMP.match(c[0]) if len(c) >= 4 else None
        if m:
            out[(int(m.group(2)), int(m.group(1)))] = (c[1], c[3])
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    b = base(orgao.get("link") or "")
    pessoas, vistos = [], set()
    for pagina in range(1, PAGINAS + 1):
        url = b + LISTA + (f"&page={pagina}" if pagina > 1 else "")
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        novos = [p for p in eleitos(corpo.decode("utf-8", "replace")) if p[2] not in vistos]
        if not novos:
            break
        pessoas += novos
        vistos |= {p[2] for p in novos}
    if not pessoas:
        raise SemConsulta(f"a lista de servidores com vínculo eletivo está vazia ({b}{LISTA})")
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for nome, cargo, caminho in pessoas:
        st, _, corpo = s.pedir(b + caminho)
        if st >= 400:
            raise ConnectionError(f"{b}{caminho}: {st}")
        if orgao.get("orgao") == "camara" and not mandato(cargo):
            cargo = f"VEREADOR ({cargo})"
        for chave, (bruto, liq) in meses_da_pessoa(corpo.decode("utf-8", "replace")).items():
            por_mes.setdefault(chave, []).append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liq})

    return percorrer(orgao, "servidores-detalhe", b + LISTA, meses, lambda ano, mes: por_mes.get((ano, mes), []))
