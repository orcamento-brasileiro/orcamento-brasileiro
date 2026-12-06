"""Robô do portal da Agência Plus (agenciaplus.com.br) na Prefeitura de Bacabal (MA): www.bacabal.ma.gov.br/pessoal.
Achado em 06/12/2026.

Sem captcha nem login. O formulário da página (exercício, mês e um termo que procura no nome ou no cargo) manda
para `/pessoal/<ano>/<mês>/<página>/<termo>`, que o robô pede direto: `/pessoal/2026/7/1/PREFEIT` traz o prefeito
e o vice do mês. A tabela tem matrícula, nome, cargo, lotação, admissão, carga horária, competência ("7/2026"),
bruto, descontos e líquido; a coluna de CPF está comentada no HTML (o robô tira os comentários antes de ler e
não a guarda). Mês sem folha: "Sua pesquisa por 10/2026 não retornou resultados". 50 linhas por página.
O termo também acha a lotação ("COMISSIONADO DO GABINETE DO PREFEITO"); só os cargos de mandato ficam.
"""

from __future__ import annotations

import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("agenciaplus",)
TERMO = {"prefeitura": "PREFEIT", "camara": "VEREAD"}


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    pagina = re.sub(r"<!--.*?-->", "", pagina, flags=re.S)
    out = []
    for c in linhas(pagina):
        if len(c) >= 10 and c[-4].strip() == f"{mes}/{ano}":
            out.append({"nome": c[1], "cargo": c[2], "bruto": c[-3], "liquido": c[-1]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    base = f"{u.scheme or 'https'}://{u.netloc}/pessoal"
    termo = TERMO[orgao["orgao"]]
    s = s or Sessao(pausa=0.5, tempo=60)

    def buscar(ano: int, mes: int) -> list[dict]:
        out, pag = [], 1
        while pag <= 20:
            pagina = s.texto(f"{base}/{ano}/{mes}/{pag}/{termo}")
            regs = ler(pagina, ano, mes)
            if not regs:
                break
            out += regs
            ultima = max([int(x) for x in re.findall(rf"/pessoal/{ano}/{mes}/(\d+)/", pagina)] or [pag])
            if pag >= ultima:
                break
            pag += 1
        return out

    return percorrer(orgao, "agenciaplus", f"{base}/<ano>/<mês>/1/{termo}", meses, buscar, hoje=hoje)
