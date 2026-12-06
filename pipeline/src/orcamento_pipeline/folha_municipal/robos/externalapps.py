"""Robô dos sites de Câmara em WordPress com o módulo "ExternalApps/FolhaPagamentos" (ex.: www.feiradesantana.ba.leg.br).

A página "Folha de Pessoal" do site carrega, por JavaScript (`externalapps_data_loader`), o HTML de
`/wp-includes/ExternalApps/FolhaPagamentos/data.php`. É um GET sem captcha nem login, com os filtros
`_f[search]=1`, `_f[funcao]` (trecho do cargo), `_f[funcionario_nome]`, `_f[mes_referencia]`, `_f[ano_referencia]` e
`page` (15 linhas por página; a paginação tem link `rel="next"`). Cada linha da tabela tem funcionário, cargo, lotação,
mês de referência ("Out/2026"), salário bruto, previdência e salário líquido; a linha escondida de detalhes traz o CPF
(mascarado), que o robô não lê.

O link do órgão no orgaos.csv é o endereço do `data.php`. O robô busca pelo cargo, com os trechos dos cargos de
mandato (vereador e presidente na Câmara; prefeito na prefeitura), mês a mês.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta
from ._mensal import Sessao, percorrer

EMPRESAS = ("externalapps",)
BUSCA = {"camara": ["VEREAD", "PRESIDENTE"], "prefeitura": ["PREFEIT"]}
MAX_PAGINAS = 20
ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def endereco(link: str, ano: int, mes: int, funcao: str, pagina: int = 1) -> str:
    q = {"_f[search]": "1", "_f[funcionario_nome]": "", "_f[funcao]": funcao, "_f[mes_referencia]": str(mes),
         "_f[ano_referencia]": str(ano), "page": str(pagina)}
    return link.split("?", 1)[0] + "?" + urllib.parse.urlencode(q)


def ler_tabela(pagina: str) -> list[dict]:
    """As linhas visíveis da tabela (as de detalhes, com o CPF, ficam de fora)."""
    out = []
    for tr in re.findall(r"<tr>\s*<td>\s*<button.*?</tr>", pagina, re.S):
        tds = [_limpo(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) >= 8:
            out.append({"nome": tds[1], "cargo": tds[2], "lotacao": tds[3], "referencia": tds[4],
                        "bruto": tds[5], "liquido": tds[7]})
    return out


def tem_proxima(pagina: str) -> bool:
    return bool(re.search(r'rel="next"', pagina))


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    link = orgao.get("link") or ""
    if "FolhaPagamentos/data.php" not in link:
        raise SemConsulta(f"link fora do padrão ExternalApps/FolhaPagamentos/data.php: {link}")
    s = s or Sessao(tempo=60)
    termos = BUSCA.get(orgao.get("orgao"), ["VEREAD", "PREFEIT"])

    def buscar(ano: int, mes: int) -> list[dict]:
        regs, vistos = [], set()
        for termo in termos:
            for pag in range(1, MAX_PAGINAS + 1):
                texto = s.texto(endereco(link, ano, mes, termo, pag))
                for r in ler_tabela(texto):
                    if r["referencia"] and r["referencia"].lower() != f"{ABREV[mes - 1]}/{ano}":
                        continue   # só o mês pedido
                    chave = (r["nome"], r["cargo"], r["bruto"], r["liquido"], r["referencia"])
                    if chave not in vistos:
                        vistos.add(chave)
                        regs.append(r | {"situacao": r["lotacao"]})
                if not tem_proxima(texto):
                    break
        return regs

    return percorrer(orgao, "externalapps", link, meses, buscar, hoje)
