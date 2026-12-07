"""Robô do portal Portal Legislativo (`transparencia.<cidade>.<uf>.portallegislativo.net`), achado em 05/12/2026 na
Câmara de Exu (PE).

Sem captcha nem login: `POST /folha.php` com camara, anoPesquisa, mesPesquisa, tipoPesquisa=1, vinculoServidor=0,
nomeServidor e pagina traz a folha do mês: Nome, Matrícula, Cargo, Lotação e o total de vantagens (bruto). Não há
líquido nem CPF. O código da Câmara (`camara`) vem do formulário da página inicial.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:portallegislativo.net",)


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("portallegislativo.net"):
        raise SemConsulta(f"o link não é do Portal Legislativo: {link}")
    return f"https://{u.netloc}"


def ler(pagina: str) -> list[dict]:
    return [{"nome": c[0], "cargo": c[2], "bruto": c[-1], "liquido": None}
            for c in linhas(pagina, so_corpo=False) if len(c) == 5 and re.search(r"\d,\d{2}$", c[4])]


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o Portal Legislativo é só da Câmara")
    b = base(orgao["link"])
    s = s or Sessao()
    inicio = s.texto(b + "/")
    m = re.search(r'name="camara"[^>]*value="(\d+)"', inicio) or re.search(r'value="(\d+)"[^>]*name="camara"', inicio)
    camara = m.group(1) if m else "2"

    def buscar(ano, mes):
        out, pagina = [], 0
        while pagina < 20:
            regs = [r for r in ler(s.texto(b + "/folha.php", {
                "camara": camara, "anoPesquisa": ano, "mesPesquisa": mes, "tipoPesquisa": "1",
                "vinculoServidor": "0", "nomeServidor": "", "pagina": pagina})) if r not in out]
            if not regs:
                break
            out += regs
            pagina += 1
        return out

    return percorrer(orgao, "outra:portallegislativo.net", b + "/folha.php", meses, buscar)
