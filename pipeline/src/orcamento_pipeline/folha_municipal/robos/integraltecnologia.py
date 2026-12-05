"""Robô do portal da Integral Tecnologia (transparencia.integraltecnologia.tec.br), achado em 12/2026 na Câmara de
Caucaia (CE), no link "Despesa com pessoal" do site da Câmara.

O portal é Angular e lê uma API aberta (api.transparencia.integraltecnologia.tec.br), sem captcha nem login. Cada
órgão é uma "entidade" com um número, que é o fim do link (`transparencia.integraltecnologia.tec.br/3`):
- `entidade`: a lista das entidades (em 12/2026: Câmara de Caucaia, previdência de Caucaia e de Pacatuba, e uma de
  teste);
- `entidade/meses/<entidade>`: os meses publicados, "MMAAAA" (o mês 13 é o 13º e o 14 o adiantamento do 13º, que
  ficam de fora);
- `funcionario/<entidade>/<MM>/<AAAA>`: a folha do mês inteira (uma lista), com matrícula, nome, órgão, setor,
  cargo, `provento` (o bruto), `desconto` e `liquido`. Não há CPF.
O portal não filtra por cargo: a folha vem toda e só os cargos de mandato (comum.mandato) ficam.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:integraltecnologia.tec.br",)
API = "https://api.transparencia.integraltecnologia.tec.br/"


def entidade(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    m = re.search(r"/(\d+)/?$", u.path)
    if not u.netloc.endswith("integraltecnologia.tec.br") or not m:
        raise SemConsulta(f"link sem o número da entidade da Integral Tecnologia: {link}")
    return m.group(1)


def _json(s: Sessao, url: str):
    st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    return json.loads(corpo)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    ent = entidade(orgao["link"])
    publicados = {(int(c[2:]), int(c[:2])) for c in _json(s, API + f"entidade/meses/{ent}")
                  if re.fullmatch(r"\d{6}", str(c))}

    def buscar(ano: int, mes: int) -> list[dict]:
        if (ano, mes) not in publicados:
            return []
        return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("provento"),
                 "liquido": x.get("liquido"), "situacao": x.get("setor") or ""}
                for x in _json(s, API + f"funcionario/{ent}/{mes:02d}/{ano}")]

    return percorrer(orgao, "outra:integraltecnologia.tec.br", f"{API}funcionario/{ent} (entidade {ent})", meses,
                     buscar, hoje=hoje)
