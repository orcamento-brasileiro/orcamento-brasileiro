"""Um robô por empresa de portal. Cada arquivo desta pasta é um robô e o comando o acha sozinho.

O contrato de um robô (ver betha.py como exemplo e docs/folha-municipal.md, "Como fazer um robô novo"):

    EMPRESAS = ("fiorilli",)        # os valores da coluna `empresa` do orgaos.csv que este robô atende

    def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
        # orgao: uma linha do orgaos.csv (uf, municipio, orgao, ibge, empresa, link, site...)
        # devolve os eleitos dos últimos `meses` meses publicados (comum.Linha) e um resumo para o estado:
        # {"consulta": "...", "ultimo_mes": "AAAA-MM", "meses_publicados": N, "cargos": "PREFEITO; VEREADOR"}
        # levanta comum.SemConsulta se o portal não tiver remuneração por mês com cargo e valor;
        # qualquer outra exceção vira "erro" no estado (um portal quebrado não para os outros).

Regras: só pedir ao portal os cargos de mandato (comum.mandato), quando o portal deixar filtrar; nunca guardar CPF;
nunca contornar captcha — a exceção é a IPM/Atende.Net (ipm.py), que resolve o Turnstile pelo CapSolver, decisão de
05/12/2026; usar comum.Http (pausa entre chamadas, novas tentativas).
"""

from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType


def carregar() -> dict[str, ModuleType]:
    """{nome do robô: módulo}, um por arquivo desta pasta."""
    robos = {}
    for m in pkgutil.iter_modules(__path__):
        if not m.name.startswith("_"):
            robos[m.name] = importlib.import_module(f"{__name__}.{m.name}")
    return robos
