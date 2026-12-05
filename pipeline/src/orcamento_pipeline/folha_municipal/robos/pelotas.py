"""Robô do portal da transparência da Prefeitura de Pelotas (RS): transparencia.pelotas.rs.gov.br.

O PNTP guardou o endereço antigo (site.pelotas.com.br/transparencia/...), que hoje leva para a página inicial. A
consulta nova, sem captcha nem login (achada em 05/12/2026):
1. `GET /recursos-humanos/salarios` lista as referências no campo `form_id_simulacao` ("Prefeitura - Novembro de
   2026" = 12085; as folhas de 13º ficam de fora), de 2016 em diante.
2. `GET /recursos-humanos/salarios/salarios-relacao?form_ano=AAAA&form_id_simulacao=<id>&form_nome=&form_cargo=Prefeito`
   traz um cartão por pessoa (matrícula, nome, cargo, lotação) com o link do extrato
   (`.../salarios-extrato-vencimento/<id>/<pessoa>`); o robô pede só "Prefeito" e "Vice Prefeito".
3. O extrato traz as verbas, o TOTAL BRUTO e o TOTAL LÍQUIDO do mês. Não há CPF nas páginas.
A Câmara de Pelotas não está neste portal.
"""

from __future__ import annotations

import html
import re

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:pelotas.com.br",)
BASE = "https://transparencia.pelotas.rs.gov.br/recursos-humanos/salarios"
CARGOS = ("Prefeito", "Vice Prefeito")
MESES = {m: i for i, m in enumerate(["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO",
                                     "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"], 1)}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def referencias(pagina: str) -> dict[tuple[int, int], str]:
    """{(ano, mês): id} das folhas mensais da Prefeitura."""
    out = {}
    for v, texto in re.findall(r'<option value="(\d+)"[^>]*>\s*([^<]+?)\s*</option>', pagina):
        m = re.fullmatch(r"PREFEITURA - (\w+) DE (\d{4})", sem_acento(texto).strip())
        if m and m.group(1) in MESES:
            out.setdefault((int(m.group(2)), MESES[m.group(1)]), v)
    return out


def cartoes(pagina: str) -> list[dict]:
    out = []
    for c in re.findall(r'<article class="salario-card">(.*?)</article>', pagina, re.S):
        link = re.search(r'<h2>\s*<a[^>]+href="([^"]+salarios-extrato-vencimento/[^"]+)"[^>]*>(.*?)</a>', c, re.S)
        cargo = re.search(r"<strong>Cargo</strong>\s*<span>(.*?)</span>", c, re.S)
        if link and cargo:
            out.append({"nome": _texto(link.group(2)), "cargo": _texto(cargo.group(1)), "extrato": html.unescape(link.group(1))})
    return out


def totais(pagina: str) -> tuple[str | None, str | None]:
    t = _texto(pagina)
    b = re.search(r"TOTAL BRUTO:\s*([\d.,]+)", t)
    li = re.search(r"TOTAL L[IÍ]QUIDO:\s*([\d.,]+)", t)
    return (b.group(1) if b else None), (li.group(1) if li else None)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Pelotas não tem a folha da Câmara")
    s = s or Sessao()
    refs = referencias(s.texto(BASE))
    if not refs:
        raise SemConsulta(f"sem referências mensais em {BASE}")

    def buscar(ano, mes):
        ident = refs.get((ano, mes))
        if not ident:
            return []
        out = []
        for cargo in CARGOS:
            pag = s.texto(f"{BASE}/salarios-relacao?form_ano={ano}&form_id_simulacao={ident}&form_nome="
                          f"&form_cargo={cargo.replace(' ', '+')}")
            for c in cartoes(pag):
                bruto, liquido = totais(s.texto(c["extrato"]))
                out.append({"nome": c["nome"], "cargo": c["cargo"], "bruto": bruto, "liquido": liquido})
        return out or [{"nome": "", "cargo": ""}]   # mês publicado, sem eleito achado

    return percorrer(orgao, "outra:pelotas.com.br", BASE, meses, buscar, volta=36)
