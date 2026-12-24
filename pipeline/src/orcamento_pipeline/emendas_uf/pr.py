"""Paraná: o painel das emendas estaduais, da Secretaria do Desenvolvimento Social com a da Fazenda, de 2024 em diante.

A consulta do painel é um formulário que devolve uma tabela HTML com uma linha por emenda: deputado, valor previsto, entidade,
cidade, situação e "valor realizado", que vem do sistema financeiro da Fazenda. O painel não explica essa palavra. Comparada
emenda a emenda com o CSV da Fazenda (empenhado e pago em cada ano), ela é o pago: a única emenda paga só em parte (2025.A0111,
R$ 125 mil empenhados e R$ 100 mil pagos) aparece como R$ 100 mil, e há emendas empenhadas com realizado zero.
O CSV só tem 2025 e 2026 e não mostra o que foi pago depois do fim do ano; por isso o painel vale mais.
O CNPJ da entidade só serve para saber que ela não é uma pessoa: não sai daqui.
"""

from __future__ import annotations

import html
import re

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_da_coluna

PAINEL = "https://www.social.pr.gov.br/emendas"
CONSULTA = PAINEL + "/lstConsulta.php"
INICIO = 2024                  # o painel não tem 2023
COLUNAS = 20
AUTOR, NUMERO, FUNCAO, PREVISTO, CNPJ, ENTIDADE, MUNICIPIO, REALIZADO = 1, 2, 6, 7, 8, 9, 12, 17
META = {"nome": "Paraná", "fonte": "Governo do Paraná: painel das emendas parlamentares estaduais", "url": PAINEL, "pago": True, "pix": False}
NOTA = ("No Paraná, as emendas do painel do governo vão todas para entidades sociais, como as Apaes, para comprar equipamentos e veículos. "
        "Não há dados de 2023. O valor pago é o que o painel chama de \"valor realizado\".")
APELIDOS = {"paulo-gomes-junior": "Paulo Gomes da Tv"}


def celulas(linha: str) -> list[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td\b[^>]*>(.*?)</td>", linha, re.S)]


def tabela(t: str) -> list[list[str]]:
    """As linhas da tabela que são de uma emenda (as outras são título e totais)."""
    return [cs for cs in map(celulas, re.findall(r"<tr\b[^>]*>(.*?)</tr>", t, re.S)) if len(cs) == COLUNAS]


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    hoje = ee.dt.date.today().year
    saida = []
    for ano in range(INICIO, hoje + 1):
        dados = f"nAno={ano}&strDeputado=&nEmenda=&nCNPJ=&strInstituicao=&cbOrdem=1&cbTodos=S".encode()
        b = ee.baixar(CONSULTA, ee.PASTA / "PR" / f"{ano}.html", forcar or ano >= hoje - 1, dados=dados)
        linhas = tabela(b.decode("utf-8", "replace"))
        if not linhas and ano < hoje:
            raise ValueError(f"PR {ano}: o painel não devolveu nenhuma emenda")
        for l in linhas:
            saida.append(ee.Linha("PR", ano, l[AUTOR], False, cidade_da_coluna(l[MUNICIPIO], "PR", ibge_de), 1, ee.area(l[FUNCAO]), False,
                                  ee.numero(l[PREVISTO]), ee.numero(l[REALIZADO]), l[NUMERO], ee.recebedor(l[ENTIDADE], l[CNPJ])))
    return saida
