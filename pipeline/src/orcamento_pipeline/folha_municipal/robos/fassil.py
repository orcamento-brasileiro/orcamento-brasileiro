"""Robô da Fassil (fassilcloud.net): hospeda, em Mato Grosso, o "Portal da Transparência" da Fiorilli.

Os seis órgãos marcados `outra:fassilcloud.net` no PNTP (Campos de Júlio, Comodoro e Nossa Senhora do Livramento,
prefeitura e Câmara) usam o SCPI da Fiorilli num servidor da Fassil, cada cidade num endereço e numa porta própria
(`pmcomodoro.fassilcloud.net:865/transparencia/`, `pmcjmt.fassilcloud.net:879/transparenciacamara/`...). A página
`Servidores.aspx` é a mesma dos outros 542 órgãos da Fiorilli, então o robô usa o código de `robos/fiorilli.py`
(troca de mês pelo formulário, filtro da coluna Cargo, troca de exercício e, na Câmara, a entidade da Câmara).
Outros órgãos na mesma nuvem (Mirassol d'Oeste, Figueirópolis d'Oeste, `scpi-*.fassilcloud.com.br`) já estão
marcados `fiorilli` no PNTP e ficam com aquele robô.

O que muda aqui:
- o servidor é lento e às vezes fica fora do ar: o robô abre antes a página inicial (que também cria a sessão),
  e uma consulta que dá erro 500 (a Câmara de Comodoro responde "Erro no tempo de execução" depois de ~45 s)
  vira `erro` com duas tentativas, não três;
- as linhas saem com `empresa="fassil"`.
"""

from __future__ import annotations

import dataclasses
import re

from ..comum import Linha, SemConsulta
from . import fiorilli

EMPRESAS = ("outra:fassilcloud.net",)


class FiorilliFassil(fiorilli.Fiorilli):
    def __init__(self, url_base: str, http: fiorilli.Sessao | None = None):
        # duas tentativas, não três: um erro 500 deste servidor demora quase um minuto para chegar
        super().__init__(url_base, http or fiorilli.Sessao(pausa=0.5, tentativas=2, tempo=90))

    def abrir(self) -> str:
        # Primeiro a página inicial (rápida, e abre a sessão: sem ela a Câmara de Comodoro manda `Servidores.aspx`
        # para Erro.aspx depois de ~45 s); um servidor fora do ar falha aqui, sem esperar a consulta.
        st, _ = self.http.pedir(self.base + "Default.aspx", tentativas=1, tempo=60)
        if st >= 400:
            raise ConnectionError(f"a página inicial do portal respondeu com erro {st}")
        st, p = self.http.pedir(self.url)
        if re.search(r"(?i)/erro\.aspx", self.http.url_final):
            raise ConnectionError("o portal só abre a página de erro (Erro.aspx)")
        if st >= 500:
            raise ConnectionError(f"a consulta de servidores responde com erro {st} do servidor "
                                  "(\"Erro no tempo de execução\")")
        if st >= 400 or "gridPessoal" not in p:
            raise SemConsulta(f"sem a consulta de servidores do SCPI ({st}) em {self.url}")
        self._guardar(p)
        return p


def coletar(orgao: dict, meses: int, f: fiorilli.Fiorilli | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, e o resumo para o estado."""
    f = f or FiorilliFassil(fiorilli.base(orgao["link"]))
    linhas, resumo = fiorilli.coletar(orgao, meses, f)
    return [dataclasses.replace(x, empresa="fassil") for x in linhas], resumo
