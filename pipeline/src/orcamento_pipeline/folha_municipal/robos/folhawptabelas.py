"""Robô da página WordPress "Folha de Pessoal" com a folha inteira em tabelas, um bloco por mês (Prefeitura de Santa
Luzia do Norte, AL: `/portal-da-transparencia/folha-de-pessoal/`). A empresa não se identifica no site.

Sem captcha nem login: a página (uns 4 MB) traz, sob "FOLHA DE PESSOAL <ano>", uma aba por mês ("JANEIRO", ...,
"DEZEMBRO 13º"), cada uma com uma `<table>` cuja primeira linha é o cabeçalho: MATRICULA, SERVIDOR, CARGO, ORGAO,
(SALARIO BASE), BRUTO, gratificações, DESCONTOS e LIQUIDO (as colunas mudam de um mês para outro; o robô as acha pelo
nome). O texto "Recaptcha Error" da página é só uma mensagem do tema, sem formulário na folha.

O bruto é a coluna BRUTO e o líquido a LIQUIDO. A aba do 13º fica de fora. O robô baixa a página uma vez por coleta.
"""

from __future__ import annotations

import html as html_mod
import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("folhawptabelas",)
EMPRESA = "folhawptabelas"
MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _coluna(cab: list[str], *nomes: str) -> int | None:
    for i, c in enumerate(cab):
        if c.upper().replace(" ", "") in nomes:
            return i
    return None


def tabelas_por_mes(pagina: str) -> dict[tuple[int, int], list[dict]]:
    out: dict[tuple[int, int], list[dict]] = {}
    for m in re.finditer(r"<table\b.*?</table>", pagina or "", re.S | re.I):
        antes = pagina[:m.start()]
        anos = re.findall(r"FOLHA DE PESSOAL\s+(\d{4})", antes)
        rotulos = [_texto(x) for x in re.findall(r">([^<>]*[A-Za-z][^<>]*)<", antes[-3000:]) if _texto(x)]
        if not anos or not rotulos or rotulos[-1].upper() not in MESES:
            continue   # aba do 13º ou tabela fora do modelo
        chave = (int(anos[-1]), MESES.index(rotulos[-1].upper()) + 1)
        linhas = [[_texto(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
                  for tr in re.findall(r"<tr\b.*?</tr>", m.group(0), re.S | re.I)]
        if not linhas:
            continue
        cab = linhas[0]
        i_nome, i_cargo = _coluna(cab, "SERVIDOR"), _coluna(cab, "CARGO")
        i_bruto, i_liq = _coluna(cab, "BRUTO"), _coluna(cab, "LIQUIDO", "LÍQUIDO")
        if None in (i_nome, i_cargo, i_bruto, i_liq):
            continue
        regs = out.setdefault(chave, [])
        for r in linhas[1:]:
            if len(r) > max(i_nome, i_cargo, i_bruto, i_liq) and r[i_nome]:
                regs.append({"nome": r[i_nome], "cargo": r[i_cargo], "bruto": r[i_bruto], "liquido": r[i_liq]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    link = orgao.get("link") or ""
    if not link.startswith("http"):
        raise SemConsulta(f"link sem endereço: {link}")
    por_mes = tabelas_por_mes(s.texto(link))
    if not por_mes:
        raise SemConsulta(f"a página não tem tabela de folha por mês: {link}")
    return percorrer(orgao, EMPRESA, link, meses, lambda ano, mes: por_mes.get((ano, mes), []))
