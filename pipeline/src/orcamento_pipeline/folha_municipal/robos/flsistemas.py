"""Robô da FL Sistemas (flsistemas.net/folha/recursoshumanos/?codigom=<órgão>): Câmaras do Ceará.

O link do órgão abre uma grade Scriptcase ("recursoshumanos") com o mês corrente da folha: matrícula, nome, data de
admissão, modalidade, natureza, cargo, lotação, proventos, salário base, situação e competência ("11/2026"). A grade
também traz uma coluna escondida com o CPF inteiro, sem máscara: o robô não a lê (só pega, das células, nome,
cargo, proventos, situação e competência, pelos ids `id_sc_field_<campo>_<linha>`), e nada da página é guardado.

Sem captcha nem login. A grade guarda o estado na sessão (cookie e `script_case_init` da página) e muda por AJAX:
`POST index.php` com `nmgp_opcao=ajax_navigate`, `script_case_init`, `opc` e `parm` devolve JSON com o HTML novo:
- `opc=muda_qt_linhas`, `parm=200`: 200 linhas por página (a Câmara tem umas 30 pessoas);
- `opc=grid_search`, `parm=compete_DYN_eq_DYN_MM/AAAA`: o filtro "Competência" da grade, que troca o mês.

Proventos vira o bruto; a grade não mostra o líquido. Cada linha é uma pessoa no mês.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date
from urllib.parse import urlsplit

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:flsistemas.net",)
EMPRESA = "flsistemas"
CAMPOS = ("nome", "cargo", "totproventos", "situacao", "competencia")   # nunca "cpf"
_CELULA = re.compile(r'<span id="id_sc_field_(' + "|".join(CAMPOS) + r')_(\d+)"[^>]*>(.*?)</span>', re.S)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def ler_grade(h: str) -> list[dict]:
    """As linhas da grade: {nome, cargo, totproventos, situacao, competencia}, sem o CPF."""
    linhas: dict[int, dict] = {}
    for campo, i, valor in _CELULA.findall(h or ""):
        linhas.setdefault(int(i), {})[campo] = _texto(valor)
    return [linhas[i] for i in sorted(linhas)]


def html_do_ajax(corpo: str) -> str:
    try:
        r = json.loads(corpo)
    except ValueError:
        return corpo
    return " ".join(str(x.get("value") or "") for x in r.get("setValue") or [])


class Grade:
    def __init__(self, link: str, s: Sessao | None = None):
        p = urlsplit(link)
        if "flsistemas.net" not in p.netloc:
            raise SemConsulta(f"link fora da FL Sistemas: {link}")
        self.link = link
        self.ajax = f"{p.scheme or 'https'}://{p.netloc}{p.path.rsplit('/', 1)[0]}/index.php"
        self.s = s or Sessao(tempo=60)
        self.init = ""

    def abrir(self) -> str:
        p = self.s.texto(self.link)
        m = re.search(r'name="script_case_init" value="(\d+)"', p)
        if not m:
            raise SemConsulta(f"{self.link} não é a grade de recursos humanos da FL Sistemas")
        self.init = m.group(1)
        self.navegar("muda_qt_linhas", "200")
        return p

    def navegar(self, opc: str, parm: str) -> str:
        return html_do_ajax(self.s.texto(self.ajax, {"nmgp_opcao": "ajax_navigate", "script_case_init": self.init,
                                                     "opc": opc, "parm": parm},
                                         cabecalhos={"X-Requested-With": "XMLHttpRequest"}))

    def mes(self, ano: int, mes: int) -> list[dict]:
        comp = f"{mes:02d}/{ano}"
        return [x for x in ler_grade(self.navegar("grid_search", f"compete_DYN_eq_DYN_{comp}"))
                if x.get("competencia") == comp]


def coletar(orgao: dict, meses: int, g: Grade | None = None, hoje: date | None = None) -> tuple:
    g = g or Grade(orgao["link"])
    g.abrir()

    def buscar(ano: int, mes: int):
        return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("totproventos"), "liquido": None,
                 "situacao": x.get("situacao", "")} for x in g.mes(ano, mes)]

    return percorrer(orgao, EMPRESA, orgao["link"], meses, buscar, hoje=hoje)
