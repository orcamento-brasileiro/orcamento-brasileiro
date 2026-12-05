"""Robô do "Transparência RH" da Prefeitura de Parauapebas (PA): transparenciarh.parauapebas.pa.gov.br.

É um site Next.js (versão 2.0.1, sem marca de fornecedor), sem captcha nem login. A tela "Remuneração"
(`/remuneracao?competencia=MM/AAAA&cargo=<cargo>`) é montada no navegador a partir do payload RSC do Next, que vem
com o cabeçalho `RSC: 1` (o HTML da primeira carga ignora os filtros). O payload traz:
- a lista de competências ("11/2026", "13/2025" = 13º...) e a lista de cargos do filtro;
- a tabela do mês em `{"content": [...]}`: matrícula, nome, vencimento, verbas, descontos, total bruto, total de
  descontos e total líquido. A tabela não tem a coluna do cargo: o robô pede um cargo de cada vez.
O robô pede, mês a mês, só os cargos de mandato da lista (PREFEITO e VICE PREFEITO na prefeitura). O 13º fica de fora.
O mesmo endereço não tem a Câmara (que tem portal próprio).
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("parauapebasrh",)
EMPRESA = "parauapebasrh"


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"https://{u.netloc}"


def conteudo(rsc: str) -> list[dict]:
    """As linhas da tabela no payload RSC (`{"content":[...]}` da tabela de remuneração)."""
    for m in re.finditer(r'\{"content":(\[.*?\])\}', rsc):
        try:
            v = json.loads(m.group(1))
        except ValueError:
            continue
        if not v or (isinstance(v[0], dict) and "totalRemuneracaoBruta" in v[0]):
            return v
    return []


def cargos(rsc: str) -> list[str]:
    """A lista de cargos do filtro: o vetor de textos do payload em que estão os cargos de mandato."""
    melhor: list[str] = []
    for m in re.finditer(r'\[(?:"[^"\[\]]*",)+"[^"\[\]]*"\]', rsc):
        try:
            v = json.loads(m.group(0))
        except ValueError:
            continue
        if any(mandato(x) for x in v) and len(v) > len(melhor):
            melhor = v
    return melhor


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o Transparência RH de Parauapebas é só da prefeitura")
    b = base(orgao["link"])
    s = s or Sessao(cabecalhos={"RSC": "1"})

    def rsc(**q) -> str:
        return s.texto(f"{b}/remuneracao?{urllib.parse.urlencode(q)}&_rsc=")

    quero = DO_ORGAO[orgao["orgao"]]
    lista = [c for c in cargos(rsc()) if mandato(c) in quero]
    if not lista:
        raise SemConsulta(f"{b}/remuneracao: a lista de cargos não tem prefeito nem vice")

    def buscar(ano: int, mes: int) -> list[dict]:
        out = []
        for c in lista:
            for x in conteudo(rsc(competencia=f"{mes:02d}/{ano}", cargo=c)):
                if x.get("competencia") != f"{mes:02d}/{ano}":
                    continue
                out.append({"nome": x.get("nome"), "cargo": c, "bruto": x.get("totalRemuneracaoBruta"),
                            "liquido": x.get("totalRemuneracaoLiquida")})
        return out

    return percorrer(orgao, EMPRESA, f"{b}/remuneracao", meses, buscar)
