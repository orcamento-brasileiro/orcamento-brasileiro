"""Robô dos sites de Câmara da Soluções Públicas (solucoespublicas.com, tema "zeus-cam"), no Maranhão; achado em
12/2026 na Câmara de São José de Ribamar.

O site tem a página "Folha de Pagamento" (`/transparencia/folha-anterior-a-2023`, apesar do nome, com a folha
atual), feita para o padrão do TCE-MA. A tabela da página lê uma URL aberta, sem captcha nem login:
`GET /tce-ma-api-folha?mes=<MM>&ano=<AAAA>` → {"data": [...]}, a folha do mês inteira (sem os parâmetros, a do último
mês). O mês tem de ter dois dígitos ("mes=1" volta vazio). Cada linha tem nome, cargo, `tipoFolhaNome`
("Folha Mensal (Normal)", "Fechamento 13º", "Complementar de Encargos"), `valorBruto`, `valorLiquido`, mês, ano,
lotação e o vínculo (`categoriaSituacaoCargo`). Há também CPF (mascarado) e matrícula, que o robô nunca lê.
Só a folha mensal normal entra; o 13º e as complementares ficam de fora. Não há filtro de cargo: a folha vem toda e
só os cargos de mandato (comum.mandato) ficam.

O link antigo da Câmara de São José de Ribamar no PNTP levava à Inforfolha, que só tem a folha de 2022 a 2024.
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:solucoespublicas.com",)


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}/"


def ler(dados: list[dict]) -> list[dict]:
    return [{"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("valorBruto"),
             "liquido": x.get("valorLiquido"), "situacao": x.get("tipoFolhaNome") or ""}
            for x in dados if "MENSAL" in str(x.get("tipoFolhaNome") or "").upper()]


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("os sites da Soluções Públicas vistos são de Câmaras")
    s = s or Sessao()
    url = raiz(orgao["link"]) + "tce-ma-api-folha"

    def buscar(ano: int, mes: int) -> list[dict]:
        st, _, corpo = s.pedir(f"{url}?mes={mes:02d}&ano={ano}", cabecalhos={"Accept": "application/json",
                                                                         "X-Requested-With": "XMLHttpRequest"})
        if st == 404:
            raise SemConsulta(f"o site não tem a folha do padrão TCE-MA ({url}: 404)")
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler(json.loads(corpo).get("data") or [])

    return percorrer(orgao, "outra:solucoespublicas.com", url, meses, buscar, hoje=hoje)
