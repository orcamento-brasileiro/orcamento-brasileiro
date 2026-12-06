"""Robô da Sisfol (sisfol.com.br/portal): "Portal do Servidor" da Prefeitura e da Câmara de Aliança (PE).

O portal é JSF/PrimeFaces, sem captcha nem login (a consulta não pede CPF de quem consulta):
1. `index.jsf`: lista "Selecione a unidade gestora" (`formPrinc:selEmpresa_input`; o valor é o código da unidade,
   o texto é o nome: "ALIANÇA, CÂMARA MUNICIPAL", "PREFEITURA MUNICIPAL DE ALIANÇA"...). O botão de entrar é um POST
   parcial do PrimeFaces que responde com um redirecionamento para `principal.jsf`; a unidade fica na sessão.
2. `folhapagamento.jsf`: listas de ano (`frmPrinc:edSelAno_input`) e de movimento (`frmPrinc:edSelMovimento_input`,
   com textos como "NOVEMBRO - NORMAL - 11/2026", "AVOS DECIMO MARÇO - DÉCIMO TERCEIRO - 12/2026",
   "1/3 FERIAS VEREADORES - COMPLEMENTAR - 10/2026"). Fica só o movimento " - NORMAL - MM/AAAA" (a folha mensal).
   Trocar o ano é um POST parcial que devolve a lista de movimentos daquele ano; trocar o movimento devolve a tabela.
3. A tabela (`frmPrinc:tbl`) mostra 6 servidores por página: nome, "cargo - código", matrícula, CPF (mascarado; não é
   lido) e, numa linha de resumo, vencimentos, outras vantagens, total bruto, descontos e líquido. As páginas
   seguintes são POSTs parciais da tabela (`frmPrinc:tbl_first`); o portal só aceita 6 linhas por página. O campo
   "nome" (`frmPrinc:txtNome`) filtra a tabela pelo começo do nome.

Câmara: o robô lê a tabela inteira (cerca de 50 linhas, 9 páginas por mês). Prefeitura (mais de 1.500 linhas): o robô
busca pelo nome dos eleitos de 2024 (prefeito e vice, no arquivo do TSE): primeiro as duas primeiras palavras do
nome; se não achar ninguém com cargo de prefeito ou vice, só a primeira. O cargo vem como no portal ("VICE PREFETO -
12300", com o erro de digitação, que o robô lê como "VICE PREFEITO").
"""

from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urljoin

from ..comum import SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:sisfol.com.br",)
EMPRESA = "sisfol"
RAIZ = "https://sisfol.com.br/portal/"
AJAX = {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}
POR_PAGINA = 6
MAX_PAGINAS = 60


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def cargo_lido(cargo: str) -> str:
    """O cargo sem o código do fim ("VEREADOR - N-VER" → "VEREADOR") e com "PREFETO" corrigido."""
    c = re.sub(r"\s+-\s+[\w-]*\d[\w-]*$|\s+-\s+N-\w+$", "", cargo.strip())
    return re.sub(r"\bPREFETO\b", "PREFEITO", c)


# --- leitura das páginas e respostas -------------------------------------------------------------------------------

def opcoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(r'<select[^>]*name="' + re.escape(nome) + r'"[^>]*>(.*?)</select>', pagina, re.S)
    return [(v, html.unescape(t).strip()) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)',
                                                                  m.group(1))] if m else []


def unidade(ops: list[tuple[str, str]], orgao: dict) -> str | None:
    muni = so_letras(orgao["municipio"])
    quer = "CAMARA" if orgao["orgao"] == "camara" else "PREFEITURA"
    for v, t in ops:
        nome = so_letras(t)
        if quer in nome and re.search(r"\b" + re.escape(muni) + r"\b", nome):
            return v
    return None


def movimentos_normais(ops: list[tuple[str, str]]) -> dict[tuple[int, int], str]:
    out = {}
    for v, t in ops:
        m = re.search(r" - NORMAL - (\d\d)/(\d{4})$", sem_acento(t))
        if m:
            out.setdefault((int(m.group(2)), int(m.group(1))), v)
    return out


def atualizacoes(resposta: str) -> dict[str, str]:
    return dict(re.findall(r'<update id="([^"]+)"><!\[CDATA\[(.*?)\]\]></update>', resposta, re.S))


