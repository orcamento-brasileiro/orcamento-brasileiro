"""Robô do "Cidade Digital" antigo da Agili (ASP.NET + DevExpress), hospedado pelas próprias prefeituras de Mato Grosso
do Sul em endereços `*.ddns.com.br` (`<host>/Cidadao/ConsultaServidores.aspx`).

Não é o ÁGILIBlue de `robos/agili.py` (aquele é uma API JSON); é o portal velho, um formulário ASP.NET. Como a página
faz, sem captcha nem login:
1. `GET /Cidadao/ConsultaServidores.aspx` abre o formulário com o mês mais recente e as listas (combos DevExpress) de
   exercício, mês (1–12; 13 e 14 são as parcelas do 13º), cargo, investidura etc. Os valores de cada combo vêm no
   script da página (`itemsValue=[...]`), na mesma ordem dos textos.
2. Escolher exercício, mês e cargo é reenviar o formulário (POST com `__VIEWSTATE`, `<combo>_VI` = valor,
   `<combo>` = texto e o botão `btnPesquisar`). A tabela (`grdFunc`) traz Nome, CPF (mascarado), Cargo, Secretaria,
   Investidura, Salário bruto, Descontos, Salário líquido, Situação e Mês, 10 linhas por página.
O robô pede só os cargos de mandato da lista (prefeito e vice na prefeitura, vereadores na Câmara), um por vez: cada
pedido traz uma ou duas linhas. A coluna do CPF nunca é lida.

Portal fora do ar: alguns endereços ddns não respondem mais (Câmara de Anaurilândia, Câmara de Ituiutaba/MG). Aí o
robô procura, no site do órgão (coluna `site`), um link para um portal que já tem robô e passa a coleta a ele, como
o robô da Softcam: ÁGILIBlue (`transparencia-ocmblue.com.br`, `agilicloud`) → `robos/agili.py`; SMARapd →
`robos/smarapd.py`.
"""

from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, mandato
from . import agili, smarapd
from ._mensal import DO_ORGAO, Sessao, num
from ._repasse import repassar

EMPRESAS = ("outra:agili-cidade-digital", "outra:ddns.com.br")
EMPRESA = "cidadedigital"
PAGINA = "/Cidadao/ConsultaServidores.aspx"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
DESTINOS = (  # (trecho do host, robô, nome) dos portais para onde o site pode mandar
    ("transparencia-ocmblue.com.br", agili.coletar, "ÁGILIBlue"),
    ("agilicloud.com.br", agili.coletar, "ÁGILIBlue"),
    ("smarapd.com.br", smarapd.coletar, "SMARapd"),
)


def base(link: str) -> str:
    u = urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"{u.scheme or 'http'}://{u.netloc}"


# --- a página ------------------------------------------------------------------------------------------------------

def campos(p: str) -> dict:
    """Os campos do formulário que o navegador enviaria (inputs; sem botões nem caixas de marcar)."""
    f = {}
    for m in re.finditer(r"<input\b[^>]*>", p):
        t = m.group(0)
        n = re.search(r'name="([^"]*)"', t)
        tipo = re.search(r'type="([^"]*)"', t)
        if not n or (tipo and tipo.group(1).lower() in ("submit", "image", "button", "checkbox")):
            continue
        v = re.search(r'value="([^"]*)"', t)
        f[n.group(1)] = html.unescape(v.group(1)) if v else ""
    return f


def nome_do_campo(f: dict, combo: str) -> str:
    """O `name` do combo (`ctl00$ContentPlaceHolder2$ctl00$cmbCargo`); o prefixo pode mudar de portal para portal."""
    for k in f:
        if k.endswith("$" + combo):
            return k
    raise SemConsulta(f"o formulário não tem o campo {combo}")


def itens(p: str, combo: str) -> list[tuple[str, str]]:
    """[(texto, valor)] de um combo DevExpress."""
    m = re.search(r"_%s_DDD_L_LBT(.*?)</table>" % combo, p, re.S)
    textos = [html.unescape(x).strip()
              for x in re.findall(r'<td[^>]*class="dxeListBoxItem[^"]*"[^>]*>([^<]*)</td>', m.group(1))] if m else []
    v = re.search(r"_%s_DDD_L'\);.*?itemsValue=\[(.*?)\];" % combo, p, re.S)
    valores = re.findall(r"'([^']*)'", v.group(1)) if v else []
    return list(zip(textos, valores)) if valores else [(t, t) for t in textos]   # sem itemsValue, o valor é o texto


