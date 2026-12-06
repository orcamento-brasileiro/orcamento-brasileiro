"""Robô provisório do portal novo da Kalana (`kalana.com.br/transparencia/<CNPJ>/0000/servidores`): prefeituras e Câmaras de Alagoas.

Vários sites de Alagoas (de modelos diferentes) não têm a folha: abrem num iframe, ou num link, o portal da Kalana,
um por CNPJ do órgão. Em 06/12/2026 o portal respondia 503 a qualquer página, com o aviso "Manutenção programada"
e a volta prevista para segunda-feira, 07/12/2026; por isso a leitura da folha ainda não foi escrita (não deu para
ver a página).

Este robô só confirma o endereço (o `link` da correção é a página de servidores da Kalana) e devolve `erro` com o
motivo: o portal fora do ar, ou no ar mas ainda sem leitura. Quando o portal voltar, escreva aqui a leitura e rode
`coletar --robo kalanacnpj` de novo: os órgãos já estão ligados.

Não é o robô `kalana` (portal antigo, `transparencia.<cidade>.al.gov.br/servidores/servidoresjson.php`): nos órgãos
ligados aqui o portal antigo existe, mas responde `null` em todos os meses (2024 a 2026, conferido em 06/12/2026); a
folha passou para o portal novo, por CNPJ.
"""

from __future__ import annotations

import re

from ..comum import SemConsulta
from ._mensal import Sessao

EMPRESAS = ("kalanacnpj",)
_URL = re.compile(r"https?://(?:www\.)?kalana\.com\.br/transparencia/(\d{14})/")


def cnpj(link: str) -> str:
    m = _URL.match(link or "")
    if not m:
        raise SemConsulta(f"link fora do portal da Kalana: {link}")
    return m.group(1)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(tentativas=1)
    link = orgao.get("link") or ""
    cnpj(link)
    st, _, corpo = s.pedir(link)
    texto = corpo.decode("utf-8", "replace")
    if st >= 500 or "Manutenção" in texto:
        raise ConnectionError(f"o portal da Kalana está fora do ar ({st}, manutenção anunciada até 07/12/2026): {link}")
    raise ConnectionError(f"o portal da Kalana respondeu {st}, mas a leitura da folha ainda não foi escrita: {link}")
