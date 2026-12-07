"""Robô da página "Remuneração Nominal dos Servidores" (`/portal/portal-remuneracao-servidores`) dos portais PHP de
Câmaras do Maranhão (Fernando Falcão, São João do Carú: cm<cidade>.ma.gov.br). Achado em 06/12/2026; a empresa não se
identifica no site.

Sem captcha nem login. A página tem um formulário com `pesquisaMes` (01 a 12) e `pesquisaAno`, que volta a tabela do
mês inteira no HTML (o DataTables só pagina na tela): Período ("Setembro/2026"), Matrícula, Servidor, CPF (mascarado;
o robô não guarda), Cargo, Lotação, CH, Admissão, Vl. Bruto, Desconto e Vl. Líquido. O POST só é atendido com o
cookie de sessão da primeira visita à página (e o Referer dela); sem ele, a tabela volta vazia.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from .cidadaopi import MESES

EMPRESAS = ("cmremuneracaoma",)
CAMINHO = "/portal/portal-remuneracao-servidores"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def endereco(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}{CAMINHO}"


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    """As linhas do mês pedido: {nome, cargo, bruto, liquido}. Linha de outro período fica de fora."""
    i = pagina.find("<table")
    if i < 0:
        return []
    cab, out = None, []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina[i:], re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if cab is None:
            cab = [sem_acento(c).upper() for c in cels]
            continue
        if len(cels) != len(cab):
            continue
        r = {k: v for k, v in zip(cab, cels) if k != "CPF"}
        m = re.match(r"([A-Z]+)\s*/\s*(\d{4})", sem_acento(r.get("PERIODO", "")).upper())
        if not m or (int(m.group(2)), MESES.get(m.group(1))) != (ano, mes):
            continue
        out.append({"nome": r.get("SERVIDOR", ""), "cargo": r.get("CARGO", ""), "bruto": r.get("VL. BRUTO"),
                    "liquido": r.get("VL. LIQUIDO")})
    return out


def anos(pagina: str) -> set[int]:
    sel = re.search(r'<select[^>]*name="pesquisaAno".*?</select>', pagina, re.S | re.I)
    return {int(x) for x in re.findall(r'value="(\d{4})"', sel.group(0))} if sel else set()


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = endereco(orgao.get("link") or "")
    s = s or Sessao(pausa=0.5, tempo=60)
    primeira = s.texto(url)   # abre a sessão (cookie) que o POST exige
    if 'name="pesquisaMes"' not in primeira:
        raise SemConsulta(f"sem o formulário da remuneração nominal em {url}")
    publicados = anos(primeira)

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in publicados:
            return []
        pagina = s.texto(url, {"pesquisaMes": f"{mes:02d}", "pesquisaAno": str(ano), "botao_pesquisar": "Pesquisar"},
                         cabecalhos={"Referer": url})
        return ler(pagina, ano, mes)

    return percorrer(orgao, "cmremuneracaoma", url, meses, buscar, hoje=hoje)