def ler_tabela(trecho: str) -> tuple[list[dict], int]:
    """As linhas (nome, cargo, bruto, líquido) e o total de linhas da tabela. Da linha do servidor só se leem as
    duas primeiras células (nome e cargo): a matrícula e o CPF não são lidos."""
    out = []
    blocos = re.split(r'(?=<tr data-ri="\d+")', trecho)
    for b in blocos[1:]:
        cel = re.findall(r'<td[^>]*>(.*?)</td>', b.split("</tr>", 1)[0], re.S)
        if len(cel) < 2:
            continue
        resumo = _texto(b.split("</tr>", 1)[1] if "</tr>" in b else "")
        bruto = re.search(r"TOTAL BRUTO:\s*([\d.,]+)", resumo)
        liq = re.search(r"L[IÍ]QUIDO:\s*([\d.,-]+)", resumo)
        out.append({"nome": _texto(cel[0]), "cargo": cargo_lido(_texto(cel[1])),
                    "bruto": bruto.group(1) if bruto else None, "liquido": liq.group(1) if liq else None})
    m = re.search(r"rowCount:(\d+)", trecho)
    return out, int(m.group(1)) if m else len(out)


class Portal:
    def __init__(self, s: Sessao | None = None):
        self.s = s or Sessao(tempo=60)
        self.viewstate, self.campos, self.unidade = "", {}, ""
        self.movs: dict[tuple[int, int], str] = {}
        self.anos: set[int] = set()
        self.ano = 0

    def _ajax(self, url: str, form: dict) -> str:
        st, _, corpo = self.s.pedir(url, form, cabecalhos=AJAX)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        r = corpo.decode("utf-8", "replace")
        vs = re.search(r'<update id="[^"]*javax.faces.ViewState[^"]*"><!\[CDATA\[(.*?)\]\]>', r, re.S)
        if vs:
            self.viewstate = vs.group(1)
        return r

    def entrar(self, orgao: dict) -> None:
        p = self.s.texto(RAIZ + "index.jsf")
        cod = unidade(opcoes(p, "formPrinc:selEmpresa_input"), orgao)
        if cod is None:
            raise SemConsulta(f"o portal da Sisfol não tem a unidade gestora de {orgao['municipio']} ({orgao['orgao']})")
        self.unidade = dict(opcoes(p, "formPrinc:selEmpresa_input"))[cod]
        acao = html.unescape(re.search(r'<form id="formPrinc"[^>]*action="([^"]+)"', p).group(1))
        bt = re.search(r'<button id="(formPrinc:[^"]+)"', p).group(1)
        vs = re.search(r'name="javax.faces.ViewState"[^>]*value="([^"]+)"', p).group(1)
        r = self._ajax(urljoin(RAIZ, acao), {
            "javax.faces.partial.ajax": "true", "javax.faces.source": bt,
            "javax.faces.partial.execute": f"{bt} formPrinc:selEmpresa", "formPrinc": "formPrinc",
            "formPrinc:selEmpresa_focus": "", "formPrinc:selEmpresa_input": cod, bt: bt,
            "javax.faces.ViewState": html.unescape(vs)})
        if "<redirect" not in r:
            raise SemConsulta("o portal da Sisfol não abriu a unidade gestora")
        f = self.s.texto(RAIZ + "folhapagamento.jsf")
        vs = re.search(r'name="javax.faces.ViewState"[^>]*value="([^"]+)"', f)
        if not vs or "frmPrinc:edSelMovimento_input" not in f:
            raise SemConsulta("o portal da Sisfol não tem a tela da folha de pagamento")
        self.viewstate = html.unescape(vs.group(1))
        anos = opcoes(f, "frmPrinc:edSelAno_input")
        self.anos = {int(v) for v, _ in anos if v.isdigit()}
        sel = re.search(r'<option value="(\d{4})" selected', f)
        self.ano = int(sel.group(1)) if sel else max(self.anos or {0})
        self.movs = movimentos_normais(opcoes(f, "frmPrinc:edSelMovimento_input"))
        self.campos = {"frmPrinc": "frmPrinc", "frmPrinc:edSelAno_focus": "", "frmPrinc:edSelAno_input": str(self.ano),
                       "frmPrinc:edSelMovimento_focus": "", "frmPrinc:edSelMovimento_input": "",
                       "frmPrinc:txtNome": ""}

    def _post(self, fonte: str, executa: str, mostra: str, evento: str | None = None, extra: dict | None = None
              ) -> str:
        f = {**self.campos, "javax.faces.partial.ajax": "true", "javax.faces.source": fonte,
             "javax.faces.partial.execute": executa, "javax.faces.partial.render": mostra,
             "javax.faces.ViewState": self.viewstate, **(extra or {})}
        if evento:
            f |= {"javax.faces.behavior.event": evento, "javax.faces.partial.event": evento}
        else:
            f[fonte] = fonte
        return self._ajax(RAIZ + "folhapagamento.jsf", f)

    def escolher_ano(self, ano: int) -> None:
        if ano == self.ano:
            return
        self.campos["frmPrinc:edSelAno_input"] = str(ano)
        r = self._post("frmPrinc:edSelAno", "frmPrinc:edSelAno frmPrinc:txtNome",
                       "frmPrinc:edSelMovimento frmPrinc:tbl frmPrinc:txtNome", "change")
        trecho = atualizacoes(r).get("frmPrinc:edSelMovimento", "")
        self.movs = movimentos_normais(opcoes(trecho, "frmPrinc:edSelMovimento_input"))
        self.ano = ano

    def _paginas(self, primeira: str) -> list[dict]:
        linhas, total = ler_tabela(atualizacoes(primeira).get("frmPrinc:tbl", primeira))
        for _ in range(MAX_PAGINAS):
            if len(linhas) >= total:
                break
            r = self._post("frmPrinc:tbl", "frmPrinc:tbl", "frmPrinc:tbl", "page", {
                "frmPrinc:tbl": "frmPrinc:tbl", "frmPrinc:tbl_pagination": "true",
                "frmPrinc:tbl_first": str(len(linhas)), "frmPrinc:tbl_rows": str(POR_PAGINA),
                "frmPrinc:tbl_skipChildren": "true", "frmPrinc:tbl_encodeFeature": "true"})
            mais, _ = ler_tabela(atualizacoes(r).get("frmPrinc:tbl", r))
            if not mais:
                break
            linhas += mais
        return linhas

    def abrir_mes(self, ano: int, mes: int, nome: str = "") -> str | None:
        """Escolhe o movimento normal do mês; devolve a resposta (a tabela) ou None se o mês não tem folha."""
        if ano not in self.anos:
            return None
        self.escolher_ano(ano)
        mov = self.movs.get((ano, mes))
        if not mov:
            return None
        self.campos["frmPrinc:edSelMovimento_input"] = mov
        self.campos["frmPrinc:txtNome"] = nome
        return self._post("frmPrinc:edSelMovimento", "frmPrinc:edSelMovimento frmPrinc:txtNome",
                          "frmPrinc:tbl frmPrinc:txtNome", "change")

    def tudo(self, ano: int, mes: int) -> list[dict]:
        r = self.abrir_mes(ano, mes)
        return self._paginas(r) if r else []

    def buscar_nome(self, nome: str) -> list[dict]:
        self.campos["frmPrinc:txtNome"] = nome
        r = self._post("frmPrinc:j_idt40", "frmPrinc:j_idt40 frmPrinc:txtNome", "frmPrinc:tbl")
        return self._paginas(r)


