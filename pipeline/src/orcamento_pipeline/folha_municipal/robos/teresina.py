"""Robô do portal da transparência da Prefeitura de Teresina (PI): transparencia.teresina.pi.gov.br/servidores.

Sem captcha nem login (achado em 05/12/2026). A página é um aplicativo que lê uma API JSON:
`POST /transparencia/servidores/?page=1&page_size=50` com o corpo
`{"ano": {"operator": "=", "value": 2026}, "mes": {"operator": "=", "value": 10},
  "quadro": {"operator": "like", "value": "MANDATO"}}` devolve a folha do mês do quadro "CARGO DE MANDATO ELETIVO"
(o prefeito e o vice). Cada registro traz nome, lotação, valores (`valorfixo`, `valorvariavel`, `valoreventual`,
`valorfuncao`, `valorindenizacao`, `valordiversos`), descontos (`valorirpf`, `valorprevidencia`, `valorredutor`,
`valoreventual_desconto`) e `valorliquido`; o campo `cargo` vem vazio. O cargo sai da lotação ("VICE PREFEITO - ..."
é o vice, "GABINETE DO PREFEITO" é o prefeito) ou, se a lotação não disser, do nome igual ao dos eleitos de 2024.
Bruto é a soma dos valores pagos; líquido é `valorliquido`.

A API às vezes ignora o filtro e devolve a folha inteira (milhões de linhas): o robô confere ano, mês e quadro de
cada linha e pede de novo quando o total vem grande demais.

A Câmara de Teresina tem portal próprio (transparencia.teresina.pi.leg.br), mas a folha de lá mostra só matrícula e
CPF, sem o nome: fica `sem-consulta` (robô semconsulta).
"""

from __future__ import annotations

import json
import re
import time

from ..comum import SemConsulta, eleitos_2024, so_letras
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("teresina",)
API = "https://transparencia.teresina.pi.gov.br/transparencia/servidores/?page={pagina}&page_size=50"
FONTE = "https://transparencia.teresina.pi.gov.br/servidores"
VALORES = ("valorfixo", "valorvariavel", "valoreventual", "valorfuncao", "valorindenizacao", "valordiversos")
TOTAL_MAX = 500     # mais que isso no quadro de mandato eletivo é sinal de que a API ignorou o filtro


def corpo(ano: int, mes: int) -> dict:
    return {"ano": {"operator": "=", "value": ano}, "mes": {"operator": "=", "value": mes},
            "quadro": {"operator": "like", "value": "MANDATO"}}


def cargo_de(r: dict, eleitos: dict[str, str]) -> str:
    lot = re.sub(r"\s+", " ", str(r.get("orgaoLotacao") or "")).upper()
    if re.search(r"VICE.?PREFEIT", lot):
        return "VICE-PREFEITO"
    if re.search(r"GABINETE DO PREFEIT", lot):
        return "PREFEITO"
    return str(r.get("cargo") or "").strip() or eleitos.get(so_letras(str(r.get("nome") or "")), "")


def linha(r: dict, eleitos: dict[str, str]) -> dict:
    """Só os campos que o robô usa (nome, cargo e valores)."""
    vals = [num(r.get(k)) for k in VALORES]
    bruto = round(sum(v for v in vals if v), 2) if any(v is not None for v in vals) else None
    return {"nome": r.get("nome"), "cargo": cargo_de(r, eleitos), "bruto": bruto, "liquido": num(r.get("valorliquido"))}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None,
            tentativas: int = 3) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Teresina não tem a folha da Câmara")
    s = s or Sessao(tempo=120)
    eleitos = {so_letras(nome): cargo.upper() for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"])}

    def pagina(ano, mes, n):
        for i in range(tentativas):
            st, _, b = s.pedir(API.format(pagina=n), json_corpo=corpo(ano, mes),
                               cabecalhos={"Accept": "application/json"})
            if st >= 400:
                raise ConnectionError(f"{API}: {st}")
            d = json.loads(b or b"{}")
            if int(d.get("total") or 0) <= TOTAL_MAX:
                return d
            time.sleep(3 * (i + 1))
        raise ConnectionError(f"a API de servidores de Teresina ignorou o filtro em {mes:02d}/{ano}")

    def buscar(ano, mes):
        out, n = [], 1
        while True:
            d = pagina(ano, mes, n)
            for r in d.get("data") or d.get("results") or []:
                if r.get("ano") == ano and r.get("mes") == mes and "MANDATO" in str(r.get("Quadro") or "").upper():
                    out.append(linha(r, eleitos))
            if d.get("last_page", True) or n >= int(d.get("number_of_pages") or 1):
                return out
            n += 1

    return percorrer(orgao, "teresina", FONTE, meses, buscar, hoje=hoje)
