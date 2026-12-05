"""Robô do portal portaltransp.com.br, achado em 05/12/2026 na Prefeitura (`data=pjtb`) e na Câmara (`data=cjtb`) de
Juatuba (MG).

Sem captcha nem login:
1. `GET /remuneracao/servidores/?data=<órgão>&valuable=AAAA&referencia=MM/AAAA&cargo=PREFEITO&pagina=1&ordenado=1`
   lista as pessoas do cargo (busca por trecho): matrícula, nome, cargo ("0087 – PREFEITO MUNICIPAL"), uma coluna de
   CPF (o robô não lê), lotação, admissão; sem valor. O robô acha o mês mais recente com a lista.
2. `GET /remuneracao/servidores-detalhes/?exercicio=AAAA&matricula=<mat>&data=<órgão>&servidor=<nome>` (o link da
   lista, com os espaços do cadastro) traz cada mês, do mais recente para trás (desde janeiro do ano anterior): na
   Prefeitura só o líquido; na Câmara também proventos (o bruto) e descontos.
Quem saiu do cargo antes do mês mais recente não aparece na lista e fica de fora.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from collections import defaultdict
from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, antes, percorrer
from ._tabela import linhas, texto

EMPRESAS = ("outra:portaltransp.com.br",)
RAIZ = "https://portaltransp.com.br/remuneracao/"
BUSCA = {"prefeitura": "PREFEITO", "camara": "VEREADOR"}
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
                                     "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}


def codigo(link: str) -> str:
    m = re.search(r"[?&]data=([a-z0-9]+)", link or "")
    if not m:
        raise SemConsulta(f"o link não diz o órgão (data=): {link}")
    return m.group(1)


def cargo_limpo(c: str) -> str:
    return re.sub(r"^\d+\s*[–-]\s*", "", c or "").strip()


def pessoas(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        link = re.search(r'href="([^"]*servidores-detalhes[^"]*)"', tr)
        if len(c) >= 3 and re.match(r"^\d+$", c[0]):
            out.append({"matricula": c[0], "nome": c[1], "cargo": cargo_limpo(c[2]),
                        "detalhe": html.unescape(link.group(1)) if link else None})
    return out


def historico(pagina: str) -> list[tuple[int, int, str, str | None, str]]:
    """[(ano, mês, cargo, bruto, líquido)] da página de detalhes. Na Prefeitura as colunas são cargo, lotação,
    líquido e referência; na Câmara, cargo, lotação, proventos, descontos, líquido e referência."""
    out = []
    for c in linhas(pagina, so_corpo=False):
        if len(c) >= 4:
            m = re.fullmatch(r"(\w+)/(\d{4})", sem_acento(c[-1]))
            if m and m.group(1) in MESES:
                bruto = c[2] if len(c) >= 6 else None
                out.append((int(m.group(2)), MESES[m.group(1)], cargo_limpo(c[0]), bruto, c[-2]))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    dado = codigo(orgao["link"])
    s = s or Sessao()
    hoje = hoje or date.today()
    ano, mes, lista = hoje.year, hoje.month, []
    for _ in range(6):   # o mês mais recente com a lista do cargo
        q = {"data": dado, "valuable": ano, "referencia": f"{mes:02d}/{ano}", "cargo": BUSCA[orgao["orgao"]],
             "pagina": 1, "ordenado": 1}
        lista = [p for p in pessoas(s.texto(RAIZ + "servidores/?" + urllib.parse.urlencode(q)))
                 if mandato(p["cargo"]) in DO_ORGAO[orgao["orgao"]]]
        if lista:
            break
        ano, mes = antes(ano, mes)
    if not lista:
        raise SemConsulta(f"nenhum {BUSCA[orgao['orgao']].lower()} na lista dos últimos 6 meses ({dado})")
    por_mes = defaultdict(list)
    for p in lista:   # a página de um exercício já traz também os meses do ano anterior
        # o link da lista leva a matrícula e o nome com os espaços do cadastro; na Câmara, sem eles a página vem vazia
        url = (p["detalhe"].replace(" ", "+") if p["detalhe"] else RAIZ + "servidores-detalhes/?" + urllib.parse.urlencode(
            {"exercicio": ano, "matricula": p["matricula"], "data": dado, "servidor": p["nome"]}))
        vistos = set()
        for a, m, cargo, bruto, liquido in historico(s.texto(url)):
            if (a, m) not in vistos:
                vistos.add((a, m))
                por_mes[(a, m)].append({"nome": p["nome"], "cargo": cargo or p["cargo"], "bruto": bruto,
                                        "liquido": liquido})
    return percorrer(orgao, "outra:portaltransp.com.br", RAIZ + f"servidores/?data={dado}", meses,
                     lambda a, m: por_mes.get((a, m)), hoje=hoje)
