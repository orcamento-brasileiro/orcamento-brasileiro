"""Robô do "WebFolha Transparência" (sistema TFO, feito no Webrun/Softwell Maker): Prefeitura de Paragominas (PA).

O link da CR2 para a folha da prefeitura leva a `http://app.paragominas.pa.gov.br:8088/TFO001/open.do?sys=TFO`
(achado em 14/12/2026). Sem captcha nem login. A tela principal (form 500000735) embute o form 500000736, com as abas
"Informações Funcionais" (nome, cargo, secretaria) e "Remuneração" (vencimentos, gratificações, adicionais, abono,
13º, deduções legais e líquido; sem cargo). Como a página faz:

1. `open.do`, `form.jsp` e `openform.do` dos dois forms abrem a sessão (cookie JSESSIONID).
2. `POST executeRule.do` com a regra "WebFolha Transparencia Ao Entrar SRV" devolve uma lista; os itens 7 e 8 (contando de 1) são o
   mês e o ano que a tela abre (o último publicado).
3. `POST executeRule.do` com "Informacoes Funcionais Filtrar SRV" ou "Remuneracao Filtrar SRV" e os parâmetros
   P_0 mês, P_1 ano, P_2 nome, P_3 cargo (trecho), P_4 secretaria monta a grade no servidor;
   `GET navigate.do?...&componentID=<grade>` devolve as linhas (`data_<grade> = [...]`), como no robô `webrun`.

O robô pede o cargo "PREFEITO" (acha o prefeito e o "VICEPREFEITO") nas duas abas e junta pela matrícula.
Bruto = vencimentos + gratificações + adicionais + abono (o 13º fica de fora); o líquido é o da fonte, a não ser no
mês com 13º, em que o líquido da fonte inclui o 13º: aí fica vazio e a `situacao` diz "13º pago no mês".

Cuidado: quando a regra falha no servidor ("syntax error at or near AND", visto em 14/12/2026 depois de consultas
sem resultado), a consulta fica quebrada por alguns minutos para qualquer sessão. Por isso o robô só pede meses a
partir do último publicado, faz uma pausa e tenta de novo uma vez, e para na segunda falha com o que já tem.
A grade não tem CPF.
"""

from __future__ import annotations

import re
import time
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("webfolha",)
FORM_TELA, FORM_ABAS = "500000735", "500000736"
GRADE_FUNCIONAL, GRADE_REMUNERACAO = "1036700", "1036704"
REGRA_ENTRAR = "WebFolha Transparencia Ao Entrar SRV"
REGRA = {GRADE_FUNCIONAL: "Informacoes Funcionais Filtrar SRV", GRADE_REMUNERACAO: "Remuneracao Filtrar SRV"}
CARGO = "PREFEITO"   # o filtro é por trecho: acha "PREFEITO" e "VICEPREFEITO"
PAUSA_ERRO = 60      # segundos antes de tentar de novo quando a regra falha


class Falhou(ConnectionError):
    """A regra de consulta falhou no servidor do WebFolha."""


def base_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if "sys=TFO" not in u.query or not u.path.rstrip("/").rsplit("/", 1)[0]:
        raise SemConsulta(f"link fora do WebFolha (open.do?sys=TFO): {link}")
    return f"{u.scheme or 'http'}://{u.netloc}{u.path.rsplit('/', 1)[0]}"


