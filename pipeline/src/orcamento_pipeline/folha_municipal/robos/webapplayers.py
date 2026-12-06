"""Robô dos portais "WebApp Layers" (Laravel + Vue) de prefeituras e Câmaras do Piauí e do Maranhão: Bocaina, Picos,
Valença do Piauí, Palmeirais, Riacho Frio, Parnarama e outros (<órgão>.pi.gov.br, <órgão>.pi.leg.br,
<órgão>.ma.leg.br). Achado em 06/12/2026; a empresa não se identifica no site.

Sem captcha nem login. A folha fica em `/transparencia/folha-pagamento?mes=MM&ano=AAAA` (o PNTP às vezes guardou
`/transparencia/servidores` ou `/transparencia/padrao-de-remuneracao`, do mesmo portal). A página traz a tabela do mês
inteira no HTML (o DataTables só pagina na tela), com as colunas Número, Servidor, Cargo, Lotação, Folha ("Normal"...),
Remuneração (o bruto), R. Líquida e as bases de INSS, IRPF e FGTS. Não vem CPF. Mês não publicado: tabela vazia.

Ficam só as linhas da folha "Normal" (a mensal): 13º, férias e rescisão ficam de fora. O cargo vem na coluna Cargo
("PREFEITO MUNICIPAL", "VEREADOR(A)", "PRESIDENTE DA CAMARA"); a lotação ("GABINETE DO PREFEITO") não é usada.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("webapplayers",)
CAMINHO = "/transparencia/folha-pagamento"
FOLHAS_MENSAIS = {"NORMAL", "MENSAL", ""}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def base(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def selecionado(pagina: str, nome: str) -> str | None:
    sel = re.search(rf'<select[^>]*name="{nome}".*?</select>', pagina, re.S | re.I)
    if not sel:
        return None
    m = re.search(r'<option[^>]*value="([^"]*)"[^>]*selected', sel.group(0), re.I)
    return m.group(1) if m else None


def ler(pagina: str) -> list[dict]:
    """As linhas da tabela da folha como {coluna sem acento: valor}."""
    i = pagina.find("<table")
    if i < 0:
        return []
    tabela = pagina[i:pagina.find("</table>", i)]
    cab = re.search(r"<thead.*?</thead>", tabela, re.S | re.I)
    if not cab:
        return []
    nomes = [sem_acento(_texto(x)) for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S | re.I)]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela[cab.end():], re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cels) == len(nomes):
            out.append(dict(zip(nomes, cels)))
    return out


def _col(r: dict, *prefixos: str) -> str:
    for k, v in r.items():
        if any(k.startswith(p) for p in prefixos):
            return v
    return ""


def registros(pagina: str) -> list[dict]:
    out = []
    for r in ler(pagina):
        if sem_acento(_col(r, "FOLHA")) not in FOLHAS_MENSAIS:
            continue
        bruto, liquido = num(_col(r, "REMUNER")), num(_col(r, "R. LIQ", "LIQUID"))
        if not bruto and not liquido:
            continue   # na folha com tudo zerado (vereador de licença no mês, como em Picos)
        out.append({"nome": _col(r, "SERVIDOR", "NOME"), "cargo": _col(r, "CARGO"),
                    "bruto": _col(r, "REMUNER"), "liquido": _col(r, "R. LIQ", "LIQUID") or None})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = base(orgao.get("link") or "") + CAMINHO
    s = s or Sessao(pausa=0.5, tempo=60)
    primeira = s.texto(url)
    if 'name="mes"' not in primeira or "<table" not in primeira:
        raise SemConsulta(f"sem o formulário da folha (mês e ano) em {url}")

    def buscar(ano: int, mes: int) -> list[dict]:
        pagina = s.texto(f"{url}?mes={mes:02d}&ano={ano}")
        if selecionado(pagina, "mes") not in (None, f"{mes:02d}") or selecionado(pagina, "ano") not in (None, str(ano)):
            return []   # o portal voltou a outro mês (o ano não está na lista)
        return registros(pagina)

    return percorrer(orgao, "webapplayers", url, meses, buscar, hoje=hoje)