def _texto(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def cabecalho(p: str) -> list[str]:
    return [_texto(x) for x in re.findall(r'grdFunc_col\d+".*?<td[^>]*>([^<]*)</td>', p, re.S)]


def tabela(p: str) -> list[dict]:
    """As linhas da tabela, com as colunas pelo nome (a do CPF é descartada)."""
    cols = cabecalho(p)
    out = []
    for corpo in re.findall(r'id="[^"]*grdFunc_DXDataRow\d+"[^>]*>(.*?)</tr>', p, re.S):
        cel = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
        r = {c: v for c, v in zip(cols, cel) if c and c.upper() != "CPF"}
        out.append(r)
    return out


def paginas(p: str) -> int:
    m = re.search(r"P(?:á|&#225;)gina \d+ de (\d+)", p)
    return int(m.group(1)) if m else 1


def _col(r: dict, *nomes: str) -> str:
    for k, v in r.items():
        if k.lower() in nomes:
            return v
    return ""


# --- a coleta ------------------------------------------------------------------------------------------------------

class Portal:
    def __init__(self, raiz: str, s: Sessao | None = None):
        self.url = raiz + PAGINA
        self.s = s or Sessao(pausa=1.0, tempo=60)
        self.pagina = ""

    def abrir(self) -> str:
        st, _, corpo = self.s.pedir(self.url)
        p = corpo.decode("utf-8", "replace")
        if st >= 400 or "grdFunc" not in p:
            raise SemConsulta(f"sem a consulta de servidores do Cidade Digital ({st}) em {self.url}")
        self.pagina = p
        return p

    def buscar(self, ano: int, mes: int, cargo: tuple[str, str]) -> str:
        p = self.pagina
        f = campos(p)
        ex, cm, cc = nome_do_campo(f, "cmbExercicio"), nome_do_campo(f, "cmbMes"), nome_do_campo(f, "cmbCargo")
        vi = lambda nome: nome.replace("$", "_") + "_VI"  # noqa: E731
        f.update({ex: str(ano), vi(ex): str(ano), cm: MESES[mes - 1], vi(cm): str(mes), cc: cargo[0], vi(cc): cargo[1],
                  ex.rsplit("$", 1)[0] + "$btnPesquisar": ""})   # o botão "Pesquisar" (um submit)
        for k in f:  # os campos escondidos com o ano e o mês da consulta
            if k.endswith("$hfAnoConsulta"):
                f[k] = str(ano)
            elif k.endswith("$hfMesConsulta"):
                f[k] = str(mes)
        st, _, corpo = self.s.pedir(self.url, f)
        if st >= 400:
            raise ConnectionError(f"{self.url}: {st}")
        return corpo.decode("utf-8", "replace")


def coletar_portal(orgao: dict, meses: int, portal: Portal, hoje: date | None = None) -> tuple[list[Linha], dict]:
    hoje = hoje or date.today()
    p = portal.abrir()
    quero = DO_ORGAO[orgao["orgao"]]
    cargos = [c for c in itens(p, "cmbCargo") if mandato(c[0]) in quero]
    if not cargos:
        raise SemConsulta(f"a lista de cargos do portal não tem {' nem '.join(sorted(quero))} ({portal.url})")
    anos = sorted({int(t) for t, _ in itens(p, "cmbExercicio") if t.isdigit() and int(t) <= hoje.year},
                  reverse=True) or [hoje.year]
    out, publicados, vazios, cortados = [], [], 0, 0
    for ano in anos:
        for mes in range(12, 0, -1):
            if (ano, mes) > (hoje.year, hoje.month):
                continue
            if len(publicados) >= meses or (publicados and vazios >= 6):
                break
            achou = False
            for cargo in cargos:
                r = portal.buscar(ano, mes, cargo)
                if paginas(r) > 1:
                    cortados += 1
                for x in tabela(r):
                    c = _col(x, "cargo")
                    m = mandato(c)
                    if m not in quero or (_col(x, "mês", "mes") or MESES[mes - 1]).lower() != MESES[mes - 1]:
                        continue
                    achou = True
                    out.append(Linha(
                        ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                        municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=EMPRESA, mandato=m,
                        nome=_col(x, "nome"), cargo=c, competencia=f"{ano}-{mes:02d}",
                        bruto=num(_col(x, "salário bruto", "salario bruto")),
                        liquido=num(_col(x, "salário líquido", "salario liquido")),
                        situacao=_col(x, "investidura"), fonte=portal.url, coletado_em=hoje.isoformat()))
            if achou:
                publicados.append((ano, mes))
                vazios = 0
            elif publicados:
                vazios += 1
        if len(publicados) >= meses or (publicados and vazios >= 6) or ano < hoje.year - 2:
            break
    if not publicados:
        raise SemConsulta(f"nenhum mês com {' ou '.join(sorted(quero))} na folha ({portal.url})")
    consulta = portal.url + (f"; {cortados} buscas com mais de uma página (só a primeira lida)" if cortados else "")
    return out, {"consulta": consulta, "ultimo_mes": "%d-%02d" % publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}


def destino(orgao: dict, s: Sessao) -> tuple[str, object, str] | None:
    """(link, robô, nome) de um portal com robô para onde o site do órgão manda, se houver."""
    site = (orgao.get("site") or "").strip()
    if not site.startswith("http"):
        return None
    try:
        st, _, corpo = s.pedir(site)
    except ConnectionError:
        return None
    pagina = corpo.decode("utf-8", "replace") if st < 400 else ""
    for href in re.findall(r'href="(https?://[^"]+)"', pagina):
        for trecho, robo, nome in DESTINOS:
            if trecho in urlsplit(href).netloc:
                return html.unescape(href), robo, nome
    return None


def coletar(orgao: dict, meses: int, portal: Portal | None = None, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=1.0, tempo=60)
    portal = portal or Portal(base(orgao["link"]), s)
    try:
        return coletar_portal(orgao, meses, portal)
    except (ConnectionError, SemConsulta) as erro:
        d = destino(orgao, s)
        if not d:
            if isinstance(erro, ConnectionError):
                raise ConnectionError(f"o portal {portal.url} não responde e o site do órgão não leva a outro portal"
                                      f" com robô ({erro})") from None
            raise
        link, robo, nome = d
    return repassar(orgao, meses, link, robo, nome, EMPRESA, antes=f"o portal {portal.url} não responde ou não tem "
                    "a consulta; o site do órgão leva ao ")
