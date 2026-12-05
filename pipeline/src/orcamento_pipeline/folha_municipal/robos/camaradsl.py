"""Robô do portal de transparência da Câmara de Divino de São Lourenço (ES): transparencia.camaramunicipaldsl.com.br.

Sem captcha nem login (achado em 05/12/2026):
- `folhas-pagamento-servidores.php?unidade=VEREADOR&ano=AAAA` lista os vereadores do ano (nome, unidade, cargo,
  situação) com o link do detalhe de cada um;
- `detalhes-folha-servidor.php?matricula=N&ano=AAAA` traz uma tabela Mês, Vencimento, Descontos e Valor Líquido
  daquele ano. A página também mostra o CPF (mascarado); o robô não o lê.
O site é lento: um pedido por vereador e por ano, com pausa.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer
from ._tabela import texto

EMPRESAS = ("outra:camaramunicipaldsl.com.br",)
BASE = "https://transparencia.camaramunicipaldsl.com.br/"
MESES = {m: i for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                                     "setembro", "outubro", "novembro", "dezembro"], 1)}


def ler_lista(pagina: str) -> list[dict]:
    """Os servidores da lista: {matricula, nome, cargo}."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        m = re.search(r"matricula=(\w+)", tr)
        tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if m and len(tds) >= 3:
            out.append({"matricula": m.group(1), "nome": tds[0], "cargo": tds[2]})
    return out


def ler_detalhe(pagina: str) -> dict[int, tuple[str, str]]:
    """Mês → (vencimento, líquido)."""
    out = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        tds = [texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) >= 4 and tds[0].lower() in MESES:
            out[MESES[tds[0].lower()]] = (tds[1], tds[3])
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("este portal é só da Câmara de Divino de São Lourenço")
    s = s or Sessao(pausa=1.5, tempo=120)
    anos: dict[int, dict[int, list[dict]]] = {}

    def do_ano(ano: int) -> dict[int, list[dict]]:
        if ano not in anos:
            por_mes: dict[int, list[dict]] = {}
            for v in ler_lista(s.texto(f"{BASE}folhas-pagamento-servidores.php?unidade=VEREADOR&ano={ano}")):
                det = ler_detalhe(s.texto(f"{BASE}detalhes-folha-servidor.php?matricula={v['matricula']}&ano={ano}"))
                for mes, (bruto, liquido) in det.items():
                    por_mes.setdefault(mes, []).append(
                        {"nome": v["nome"], "cargo": v["cargo"], "bruto": bruto, "liquido": liquido})
            anos[ano] = por_mes
        return anos[ano]

    return percorrer(orgao, EMPRESAS[0], BASE + "folhas-pagamento-servidores.php?unidade=VEREADOR", meses,
                     lambda a, m: do_ano(a).get(m), vazios_max=12)
