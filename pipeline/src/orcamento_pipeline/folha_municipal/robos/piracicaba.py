"""Robô do portal próprio da Prefeitura de Piracicaba (SP): transparencia.piracicaba.sp.gov.br.

O portal (WordPress) tem um relatório só dos agentes políticos, sem captcha nem login (achado em 05/12/2026):
`GET /relatorio/folha-salarial-de-agente-politico/?filtered=1&ano_exercicio=AAAA&mes_extenso=Outubro`. A tabela é
preenchida no navegador (dynatable) a partir de um JSON que já vem na página, em `<div id="records">`: uma lista com
mes_ordinal, ano_exercicio, nome_funcionario, cargo_funcionario ("PREFEITO MUNICIPAL", "VICE - PREFEITO MUNICIPAL",
secretários), salario_bruto, descontos e salario_liquido. O número funcional vem na lista e não é guardado.

A Câmara tem portal próprio (transparencia.camarapiracicaba.sp.gov.br), que estava fora do ar (523) em 05/12/2026:
não está neste robô.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("piracicaba",)
URL = "https://transparencia.piracicaba.sp.gov.br/relatorio/folha-salarial-de-agente-politico/"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    m = re.search(r'<div id="records"[^>]*>\s*(\[.*?\])\s*</div>', pagina, re.S)
    if not m:
        return []
    out = []
    for x in json.loads(html.unescape(m.group(1)) if "&quot;" in m.group(1) else m.group(1)):
        if str(x.get("ano_exercicio")) != str(ano) or str(x.get("mes_ordinal")).lstrip("0") != str(mes):
            continue
        out.append({"nome": x.get("nome_funcionario"), "cargo": x.get("cargo_funcionario"),
                    "bruto": x.get("salario_bruto"), "liquido": x.get("salario_liquido")})
    return out


def folha(s, ano: int, mes: int) -> list[dict]:
    q = urllib.parse.urlencode({"filtered": 1, "ano_exercicio": ano, "cargo_funcionario": "", "funcao_funcionario": "",
                                "mes_extenso": MESES[mes - 1], "nome_funcionario": ""})
    return ler(s.texto(f"{URL}?{q}"), ano, mes)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o relatório de agentes políticos da Prefeitura de Piracicaba não tem a Câmara")
    s = s or Sessao()
    return percorrer(orgao, "piracicaba", URL, meses, lambda a, m: folha(s, a, m), hoje=hoje)
