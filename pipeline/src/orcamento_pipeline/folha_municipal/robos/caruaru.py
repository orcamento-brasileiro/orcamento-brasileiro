"""Robô do portal próprio da Câmara de Caruaru (PE): transparencia.caruaru.pe.leg.br/folha.

A página é PHP com uma tabela que lê três URLs em JSON, abertas, sem captcha nem login:
- `folha/anos` e `folha/meses/<ano>`: os anos e os meses publicados (o mês 13 é o 13º salário, que fica de fora);
- `folha/dados?ano=&mes=&busca=&page=&perPage=&ordenarPor=&ordenarDirecao=`: a folha do mês, paginada
  ({rows, total, page, perPage}); `busca` procura o trecho em nome, cargo, lotação e vínculo. Cada linha tem
  matrícula, nome, cargo, lotação, vínculo (`descricao`, "Eletivo"), admissão, `vencimentos` (o bruto),
  `descontos` e `valor_liquido_f` (o líquido, em texto "4.532,43").
O robô busca "VEREAD" e fica com quem tem cargo de mandato (comum.mandato); a busca também traz assessores dos
gabinetes ("GABINETE VEREADOR ..." é a lotação deles), que ficam de fora pelo cargo.
A resposta traz também o CPF inteiro, sem máscara: o robô nunca lê esse campo.
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("caruaru",)
BASE = "https://transparencia.caruaru.pe.leg.br/folha"
POR_PAGINA = 100


def _json(s: Sessao, url: str):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return json.loads(corpo)


def folha(s: Sessao, ano: int, mes: int) -> list[dict]:
    out, pagina = [], 1
    while True:
        q = urllib.parse.urlencode({"ano": ano, "mes": mes, "busca": "VEREAD", "page": pagina, "perPage": POR_PAGINA,
                                    "ordenarPor": "nome", "ordenarDirecao": "asc"})
        r = _json(s, f"{BASE}/dados?{q}")
        if r.get("erro"):
            raise ConnectionError(f"{BASE}/dados: {r['erro']}")
        linhas = r.get("rows") or []
        for x in linhas:
            out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("vencimentos"),
                        "liquido": x.get("valor_liquido_f"), "situacao": x.get("descricao") or ""})
        if not linhas or pagina * POR_PAGINA >= int(r.get("total") or 0):
            return out
        pagina += 1


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o portal da Câmara de Caruaru não tem a folha da prefeitura")
    s = s or Sessao()
    anos = {int(a) for a in _json(s, f"{BASE}/anos") if str(a).isdigit()}
    meses_do_ano: dict[int, set[int]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_do_ano:
            meses_do_ano[ano] = {int(m) for m in _json(s, f"{BASE}/meses/{ano}")}
        return folha(s, ano, mes) if mes in meses_do_ano[ano] else []

    return percorrer(orgao, "caruaru", BASE, meses, buscar, hoje=hoje)
