"""Passar a coleta a outro robô (como faz o robô da Softcam): para as empresas que só fazem o site do órgão e levam a
folha para o portal de outra empresa, que já tem robô.

Não é um robô (o nome começa com "_"): `robos.carregar` o pula.

`repassar` chama o robô do destino com o endereço achado no site, fica só com os cargos do órgão (o portal pode ser
o do município inteiro), troca a `empresa` das linhas pela do robô que repassou e diz no resumo para onde foi.
"""

from __future__ import annotations

import dataclasses
from typing import Callable

from ..comum import Linha, SemConsulta
from ._mensal import DO_ORGAO


def repassar(orgao: dict, meses: int, link: str, robo: Callable, nome: str, empresa: str,
             antes: str = "") -> tuple[list[Linha], dict]:
    """`antes`: o que explicar no começo da coluna `consulta` (por exemplo, por que o portal original não serviu)."""
    try:
        linhas, resumo = robo({**orgao, "link": link}, meses)
    except SemConsulta as e:
        raise SemConsulta(f"{antes}{nome} ({link}): {e}") from None
    quero = DO_ORGAO[orgao["orgao"]]
    fora = sum(x.mandato not in quero for x in linhas)
    linhas = [dataclasses.replace(x, empresa=empresa) for x in linhas if x.mandato in quero]
    consulta = f"{antes}{nome} ({link}): {resumo.get('consulta', '')}"
    if fora:
        consulta += f"; {fora} linhas de mandato do outro órgão ficaram de fora"
    return linhas, {**resumo, "consulta": consulta, "cargos": "; ".join(sorted({x.cargo for x in linhas}))}
