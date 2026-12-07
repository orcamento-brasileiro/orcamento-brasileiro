"""Robô do portal próprio da Prefeitura de Santo André (SP): www.santoandre.sp.gov.br/transparencia/wp_psa_folha_v3/.

A página "Folha de Pagamento" (nome, cargo, ano e mês) lê, pelo `js/folha.js`, um `consultabll.php` que responde em
JSON, sem captcha nem login (achado em 05/12/2026):
- `?tip_opcao=list_cargo`: os nomes dos cargos ("PREFEITO", "VICE-PREFEITO", "ASSESSOR ESPECIAL DO PREFEITO"...);
- `?tip_opcao=list_ano` e `?tip_opcao=list_mes&num_ano=AAAA`: os anos (desde 2017) e os meses publicados ("01".."11");
- `?tip_opcao=write_funcionario_2&num_ano=AAAA&num_mes=MM&dsc_cargo=<cargo>`: uma string com a tabela HTML do mês
  (Funcionário, Cargo, Categoria, Salário Base/Subsídios e Salário Líquido; a última linha é o total). Sem CPF.
O robô pede só os cargos de mandato (prefeito e vice). O bruto é o "Salário Base/Subsídios". A Câmara de Santo André
tem outro portal (GPMod).
"""

from __future__ import annotations

import json
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer
from ._tabela import linhas

EMPRESAS = ("santoandre",)
BASE = "https://www.santoandre.sp.gov.br/transparencia/wp_psa_folha_v3/"
API = BASE + "consultabll.php"
FONTE = BASE + "index.php"


def ler(tabela: str) -> list[dict]:
    out = []
    for c in linhas(tabela, so_corpo=False):
        if len(c) < 5 or c[0].startswith("Funcion") or c[0].startswith("Total"):
            continue
        out.append({"nome": c[0], "cargo": c[1], "bruto": num(c[3]), "liquido": num(c[4])})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da folha de Santo André só tem a Prefeitura")
    s = s or Sessao(pausa=1.0)
    cargos = [c.strip() for c in json.loads(s.texto(API + "?tip_opcao=list_cargo"))
              if mandato(c) in ("prefeito", "vice-prefeito")]
    if not cargos:
        raise SemConsulta("a lista de cargos da folha de Santo André não tem prefeito nem vice-prefeito")
    anos = {int(a) for a in json.loads(s.texto(API + "?tip_opcao=list_ano"))}
    meses_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_ano:
            meses_ano[ano] = {int(m) for m in json.loads(s.texto(f"{API}?tip_opcao=list_mes&num_ano={ano}"))}
        if mes not in meses_ano[ano]:
            return []
        regs = []
        for c in cargos:
            q = urllib.parse.urlencode({"tip_opcao": "write_funcionario_2", "num_ano": ano, "num_mes": f"{mes:02d}",
                                        "dsc_cargo": c})
            tabela = json.loads(s.texto(f"{API}?{q}"))
            regs += ler(tabela if isinstance(tabela, str) else "")
        return regs

    return percorrer(orgao, "santoandre", FONTE, meses, buscar)
