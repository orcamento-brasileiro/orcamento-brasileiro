"""Robô da Primax (primaxonline.com.br): Prefeitura e Câmara de Três Rios (RJ).

Os dois órgãos publicam a folha no relatório "Salário bruto conforme folha fechada" da Primax
(`www1.primaxonline.com.br/contabil/transparencia/flhrel053.php`), sem captcha nem login:
- Câmara: o link da PNTP já é esse relatório (`flhrel053.php?r=...`);
- Prefeitura: o link da PNTP é uma tela de pesquisa que leva a consulta SQL no próprio endereço (`qrw=`); o robô
  não usa esse endereço. Ele lê o site da prefeitura, acha o portal da transparência da Primax
  (`transparenciapmtr.primaxonline.com.br`) e, nele, o link "Cargos e salários" para o mesmo relatório
  (`flhrel053.php?ref=...`).

Como o relatório funciona (o mesmo que a página faz no navegador):
1. A página do relatório traz o órgão (`prc`, o CNPJ em base64), a entidade (`etd`) e, no botão de lupa da folha,
   `pesquisa('X2Zmbw==', '<código>', ...)`: o código da lista de folhas daquela sessão.
2. A lista de folhas (`cgi-bin/pesqgridpt.php?obj=X2Zmbw==&qrw=<código>`) mostra 20 folhas por página, da mais nova
   para a mais velha, cada uma como `valida("_ffo", "<nº>", "<descrição> - TIPO: NORMAL - DATA DA FOLHA: 01/10/2026
   ...")`. A página seguinte é o mesmo formulário com `lm=20`, `lm=40`...
3. A folha escolhida vem em JSON (`transparencia/flhrel053json.php?prc=...&etd=...&d1=<nº>`): `item1`, `item2`...
   com servidor ("000010-10-NOME"), cargo ("106-VEREADOR"), regime, lotação e `sal_bruto` (o bruto; o líquido não é
   publicado). A data de admissão também vem e não é lida.

Fica só a folha mensal: a de TIPO NORMAL cuja descrição não fala em suplementar, complementar, férias, décimo ou
rescisão; se sobrar mais de uma no mês, a que diz "NORMAL" (senão a primeira da lista).
"""

from __future__ import annotations

import html
import json
import re
from datetime import date
from urllib.parse import urlencode, urljoin, urlsplit

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._repasse import links

EMPRESAS = ("outra:primaxonline.com.br",)
EMPRESA = "primaxonline"
RAIZ = "https://www1.primaxonline.com.br/contabil"
PAGINAS_DA_LISTA = 3    # 20 folhas por página: 60 folhas cobrem mais de 12 meses, com férias e suplementares
_FORA = re.compile(r"SUPLEMENT|COMPLEMENT|FERIAS|DECIMO|13 ?O|RESCIS|ADIANT|ABONO")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# --- 1. Achar o relatório ------------------------------------------------------------------------------------------

def eh_relatorio(url: str) -> bool:
    return "primaxonline.com.br" in url and "/flhrel053.php" in url


def portais(pagina: str, base: str) -> list[str]:
    """As páginas de entrada dos portais da transparência da Primax (`transparencia*.primaxonline.com.br`)."""
    out = []
    for u in links(pagina, base):
        h = urlsplit(u).netloc.lower()
        if h.startswith("transparencia") and h.endswith(".primaxonline.com.br") and f"https://{h}/" not in out:
            out.append(f"https://{h}/")
    return out


def achar_relatorio(orgao: dict, s: Sessao) -> str:
    link = (orgao.get("link") or "").strip()
    if eh_relatorio(link):
        return link
    site = (orgao.get("site") or "").strip()
    if not site:
        raise SemConsulta("o link não é o relatório da folha da Primax e o órgão não tem site")
    pagina = s.texto(site)
    for portal in portais(pagina, site):
        try:
            p = s.texto(portal)
        except ConnectionError:
            continue
        for u in links(p, portal):
            if eh_relatorio(u):
                return u
    raise SemConsulta("o site não leva ao relatório da folha da Primax (flhrel053.php)")


# --- 2. Ler o relatório --------------------------------------------------------------------------------------------

def ler_relatorio(pagina: str) -> tuple[str, str, str]:
    """(prc, etd, código da lista de folhas) da página do relatório."""
    prc = re.search(r'name="prc"[^>]*value="([^"]*)"', pagina)
    etd = re.search(r'name="etd"[^>]*value="([^"]*)"', pagina)
    qrw = re.search(r"pesquisa\('X2Zmbw==',\s*'([0-9a-f]+)'", pagina)
    if not (prc and etd and qrw) or not prc.group(1):
        raise SemConsulta("a página do relatório da Primax não traz o órgão e a lista de folhas")
    return prc.group(1), etd.group(1), qrw.group(1)


