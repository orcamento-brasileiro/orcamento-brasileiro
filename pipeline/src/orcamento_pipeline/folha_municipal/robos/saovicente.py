"""Robô da Prefeitura e da Câmara de São Vicente (SP): portal da transparência WebPúblico (JSF/PrimeFaces).

O antigo portal GeoSIAP (online.saovicente.sp.gov.br) saiu do DNS. A folha está agora em
`transparencia.saovicente.sp.gov.br/servidor/por-tipo/SERVIDORES`, sem captcha nem login, numa só consulta para a
Prefeitura e a Câmara (o vereador aparece com o cargo "12 - VEREADOR" e o vínculo AGENTE POLÍTICO).

Como a consulta funciona (dez/2026):
- a página traz o formulário `Formulario` (exercício, mês, tipo de folha, tipo, modalidade, lotação, cargo, nome);
  os nomes dos campos são `Formulario:j_idtNNN`, gerados pelo JSF, por isso o robô os acha pelo rótulo;
- o botão "Pesquisar" ignora a modalidade, a lotação e o cargo escolhidos no `<select>`; o filtro que vale é o da
  janela "Pesquisar" de cada um: escolher o cargo na lista (`..._input`, evento "change") e clicar "Filtrar"
  (o `filtrar()` do bloco do cargo), que já devolve a tabela filtrada com o mês e o tipo de folha do formulário;
- o mês tem de ser um mês só ("Todos" volta vazio); a tabela vem de 10 em 10, e o robô passa a 100 por página.
Colunas: Servidor ("1/656 - NOME": vínculo/matrícula e nome), Mês ("9/2026", sem o zero), Tipo de Folha, Admissão, Cargo, Vínculo, CH,
Vencimento Base, Outras Verbas, Salário Bruto, Descontos, Salário Líquido. Bruto e líquido são os da tabela, da folha
"Normal" do mês. Prefeito, vice e vereador têm o vínculo AGENTE POLÍTICO; num mês em que o filtro do cargo traz outro
vínculo (em 09/2026 o filtro VEREADOR trouxe 57 linhas, 49 de cargo em comissão e concursados, com o mesmo bruto e
líquidos repetidos), o mês inteiro fica de fora e vai anotado no resumo, porque não dá para saber quais linhas são
de vereador. A página de detalhes de cada servidor não é aberta; não há CPF na tabela.
"""

from __future__ import annotations

import html
import re
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("saovicente",)
CONSULTA = "https://transparencia.saovicente.sp.gov.br/servidor/por-tipo/SERVIDORES"
RAIZ = "https://transparencia.saovicente.sp.gov.br"
# cargos de cada órgão, como aparecem na lista de cargos (sem o código)
CARGOS = {"prefeitura": ("PREFEITO MUNICIPAL", "VICE-PREFEITO MUNICIPAL"), "camara": ("VEREADOR",)}


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _opcoes(corpo: str) -> list[tuple[str, str, bool]]:
    """[(valor, texto, selecionada)]; sem `value`, o navegador manda o texto."""
    out = []
    for o in re.finditer(r"<option([^>]*)>([^<]*)</option>", corpo):
        v = re.search(r'value="([^"]*)"', o.group(1))
        texto = html.unescape(o.group(2)).strip()
        out.append((html.unescape(v.group(1)) if v else texto, texto, "selected" in o.group(1)))
    return out


