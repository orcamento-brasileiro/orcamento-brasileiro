"""Robô para órgão de site próprio que estava fora do ar quando foi olhado à mão (lote G2, 06/12/2026).

Um órgão entra aqui pela correção do mapa (correcoes.csv) com a empresa `site-fora-do-ar`, o link do portal da folha e
o motivo (com os horários em que não respondeu). A cada coleta o robô visita o link uma vez:
- se continua fora do ar (sem resposta ou erro 5xx), o órgão fica `erro`, com o status e o motivo;
- se responde, o órgão fica `sem-consulta` dizendo que o site voltou e precisa ser olhado de novo (e ligado ao robô
  certo).
Assim o órgão não some da conta e não fica marcado como fora do ar sem que alguém tenha tentado de novo.
"""

from __future__ import annotations

from ..comum import SemConsulta
from .semconsulta import motivo
from ._mensal import Sessao

EMPRESAS = ("site-fora-do-ar",)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0, tempo=60)
    link = (orgao.get("link") or "").strip()
    por_que = motivo(orgao)
    try:
        st, _, _ = s.pedir(link)
    except Exception as e:   # sem resposta: continua fora do ar
        raise ConnectionError(f"{link}: {type(e).__name__}: {e}; {por_que}".rstrip("; ")) from None
    if st >= 500:
        raise ConnectionError(f"{link}: {st}; {por_que}".rstrip("; "))
    raise SemConsulta(f"o site voltou a responder ({st} em {link}): olhar de novo e ligar ao robô certo; antes: "
                      f"{por_que}")
