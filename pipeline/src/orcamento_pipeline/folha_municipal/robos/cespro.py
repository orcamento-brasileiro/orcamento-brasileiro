"""Robô dos órgãos com `empresa = outra:cespro.com.br` (Rio Grande do Sul).

A Cespro faz só o site de legislação desses órgãos: a folha de cada um está num sistema diferente, com link na página
de transparência do site (a coluna `link` do orgaos.csv) ou na página inicial. O robô procura nelas e passa a coleta ao
robô do sistema achado:

- Pronim TB da cidade360 (`webapp1-<cidade>.cidade360.cloud/pronimtb...`, às vezes escrito como texto, sem link):
  `robos/cidade360.py` (Câmara de Ibiraiaras);
- multi24h (`multi24h.<cidade>.rs.gov.br/multi24/sistemas/transparencia/?entidade=N`): `robos/multi24h.py`
  (Prefeitura e Câmara de Lindolfo Collor, Câmara de Pouso Novo, pelo link da página inicial do site); se o servidor
  não responder pelo esquema do link, o robô tenta o outro (http/https).

Os outros ficam de fora, com o motivo:
- portal GRP da Thema (`grp.<cidade>.rs.gov.br/transparencia/...#/`, Câmara de Candelária): a consulta de remuneração
  é uma API JSON (`/infra/apigw/transparencia/service/contabilidade/...`). Em 06/12/2026 ela respondia 500 a qualquer
  pedido, também no navegador: o robô confere a lista de referências e, com 500, levanta erro (o órgão fica `erro`, e
  outra coleta tenta de novo); se ela voltar, fica `sem-consulta` até alguém escrever o leitor;
- portal da Tche em GeneXus (`.../TransparenciaJavaEnvironment.../com.tche.transparencia.wfolha`, Câmara de Chapada):
  não há robô da Tche;
- só o quadro funcional anual em PDF, ou nada (Câmara de Charqueadas): `sem-consulta`.
As linhas saem com `empresa="cespro"`.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..comum import Linha, SemConsulta, sem_acento
from . import cidade360, multi24h
from ._mensal import Sessao
from ._repasse import abrir, host, links, tentar

EMPRESAS = ("outra:cespro.com.br",)
EMPRESA = "cespro"


def _multi24h(orgao: dict, meses: int, coletar=multi24h.coletar) -> tuple[list[Linha], dict]:
    """O multi24h pelo link; se o servidor não responder por ele, pelo outro esquema (http/https): o de Pouso Novo tem
    certificado sem a cadeia, e o de Lindolfo Collor recusa o POST por http (405)."""
    try:
        return coletar(orgao, meses)
    except ConnectionError as e:
        link = orgao["link"]
        outro = ("http://" + link[8:]) if link.startswith("https://") else ("https://" + link[7:])
        try:
            return coletar({**orgao, "link": outro}, meses)
        except ConnectionError:
            raise e from None


ROBOS = {"cidade360": (cidade360.coletar, "Pronim TB (cidade360)"), "multi24h": (_multi24h, "multi24h")}
THEMA_API = "/infra/apigw/transparencia/service/contabilidade/administracaoRH/retornaTodosReferencia/"


def sistema(url: str) -> str | None:
    u = urlsplit(url)
    h = host(url)
    if h.endswith("cidade360.cloud") and re.match(r"/pronim", u.path, re.I):
        return "cidade360"
    if "/multi24/sistemas/transparencia" in u.path:
        return "multi24h"
    if h.startswith("grp.") and u.path.startswith("/transparencia"):
        return "thema"
    if "com.tche.transparencia" in u.path:
        return "tche"
    return None


def thema(s: Sessao, url: str) -> str:
    """O motivo de ficar de fora, ou ConnectionError se a API de remuneração do GRP estiver respondendo 500."""
    u = urlsplit(url)
    api = f"{u.scheme}://{u.netloc}{THEMA_API}"
    st, _, _ = s.pedir(api)
    if st >= 500:
        raise ConnectionError(f"o módulo de remuneração do portal GRP da Thema responde {st} ({api})")
    return f"a folha está no portal GRP da Thema ({url}), que não tem robô"


def coletar(orgao: dict, meses: int, s: Sessao | None = None, robos: dict | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, pelo sistema que o site indica."""
    s = s or Sessao(tempo=60)
    robos = robos or ROBOS
    link = orgao.get("link") or ""
    u = urlsplit(orgao.get("site") or link)
    pares, falhas = [("", link)], []
    for url in dict.fromkeys(x for x in (link, f"https://{u.netloc}/" if u.netloc else "") if x):
        if sistema(url) in ("thema", "tche"):
            continue
        try:
            pagina, visitados = abrir(s, url)
        except ConnectionError as e:
            falhas.append(f"{url} não abriu ({e})")
            continue
        pares += [("", v) for v in visitados[1:]] + links(pagina, visitados[-1])
    if falhas and len(pares) == 1 and not sistema(link):
        raise ConnectionError("; ".join(falhas))
    achados = [(sistema(url), url) for _, url in pares]
    alvos = [(url, *robos[q]) for q, url in achados if q in robos]
    if alvos:
        return tentar(orgao, meses, alvos, EMPRESA)
    for q, url in achados:
        if q == "thema":
            raise SemConsulta(thema(s, url))
        if q == "tche":
            raise SemConsulta(f"a folha está no portal da Tche em GeneXus ({url}), que não tem robô")
    textos = " ".join(sem_acento(t) for t, _ in pares)
    if re.search(r"QUADRO FUNCIONAL.{0,20}SALARIOS", textos):
        raise SemConsulta("o site só publica o quadro funcional e salários do ano, em PDF (não a folha do mês)")
    raise SemConsulta("o site não tem link para a folha de pagamento com nome e valor")