def ler_formulario(pagina: str) -> dict:
    """Do HTML da consulta: endereço do POST, campos com os valores padrão, nomes dos campos pelo rótulo, a lista de
    cargos ({texto sem código: valor}), a lista e o "Filtrar" do bloco do cargo e o link de 100 por página."""
    i = pagina.find('<form id="Formulario"')
    if i < 0:
        raise SemConsulta(f"a página {CONSULTA} não tem mais o formulário da consulta")
    f = pagina[i:pagina.find("</form>", i)]
    acao = html.unescape(re.search(r'action="([^"]+)"', f).group(1))
    campos: dict[str, str] = {}
    for m in re.finditer(r"<input[^>]*>", f):
        tag = m.group(0)
        n = re.search(r'name="([^"]+)"', tag)
        if not n or re.search(r'type="(checkbox|radio|submit|button)"', tag):
            continue
        v = re.search(r'value="([^"]*)"', tag)
        campos[n.group(1)] = html.unescape(v.group(1)) if v else ""
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', f, re.S):
        ops = _opcoes(m.group(2))
        if 'size="2"' in m.group(0) or not ops:   # as listas das janelas "Pesquisar" vão vazias
            continue
        sel = [v for v, _, s in ops if s]
        campos[m.group(1)] = sel[0] if sel else ops[0][0]
    rotulos = {}
    for m in re.finditer(r"<label>([^<]+)</label>\s*(?:<div[^>]*>\s*<div[^>]*>)?\s*<(?:select|input)[^>]*name=\"([^\"]+)\"",
                         f):
        rotulos[sem_acento(m.group(1).strip())] = m.group(2)
    for r in ("EXERCICIO", "MES", "TIPO DE FOLHA", "TIPO", "CARGO"):
        if r not in rotulos:
            raise SemConsulta(f"o formulário de {CONSULTA} não tem mais o campo {r}")
    k = f.find("<label>Cargo</label>")
    bloco = f[k:f.find("<label>", k + 10) if f.find("<label>", k + 10) > 0 else len(f)]
    lista = re.search(r'<select id="([^"]+)_input"[^>]*size="2"', bloco)
    filtrar = re.search(r'filtrar = function\(\) \{PrimeFaces\.ab\(\{s:"([^"]+)"', bloco)
    if not lista or not filtrar:
        raise SemConsulta(f"o bloco do cargo em {CONSULTA} mudou (sem a lista ou o \"Filtrar\")")
    cargos = {}
    sel_cargo = re.search(r'<select name="' + re.escape(rotulos["CARGO"]) + r'"[^>]*>(.*?)</select>', f, re.S)
    for v, t, _ in _opcoes(sel_cargo.group(1) if sel_cargo else ""):
        cargos.setdefault(sem_acento(re.sub(r"^\s*\d+\s*-\s*", "", t)), v)
    cem = re.search(r'<a id="([^"]+)"[^>]*class="[^"]*ro-paginacao-tamanho[^"]*"[^>]*>100</a>', f)
    return {"acao": acao, "campos": campos, "rotulos": rotulos, "cargos": cargos, "lista": lista.group(1),
            "filtrar": filtrar.group(1), "cem": cem.group(1) if cem else None,
            "tabela": _id_da_tabela(f)}


def _id_da_tabela(f: str) -> str:
    """O componente que contém a tabela e a paginação (para pedir só ele de volta)."""
    m = re.search(r'id="(Formulario:j_idt\d+):j_idt\d+:j_idt\d+"[^>]*class="ui-outputpanel', f)
    return m.group(1) if m else "Formulario"


def viewstate(resposta: str) -> str | None:
    m = re.search(r'ViewState[^>]*><!\[CDATA\[([^\]]+)\]\]>', resposta)
    return m.group(1) if m else None


