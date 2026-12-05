"""Robô do portal próprio da Prefeitura de Imperatriz (MA): sti.imperatriz.ma.gov.br/remuneracao/.

A página "Relação de Servidores" é HTML feito no servidor, sem captcha nem login: `?q=<nome>&mes_ano=<MMAAAA>` traz
os servidores daquele mês cujo nome tem o trecho `q`, 20 por página, cada um num cartão com matrícula e CPF
mascarados, NOME, CARGO, local de trabalho, situação, carga horária, admissão, exoneração, Bruto, Desconto e
Líquido. A lista `mes_ano` da página dá os meses publicados ("102026"; "todos" mostra um cartão por servidor,
sem o mês). A busca `q` é só pelo nome (procurar "PREFEITO" não acha nada), e a exportação em CSV não respeita o
mês (traz o último registro de cada servidor).
Por isso o robô procura, mês a mês, o nome de cada prefeito e vice eleito em 2024 (comum.eleitos_2024, arquivo do
TSE) e fica com os cartões cujo cargo é de mandato (comum.mandato): o prefeito também aparece como professor
licenciado ("LICENCA PARA CARGO ELETIVO"), linha que fica de fora. O CPF mascarado do cartão nunca é lido.
A Câmara de Imperatriz não está neste portal (usa o da Fênix).
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024
from ._mensal import Sessao, percorrer

EMPRESAS = ("imperatriz",)
BASE = "https://sti.imperatriz.ma.gov.br/remuneracao/"


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def meses_publicados(pagina: str) -> set[tuple[int, int]]:
    m = re.search(r'<select[^>]*name="mes_ano"[^>]*>(.*?)</select>', pagina, re.S)
    return {(int(v[2:]), int(v[:2])) for v in re.findall(r'value="(\d{6})"', m.group(1) if m else "")}


def ler(pagina: str) -> list[dict]:
    out = []
    for art in re.findall(r"<article[^>]*payroll-public-item[^>]*>(.*?)</article>", pagina, re.S):
        nome = re.search(r'payroll-public-item__name">(.*?)</span>', art, re.S)
        cargo = re.search(r'payroll-public-item__role">(.*?)</div>', art, re.S)
        sit = re.search(r'payroll-public-status">(.*?)</span>', art, re.S)
        valores = {_txt(r): _txt(v) for r, v in re.findall(
            r'payroll-public-money__label">(.*?)</span>\s*<div class="payroll-public-money__value">(.*?)</div>',
            art, re.S)}
        if not nome or not cargo:
            continue
        out.append({"nome": re.sub(r"^NOME:\s*", "", _txt(nome.group(1))),
                    "cargo": re.sub(r"^CARGO:\s*", "", _txt(cargo.group(1))),
                    "bruto": valores.get("Bruto"), "liquido": valores.get("Líquido"),
                    "situacao": _txt(sit.group(1)) if sit else ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None,
            eleitos: list[tuple[str, str]] | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Imperatriz não tem a folha da Câmara")
    eleitos = eleitos if eleitos is not None else eleitos_2024(orgao["uf"], orgao["municipio"])
    nomes = sorted({n for c, n in eleitos if c in ("PREFEITO", "VICE-PREFEITO")})
    if not nomes:
        raise SemConsulta("a busca do portal é só por nome, e não há a lista de eleitos do TSE")
    s = s or Sessao()
    publicados = meses_publicados(s.texto(BASE + "?q=&mes_ano=todos"))

    def buscar(ano: int, mes: int) -> list[dict]:
        if (ano, mes) not in publicados:
            return []
        out = []
        for n in nomes:
            out += ler(s.texto(BASE + "?" + urllib.parse.urlencode({"q": n, "mes_ano": f"{mes:02d}{ano}"})))
        return out

    return percorrer(orgao, "imperatriz", BASE + " (busca pelo nome dos eleitos de 2024)", meses, buscar, hoje=hoje)
