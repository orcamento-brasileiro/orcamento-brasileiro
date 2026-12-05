"""Robô do portal próprio da Prefeitura de Mauá (SP): sistemas.maua.sp.gov.br/Portaldatransparencia/Servidores.

Sem captcha nem login (achado em 05/12/2026). A consulta é um formulário GET:
`/Portaldatransparencia/Servidores/Filtrar?selectMes=M&selectAno=AAAA&selectVinculo=<código>&txtNome=&selectCargo=
&selectSituacao=&selectSecretaria=&field=&order=`. A página volta com a tabela Nome, Vínculo, Cargo, Situação,
Secretaria, Salário Bruto e Salário Líquido (e uma linha de total no fim). Os vínculos de mandato são
"CARGO ELETIVO (PREF)" e "CARGO ELETIVO (VICE)"; o robô lê os códigos deles na lista do formulário.
A Câmara tem outro portal (Citynex/GPMod), que não é este robô.
"""

from __future__ import annotations

import re
import urllib.parse

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import linhas, texto

EMPRESAS = ("maua",)
BASE = "https://sistemas.maua.sp.gov.br/Portaldatransparencia/Servidores"


def vinculos(pagina: str) -> list[str]:
    sel = re.search(r'name="selectVinculo".*?</select>', pagina, re.S)
    if not sel:
        return []
    return [v for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', sel.group(0))
            if v and "ELETIVO" in sem_acento(texto(t))]


def ler(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina):
        if len(c) >= 7 and c[0] and not re.match(r"^\d+ registros?$", c[0]):
            out.append({"nome": c[0], "cargo": c[2], "situacao": c[3], "bruto": c[5], "liquido": c[6]})
    return out


def folha(s, codigos: list[str], ano: int, mes: int) -> list[dict]:
    out = []
    for v in codigos:
        q = urllib.parse.urlencode({"field": "", "order": "", "selectMes": mes, "selectAno": ano, "txtNome": "",
                                    "selectVinculo": v, "selectCargo": "", "selectSituacao": "",
                                    "selectSecretaria": ""})
        out += ler(s.texto(f"{BASE}/Filtrar?{q}"))
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Mauá não tem a folha da Câmara")
    s = s or Sessao()
    codigos = vinculos(s.texto(BASE))
    if not codigos:
        raise SemConsulta("o formulário de servidores de Mauá não tem o vínculo de cargo eletivo")
    return percorrer(orgao, "maua", BASE, meses, lambda a, m: folha(s, codigos, a, m), hoje=hoje)