def ler_linhas(resposta: str) -> list[dict]:
    """As linhas da tabela de resultados (sem a linha de totais)."""
    i = resposta.find("ro-tabela-data")
    if i < 0:
        raise ValueError("resposta sem a tabela de resultados")
    t = resposta[i:resposta.find("</table>", i)]
    cab = [sem_acento(_txt(c)) for c in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)]
    out = []
    for tr in re.findall(r"<tr(?![^>]*totalizador)[^>]*>(.*?)</tr>", t, re.S):
        cs = [_txt(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cs) != len(cab):
            continue
        d = dict(zip(cab, cs))
        nome = re.sub(r"^\d+/\d+\s*-\s*", "", d.get("SERVIDOR", ""))
        out.append({"nome": nome, "cargo": d.get("CARGO", ""), "mes": d.get("MES", ""),
                    "folha": d.get("TIPO DE FOLHA", ""), "vinculo": d.get("VINCULO", ""),
                    "bruto": d.get("SALARIO BRUTO"), "liquido": d.get("SALARIO LIQUIDO"), "situacao": ""})
    return out


def _mes(texto: str) -> tuple[int, int] | None:
    """"9/2026" ou "09/2026" -> (2026, 9)."""
    m = re.fullmatch(r"\s*(\d{1,2})/(\d{4})\s*", texto or "")
    return (int(m.group(2)), int(m.group(1))) if m else None


def total(resposta: str) -> int | None:
    m = re.search(r"Total:\s*<strong>\s*(\d+)", resposta)
    return int(m.group(1)) if m else None


class Consulta:
    def __init__(self, s: Sessao):
        self.s = s
        self.f = ler_formulario(s.texto(CONSULTA))
        self.url = RAIZ + self.f["acao"] if self.f["acao"].startswith("/") else self.f["acao"]
        self.campos = dict(self.f["campos"], Formulario="Formulario")
        self.suspeitos: list[str] = []
        if self.f["cem"]:
            self._ajax(self.f["cem"], {}, self.f["tabela"])

    def _ajax(self, fonte: str, extra: dict, render: str, execute: str = "@all") -> str:
        d = dict(self.campos)
        d.update(extra)
        d.update({"javax.faces.partial.ajax": "true", "javax.faces.source": fonte,
                  "javax.faces.partial.execute": execute, "javax.faces.partial.render": render, fonte: fonte})
        r = self.s.texto(self.url, form=d, cabecalhos={"Faces-Request": "partial/ajax",
                                                         "X-Requested-With": "XMLHttpRequest"})
        vs = viewstate(r)
        if vs:
            self.campos["javax.faces.ViewState"] = vs
        return r

    def cargo(self, ano: int, mes: int, cargo: str) -> list[dict]:
        """A folha Normal de um mês, filtrada por um cargo (texto sem o código)."""
        valor = self.f["cargos"].get(cargo)
        if valor is None:
            return []
        rot = self.f["rotulos"]
        filtros = {rot["EXERCICIO"]: str(ano), rot["MES"]: str(mes), rot["TIPO DE FOLHA"]: "NORMAL",
                   rot["TIPO"]: "TODOS"}
        lista = self.f["lista"]
        self._ajax(lista, dict(filtros, **{lista + "_input": valor, "javax.faces.behavior.event": "change",
                                           "javax.faces.partial.event": "change"}), lista, execute=lista)
        r = self._ajax(self.f["filtrar"], dict(filtros, **{lista + "_input": valor}), self.f["tabela"])
        linhas = ler_linhas(r)
        n = total(r)
        if n is not None and n > len(linhas):
            raise ValueError(f"{cargo} {mes:02d}/{ano}: {n} registros e só {len(linhas)} na página")
        linhas = [x for x in linhas if _mes(x["mes"]) == (ano, mes) and sem_acento(x["folha"]) == "NORMAL"
                  and sem_acento(re.sub(r"^\s*\d+\s*-\s*", "", x["cargo"])) == cargo]
        outros = sorted({x["vinculo"] for x in linhas if sem_acento(x["vinculo"]) != "AGENTE POLITICO"})
        if outros:  # 09/2026: o filtro VEREADOR trouxe 57 linhas, 49 delas de cargo em comissão e concursados
            self.suspeitos.append(f"{mes:02d}/{ano} {cargo} ({len(linhas)} linhas, com vínculo {', '.join(outros)})")
            return []
        return linhas


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    c = Consulta(s)
    cargos = CARGOS[orgao["orgao"]]
    if not any(x in c.f["cargos"] for x in cargos):
        raise SemConsulta(f"a lista de cargos de {CONSULTA} não tem {', '.join(cargos)}")

    def buscar(ano: int, mes: int) -> list[dict]:
        return [r for cg in cargos for r in c.cargo(ano, mes, cg)]

    linhas, resumo = percorrer(orgao, EMPRESAS[0], CONSULTA, meses, buscar, hoje=hoje)
    if c.suspeitos:
        resumo["consulta"] += ("; meses deixados de fora porque o filtro do cargo trouxe gente que não é agente "
                               "político: " + "; ".join(c.suspeitos))
    return linhas, resumo