def buscas(nome: str) -> list[str]:
    p = so_letras(nome).split()
    return list(dict.fromkeys([" ".join(p[:2]), p[0]])) if p else []


def coletar(orgao: dict, meses: int, portal: Portal | None = None, eleitos: list | None = None,
            hoje: date | None = None) -> tuple:
    portal = portal or Portal()
    portal.entrar(orgao)
    if orgao["orgao"] == "camara":
        buscar = portal.tudo
        modo = "tabela inteira"
    else:
        eleitos = eleitos_2024(orgao["uf"], orgao["municipio"]) if eleitos is None else eleitos
        nomes = [n for c, n in eleitos if c in ("PREFEITO", "VICE-PREFEITO")]
        if not nomes:
            raise SemConsulta("a busca da prefeitura é por nome e não há prefeito nem vice de 2024 no arquivo do TSE")
        modo = "busca pelo nome do prefeito e do vice eleitos em 2024"

        def buscar(ano: int, mes: int):
            if portal.abrir_mes(ano, mes) is None:
                return []
            out = []
            for nome in nomes:
                for termo in buscas(nome):
                    achou = [x for x in portal.buscar_nome(termo) if mandato(x["cargo"]) in ("prefeito", "vice-prefeito")]
                    if achou:
                        out += [x for x in achou if x not in out]
                        break
            # mês com folha mas sem prefeito nem vice: devolve uma linha neutra para contar o mês como publicado
            return out or [{"nome": "", "cargo": ""}]

    linhas, resumo = percorrer(orgao, EMPRESA, RAIZ + "folhapagamento.jsf", meses, buscar, hoje=hoje)
    return linhas, {**resumo, "consulta": f"Sisfol ({portal.unidade}, {modo}): {resumo['consulta']}"}
