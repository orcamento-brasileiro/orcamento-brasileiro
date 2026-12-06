"""Robô do portal próprio da Prefeitura de Itacoatiara (AM): transparencia.itacoatiara.am.gov.br/folha-pagamento/.
Achado em 06/12/2026.

Sem captcha nem login. A página (WordPress) aceita na URL `ano_competencia`, `mes_competencia` (1 a 12) e `nome`
(trecho do nome) e devolve a tabela do mês: ANO, MÊS, NOME, DEPARTAMENTO ("GP GABINETE DO PREFEITO"), PROVENTO,
DESCONTO e LÍQUIDO. Sem o nome, o mês vem inteiro (uns 7 mil nomes, 5 MB). Não há coluna de cargo: o robô procura
cada eleito de 2024 da prefeitura (prefeito e vice, pelo arquivo do TSE) pelas duas primeiras palavras do nome e
fica só com as linhas de nome idêntico, como o fiorilli. Mês sem folha publicada volta a tabela vazia (aí, o mês
conta como não publicado). A Câmara de Itacoatiara usa outro portal.
"""

from __future__ import annotations

import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento, so_letras
from ._mensal import Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("itacoatiara",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
DA_PREFEITURA = ("PREFEITO", "VICE-PREFEITO")


def ler(pagina: str, ano: int, mes: int) -> list[dict]:
    """[{nome, provento, liquido}] das linhas do mês pedido."""
    out = []
    for c in linhas(pagina, so_corpo=False):
        if len(c) == 7 and c[0] == str(ano) and sem_acento(c[1]) == MESES[mes - 1]:
            out.append({"nome": c[2], "bruto": c[4], "liquido": c[6]})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal da Prefeitura de Itacoatiara não tem a folha da Câmara")
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    url = f"{u.scheme or 'https'}://{u.netloc}{u.path or '/folha-pagamento/'}"
    eleitos = [(c, n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c in DA_PREFEITURA]
    if not eleitos:
        raise SemConsulta("a folha não tem cargo e não há os eleitos de 2024 (TSE) para achar pelo nome")
    s = s or Sessao(pausa=0.5, tempo=90)

    def buscar(ano: int, mes: int) -> list[dict]:
        out = []
        for cargo, nome in eleitos:
            busca = " ".join(sem_acento(nome).split()[:2])
            q = urllib.parse.urlencode({"ano_competencia": ano, "mes_competencia": mes, "nome": busca})
            for r in ler(s.texto(f"{url}?{q}"), ano, mes):
                if so_letras(r["nome"]) == so_letras(nome):
                    out.append({**r, "cargo": f"{cargo} (pelo nome, TSE 2024)"})
        return out

    return percorrer(orgao, "itacoatiara", url, meses, buscar, hoje=hoje)
