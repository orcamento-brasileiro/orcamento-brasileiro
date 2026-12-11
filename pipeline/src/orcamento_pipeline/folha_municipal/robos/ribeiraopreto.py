"""Robô da Prefeitura de Ribeirão Preto (SP): a consulta de remuneração do site tem captcha (Cloudflare Turnstile),
que dá para resolver com navegador real + CapSolver, como o `robos/ipm.py`.

Visto em 05/12/2026:
- www.ribeiraopreto.sp.gov.br/administracao/quadro-funcional-salarios-completo (o link do PNTP) é um formulário JSF
  (PrimeFaces) com empresa, secretaria, local, cargo (há "PREFEITO(A) MUNICIPAL" e "VICE-PREFEITO"), vínculo, nome, mês
  e ano, mas o botão Buscar só responde com o Cloudflare Turnstile resolvido (navegador real + CapSolver).
- A página irmã sem captcha (.../quadro-funcional-salarios, só empresa e nome) acha o nome no autocompletar, mas
  responde "Nenhum funcionário encontrado" para qualquer pessoa, até para o prefeito.
A Câmara de Ribeirão Preto publica a folha noutro servidor (transparencia.camararibeiraopreto.sp.gov.br/vencimentos/,
num iframe de www.camararibeiraopreto.sp.gov.br/consulta-remuneracao), que estava fora do ar (sem resposta na porta
443) nesse dia; a Câmara não está ligada a este robô.
"""

from __future__ import annotations

from ..comum import SemConsulta

EMPRESAS = ("ribeiraopreto",)
LINK = "https://www.ribeiraopreto.sp.gov.br/administracao/quadro-funcional-salarios-completo"


def coletar(orgao: dict, meses: int) -> tuple[list, dict]:
    if orgao.get("orgao") == "camara":
        raise SemConsulta("o portal de vencimentos da Câmara de Ribeirão Preto não respondia em 05/12/2026")
    raise SemConsulta("a consulta de remuneração da Prefeitura de Ribeirão Preto pede o captcha Cloudflare Turnstile "
                      "(a página sem captcha não acha ninguém)")
