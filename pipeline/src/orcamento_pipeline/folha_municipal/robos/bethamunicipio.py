"""Robô da Câmara (ou prefeitura) cuja folha está no portal Betha do município inteiro, o mesmo do outro órgão.

Achado em 06/12/2026: o site da Câmara de São João Batista (SC) manda para o portal Betha da Prefeitura, onde a
consulta de remuneração traz também os vereadores ("10 - VEREADOR", "6 - PRESIDENTE DA CAMARA"); o de Antônio Carlos
(SC) tem o cargo "51-VEREADOR". O robô `betha` guarda todo cargo de mandato que o portal tiver, então, ligado a esse
portal, a Câmara ficaria também com o prefeito e o vice. Este robô usa o `betha` e fica só com os mandatos do órgão
(como o `softcam` faz com o Betha de Lauro Müller). Sem mandato do órgão no portal, o órgão fica `sem-consulta`: a
folha dele não está ali.
"""

from __future__ import annotations

import dataclasses

from ..comum import Linha, SemConsulta
from . import betha
from ._mensal import DO_ORGAO

EMPRESAS = ("betha-municipio",)


def coletar(orgao: dict, meses: int, b: betha.Betha | None = None) -> tuple[list[Linha], dict]:
    linhas, resumo = betha.coletar(orgao, meses, b)
    quero = DO_ORGAO[orgao["orgao"]]
    fora = sum(x.mandato not in quero for x in linhas)
    linhas = [dataclasses.replace(x, empresa=EMPRESAS[0]) for x in linhas if x.mandato in quero]
    if not linhas and resumo.get("meses_publicados"):
        raise SemConsulta(f"o portal Betha do município ({orgao['link']}) não traz folha de mandato da "
                          f"{orgao['orgao']} nos meses publicados (cargos de mandato: "
                          f"{resumo.get('cargos') or 'nenhum'})")
    consulta = str(resumo.get("consulta", ""))
    if fora:
        consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
    return linhas, {**resumo, "consulta": consulta, "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
