"""Robô do portal da folha da Prefeitura de Maracanaú (CE): portaltransparencia.maracanau.ce.gov.br.

O PNTP apontava o Governo Transparente (1320490), que não tem a folha. A página "Portal da Transparência e Acesso à
Informação" do site da Prefeitura leva a portaltransparencia.maracanau.ce.gov.br ("Folha de Pagamento"), uma página
Vue sem captcha nem login:
- a página traz as listas dos filtros nos atributos `:src` dos `<b-form-select>` (secretaria, vínculo, cargo);
- `GET /listar?ano=&mes=&cargo=&page=` (com `X-Requested-With`) devolve a paginação do Laravel:
  `{"pages", "last_page", "data": [{matricula, nome, cpf (mascarado), situacao, secretaria, vinculo, cargo,
  tipo_pagamento, remuneracao_bruta, descontos, valor_rpps, liquido}]}`.
O robô pede só os cargos de prefeito e vice da lista e nunca lê o CPF.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("maracanau",)
BASE = "https://portaltransparencia.maracanau.ce.gov.br/"
MAX_PAGINAS = 20


def cargos(pagina: str) -> list[str]:
    """Os cargos de prefeito e vice do filtro "Cargo" da página."""
    m = re.search(r'name="cargo"[^>]*?:src="(\[.*?\])"', pagina, re.S)
    if not m:
        return []
    ops = json.loads(html.unescape(m.group(1)))
    return [o["value"] for o in ops if mandato(str(o.get("label") or o.get("value"))) in ("prefeito", "vice-prefeito")]


def linhas(resposta: dict) -> list[dict]:
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("remuneracao_bruta"),
             "liquido": x.get("liquido"), "situacao": " / ".join(str(x.get(k) or "").strip()
                                                                 for k in ("situacao", "tipo_pagamento"))}
            for x in resposta.get("data") or []]


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da folha da Prefeitura de Maracanaú não tem a folha da Câmara")
    s = s or Sessao(tempo=60, cabecalhos={"X-Requested-With": "XMLHttpRequest", "Referer": BASE})
    cs = cargos(s.texto(BASE))
    if not cs:
        raise SemConsulta("o filtro de cargos do portal não tem prefeito nem vice-prefeito")

    def buscar(ano: int, mes: int) -> list[dict]:
        regs = []
        for c in cs:
            for pag in range(1, MAX_PAGINAS + 1):
                q = urllib.parse.urlencode({"ano": ano, "mes": mes, "cargo": c, "page": pag})
                r = json.loads(s.texto(BASE + "listar?" + q))
                regs += linhas(r)
                if pag >= int(r.get("last_page") or 1):
                    break
        return regs

    return percorrer(orgao, "maracanau", BASE, meses, buscar, hoje)
