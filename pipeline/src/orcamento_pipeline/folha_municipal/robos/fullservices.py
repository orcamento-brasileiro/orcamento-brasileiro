"""Robô da Full Services (full.services): sites WordPress de prefeituras e Câmaras da Paraíba.

A Full Services faz só o site. A folha fica no portal de outra empresa, que já tem robô, e o robô passa a coleta a
ele (como o robô da Softcam):
- Elmar Tecnologia (`transparencia.elmartecnologia.com.br/...?ctx=<código>`): a página "Folha de Pessoal" da Câmara
  de Rio Tinto leva direto à folha; a "Portal da Transparência" de Gurinhém tem links da Elmar com o código da
  prefeitura (201083). O site da Câmara de Gurinhém não tem o código, mas o robô da Elmar acha o da Câmara trocando o
  primeiro dígito do da prefeitura (101083) e confere pelo nome da entidade. → `robos/elmar.py`.
- Publicsoft (`portaldatransparencia.publicsoft.com.br/sistemas/ContabilidadePublica/<código>/folha-pagamento`): a
  "Folha de Pessoal" da Câmara de Pilar. → `robos/publicsoft.py`.

O robô lê o link do PNTP e o site do órgão; se nenhum dos dois levar a um portal com robô, lê também as páginas do
outro órgão da cidade (prefeitura ou Câmara) que estejam no `orgaos.csv`, só para achar o código da Elmar.
"""

from __future__ import annotations

import html
import re

from ..comum import ORGAOS, SemConsulta, ler_csv
from . import elmar, publicsoft
from ._mensal import Sessao
from ._repasse import repassar

EMPRESAS = ("outra:full.services",)
EMPRESA = "fullservices"
_PUBLICSOFT = re.compile(r"https?://portaldatransparencia\.publicsoft\.com\.br/[^\s\"'<>]+")


def paginas(orgao: dict) -> list[str]:
    return list(dict.fromkeys(u.strip() for u in (orgao.get("link"), orgao.get("site"))
                              if (u or "").strip().startswith("http")))


def vizinho(orgao: dict) -> dict | None:
    for o in ler_csv(ORGAOS):
        if o["ibge"] == orgao.get("ibge") and o["orgao"] != orgao["orgao"]:
            return o
    return None


def ler(urls: list[str], s: Sessao) -> str:
    texto = ""
    for u in urls:
        try:
            st, _, corpo = s.pedir(u)
        except ConnectionError:
            continue
        if st < 400:
            texto += html.unescape(corpo.decode("utf-8", "replace"))
    return texto


def destino(texto: str) -> tuple[str, object, str] | None:
    m = _PUBLICSOFT.search(texto)
    if m:
        return m.group(0), publicsoft.coletar, "Publicsoft"
    cods = elmar.codigos(texto)
    if cods:
        return elmar.PORTAL.format(ctx=cods[0]), elmar.coletar, "Elmar"
    return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, vizinhos: bool = True) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    d = destino(ler(paginas(orgao), s))
    antes = ""
    if not d and vizinhos and (v := vizinho(orgao)):
        texto = ler(paginas(v), s)
        cods = elmar.codigos(texto)
        if cods:
            d = elmar.PORTAL.format(ctx=cods[0]), elmar.coletar, "Elmar"
            antes = f"o site não tem o link da folha; o do(a) {v['orgao']} leva ao "
    if not d:
        raise SemConsulta(f"o site não leva a um portal de folha com robô ({', '.join(paginas(orgao))})")
    link, robo, nome = d
    return repassar(orgao, meses, link, robo, nome, EMPRESA, antes=antes)
