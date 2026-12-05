"""Robô do portal próprio da Prefeitura de São José dos Campos (SP): servicos.sjc.sp.gov.br/portal_da_transparencia/.

A página "Consulta de salários" do site (www.sjc.sp.gov.br/.../recursos-humanos/consulta-de-salarios/) leva a
`salarios.aspx`, um formulário ASP.NET (WebForms, com __VIEWSTATE), sem captcha nem login (achado em 05/12/2026):
1. `GET salarios.aspx`: a lista de períodos ("202611" = Novembro/2026);
2. `POST` com o período e `__EVENTTARGET=ctl00$cphConteudo$btn_Pesquisar`: "Salários de Novembro/2026", a tabela de
   todos os servidores (Nome, Tempo de Serviço, Remuneração do Mês, Verba Eventual), em páginas;
3. `POST` com `ctl00$cphConteudo$txtCargo` (o campo se chama "Cargo", mas a tela diz "Nome" e filtra pelo nome) e
   `__EVENTTARGET=ctl00$cphConteudo$btn_filtrar`: só as linhas com aquele nome ("(filtrado)").
A tabela não tem cargo, CPF nem líquido. O robô filtra pelo nome de cada eleito de 2024 da lista do TSE (prefeito e
vice, `comum.eleitos_2024`) e só aceita a linha com o nome igual, sem acento; o cargo gravado diz de onde veio:
"PREFEITO (pelo nome, TSE 2024)". O bruto é a "Remuneração do Mês"; a verba eventual (férias, 13º e outras) fica fora,
e a situação diz o valor. A Câmara de São José dos Campos tem outro portal.
"""

from __future__ import annotations

import html
import re
import ssl
import urllib.request

import certifi

from ..comum import SemConsulta, eleitos_2024, so_letras
from ._mensal import Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("saojosedoscampos",)
URL = "https://servicos.sjc.sp.gov.br/portal_da_transparencia/salarios.aspx"
FONTE = ("https://www.sjc.sp.gov.br/servicos/governanca/portal-da-transparencia/recursos-humanos/"
         "consulta-de-salarios/")
CAMPO_NOME = "ctl00$cphConteudo$txtCargo"


class SessaoTLS(Sessao):
    """A Sessao de sempre, com a lista de raízes do certifi: o servidor manda a cadeia até a Sectigo R46, que nem todo
    sistema tem. A verificação do certificado continua ligada."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        tls = ssl.create_default_context(cafile=certifi.where())
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies),
                                               urllib.request.HTTPSHandler(context=tls))


def ocultos(pagina: str) -> dict[str, str]:
    """Os campos escondidos do formulário (__VIEWSTATE, __EVENTVALIDATION...)."""
    return {m.group(1): html.unescape(m.group(2))
            for m in re.finditer(r'<input type="hidden" name="([^"]*)" id="[^"]*" value="([^"]*)"', pagina)}


def periodos(pagina: str) -> set[str]:
    i = pagina.find("cmbPeriodo")
    return set(re.findall(r'<option[^>]*value="(\d{6})"', pagina[i:pagina.find("</select>", i)] if i >= 0 else ""))


def titulo(pagina: str) -> str:
    m = re.search(r"Sal(?:&#225;|á)rios de ([^<(]+)", pagina)
    return texto(m.group(1)) if m else ""


def ler(pagina: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        c = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) == 4 and c[0] != "Nome" and re.search(r"\d,\d\d$", c[2]):
            out.append({"nome": c[0], "bruto": num(c[2]), "eventual": num(c[3]) or 0})
    return out


_MES = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
        "Novembro", "Dezembro"]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta de salários de São José dos Campos só tem a Prefeitura")
    eleitos = [(c, n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in ("PREFEITO", "VICE-PREFEITO")]
    if not eleitos:
        raise SemConsulta("a tabela de salários não mostra o cargo (e não há a lista de eleitos do TSE)")
    s = s or SessaoTLS(pausa=1.0, tempo=120)
    publicados = periodos(s.texto(URL))
    if not publicados:
        raise SemConsulta("a consulta de salários não lista períodos")

    def buscar(ano: int, mes: int) -> list[dict]:
        per = f"{ano}{mes:02d}"
        if per not in publicados:
            return []
        p = s.texto(URL)   # cada mês começa do formulário limpo
        p = s.texto(URL, ocultos(p) | {"ctl00$cphConteudo$cmbPeriodo": per, "__EVENTARGUMENT": "",
                                       "__EVENTTARGET": "ctl00$cphConteudo$btn_Pesquisar"})
        if not titulo(p).startswith(f"{_MES[mes]}/{ano}"):
            raise ConnectionError(f"{URL}: pedi {per} e veio '{titulo(p)}'")
        regs = []
        for cargo, nome in eleitos:
            f = s.texto(URL, ocultos(p) | {CAMPO_NOME: nome, "__EVENTARGUMENT": "",
                                           "__EVENTTARGET": "ctl00$cphConteudo$btn_filtrar"})
            for r in ler(f):
                if so_letras(r["nome"]) != so_letras(nome):
                    continue
                regs.append({"nome": r["nome"], "cargo": f"{cargo} (pelo nome, TSE 2024)", "bruto": r["bruto"],
                             "liquido": None,
                             "situacao": (f"verba eventual de R$ {r['eventual']:.2f} fora".replace(".", ",")
                                          if r["eventual"] else "")})
        return regs

    return percorrer(orgao, "saojosedoscampos", FONTE, meses, buscar)
