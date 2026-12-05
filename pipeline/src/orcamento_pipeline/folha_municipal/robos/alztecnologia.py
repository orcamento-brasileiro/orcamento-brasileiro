"""Robô do portal de folha da ALZ Tecnologia (Prefeitura de Jequié, BA): folhajequie.alztecnologia.com.br.

Sem captcha nem login (achado em 05/12/2026): `POST /load_servidores.php` com mes, ano, nome e situacao devolve a
tabela do mês (HTML, latin-1): Nome, Situação, Matrícula, Cargo, Função, Lotação, Salário Base, Salário Líquido,
Carga Horária, Admissão, Rescisão. `nome=%` traz a folha inteira (4,5 MB); não há filtro de cargo. Não há CPF nem o
bruto: o robô grava o "Salário Base" como bruto (para prefeito e vice é o subsídio) e o líquido da tabela.
"""

from __future__ import annotations

import html
import re

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:alztecnologia.com.br",)
URL = "https://folhajequie.alztecnologia.com.br/load_servidores.php"


def _celulas(linha: str) -> list[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]


def ler(pagina: str) -> list[dict]:
    out = []
    corpo = pagina.split("<tbody>", 1)[-1]
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S):
        c = _celulas(tr)
        if len(c) < 8 or not re.search(r"PREFEIT|VEREAD", c[3] + c[4], re.I):
            continue
        out.append({"nome": c[0], "cargo": c[3] or c[4], "bruto": c[6], "liquido": c[7], "situacao": c[1]})
    # um mês publicado sem eleito ainda conta como publicado
    return out or ([{"nome": "", "cargo": ""}] if "<tbody>" in pagina and "<td" in corpo else [])


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da ALZ é só da folha da Prefeitura de Jequié")
    s = s or Sessao(pausa=2, tempo=180)

    def buscar(ano, mes):
        st, _, corpo = s.pedir(URL, {"mes": str(mes), "ano": str(ano), "nome": "%", "situacao": ""})
        if st >= 400:
            raise ConnectionError(f"{URL} {mes}/{ano}: {st}")
        return ler(corpo.decode("latin-1"))

    return percorrer(orgao, "outra:alztecnologia.com.br", URL, meses, buscar)
