"""Robô da AirDoc / GovHub (airdoc.com.br/PortalMunicipio/<uf>/<órgão>): sites de prefeituras e Câmaras da Bahia.

O site é um app React que só tem documentos (diário oficial, atos, contas públicas, licitações) e um "Portal do
Servidor" com login (contracheque): não publica a folha por pessoa. O botão "Receitas e Despesas" do site leva ao
Transparência 131 do IM Publicações (`impublicacoes.org/transparencia131/chart.php?id=ba_pm_sao_jose_jacuipe`), onde
está a folha mensal, e este robô passa a coleta ao robô `impublicacoes` (como o robô da Softcam).

O endereço do botão vem de uma API do site que só responde ao próprio app (401 de fora). Por isso o robô monta o
`id` do Transparência 131 como ele é nos órgãos vistos — `ba_` + `pm`/`cm` + o nome da cidade em minúsculas, sem
acento, com `_` entre as palavras, sem ou com "de/do/da/dos/das" (`ba_pm_sao_jose_jacuipe`, `ba_cm_itarantim`,
`ba_cm_potiragua`) — e só aceita o `id` cuja página traz o nome do órgão ("CÂMARA MUNICIPAL DE ITARANTIM").
"""

from __future__ import annotations

import re

from ..comum import SemConsulta, so_letras
from . import impublicacoes
from ._repasse import repassar

EMPRESAS = ("outra:airdoc.com.br",)
EMPRESA = "airdoc"
_LIGA = {"DE", "DO", "DA", "DOS", "DAS", "E"}
# Em 06/12/2026 o servidor do Transparência 131 respondia a toda consulta com o alerta "o Retorno da Busca deu :
# Access violation at address" e a tabela vazia, em todos os órgãos: é pane do servidor (erro), não falta de folha.
_PANE = "Access violation"


def candidatos(orgao: dict) -> list[str]:
    palavras = so_letras(orgao["municipio"]).lower().split()
    sem_liga = [p for p in palavras if p.upper() not in _LIGA]
    tipo = "cm" if orgao["orgao"] == "camara" else "pm"
    uf = orgao["uf"].lower()
    nomes = dict.fromkeys(["_".join(sem_liga), "_".join(palavras), "".join(palavras)])
    return [f"{uf}_{tipo}_{n}" for n in nomes] + [f"{tipo}_{n}" for n in nomes]


def confere(pagina: str, orgao: dict) -> bool:
    """A página do Transparência 131 é do órgão: traz "CÂMARA MUNICIPAL DE <CIDADE>" (ou "PREFEITURA ...")."""
    tipo = "CAMARA" if orgao["orgao"] == "camara" else "PREFEITURA"
    texto = so_letras(re.sub(r"<[^>]+>", " ", pagina))
    return re.search(rf"\b{tipo} MUNICIPAL (?:DE |DO |DA |DOS |DAS )?{so_letras(orgao['municipio'])}\b", texto) is not None


def achar(orgao: dict, s: impublicacoes.Sessao) -> str | None:
    for oid in candidatos(orgao):
        url = f"{impublicacoes.RAIZ}/folhapag_rh.php?id={oid}"
        try:
            st, corpo = s.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        except ConnectionError:
            continue
        try:
            pagina = corpo.decode("utf-8")
        except UnicodeDecodeError:   # a página vem em latin-1
            pagina = corpo.decode("latin-1")
        if st < 400 and confere(pagina, orgao):
            if _PANE in pagina:
                raise ConnectionError(f"o Transparência 131 está com erro no servidor (\"{_PANE}\") em {url}")
            return url
    return None


def coletar(orgao: dict, meses: int, s: impublicacoes.Sessao | None = None) -> tuple[list, dict]:
    s = s or impublicacoes.Sessao()
    link = achar(orgao, s)
    if not link:
        raise SemConsulta("o site da AirDoc não publica a folha, e o órgão não foi achado no Transparência 131 "
                          f"(tentados: {', '.join(candidatos(orgao))})")
    return repassar(orgao, meses, link, impublicacoes.coletar, "Transparência 131 (IM Publicações)", EMPRESA,
                    antes="o site da AirDoc não publica a folha; a folha está no ")
