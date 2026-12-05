"""Robô da Prefeitura de Barueri (SP): a consulta pede a identificação de quem consulta (olhado em 05/12/2026).

O link do PNTP (www.barueri.sp.gov.br/Transparencia/Demonstrativos.aspx, "Remuneração de Agentes Públicos") manda
para `Identificacao.aspx`, que pede CPF, nome completo, e-mail e telefone de quem consulta antes de mostrar a folha.
O robô não preenche dados de ninguém: o órgão fica sem consulta. A Câmara está no robô cecam.
"""

from __future__ import annotations

from ..comum import SemConsulta

EMPRESAS = ("barueri",)
MOTIVO = ("a Remuneração de Agentes Públicos de Barueri pede CPF, nome, e-mail e telefone de quem consulta "
          "(Identificacao.aspx)")


def coletar(orgao: dict, meses: int) -> tuple[list, dict]:
    raise SemConsulta(MOTIVO)
