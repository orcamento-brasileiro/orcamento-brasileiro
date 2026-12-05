"""Robô do portal da Prefeitura de Rio Branco (AC): transparencia.riobranco.ac.gov.br/portal-transparencia/servidor/.

O endereço guardado (transparencia.riobranco.ac.gov.br/servidor/) não abre mais; a consulta de servidores está em
/portal-transparencia/servidor/, sem captcha nem login (achado em 05/12/2026). É uma página JSF/PrimeFaces:
1. `GET` abre a sessão e traz o formulário "Formulario" com o `javax.faces.ViewState`, a lista de anos (cada ano tem
   um id interno), a de meses, o tipo de folha e a caixa de cargo (autocomplete).
2. Um `POST` ajax na caixa de cargo com `..._query=PREFEITO` devolve os cargos que casam ("1 - PREFEITO",
   "650 - VICE PREFEITO", ...), cada um com um id.
3. Para cada cargo de prefeito ou vice, ano e mês, um `POST` ajax de "itemSelect" com o formulário inteiro devolve a
   tabela do mês: servidor ("matrícula/dígito-NOME"), tipo de folha, admissão, cargo, vínculo, CH, vencimento base,
   outras verbas, salário bruto, descontos e salário líquido. O robô fica só com a folha "Normal".
A Câmara de Rio Branco não está neste portal.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta, mandato
from . import _tabela
from ._mensal import Sessao, percorrer

EMPRESAS = ("riobranco",)
URL = "https://transparencia.riobranco.ac.gov.br/portal-transparencia/servidor/"
CARGO = "Formulario:accargo:accargo"
AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}


def selects(pagina: str) -> dict[str, list[tuple[str, str]]]:
    """{nome do select: [(valor, rótulo)]} do formulário."""
    out = {}
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', pagina, re.S):
        out[m.group(1)] = [(v, _tabela.texto(t)) for v, t in
                           re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(2))]
    return out


class Formulario:
    """Os campos do formulário, achados pelo conteúdo (os ids "j_idtNN" mudam quando o portal é atualizado)."""

    def __init__(self, pagina: str):
        vs = re.search(r'name="javax.faces.ViewState"[^>]*value="([^"]+)"', pagina)
        form = re.search(r'<form id="Formulario".*?</form>', pagina, re.S)
        if not vs or not form:
            raise SemConsulta(f"sem o formulário de servidores em {URL}")
        self.viewstate = vs.group(1)
        self.base = {"Formulario": "Formulario"}
        self.anos: dict[int, str] = {}
        self.campo_ano = self.campo_mes = None
        for nome, opcoes in selects(form.group(0)).items():
            rotulos = [r for _, r in opcoes]
            if opcoes and all(re.fullmatch(r"\d{4}", r) for r in rotulos):
                self.campo_ano = nome
                for v, r in opcoes:
                    self.anos[int(r)] = v           # ano repetido: fica o último id
            elif "Janeiro" in rotulos:
                self.campo_mes = nome
            else:
                vals = [v for v, _ in opcoes]
                self.base[nome] = "TODOS" if "TODOS" in vals else (vals[0] if vals else "")
        for m in re.finditer(r'<input[^>]*type="(?:text|hidden)"[^>]*>', form.group(0)):
            tag = m.group(0)
            nome = re.search(r'name="([^"]+)"', tag)
            if nome and nome.group(1).startswith("Formulario:") and "disabled" not in tag:
                self.base[nome.group(1)] = ""
        if not self.campo_ano or not self.campo_mes:
            raise SemConsulta(f"o formulário de {URL} não tem ano e mês")

    def campos(self, **extra) -> dict:
        return self.base | {"javax.faces.ViewState": self.viewstate} | extra


def cargos(resposta: str) -> list[tuple[str, str]]:
    """[(id, rótulo)] dos cargos do autocomplete que são de prefeito ou vice."""
    return [(v, re.sub(r"\s+", " ", r).strip()) for v, r in
            re.findall(r'data-item-value="([^"]*)"[^>]*data-item-label="([^"]*)"', resposta)
            if mandato(_tabela.texto(r))]


def tabela(resposta: str) -> list[dict]:
    i = resposta.find("Salário Liquído")
    out = []
    for c in _tabela.linhas(resposta[i:] if i >= 0 else resposta, so_corpo=False):
        if len(c) < 13 or not c[2]:
            continue
        servidor, tipo, _adm, cargo, vinculo = c[2:7]
        if tipo.strip().lower() != "normal":
            continue
        out.append({"nome": re.sub(r"^[\d./]+-\s*", "", servidor), "cargo": cargo, "bruto": c[10],
                    "liquido": c[12], "situacao": vinculo})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Rio Branco não tem a folha da Câmara")
    s = s or Sessao(tempo=120)
    f = Formulario(s.texto(URL))
    ano_atual = max(f.anos)

    def ajax(extra: dict) -> str:
        r = s.texto(URL, f.campos(**{"javax.faces.partial.ajax": "true", "javax.faces.source": CARGO} | extra),
                    cabecalhos=AJAX)
        vs = re.search(r'javax.faces.ViewState[^>]*><!\[CDATA\[([^\]]+)', r)
        if vs:
            f.viewstate = vs.group(1)
        return r

    achados = cargos(ajax({"javax.faces.partial.execute": CARGO, "javax.faces.partial.render": CARGO,
                           f"{CARGO}_query": "PREFEITO", f"{CARGO}_input": "PREFEITO",
                           f.campo_ano: f.anos[ano_atual]}))
    if not achados:
        raise SemConsulta("a caixa de cargos do portal não tem prefeito nem vice-prefeito")

    def buscar(ano, mes):
        if ano not in f.anos:
            return []
        out = []
        for cid, rotulo in achados:
            out += tabela(ajax({"javax.faces.partial.execute": "Formulario", "javax.faces.partial.render": "Formulario",
                                "javax.faces.behavior.event": "itemSelect", "javax.faces.partial.event": "itemSelect",
                                f"{CARGO}_itemSelect": cid, f"{CARGO}_hinput": cid, f"{CARGO}_input": rotulo,
                                f.campo_ano: f.anos[ano], f.campo_mes: str(mes)}))
        return out

    return percorrer(orgao, "riobranco", URL, meses, buscar, hoje=hoje)
