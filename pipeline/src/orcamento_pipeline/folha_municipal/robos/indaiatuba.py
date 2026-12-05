"""Robô da Prefeitura de Indaiatuba (SP): a consulta pede CPF e captcha (olhado em 05/12/2026).

A "Folha de Pagamento" (www.indaiatuba.sp.gov.br/administracao/rh/pessoal/folha-de-pagamento/) só abre depois de um
formulário com CPF, data de nascimento e nome da mãe de quem consulta ("de acordo com a Receita Federal") e um captcha
de imagem. O portal de transparência só aponta para essa página e para a tabela de padrão remuneratório dos cargos
(sem nomes). O robô não preenche dados de ninguém nem resolve captcha: o órgão fica sem consulta.
A Câmara está no robô cecam.
"""

from __future__ import annotations

from ..comum import SemConsulta

EMPRESAS = ("indaiatuba",)
MOTIVO = ("a Folha de Pagamento de Indaiatuba pede CPF, data de nascimento e nome da mãe de quem consulta, "
          "mais um captcha")


def coletar(orgao: dict, meses: int) -> tuple[list, dict]:
    raise SemConsulta(MOTIVO)