def _js(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def ler_grade(texto: str, gid: str) -> list[dict]:
    """As linhas da grade, {título da coluna sem acento, em maiúsculas: valor}."""
    cols = re.search(r"cols_" + gid + r" = \[(.*?)\];", texto, re.S)
    dados = re.search(r"data_" + gid + r" = \[(.*?)\n\];", texto, re.S)
    if not cols or not dados:
        return []
    titulos = {}
    for nome, titulo in re.findall(r"'name':'(\w+)','title':'((?:[^'\\]|\\.)*)'", cols.group(1)):
        titulos[nome] = sem_acento(_js(titulo)).upper().strip()
    out = []
    for corpo in re.findall(r"\{(.*?),row:\d+\}", dados.group(1), re.S):
        campos = {}
        for k, texto_v, num_v in re.findall(r"'(\w+)':(?:'((?:[^'\\]|\\.)*)'|(-?[\d.]+))", corpo):
            campos[titulos.get(k, k)] = float(num_v) if num_v else _js(texto_v).strip()
        out.append(campos)
    return out


class WebFolha:
    def __init__(self, base: str, s: Sessao | None = None, pausa_erro: float = PAUSA_ERRO):
        self.base, self.s, self.pausa_erro = base, s, pausa_erro

    def _texto(self, caminho: str, form: dict | None = None) -> str:
        st, _, corpo = self.s.pedir(f"{self.base}/{caminho}", form)
        if st >= 400:
            raise ConnectionError(f"{self.base}/{caminho}: {st}")
        return corpo.decode("utf-8", "replace")  # o TFO responde em UTF-8 (o webrun da Bahia, em ISO-8859-1)

    def abrir(self):
        self.s = Sessao()
        q = "action=openform&mode=-1&goto=-1&filter=&scrolling=True"
        self._texto("open.do?sys=TFO")
        self._texto(f"form.jsp?sys=TFO&{q}&formID={FORM_TELA}&firstLoad=true")
        self._texto(f"openform.do?sys=TFO&{q}&formID={FORM_TELA}&firstLoad=true")
        pag = self._texto(f"openform.do?sys=TFO&{q}&formID={FORM_ABAS}")
        if f"d.c_{GRADE_REMUNERACAO} = new HTMLGrid" not in pag:
            raise SemConsulta("a tela do WebFolha não tem a aba de remuneração")

    def ultimo_mes(self) -> tuple[int, int]:
        if self.s is None:
            self.abrir()
        r = self._texto("executeRule.do", {"sys": "TFO", "formID": FORM_TELA, "ruleName": REGRA_ENTRAR,
                                           "pType": "2", "action": "executeRule"})
        m = re.search(r"_ruleReturn = \[(.*)\];", r, re.S)
        itens = re.findall(r"'(?:[^'\\]|\\.)*'|[^,\s][^,]*", m.group(1)) if m else []
        try:
            mes, ano = int(itens[6]), int(itens[7])  # a regra conta a lista a partir de 1
        except (IndexError, ValueError):
            raise ConnectionError(f"WebFolha: a regra de entrada não deu o mês ({r[:120]!r})") from None
        return ano, mes

    def grade(self, gid: str, ano: int, mes: int, cargo: str = CARGO) -> list[dict]:
        if self.s is None:
            self.abrir()
        form = {"sys": "TFO", "formID": FORM_ABAS, "ruleName": REGRA[gid], "pType": "2", "action": "executeRule",
                "P_0": str(mes), "P_1": str(ano), "P_2": "", "P_3": cargo, "P_4": ""}
        r = self._texto("executeRule.do", form)
        if "interactionError(" in r or "setTotalRows" not in r:
            erro = re.search(r"Exce\S* (?:Gerada:\\n)?[^:]*: ([^<\\]{0,120})", r)
            raise Falhou(f"a regra {REGRA[gid]!r} falhou no portal: {erro.group(1) if erro else r[:120]!r}")
        total = int(re.search(r"setTotalRows\((\d+)\)", r).group(1))
        if not total:
            return []
        q = urllib.parse.urlencode({"sys": "TFO", "formID": FORM_ABAS, "componentID": gid, "action": "navigate",
                                    "param": "first", "inner": "true", "gt": "0"})
        linhas = ler_grade(self._texto(f"navigate.do?{q}"), gid)
        if len(linhas) < total:
            raise ConnectionError(f"a grade veio com {len(linhas)} de {total} linhas (paginada)")
        return linhas

    def mes(self, ano: int, mes: int) -> list[dict]:
        """As linhas do mês ({nome, cargo, bruto, liquido, situacao}) de quem tem "PREFEITO" no cargo."""
        for tentativa in range(2):
            try:
                cargos = {str(x.get("MATRICULA")): x.get("CARGO / FUNCAO", "")
                          for x in self.grade(GRADE_FUNCIONAL, ano, mes)}
                rem = self.grade(GRADE_REMUNERACAO, ano, mes)
                break
            except Falhou:
                if tentativa:
                    raise
                time.sleep(self.pausa_erro)
                self.abrir()
        out = []
        for x in rem:
            treze = next((float(v or 0) for k, v in x.items() if k.startswith("13")), 0.0)
            partes = ("VENCIMENTOS", "GRAT. COMISSAO", "GRAT. FUNCAO", "GRAT. PESSOAL", "ADICIONAIS", "ABONO")
            bruto = round(sum(float(x.get(p) or 0) for p in partes), 2)
            out.append({"nome": x.get("NOME"), "cargo": cargos.get(str(x.get("MATRICULA")), ""), "bruto": bruto,
                        "liquido": None if treze else x.get("LIQUIDO"),
                        "situacao": "13º pago no mês" if treze else ""})
        return out


def coletar(orgao: dict, meses: int, wf: WebFolha | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o WebFolha de Paragominas é só da prefeitura")
    wf = wf or WebFolha(base_do_link(orgao["link"]))
    ultimo = wf.ultimo_mes()
    parou = []

    def buscar(ano: int, mes: int):
        if (ano, mes) > ultimo or parou:
            return []
        try:
            return wf.mes(ano, mes)
        except Falhou:
            parou.append((ano, mes))  # o portal quebrou: fica com os meses já lidos
            return []

    linhas, resumo = percorrer(orgao, "webfolha", orgao["link"], meses, buscar, hoje=hoje)
    if parou:
        resumo["consulta"] += f"; a consulta falhou no portal em {parou[0][1]:02d}/{parou[0][0]} e parou ali"
    return linhas, resumo
