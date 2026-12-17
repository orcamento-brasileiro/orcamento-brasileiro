"""De onde veio o dinheiro de um pagamento, pela fonte do recurso no padrão do Tesouro Nacional (STN).

A classificação mora em fonte_recurso.py (a tabela inteira da STN, o código de acompanhamento das emendas e as
descrições). Este módulo fica só para quem já chama `classificar(codigo, descricao, co)`; código novo usa
`fonte_recurso.classe(codigo, co, descricao)`.
"""

from __future__ import annotations

from . import fonte_recurso as fr
from .fonte_recurso import FONTES

__all__ = ["FONTES", "classificar", "partes"]


def partes(codigo: str) -> tuple[int | None, str]:
    """"1500000100" -> (500, "0001"); "15003110" -> (500, "3110"); "500" -> (500, ""); o que não é fonte -> (None, "")."""
    fonte, co = fr.partes(codigo)
    return (int(fonte) if fonte else None), co


def classificar(codigo: str, descricao: str = "", co: str | None = None) -> int:
    """A posição em FONTES de um pagamento com esta fonte, descrição e (se vier à parte) código de acompanhamento."""
    return fr.classe(codigo, co or "", descricao)
