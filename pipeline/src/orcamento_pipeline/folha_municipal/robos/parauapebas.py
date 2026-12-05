"""Robô do portal próprio da Câmara de Parauapebas (PA): transparencia.parauapebas.pa.leg.br/rh/folha-de-pagamento/.

O link do PNTP (`/rh/tabela-remuneratoria/`) é a tabela de salários dos cargos; a folha nominal mensal é a página
"Folha de Pagamento" do mesmo portal (Django), sem captcha nem login:
- `GET /rh/folha-de-pagamento/`: o formulário com os anos (`ano`), os meses e os cargos (`cargo`, por código:
  "63" = VEREADOR);
- `GET /rh/folha-de-pagamento2csv/?ano=<ano>&cargo=<código>&lotacao=&mes=&nome=`: um CSV com o ano inteiro daquele
  cargo (com o mês vazio vêm todos os meses), colunas Ano, Mês, Matrícula, Nome, Cargo, Venc. Referência,
  Gratificações, Gratif. Pessoais, Auxílios, Férias, Redutor Constitucional, Descontos Legais, Remun. Líquida.
  Sem CPF. O mês 13 é o 13º salário e fica de fora.
O bruto é a soma das vantagens (vencimento, gratificações, gratificações pessoais, auxílios e férias) menos o
redutor constitucional (o corte do teto); bruto − descontos legais = líquido. O robô pede só os cargos de mandato.
"""

from __future__ import annotations

import csv
import html
import io
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("parauapebas",)
BASE = "https://transparencia.parauapebas.pa.leg.br/rh/"
VANTAGENS = ("Venc. Referência", "Gratificações", "Gratif. Pessoais", "Auxílios", "Férias")


def _opcoes(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(rf'<select[^>]*name="{nome}"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    return [(v, html.unescape(re.sub(r"\s+", " ", t)).strip())
            for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S) if v]


def ler_csv(texto: str) -> list[dict]:
    out = []
    for r in csv.DictReader(io.StringIO(texto.lstrip("﻿"))):
        if not str(r.get("Mês") or "").isdigit() or not 1 <= int(r["Mês"]) <= 12:
            continue
        bruto = sum(num(r.get(c)) or 0.0 for c in VANTAGENS) - (num(r.get("Redutor Constitucional")) or 0.0)
        out.append({"ano": int(r["Ano"]), "mes": int(r["Mês"]), "nome": r.get("Nome"), "cargo": r.get("Cargo"),
                    "bruto": round(bruto, 2), "liquido": r.get("Remun. Líquida"), "situacao": ""})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal da Câmara de Parauapebas não tem a folha da prefeitura")
    s = s or Sessao()
    pagina = s.texto(BASE + "folha-de-pagamento/")
    cargos = [v for v, t in _opcoes(pagina, "cargo") if mandato(t) == "vereador"]
    anos = {int(v) for v, _ in _opcoes(pagina, "ano") if v.isdigit()}
    if not cargos:
        raise SemConsulta("a lista de cargos da folha da Câmara de Parauapebas não tem vereador")
    por_ano: dict[int, list[dict]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in por_ano:
            por_ano[ano] = []
            for c in cargos:
                q = urllib.parse.urlencode({"ano": ano, "cargo": c, "lotacao": "", "mes": "", "nome": ""})
                por_ano[ano] += ler_csv(s.texto(BASE + "folha-de-pagamento2csv/?" + q))
        return [r for r in por_ano[ano] if r["mes"] == mes]

    return percorrer(orgao, "parauapebas", BASE + "folha-de-pagamento/", meses, buscar, hoje=hoje)
