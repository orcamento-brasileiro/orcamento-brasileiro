"""Robô sem rede para os órgãos que já foram olhados à mão e não têm consulta usável da remuneração.

Um órgão entra aqui pela correção do mapa (correcoes.csv) com a empresa `sem-consulta` e o motivo, que diz a
empresa ou o portal e o que falta (só PDF, captcha, login, sem cargo, folha vazia...). O robô não visita nada: só
devolve o motivo como "sem-consulta", para o órgão sair de "ainda sem robô" no pendentes.csv. Se o portal mudar, basta
trocar a correção para a empresa do robô certo (ou apagá-la) e rodar a coleta de novo.
"""

from __future__ import annotations

from ..comum import SemConsulta, ler_csv
from ..mapa import CORRECOES

EMPRESAS = ("sem-consulta",)


def motivo(orgao: dict, caminho=CORRECOES) -> str:
    """O motivo da última correção do órgão (a que vale no mapa, que aplica as correções em ordem)."""
    achado = ""
    for c in ler_csv(caminho):
        if str(c.get("ibge")) == str(orgao.get("ibge")) and c.get("orgao") == orgao.get("orgao"):
            achado = (c.get("motivo") or "").strip()
    return achado


def coletar(orgao: dict, meses: int) -> tuple[list, dict]:
    raise SemConsulta(motivo(orgao) or "olhado à mão: sem consulta da remuneração por cargo e mês")
