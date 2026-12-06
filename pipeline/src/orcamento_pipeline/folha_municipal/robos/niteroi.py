"""Robô da folha da Prefeitura de Niterói (RJ): o Portal da Transparência (transparencia.niteroi.rj.gov.br).

O site é um Angular (`#/folha-pagamento`) sobre a API do portal da DBSeller (CakePHP) em `/api/`, sem captcha nem
login (achado em 05/12/2026):
- `api/folha_pagamentos` (HTML): o seletor `#FiltroInstituicao` com as instituições ("31" = MUNICIPIO DE NITEROI);
- `api/folha_pagamentos/getAnos/<inst>` e `getMeses/<ano>/<inst>`: os anos e meses publicados (chave = número);
- `api/folha_pagamentos/getCargos/<ano>/<mês>/<inst>`: os cargos do mês ("PREFEITO", "PREFEITO EM EXERCICIO",
  "VICE-PREFEITO", ...);
- `POST api/folha_pagamentos/pesquisar` (instituicao, ano, mes, demitidos, cargo, lotacao, vinculo, matricula, nome,
  sidx, sord, page, rows): `{"rows": [{id, nome, cargo, lotacao, "ano/mes", cpf (mascarado), salarioBase,
  vinculo, totalBruto}]}`;
- `api/folha_pagamentos/view/<id>`: o detalhe, com "Total Bruto" e "Total Descontos" da folha de salário (os
  descontos obrigatórios).
O robô pede só os cargos de mandato de cada mês e, de cada pessoa, o detalhe: bruto = Total Bruto e líquido = Total
Bruto − Total Descontos. O CPF mascarado da lista não é lido.

A Câmara de Niterói tem o mesmo portal (cmntransparencia.niteroi.rj.gov.br), mas a folha da Câmara nele para em
08/2023; o órgão continua ligado ao robô do Fiorilli.

A leitura do portal é a do robô `dbseller` (o mesmo portal em outras cidades); aqui ficam o endereço e a
instituição fixos de Niterói.
"""

from __future__ import annotations

from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao
from .dbseller import XHR, coletar_portal, instituicao, ler_detalhe  # noqa: F401  (usadas também pelos testes)

EMPRESAS = ("niteroi",)
SITE = "https://transparencia.niteroi.rj.gov.br/"
INSTITUICAO = {"prefeitura": "MUNICIPIO DE NITEROI"}


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") not in INSTITUICAO:
        raise SemConsulta("o portal da Prefeitura de Niterói não tem a folha atual da Câmara")
    s = s or Sessao(pausa=0.8, tempo=90)
    inst = instituicao(s.texto(SITE + "api/folha_pagamentos"), INSTITUICAO[orgao["orgao"]])
    if not inst:
        raise SemConsulta(f"o portal não lista a instituição {INSTITUICAO[orgao['orgao']]}")
    return coletar_portal(orgao, meses, SITE, inst, EMPRESAS[0], s, hoje)
