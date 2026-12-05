"""Robô da folha da Prefeitura de Campos dos Goytacazes (RJ): a "Consulta Pública de Servidores" do Portal do Servidor.

`sistemas.campos.rj.gov.br/area-do-servidor/consulta_publica_servidores` (Rails), sem captcha nem login (achado em
05/12/2026). A busca é por GET com `q[matricula]` e `q[nome]` (o nome é "contém") e devolve uma tabela de 25 linhas por
página com Matrícula, Referência ("11/2026"), Nome, Vínculo, Cargo/Função, Carga Horária, Lotação, Complemento,
Data Admissão, Total Bruto, Total Líquido e Total Descontos.

O portal só mostra a última folha (uma referência) e não filtra por cargo; a lista inteira tem mais de 20 mil linhas.
Por isso o robô procura pelo nome os eleitos de 2024 para prefeito e vice (lista do TSE) e guarda as linhas cujo cargo é
de prefeito ou vice-prefeito. Quem assumiu a prefeitura aparece com o cargo novo (em 11/2026, o vice eleito era o
PREFEITO). Cada coleta traz um mês; a matrícula não é guardada.
"""

from __future__ import annotations

import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("camposdosgoytacazes",)
BASE = "https://sistemas.campos.rj.gov.br/area-do-servidor/consulta_publica_servidores"


def url_busca(nome: str) -> str:
    return BASE + "?" + urllib.parse.urlencode({"utf8": "✓", "q[matricula]": "", "q[nome]": nome,
                                                 "commit": "Pesquisar"})


def ler_tabela(pagina: str) -> list[dict]:
    out = []
    for c in linhas(pagina):
        if len(c) < 12 or "/" not in c[1]:
            continue
        mes, ano = c[1].split("/", 1)
        out.append({"ref": (int(ano), int(mes)), "nome": c[2], "situacao": c[3], "cargo": c[4], "bruto": c[9],
                    "liquido": c[10]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a consulta pública de servidores de Campos dos Goytacazes é só da Prefeitura")
    nomes = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in ("PREFEITO", "VICE-PREFEITO")]
    if not nomes:
        raise SemConsulta("sem a lista de eleitos do TSE para procurar prefeito e vice pelo nome")
    s = s or Sessao(pausa=1.0, tempo=90)
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for nome in nomes:
        for r in ler_tabela(s.texto(url_busca(sem_acento(nome)))):
            por_mes.setdefault(r.pop("ref"), []).append(r)
    if not por_mes:
        raise SemConsulta("nenhum dos eleitos para prefeito e vice está na consulta pública de servidores")
    return percorrer(orgao, EMPRESAS[0], BASE, meses, lambda a, m: por_mes.get((a, m)), hoje=hoje, vazios_max=24)
