"""Robô do gestaofiscal.org (Câmaras do Piauí, como gestaofiscal.org/fronteiras/servidores), visto em 07/12/2026.

O gestaofiscal.org é o mesmo sistema da STS Informática (o rodapé leva o logo da STS), só que num endereço comum a
vários órgãos, com o órgão no caminho: `https://gestaofiscal.org/<cidade>/servidores`. As chamadas são as do robô
`sts`, que este módulo usa inteiro, com `<base>` = `https://gestaofiscal.org/<cidade>`:
1. `GET <base>/servidores?situacao_status=A` abre o formulário `form_servidores` com o `_token` da sessão (cookie,
   dado a todo visitante), os anos e os tipos de vínculo.
2. `POST <base>/servidores` com `_token`, ano, mês, `tipo_form=busca`, `situacao_status=A`, o vínculo "Eletivos",
   `offset` (tamanho da página) e `page` devolve a lista (CPF mascarado, nome, cargo, lotação) e "Total: N". Mês sem
   folha dá "Total: 0" (em Fronteiras, outubro/2026 ainda vazio em 07/12/2026).
3. O valor só está no Detalhe de cada pessoa: `GET <base>/servidores/detalhe?cpf=&matricula=&mes=&ano=`, com os
   códigos que a própria página põe no botão. A tabela "Tipo folha" separa Normal, 13º, férias: vale só a Normal.

CPF: o parâmetro `cpf` do Detalhe é o CPF em base64. Como no robô `sts`, o Detalhe só é pedido para os cargos de
mandato (vereador, vereador presidente) e o código fica só na memória durante a chamada: não é decodificado, gravado
nem posto em mensagem de erro. Os outros servidores da lista nunca têm o Detalhe aberto.
"""

from __future__ import annotations

import re
from datetime import date

from ..comum import Linha, SemConsulta
from . import sts

EMPRESAS = ("outra:gestaofiscal.org",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
_LINK = re.compile(r"^https?://(www\.)?gestaofiscal\.org/[a-z0-9\-_]+(/|$)", re.I)


def base_do_link(link: str) -> str:
    """'https://gestaofiscal.org/fronteiras/servidores' -> 'https://gestaofiscal.org/fronteiras'."""
    link = (link or "").strip()
    if not _LINK.match(link):
        raise SemConsulta(f"o link não é de um órgão do gestaofiscal.org: {link}")
    return sts.base_do_link(link)


def coletar(orgao: dict, meses: int, s: sts.Sts | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = base_do_link(orgao.get("link", ""))
    return sts.coletar(dict(orgao, link=base + "/servidores"), meses, s=s or sts.Sts(base), hoje=hoje)
