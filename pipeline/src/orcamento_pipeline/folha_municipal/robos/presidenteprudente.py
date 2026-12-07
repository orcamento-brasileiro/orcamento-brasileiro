"""Robô do portal próprio da Prefeitura de Presidente Prudente (SP): www.presidenteprudente.sp.gov.br/transparencia.

Sem captcha nem login (achado em 05/12/2026). A página `transparencia/1/funcionalismo/remuneracao/AAAA/M` (JSF) mostra
a folha inteira do mês do "Município de Presidente Prudente" (entidade 1; 2 e 0 são o Prudenprev, 3 e 4 fundação e
SASSOM), e o botão "Exportar para CSV" é um link fixo:
`GET transparencia/1/funcionalismo/remuneracao/csv/AAAA/M` → CSV com ";" (~1,5 MB), uma linha por pessoa
("Nome";"Cargo";Admissão;Remuneração Bruta;Categoria) seguida das linhas das verbas (;;;;;SUBSÍDIO;28.283,39 e
;;;;;DESCONTOS;-7.585,55). Mês ainda não publicado dá 404.
O bruto é a "Remuneração Bruta"; o líquido é ela mais a verba DESCONTOS (negativa). O prefeito vem como
"PREFEITO MUNICIPAL" e o vice como "VICE-PREFEITO", na categoria "PREFEITO E VICE". Sem CPF.
A Câmara tem outro portal (SCPI), que não é este robô.
"""

from __future__ import annotations

import csv
import io

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("presidenteprudente",)
BASE = "https://www.presidenteprudente.sp.gov.br/transparencia/1/funcionalismo/remuneracao"


def ler(texto: str) -> list[dict]:
    """As pessoas com cargo de mandato, com o bruto e o líquido (bruto + DESCONTOS)."""
    out, atual = [], None
    for c in csv.reader(io.StringIO(texto), delimiter=";"):
        if len(c) < 5:
            continue
        if c[0].strip():
            atual = None
            if mandato(c[1]):
                atual = {"nome": c[0].strip(), "cargo": c[1].strip(), "bruto": num(c[3]), "liquido": None,
                         "situacao": c[4].strip()}
                out.append(atual)
        elif atual is not None and len(c) >= 7 and sem_acento(c[5]).strip() == "DESCONTOS":
            d = num(c[6])
            if d is not None and atual["bruto"] is not None:
                atual["liquido"] = round(atual["bruto"] + d, 2)
    return out


def folha(s, ano: int, mes: int) -> list[dict]:
    st, _, corpo = s.pedir(f"{BASE}/csv/{ano}/{mes}")
    if st == 404:
        return []
    if st >= 400:
        raise ConnectionError(f"{BASE}/csv/{ano}/{mes}: {st}")
    return ler(corpo.decode("utf-8-sig", "replace"))


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje=None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Presidente Prudente não tem a folha da Câmara")
    s = s or Sessao(tempo=180)
    return percorrer(orgao, "presidenteprudente", BASE, meses, lambda a, m: folha(s, a, m), hoje=hoje)
