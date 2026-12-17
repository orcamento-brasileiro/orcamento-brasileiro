"""De onde veio o dinheiro de um pagamento, pela fonte do recurso no padrão do Tesouro Nacional (STN).

Desde 2023 a STN padronizou as fontes de recurso para a União, os estados e os municípios (Portaria STN 710/2021 e
seguintes). O código tem três dígitos de fonte, precedidos de um dígito do exercício (1 = recurso do ano, 2 = de anos
anteriores) e, às vezes, seguidos de um código de acompanhamento (CO) de quatro dígitos. Os que interessam aqui:

- 500–502: recursos não vinculados (o caixa da própria prefeitura);
- 540–544: Fundeb (impostos e as três complementações da União);
- 550–553, 569, 570: FNDE e convênios da União na educação; 571: convênios dos estados;
- 600–606, 631: SUS e convênios da União na saúde; 621, 632: do governo do estado;
- 660, 665: assistência social da União; 661: do estado;
- 700, 704, 707–709, 711: convênios, royalties e outras transferências da União; 701, 705: dos estados;
- **706: transferência especial da União** (a emenda individual federal "Pix", art. 166-A, I, da Constituição);
- **710: transferência especial dos estados** (a emenda estadual "Pix", onde a Constituição do estado prevê);
- 572, 754: operações de crédito (empréstimos);
- 750–759, 800–802: recursos próprios com destino certo (iluminação pública, multas, taxas, previdência dos servidores).

A emenda com finalidade definida (convênio, fundo a fundo) não tem fonte própria: o Tesouro pede o código de
acompanhamento 3110 (emendas individuais) ou 3120 (de bancada) junto da fonte do convênio ou do SUS, e muitos entes
põem "EMENDA" na descrição da fonte detalhada. Por isso a classificação olha os três: o código, o acompanhamento e a
descrição. O resultado é a posição em FONTES (a mesma lista de São Paulo, pagamentos_sp.py), para a página da cidade
ler todos os estados do mesmo jeito.
"""

from __future__ import annotations

import re

from . import pagamentos as pb
from .pagamentos_sp import (CREDITO, EMENDA_ESTADO, EMENDA_UNIAO, EMENDA_VEREADOR, ESTADO, FONTES, FUNDEB, OUTRAS,
                            PROPRIO, UNIAO)

__all__ = ["FONTES", "classificar", "partes"]

DA_UNIAO = {550, 551, 552, 553, 569, 570, 576, 600, 601, 602, 603, 604, 605, 606, 631, 660, 665, 700, 704, 707, 708, 709, 711, 715}
DO_ESTADO = {571, 621, 622, 632, 661, 701, 705}
CREDITOS = {572, 634, 754}
PROPRIOS = {500, 501, 502, 750, 751, 752, 753, 755, 756, 757, 758, 759, 800, 801, 802}
FUNDEBS = {540, 541, 542, 543, 544}
# Códigos de acompanhamento da execução (CO) das emendas: 3110 individuais, 3120 de bancada (STN).
CO_EMENDA = {"3110", "3120"}

_EMENDA = re.compile(r"\bEMENDA|TRANSFERENCIA ESPECIAL")
_UNIAO = re.compile(r"\bUNIAO\b|FEDERA|\bFNDE\b|\bFNAS\b|\bFNS\b|SALARIO.?EDUCACAO|166-A")
_ESTADO = re.compile(r"\bESTAD|DOS ESTADOS")


def partes(codigo: str) -> tuple[int | None, str]:
    """"1500000100" -> (500, "0001"); "15003110" -> (500, "3110"); "500" -> (500, ""). O primeiro dígito, quando há
    mais de três, é o do exercício (1 ou 2) e fica de fora."""
    d = re.sub(r"\D", "", codigo or "")
    if len(d) == 3:
        return int(d), ""
    if len(d) >= 4 and d[0] in "12":
        return int(d[1:4]), d[4:8]
    return None, ""


def classificar(codigo: str, descricao: str = "", co: str | None = None) -> int:
    """A posição em FONTES de um pagamento com esta fonte (código no padrão da STN, com ou sem o dígito do exercício e o
    acompanhamento), a descrição da fonte e, se vier à parte, o código de acompanhamento."""
    fonte, acompanhamento = partes(codigo)
    co = (co or acompanhamento or "").strip()
    d = pb._sem_acento(descricao or "")
    if fonte == 706:
        return EMENDA_UNIAO
    if fonte == 710:
        return EMENDA_ESTADO
    if co in CO_EMENDA or _EMENDA.search(d):
        if fonte in DO_ESTADO or (_ESTADO.search(d) and not _UNIAO.search(d)):
            return EMENDA_ESTADO
        if fonte in DA_UNIAO or _UNIAO.search(d):
            return EMENDA_UNIAO
        if fonte in PROPRIOS:
            return EMENDA_VEREADOR   # emenda ao orçamento da própria cidade, com dinheiro dela
        return EMENDA_UNIAO if co in CO_EMENDA else OUTRAS
    if fonte in FUNDEBS:
        return FUNDEB
    if fonte in PROPRIOS:
        return PROPRIO
    if fonte in CREDITOS:
        return CREDITO
    if fonte in DA_UNIAO:
        return UNIAO
    if fonte in DO_ESTADO:
        return ESTADO
    if fonte is None and d:   # só a descrição, como na capital de SP
        if "FUNDEB" in d:
            return FUNDEB
        if _UNIAO.search(d):
            return UNIAO
        if _ESTADO.search(d):
            return ESTADO
    return OUTRAS
