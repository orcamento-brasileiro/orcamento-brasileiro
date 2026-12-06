"""Robô do portal com `/transparencia/_view/_demostrativos/list_folha_pagamento.php` (Prefeitura de Roteiro, AL). A
empresa não se identifica no site.

Sem captcha nem login. A página não mostra a lista inteira ("por questões de privacidade e segurança"): o formulário
(POST `nome`, `cpf`, `mes`, `ano`, `pesq=pesq`) pede o nome ou o CPF de quem se procura. O robô procura pelo nome
dos eleitos de 2024 do município (`comum.eleitos_2024`, arquivo do TSE: prefeito e vice na Prefeitura, vereadores na
Câmara), um pedido por nome e ano, sem acento. A resposta traz uma linha por mês, com Mês/Ano ("10/2026"),
Matrícula, Nome, CPF (mascarado; o robô não lê), Cargo, Secretaria ("ELETIVOS"), Salário, Proventos, Descontos e
Líquido. O bruto é "Proventos"; o líquido é "Líquido". A busca é por trecho do nome: o robô fica só com a linha cujo
nome é o do eleito e cujo cargo é de mandato (filtro de `comum.mandato`).
"""

from __future__ import annotations

import html as html_mod
import re
import unicodedata
import urllib.parse

from ..comum import SemConsulta, eleitos_2024
from ._mensal import Sessao, percorrer

EMPRESAS = ("folhapornome",)
EMPRESA = "folhapornome"
CAMINHO = "/transparencia/_view/_demostrativos/list_folha_pagamento.php"
DO_ORGAO = {"prefeitura": ("PREFEITO", "VICE-PREFEITO"), "camara": ("VEREADOR",)}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip().upper()


def endereco(link: str) -> str:
    p = urllib.parse.urlsplit(link or "")
    if not p.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{p.scheme or 'https'}://{p.netloc}{CAMINHO}"


def linhas_da_busca(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", pagina or "", re.S | re.I):
        tds = [_texto(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        m = re.fullmatch(r"(\d{2})/(\d{4})", tds[0]) if len(tds) >= 10 else None
        if not m:
            continue
        # colunas: Mês/Ano, Matrícula, Nome, CPF (não lido), Cargo, Secretaria, Salário, Proventos, Descontos, Líquido
        out.append({"ano": int(m.group(2)), "mes": int(m.group(1)), "nome": tds[2], "cargo": tds[4],
                    "situacao": tds[5], "bruto": tds[7], "liquido": tds[9]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    url = endereco(orgao.get("link"))
    nomes = sorted({sem_acento(n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
                    if c in DO_ORGAO[orgao["orgao"]]})
    if not nomes:
        raise SemConsulta("a página só busca por nome ou CPF e não há eleitos de 2024 do município para procurar")
    por_ano: dict[int, list[dict]] = {}

    def do_ano(ano: int) -> list[dict]:
        if ano not in por_ano:
            regs = []
            for n in nomes:
                pagina = s.texto(url, {"nome": n, "cpf": "", "mes": "", "ano": str(ano), "pesq": "pesq"})
                regs += [r for r in linhas_da_busca(pagina) if sem_acento(r["nome"]) == n]
            por_ano[ano] = regs
        return por_ano[ano]

    def buscar(ano: int, mes: int):
        return [r for r in do_ano(ano) if (r["ano"], r["mes"]) == (ano, mes)]

    return percorrer(orgao, EMPRESA, url, meses, buscar)
