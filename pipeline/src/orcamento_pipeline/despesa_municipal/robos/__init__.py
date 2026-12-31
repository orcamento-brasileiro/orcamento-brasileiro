"""Um robô de despesa por empresa de portal; cada arquivo desta pasta é um robô e o comando o acha sozinho.

O contrato de um robô:

    EMPRESAS = ("nucleogov",)   # os valores da coluna `empresa` do orgaos.csv (folha municipal) que ele atende

    def coletar(orgao: dict, ano: int) -> tuple[list[Despesa], dict]:
        # orgao: uma linha do orgaos.csv (uf, municipio, orgao, ibge, empresa, link, site...)
        # devolve os empenhos do ano com a fonte do recurso (comum.Despesa) e um resumo para o estado:
        # {"consulta": "<endereço do módulo de despesa>"}
        # levanta comum.SemConsulta se o portal não tiver a despesa com credor e fonte;
        # qualquer outra exceção vira "erro" no estado (um portal quebrado não para os outros).

Regras: usar comum.Http (pausa entre chamadas); nunca guardar CPF nem o nome de pessoa física (comum.credor);
captcha: parar e avisar o dono, não resolver.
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
