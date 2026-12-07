"""Robô da Prefeitura de Camaçari (BA): a consulta "Remuneração dos Funcionários" no Webrun da própria Prefeitura.

O PNTP apontava o Município Online, que não tem a folha. O portal da transparência
(transparencia.camacari.ba.gov.br/am_rh_remuneracao.php) embute, numa moldura, o Webrun (Softwell Maker) em
`consulta.camacari.ba.gov.br/webrun/form.jsp?sys=PSP&dataConnection=Camacari&formID=464568161` — o mesmo formulário
do PTP da Sudoeste, mas no sistema PSP e sem `numerotc`. Sem captcha nem login (tudo em ISO-8859-1):
1. `form.jsp` e `openform.do` abrem a sessão e trazem a regra "Portal Remuneração Servidores - Consultar Servidores",
   os componentes que ela lê (Funcionário, Cargo, Unidade, Mês, Ano, Órgão...) e o código da grade.
2. `POST executeRule.do` com a regra, mês, ano e o nome do funcionário monta a consulta no servidor ("TOTAL DE
   REGISTROS: N").
3. `navigate.do?...&componentID=<grade>&param=first` devolve a grade em JavaScript: `cols_<id> = ['Matrícula',
   'Nome', ..., 'Descrição do Cargo', 'Vínculo', ..., 'Total de Proventos', 'Total de Descontos', 'Líquido', ...,
   'Ano', 'Mês']` e `data_<id> = [['...', ...], ...]`. Não há CPF.
O filtro de cargo é uma lista fechada com códigos; a folha do mês tem uns 7.500 nomes. Por isso o robô busca pelo nome
do prefeito e do vice eleitos em 2024 (TSE) e guarda só quem tem cargo de prefeito ou vice.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024
from ._mensal import percorrer
from .webrun import Sessao, componentes, regras

EMPRESAS = ("camacari",)
BASE = "https://consulta.camacari.ba.gov.br/webrun"
FORM = "464568161"
CONSULTA = (f"{BASE}/form.jsp?sys=PSP&dataConnection=Camacari&action=openform&formID={FORM}"
            "&align=0&mode=-1&goto=-1&filter=&scrolling=no")
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]
_STR = r"'((?:[^'\\]|\\.)*)'"


def _js(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def ler_grade(texto: str) -> list[dict]:
    """As linhas da grade (`data_<id> = [[...], ...]`), com o título da coluna (`cols_<id>`) como chave."""
    cols = re.search(r"cols_\d+ = \[(.*?)\];", texto, re.S)
    dados = re.search(r"data_\d+ = \[(.*?)\];\s*$", texto, re.S | re.M)
    if not cols or not dados:
        return []
    titulos = [_js(t) for t in re.findall(_STR, cols.group(1))]
    out = []
    for lin in re.findall(r"^\[(.*)\],?\s*$", dados.group(1), re.M):
        out.append(dict(zip(titulos, (_js(v).strip() for v in re.findall(_STR, lin)))))
    return out


class Portal:
    def __init__(self, s: Sessao | None = None):
        self.s = s or Sessao(tempo=60)
        q = CONSULTA.split("?", 1)[1]
        st, _ = self.s.pedir(CONSULTA)
        if st != 200:
            raise ConnectionError(f"{CONSULTA}: {st}")
        st, pag = self.s.pedir(f"{BASE}/openform.do?{q}")
        if st != 200:
            raise ConnectionError(f"openform.do: {st}")
        comp = componentes(pag)
        rot = {}
        for cid, c in comp.items():
            rot.setdefault(c["rotulo"].upper().rstrip(" *"), cid)
        self.c_mes, self.c_ano, self.c_nome = rot.get("MÊS"), rot.get("ANO"), rot.get("FUNCIONÁRIO")
        g = re.search(r"new HTMLGrid\('PSP', \d+, (\d+),", pag)
        consulta = [(n, ids) for n, ids in regras(pag) if self.c_mes in ids and self.c_ano in ids]
        if not (self.c_mes and self.c_ano and self.c_nome and g and consulta):
            raise SemConsulta("a tela de remuneração do Webrun de Camaçari mudou: sem mês, ano, nome, grade ou regra")
        self.grade = g.group(1)
        self.regra, self.params = consulta[0]

    def buscar(self, ano: int, mes: int, nome: str) -> list[dict]:
        valores = {self.c_mes: str(mes), self.c_ano: str(ano), self.c_nome: nome}
        form = {"iframeId": f"RULE{ano}{mes:02d}", "sys": "PSP", "formID": FORM, "action": "executeRule",
                "ruleName": self.regra} | {f"P_{i}": valores.get(c, "") for i, c in enumerate(self.params)}
        st, r = self.s.pedir(f"{BASE}/executeRule.do", form)
        if st != 200:
            raise ConnectionError(f"executeRule.do: {st}")
        if "interactionError(" in r:
            raise ConnectionError("a regra de consulta falhou no portal")
        total = re.search(r"TOTAL DE REGISTROS: (\d+)", r)
        if total and total.group(1) == "0":
            return []
        q = urllib.parse.urlencode({"sys": "PSP", "formID": FORM, "componentID": self.grade, "action": "navigate",
                                    "param": "first", "inner": "true", "gt": "0"})
        st, g = self.s.pedir(f"{BASE}/navigate.do?{q}")
        if st != 200:
            raise ConnectionError(f"navigate.do: {st}")
        # a grade fica na sessão: só valem as linhas do mês pedido
        return [x for x in ler_grade(g) if x.get("Ano", str(ano)) == str(ano) and x.get("Mês", MESES[mes - 1]) ==
                MESES[mes - 1]]


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o Webrun da Prefeitura de Camaçari não tem a folha da Câmara")
    nomes = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if "PREFEITO" in c]
    if not nomes:
        raise SemConsulta("sem o prefeito e o vice eleitos em 2024 (arquivo do TSE) para buscar pelo nome")
    p = p or Portal()

    def buscar(ano: int, mes: int) -> list[dict]:
        regs = []
        for n in nomes:
            for x in p.buscar(ano, mes, n):
                regs.append({"nome": x.get("Nome"), "cargo": x.get("Descrição do Cargo"),
                             "bruto": x.get("Total de Proventos"), "liquido": x.get("Líquido"),
                             "situacao": x.get("Vínculo", "")})
        return regs

    return percorrer(orgao, "camacari", CONSULTA, meses, buscar, hoje)
