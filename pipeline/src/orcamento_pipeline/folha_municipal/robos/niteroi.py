"""Robô da folha da Prefeitura de Niterói (RJ): o Portal da Transparência (transparencia.niteroi.rj.gov.br).

O site é um Angular (`#/folha-pagamento`) sobre a API do portal da DBSeller (CakePHP) em `/api/`, sem captcha nem
login (achado em 05/12/2026):
- `api/folha_pagamentos` (HTML): o seletor `#FiltroInstituicao` com as instituições ("31" = MUNICIPIO DE NITEROI);
- `api/folha_pagamentos/getAnos/<inst>` e `getMeses/<ano>/<inst>`: os anos e meses publicados (chave = número);
- `api/folha_pagamentos/getCargos/<ano>/<mês>/<inst>`: os cargos do mês ("PREFEITO", "PREFEITO EM EXERCICIO",
  "VICE-PREFEITO", ...);
- `POST api/folha_pagamentos/pesquisar` (instituicao, ano, mes, demitidos, cargo, lotacao, vinculo, matricula, nome,
  sidx, sord, page, rows): `{"rows": [{id, nome, cargo, lotacao, "ano/mes", cpf (mascarado), salarioBase,
  vinculo, totalBruto}]}`;
- `api/folha_pagamentos/view/<id>`: o detalhe, com "Total Bruto" e "Total Descontos" da folha de salário (os
  descontos obrigatórios).
O robô pede só os cargos de mandato de cada mês e, de cada pessoa, o detalhe: bruto = Total Bruto e líquido = Total
Bruto − Total Descontos. O CPF mascarado da lista não é lido.

A Câmara de Niterói tem o mesmo portal (cmntransparencia.niteroi.rj.gov.br), mas a folha da Câmara nele para em
08/2023; o órgão continua ligado ao robô do Fiorilli.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import DO_ORGAO, Sessao, num, percorrer
from ._tabela import texto

EMPRESAS = ("niteroi",)
SITE = "https://transparencia.niteroi.rj.gov.br/"
INSTITUICAO = {"prefeitura": "MUNICIPIO DE NITEROI"}
XHR = {"X-Requested-With": "XMLHttpRequest"}


def instituicao(pagina: str, nome: str) -> str | None:
    i = pagina.find("FiltroInstituicao")
    if i < 0:
        return None
    for v, rotulo in re.findall(r"<option[^>]*value=\"([^\"]+)\"[^>]*>([^<]*)", pagina[i:pagina.find("</select>", i)]):
        if texto(rotulo).upper() == nome:
            return v
    return None


def ler_detalhe(pagina: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) da folha de salário do detalhe; líquido = Total Bruto − Total Descontos."""
    i = pagina.find("tipo-folha salario")
    parte = pagina[i:] if i >= 0 else pagina
    total = {}
    for rotulo, valor in re.findall(r"<td>\s*(?:<strong>)?\s*(Total Bruto|Total Descontos)\s*(?:</strong>)?\s*</td>"
                                    r"\s*<td[^>]*>.*?</td>\s*<td[^>]*>(.*?)</td>", parte, re.S):
        total.setdefault(rotulo, num(texto(valor)))
    bruto, desc = total.get("Total Bruto"), total.get("Total Descontos")
    return bruto, (round(bruto - desc, 2) if bruto is not None and desc is not None else None)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") not in INSTITUICAO:
        raise SemConsulta("o portal da Prefeitura de Niterói não tem a folha atual da Câmara")
    s = s or Sessao(pausa=0.8, tempo=90)
    api = SITE + "api/"
    inst = instituicao(s.texto(api + "folha_pagamentos"), INSTITUICAO[orgao["orgao"]])
    if not inst:
        raise SemConsulta(f"o portal não lista a instituição {INSTITUICAO[orgao['orgao']]}")
    anos = {int(a) for a in (json.loads(s.texto(f"{api}folha_pagamentos/getAnos/{inst}", cabecalhos=XHR)) or {})}
    quero = DO_ORGAO[orgao["orgao"]]
    meses_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_ano:
            d = json.loads(s.texto(f"{api}folha_pagamentos/getMeses/{ano}/{inst}", cabecalhos=XHR)) or {}
            meses_ano[ano] = {int(k) for k in (d if isinstance(d, dict) else {})}
        if mes not in meses_ano[ano]:
            return []
        d = json.loads(s.texto(f"{api}folha_pagamentos/getCargos/{ano}/{mes}/{inst}", cabecalhos=XHR)) or {}
        cargos = [c for c in (d.values() if isinstance(d, dict) else d) if mandato(c) in quero]
        out = [{"nome": "", "cargo": ""}]   # o mês está publicado, mesmo sem cargo de mandato
        for cargo in cargos:
            form = {"instituicao": inst, "ano": ano, "mes": mes, "demitidos": "0", "cargo": cargo, "lotacao": "",
                    "vinculo": "", "matricula": "", "nome": "", "sidx": "Servidor.nome", "sord": "asc", "page": "1",
                    "rows": "9999"}
            r = json.loads(s.texto(api + "folha_pagamentos/pesquisar", form, cabecalhos=XHR))
            for x in r.get("rows") or []:
                bruto, liquido = ler_detalhe(s.texto(f"{api}folha_pagamentos/view/{urllib.parse.quote(str(x['id']))}",
                                                     cabecalhos=XHR))
                out.append({"nome": x.get("nome"), "cargo": x.get("cargo"),
                            "bruto": bruto if bruto is not None else x.get("totalBruto"), "liquido": liquido,
                            "situacao": x.get("vinculo", "")})
        return out

    return percorrer(orgao, EMPRESAS[0], SITE + "#/folha-pagamento", meses, buscar, hoje=hoje)