def ler_lista(pagina: str) -> list[tuple[str, str]]:
    """[(nº da folha, descrição)] de uma página da lista de folhas."""
    t = html.unescape(pagina or "").replace("\\/", "/")
    out = []
    for n, d in re.findall(r'valida\("_ffo","(\d+)","([^"]*)"\)', t):
        if (n, d) not in out:
            out.append((n, d))
    return out


def formulario_da_lista(pagina: str) -> dict:
    i = pagina.find("frmDefault")
    f = pagina[i:] if i >= 0 else pagina
    campos = {}
    for m in re.finditer(r"<input[^>]*>", f, re.I):
        t = m.group(0)
        n = re.search(r'name\s*=\s*"?([^"\s>]+)', t, re.I)
        tipo = re.search(r'type\s*=\s*"?(\w+)', t, re.I)
        v = re.search(r'value\s*=\s*(?:"([^"]*)"|([^\s>]+))', t, re.I)
        if n and tipo and tipo.group(1).lower() in ("hidden", "text"):
            campos[n.group(1)] = html.unescape((v.group(1) if v.group(1) is not None else v.group(2)) if v else "")
    return campos


def folhas_mensais(lista: list[tuple[str, str]]) -> dict[tuple[int, int], str]:
    """{(ano, mês): nº} da folha mensal de cada mês (pela data da folha)."""
    por_mes: dict[tuple[int, int], list[tuple[str, str]]] = {}
    for n, d in lista:
        a = sem_acento(d)
        m = re.search(r"TIPO: ([A-Z/ ]+?) - DATA DA FOLHA: \d\d/(\d\d)/(\d{4})", a)
        if not m or not m.group(1).startswith("NORMAL"):
            continue
        desc = a[:m.start()]
        if _FORA.search(desc):
            continue
        por_mes.setdefault((int(m.group(3)), int(m.group(2))), []).append((n, desc))
    return {k: next((n for n, d in v if "NORMAL" in d), v[0][0]) for k, v in por_mes.items()}


def ler_folha(corpo: str) -> list[dict]:
    try:
        d = json.loads(corpo or "{}")
    except ValueError:
        return []
    out = []
    for k, v in (d.items() if isinstance(d, dict) else []):
        if not re.fullmatch(r"item\d+", k) or not isinstance(v, dict):
            continue
        out.append({"nome": re.sub(r"^\d+-\d+-", "", str(v.get("servidor") or "")),
                    "cargo": re.sub(r"^\d+-", "", str(v.get("cargo") or "")), "bruto": v.get("sal_bruto"),
                    "liquido": None, "situacao": re.sub(r"^\d+-", "", str(v.get("regime") or ""))})
    return out


class Primax:
    def __init__(self, relatorio: str, s: Sessao | None = None):
        self.relatorio, self.s = relatorio, s or Sessao(tempo=90)
        self.prc = self.etd = self.qrw = ""

    def abrir(self) -> None:
        self.prc, self.etd, self.qrw = ler_relatorio(self.s.texto(self.relatorio))

    def lista(self) -> list[tuple[str, str]]:
        url = f"{RAIZ}/cgi-bin/pesqgridpt.php?" + urlencode(
            {"obj": "X2Zmbw==", "qrw": self.qrw, "tit": "PESQUISA", "fgrid": "1"})
        pagina = self.s.texto(url)
        out = ler_lista(pagina)
        for i in range(1, PAGINAS_DA_LISTA):
            f = formulario_da_lista(pagina) | {"lm": str(20 * i)}
            pagina = self.s.texto(urljoin(RAIZ + "/", "cgi-bin/pesqgridpt.php"), f)
            mais = [x for x in ler_lista(pagina) if x not in out]
            if not mais:
                break
            out += mais
        return out

    def folha(self, numero: str) -> list[dict]:
        url = f"{RAIZ}/transparencia/flhrel053json.php?" + urlencode(
            {"prc": self.prc, "etd": self.etd, "d1": numero, "f1": "", "fca": "", "reg": ""})
        return ler_folha(self.s.texto(url))


def coletar(orgao: dict, meses: int, pr: Primax | None = None, hoje: date | None = None) -> tuple:
    if pr is None:
        s = Sessao(tempo=90)
        pr = Primax(achar_relatorio(orgao, s), s)
    pr.abrir()
    mensais = folhas_mensais(pr.lista())
    if not mensais:
        raise SemConsulta(f"a lista de folhas do relatório da Primax ({pr.relatorio}) não tem folha mensal")

    def buscar(ano: int, mes: int):
        n = mensais.get((ano, mes))
        return pr.folha(n) if n else []

    return percorrer(orgao, EMPRESA, pr.relatorio, meses, buscar, hoje=hoje)
