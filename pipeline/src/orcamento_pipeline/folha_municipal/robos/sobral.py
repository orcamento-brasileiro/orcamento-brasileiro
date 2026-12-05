"""Robô do portal próprio da Prefeitura de Sobral (CE): transparencia.sobral.ce.gov.br/servidores.

O link do PNTP (`/index/cargoprefeitura`) é a lista de cargos; a folha nominal é a página "Servidores Públicos" do
mesmo portal (AngularJS, feito pela COTEC da prefeitura). A página lê URLs abertas em JSON, sem captcha nem login:
- `POST servidores/getCargos`: os cargos ({CARCOD, CARNOME}), com "PREFEITO" e "VICE-PREFEITO";
- `POST servidores/pesquisar` {cargo, ano, mes, pg}: os servidores daquele cargo no mês (nome, cargo, situação,
  `SALARIO_LIQUIDO`, `CODIGO`), 10 por página, e `mes_base`, o mês que a resposta mostra;
- `POST servidores/pesquisar` {id: CODIGO, ano, mes, fficomcod: mês}: o contracheque do mês, em `descontos`, uma
  lista de eventos com `FFICLASS` (1 = provento, 4 = desconto), descrição e valor. `fficomcod` é o número da folha:
  o do mês para a folha mensal (13 é o adiantamento do 13º, que fica de fora).
O bruto é a soma dos proventos; se ela não fechar com o líquido (bruto − descontos), vale líquido + descontos.
O robô pede só os cargos de mandato (comum.mandato). As respostas também trazem o CPF (no contracheque, inteiro),
data de admissão e lotação: o robô nunca lê o CPF.
A Câmara de Sobral não está neste portal (usa a Assesi).
"""

from __future__ import annotations

import json
from datetime import date

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("sobral",)
BASE = "https://transparencia.sobral.ce.gov.br/servidores/"


def _post(s: Sessao, acao: str, corpo: dict):
    st, _, r = s.pedir(BASE + acao, json_corpo=corpo, cabecalhos={"Accept": "application/json"})
    if st >= 400:
        raise ConnectionError(f"{BASE}{acao}: {st}")
    return json.loads(r)


def _mes_base(v) -> tuple[int, int] | None:
    p = str(v or "").split("/")
    return (int(p[1]), int(p[0])) if len(p) == 2 and p[0].isdigit() and p[1].isdigit() else None


def valores(eventos: list[dict], liquido: float | None) -> tuple[float | None, float | None]:
    """(bruto, líquido) do contracheque: proventos (FFICLASS 1) e descontos (FFICLASS 4)."""
    prov = sum(num(e.get("FFIVALOR")) or 0.0 for e in eventos if str(e.get("FFICLASS")) == "1")
    desc = sum(num(e.get("FFIVALOR")) or 0.0 for e in eventos if str(e.get("FFICLASS")) == "4")
    if not eventos:
        return None, liquido
    if liquido is None:
        return round(prov, 2), round(prov - desc, 2)
    if abs(prov - desc - liquido) < 0.05:
        return round(prov, 2), liquido
    return round(liquido + desc, 2), liquido


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Sobral não tem a folha da Câmara")
    s = s or Sessao()
    cargos = [c["CARCOD"] for c in _post(s, "getCargos", {})
              if mandato(c.get("CARNOME") or "") in ("prefeito", "vice-prefeito")]
    if not cargos:
        raise SemConsulta("a lista de cargos do portal de Sobral não tem prefeito nem vice-prefeito")

    def buscar(ano: int, mes: int) -> list[dict]:
        out = []
        for cargo in cargos:
            pg = 1
            while True:
                r = _post(s, "pesquisar", {"cargo": cargo, "ano": ano, "mes": mes, "pg": pg})
                if _mes_base(r.get("mes_base")) != (ano, mes):   # mês ainda sem folha: a resposta mostra outro
                    break
                dados = r.get("data") or []
                for x in dados:
                    liq = num(x.get("SALARIO_LIQUIDO"))
                    det = _post(s, "pesquisar", {"id": str(x["CODIGO"]), "ano": str(ano), "mes": str(mes),
                                                 "fficomcod": str(mes)})
                    bruto, liq = valores(det.get("descontos") or [], liq)
                    out.append({"nome": x.get("NOME"), "cargo": x.get("CARGO"), "bruto": bruto, "liquido": liq,
                                "situacao": x.get("SITUACAO") or ""})
                if not dados or pg * 10 >= int(r.get("total") or 0):
                    break
                pg += 1
        return out

    return percorrer(orgao, "sobral", BASE, meses, buscar, hoje=hoje)
