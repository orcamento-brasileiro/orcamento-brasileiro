"""Robô do Portal IOP (portaliop.org.br): sites WordPress de Câmaras da Bahia (Canarana e Wagner).

O Portal IOP faz só o site da Câmara; a folha está no portal de outra empresa, citado no site:
- Câmara de Canarana: a página "Folha de pagamentos" (`/folha-de-pagamentos/`) mostra num iframe o relatório da
  Fator Sistemas (`transparencia.fatorsistemas.com.br/dados/folhapag.php?id=cm_canarana`);
- Câmara de Wagner: a página "Portal da transparência" liga para o relatório da IM Publicações
  (`impublicacoes.org/transparencia131/folhapag.php?id=ba_cm_wagner`).

O robô anda pelo site (o link e as páginas que falam de folha, pessoal ou transparência) até achar o endereço de um
portal que outro robô já lê, e passa a coleta a ele (`_procura.repassar`): as linhas saem com `empresa="portaliop"`.
"""

from __future__ import annotations

from ..comum import SemConsulta
from ._procura import procurar, repassar

EMPRESAS = ("outra:portaliop.org.br",)
EMPRESA = "portaliop"


def coletar(orgao: dict, meses: int, abrir_=None, robos: dict | None = None) -> tuple:
    url, vistos = procurar([orgao.get("link") or "", orgao.get("site") or ""], abrir_=abrir_)
    if not url:
        raise SemConsulta(f"o site não leva a um portal com a folha (páginas vistas: {len(vistos)})")
    return repassar(orgao, meses, url, EMPRESA, robos)
