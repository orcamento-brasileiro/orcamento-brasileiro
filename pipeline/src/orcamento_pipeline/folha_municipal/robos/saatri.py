"""Robô da Saatri (saatri.com.br): sites de prefeituras da Bahia (Anagé e Mulungu do Morro).

A Saatri faz o site da prefeitura; a folha, quando existe, está no portal de outra empresa:
- Anagé: a página "Pessoal" do site (`/transparencia/pessoal`) redireciona (HTTP 302) para
  `/transparencia/pessoal/folha-pagamento`, que redireciona para o relatório da IM Publicações
  (`impublicacoes.org/transparencia131/folhapag.php?id=ba_pm_anage`). O robô passa a coleta ao robô `impublicacoes`.
- Mulungu do Morro (06/12/2026): o portal da transparência (`transparencia.mulungudomorro.ba.gov.br`) tem o menu
  "Pessoal > Folha de Pagamento", mas o item não leva a lugar nenhum (`href="#"`), e o portal de gestão citado no site
  só tem receitas, despesas e diárias. Fica `sem-consulta`.

O robô anda pelo site (o link e as páginas que falam de folha, pessoal ou transparência), seguindo os
redirecionamentos, até achar o endereço de um portal que outro robô lê.
"""

from __future__ import annotations

from ..comum import SemConsulta
from ._procura import procurar, repassar

EMPRESAS = ("outra:saatri.com.br",)
EMPRESA = "saatri"


def coletar(orgao: dict, meses: int, abrir_=None, robos: dict | None = None) -> tuple:
    url, vistos = procurar([orgao.get("link") or "", orgao.get("site") or ""], abrir_=abrir_)
    if not url:
        raise SemConsulta("o site não publica a folha nominal: o menu \"Folha de Pagamento\" do portal da "
                          f"transparência não leva a nenhuma página ({len(vistos)} páginas vistas)")
    return repassar(orgao, meses, url, EMPRESA, robos)
