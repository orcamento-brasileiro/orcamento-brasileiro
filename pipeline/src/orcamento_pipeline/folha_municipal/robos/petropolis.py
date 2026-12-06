"""Robô do portal próprio da Prefeitura de Petrópolis (RJ): www.petropolis.rj.gov.br/sad/contracheque/servidores/.

O link do PNTP (`/transparencia/consulta.php?tipo=servidores`, Portal Fácil) dá 404. A página "Servidores" do portal
da transparência leva a uma consulta da Secretaria de Administração, sem captcha nem login:
- `listagem?funcao=PREFEITO` (GET) lista as matrículas com aquela função: matrícula, nome, cargo, lotação, regime,
  admissão, ativo e o salário bruto do último mês. As funções estão no `<select name="funcao">` da mesma página.
- `listar-por-matricula/<matrícula>` (o que o navegador abre num modal ao clicar na linha) traz os "vencimentos
  exercícios": uma tabela por ano com mês, função e valor bruto, desde 2024.
O portal só mostra o bruto; não há líquido. Só as funções de prefeito e vice são pedidas.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from collections import defaultdict

from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("petropolis",)
BASE = "https://www.petropolis.rj.gov.br/sad/contracheque/servidores/"
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
                                       "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _sem_acento(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


def funcoes(pagina: str) -> list[str]:
    """As funções de prefeito e vice do `<select name="funcao">`."""
    m = re.search(r'<select name="funcao".*?</select>', pagina, re.S)
    ops = re.findall(r'<option value="([^"]*)"', m.group(0)) if m else []
    return [html.unescape(o) for o in ops if o and mandato(html.unescape(o)) in ("prefeito", "vice-prefeito")]


def matriculas(pagina: str) -> list[tuple[str, str, str]]:
    """[(matrícula, nome, cargo)] da tabela da listagem."""
    out = []
    for m in re.finditer(r'<tr data-matricula="(\d+)">(.*?)</tr>', pagina, re.S):
        tds = [_limpo(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", m.group(2), re.S)]
        if len(tds) >= 3:
            out.append((m.group(1), tds[1], tds[2]))
    return out


def historico(pagina: str) -> list[tuple[int, int, str, float | None]]:
    """[(ano, mês, função, bruto)] dos "vencimentos exercícios" de uma matrícula."""
    out = []
    # cada ano é um bloco que começa pelo número do ano e tem linhas "Mês | Função | Valor bruto"
    partes = re.split(r">\s*(20\d\d)\s*<", pagina)
    for i in range(1, len(partes) - 1, 2):
        ano = int(partes[i])
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", partes[i + 1], re.S):
            tds = [_limpo(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(tds) >= 3 and _sem_acento(tds[0]) in MESES:
                out.append((ano, MESES[_sem_acento(tds[0])], tds[1], num(tds[2])))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Petrópolis não tem a folha da Câmara")
    s = s or Sessao(tempo=60)
    lista = s.texto(BASE + "listagem")
    fs = funcoes(lista)
    if not fs:
        raise SemConsulta("a lista de funções do portal não tem prefeito nem vice-prefeito")
    por_mes: dict[tuple[int, int], list[dict]] = defaultdict(list)
    vistas = set()
    for f in fs:
        pag = s.texto(BASE + "listagem?" + urllib.parse.urlencode({"nome": "", "funcao": f}))
        for mat, nome, _cargo in matriculas(pag):
            if mat in vistas:
                continue
            vistas.add(mat)
            for ano, mes, funcao, bruto in historico(s.texto(BASE + f"listar-por-matricula/{mat}")):
                por_mes[(ano, mes)].append({"nome": nome, "cargo": funcao, "bruto": bruto, "liquido": None})
    return percorrer(orgao, "petropolis", BASE + "listagem", meses, lambda a, m: por_mes.get((a, m)), hoje)
