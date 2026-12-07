"""Robô do portal da Sistemas Alfa (`<cidade>.sistemasalfa.com.br/servidores`, Laravel + Inertia), achado em
05/12/2026 na Prefeitura de Piranhas (AL).

Sem captcha nem login: `GET /servidores?busca=prefeito&page=N` com os cabeçalhos do Inertia (`X-Inertia: true` e a
versão que vem no `data-page` da página) devolve JSON: `props.items` paginado (15 por página, do mês mais recente para
trás) com nome, CPF mascarado (o robô não lê), regime, cargo, secretaria, referência ("9/2026"), valor_bruto e
valor_liquido. A busca é por trecho de nome ou cargo; "prefeito" traz o prefeito e o vice de todos os meses.
A referência vem como "9/2026" ou "2026-3". Em alguns meses (05 a 07/2026 em Piranhas) o cargo veio como "ELETIVO":
quando o nome é o de quem tem o cargo de mandato nos outros meses, o robô usa esse cargo.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from collections import defaultdict

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:sistemasalfa.com.br",)
BUSCA = {"prefeitura": "prefeito", "camara": "vereador"}
PAGINAS = 12


def raiz(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.endswith("sistemasalfa.com.br"):
        raise SemConsulta(f"o link não é da Sistemas Alfa: {link}")
    return f"https://{u.netloc}/servidores"


def versao(pagina: str) -> str:
    m = re.search(r'data-page="([^"]+)"', pagina)
    if not m:
        raise SemConsulta("a página de servidores não é o app Inertia esperado")
    return json.loads(html.unescape(m.group(1))).get("version") or ""


def competencia(ref) -> tuple[int, int] | None:
    ref = str(ref or "").strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", ref)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", ref)
    return (int(m.group(1)), int(m.group(2))) if m else None


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    url = raiz(orgao["link"])
    s = s or Sessao()
    h = {"X-Inertia": "true", "X-Inertia-Version": versao(s.texto(url)), "Accept": "application/json",
         "X-Requested-With": "XMLHttpRequest"}
    por_mes = defaultdict(list)
    for page in range(1, PAGINAS + 1):
        st, _, corpo = s.pedir(url + "?" + urllib.parse.urlencode({"busca": BUSCA[orgao["orgao"]], "page": page}),
                               cabecalhos=h)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        itens = json.loads(corpo)["props"]["items"]
        for x in itens.get("data") or []:
            chave = competencia(x.get("referencia"))
            if chave:
                por_mes[chave].append({
                    "nome": x.get("nome"), "cargo": str(x.get("cargo") or "").strip(), "bruto": x.get("valor_bruto"),
                    "liquido": x.get("valor_liquido"), "situacao": x.get("regime") or ""})
        if len(por_mes) > meses + 1 or not itens.get("next_page_url"):
            break
    cargo_de = {r["nome"]: r["cargo"] for regs in por_mes.values() for r in regs if mandato(r["cargo"])}
    for regs in por_mes.values():
        for r in regs:
            if r["cargo"].upper() == "ELETIVO" and r["nome"] in cargo_de:
                r["cargo"] = cargo_de[r["nome"]]
    return percorrer(orgao, "outra:sistemasalfa.com.br", url, meses, lambda a, m: por_mes.get((a, m)))
