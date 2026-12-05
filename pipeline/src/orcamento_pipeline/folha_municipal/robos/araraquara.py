"""Robô do "Gestão Transparente" da Prefeitura de Araraquara (SP): sistema3.araraquara.sp.gov.br:8080/dadosweb.

É um consultador genérico da SMARapd (dadosweb, servlet Java), diferente do PAI que o robô smarapd lê. O link do PNTP
(`loginWeb.jsp?execobj=XXPW20200`) abre sem login nem captcha (achado em 05/12/2026), com uma lista de consultas;
"Remuneraçao Mensal por Servidor" é a visão RHV12102. A página faz tudo por POSTs em `servlet/controle`, sempre com o
formulário inteiro (inputS1..15, inputI11..152, inputD.., inputF.., cb1..15) e o `obj` que vem na página:
1. `tag=cbSelView` com cbSelView=RHV12102 escolhe a visão; os filtros dela são mês (inputI11/inputI12, de/até),
   ano (inputI21/inputI22) e Nome_Funcionario (inputS3, "contém", sem diferença de maiúsculas);
2. `tag=ibPesquisar` faz a consulta e `cmd=getPage&parametros=grid` devolve a grade (20 linhas); a navegação
   (`cmd=navegacao&parametros=avancaPagina,grid`) devolve as linhas seguintes. `_gridAllRecords` diz o total.
A grade tem Nome_Funcionario, mes, ano, TIPOFOLHA, Vencimentos, Vantagem_Pessoal, Gratificacoes, Adiantamento_13,
Ferias, INSS, IRRF, Descontos_diversos, Valor_Bruto_Remuneracao e Valor_Liquido_Remuneracao. Não há cargo nem CPF.

Como não há cargo, o robô procura cada eleito de 2024 da prefeitura (prefeito e vice, pelo arquivo do TSE) pelo nome,
em todos os meses de uma vez, e guarda só as linhas com o nome idêntico (sem acento). Fica só a "Folha de Pagamento
Mensal". A vice aparece às vezes com duas linhas no mesmo mês (uma de R$ 15, de outro vínculo): fica a de maior bruto.
A Câmara tem outro portal (Betha), que não é este robô.
"""

from __future__ import annotations

import re
from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento, so_letras
from ._mensal import Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("araraquara",)
BASE = "https://sistema3.araraquara.sp.gov.br:8080/dadosweb"
ENTRADA = BASE + "/loginWeb.jsp?execobj=XXPW20200"
CONTROLE = BASE + "/servlet/controle"
VISAO = "RHV12102"
MENSAL = "FOLHA DE PAGAMENTO MENSAL"


def vazio() -> dict:
    f = {}
    for n in range(1, 16):
        f[f"inputS{n}"] = ""
        for k in "IDF":
            f[f"input{k}{n}1"] = f[f"input{k}{n}2"] = ""
        f[f"cb{n}"] = ""
    return f


def termo(nome: str) -> str:
    """O maior trecho seguido do nome só com letras sem acento (a busca é "contém" e o banco tem acentos)."""
    melhor, atual = "", []
    for p in nome.split():
        if re.fullmatch(r"[A-Za-z]+", p):
            atual.append(p)
            if len(" ".join(atual)) > len(melhor):
                melhor = " ".join(atual)
        else:
            atual = []
    return melhor or nome.split()[-1]


def grade(pagina: str) -> list[list[str]]:
    out = []
    for tr in re.findall(r"<tr tipo='tr'.*?</tr>", pagina, re.S):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) >= 15:
            out.append(c[1:])
    return out


def total(pagina: str) -> int:
    m = re.search(r'id="_gridAllRecords" value="(\d+)"', pagina)
    return int(m.group(1)) if m else 0


class Consulta:
    def __init__(self, s):
        self.s = s
        pagina = s.texto(ENTRADA)
        m = re.search(r"name='obj'[^>]*value='([^']*)'", pagina) or re.search(r"id='obj'[^>]*value='([^']*)'", pagina)
        if not m:
            raise SemConsulta("a página do Gestão Transparente de Araraquara não trouxe o identificador da consulta")
        self.base = vazio() | {"submitedType": "fastSubmit", "_context": "/dadosweb", "obj": m.group(1),
                               "dsc": "Gestão Transparente", "_tr53Tab": "tab1", "cbSelView": VISAO,
                               "_gridQueryRelacionada": "qyFiltro", "gridMarcados": ""}
        s.texto(CONTROLE, self.base | {"cmd": "", "parametros": "", "tag": "cbSelView"})

    def buscar(self, nome: str, ano_ini: int, ano_fim: int) -> list[list[str]]:
        f = self.base | {"inputS3": nome, "inputI11": "1", "inputI12": "12", "inputI21": str(ano_ini),
                         "inputI22": str(ano_fim)}
        self.s.texto(CONTROLE, f | {"cmd": "", "parametros": "", "tag": "ibPesquisar"})
        pagina = self.s.texto(CONTROLE, f | {"cmd": "getPage", "parametros": "grid", "tag": ""})
        n, linhas = total(pagina), grade(pagina)
        vistas = {tuple(x) for x in linhas}
        for _ in range(50):
            if len(linhas) >= n:
                break
            prox = grade(self.s.texto(CONTROLE, f | {"cmd": "navegacao", "parametros": "avancaPagina,grid",
                                                     "tag": "_navegBt4"}))
            novas = [x for x in prox if tuple(x) not in vistas]
            if not novas:
                break
            vistas |= {tuple(x) for x in novas}
            linhas += novas
        return linhas


def folhas(c: Consulta, eleitos: list[tuple[str, str]], ano_ini: int, ano_fim: int) -> dict:
    """{(ano, mês): [linhas]} dos eleitos, uma por pessoa e mês (a de maior bruto)."""
    por_mes: dict[tuple[int, int], dict[str, dict]] = {}
    for cargo, nome in eleitos:
        alvo = so_letras(nome)
        for x in c.buscar(termo(nome), ano_ini, ano_fim):
            if so_letras(x[0]) != alvo or sem_acento(x[3]).strip() != MENSAL:
                continue
            chave = (int(x[2]), int(x[1]))
            r = {"nome": x[0], "cargo": f"{cargo} (pelo nome, TSE 2024)", "bruto": num(x[12]), "liquido": num(x[13]),
                 "situacao": x[3]}
            atual = por_mes.setdefault(chave, {}).get(alvo)
            if atual is None or (r["bruto"] or 0) > (atual["bruto"] or 0):
                por_mes[chave][alvo] = r
    return {k: list(v.values()) for k, v in por_mes.items()}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o Gestão Transparente da Prefeitura de Araraquara não tem a folha da Câmara")
    eleitos = [(c, n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in ("PREFEITO", "VICE-PREFEITO")]
    if not eleitos:
        raise SemConsulta("a grade de remuneração não mostra o cargo (e não há a lista de eleitos do TSE)")
    hoje = hoje or date.today()
    s = s or Sessao()
    dados = folhas(Consulta(s), eleitos, hoje.year - 2, hoje.year)
    return percorrer(orgao, "araraquara", ENTRADA, meses, lambda a, m: dados.get((a, m), []), hoje=hoje)
