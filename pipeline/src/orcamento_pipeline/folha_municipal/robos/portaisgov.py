"""Robô da página "Folha de Pagamento" do portaisgov.com.br, achada em 06/12/2026 na Prefeitura de Gurupi (TO): o
portal da transparência da Prefeitura (transparencia.gurupi.to.gov.br/transparencia/folha_pagamento) embute
`portaisgov.com.br/folha-pagamento?orgao=2601`.

A página não tem captcha nem login. Ela pede a folha a um serviço intermediário, cujo endereço está escrito no próprio
HTML (`const PROXY='https://...workers.dev'`), com os parâmetros que o JavaScript da página monta:
`endpoint=/transparencia/folha-pagamento`, `anoInicial`/`anoFinal`, `mesInicial`/`mesFinal`, `pagina`, `itens`
(até 1000), `orgao` (o da página), `supabaseOnly=1`, `isFolhaBloqueada=true`, `isFolhaPaga=true` e
`isFuncionarioSemValor=false`. A resposta é JSON: `{"ok", "totalRegistros", "data": [...]}`, uma linha por pessoa no
mês, com nome, cargo, vínculo, situação, `proventos`, `descontos` e `liquido`. A folha inteira tem uns 5 mil nomes por
mês (6 páginas de 1000). Mês sem folha volta `data` vazio.

A linha traz também o CPF mascarado e a data de admissão: o robô não lê nenhum dos dois.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato
from ._mensal import Sessao, percorrer

EMPRESAS = ("portaisgov",)
POR_PAGINA = 1000
_PROXY = re.compile(r"""const\s+PROXY\s*=\s*['"](https://[^'"]+)['"]""")
_ORGAO = re.compile(r"""get\(['"]orgao['"]\)\s*\|\|\s*['"](\d+)['"]""")


def proxy_e_orgao(s: Sessao, link: str) -> tuple[str, str]:
    """(endereço do serviço que a página usa, número do órgão), lidos da página do link."""
    if "portaisgov.com.br" not in (link or ""):
        raise SemConsulta(f"o link não é a página de folha do portaisgov.com.br: {link}")
    st, _, corpo = s.pedir(link)
    if st >= 400:
        raise ConnectionError(f"{link}: {st}")
    pagina = corpo.decode("utf-8", "replace")
    m = _PROXY.search(pagina)
    if not m:
        raise SemConsulta(f"a página não diz de onde vem a folha (PROXY) ({link})")
    orgao = (urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).get("orgao") or [""])[0]
    if not orgao:
        o = _ORGAO.search(pagina)
        orgao = o.group(1) if o else ""
    if not orgao:
        raise SemConsulta(f"a página não diz o número do órgão ({link})")
    return m.group(1), orgao


def linhas(dados: list) -> list[dict]:
    """Só as linhas com cargo de mandato (a folha inteira tem milhares de nomes)."""
    out = []
    for r in dados or []:
        if not isinstance(r, dict):
            continue
        cargo = r.get("nome_cargo") or r.get("cargo") or ""
        if not mandato(cargo):
            continue
        out.append({"nome": r.get("nome_servidor") or "", "cargo": cargo, "bruto": r.get("proventos"),
                    "liquido": r.get("liquido"),
                    "situacao": " / ".join(str(r.get(k)) for k in ("nome_vinculo", "situacao_funcionario") if r.get(k))})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=90)
    link = orgao.get("link") or ""
    proxy, num_orgao = proxy_e_orgao(s, link)

    def buscar(ano, mes):
        out, pagina, vistos = [], 1, 0
        while True:
            q = {"endpoint": "/transparencia/folha-pagamento", "anoInicial": ano, "anoFinal": ano,
                 "mesInicial": mes, "mesFinal": mes, "pagina": pagina, "itens": POR_PAGINA, "supabaseOnly": "1",
                 "isFolhaBloqueada": "true", "isFolhaPaga": "true", "isFuncionarioSemValor": "false",
                 "orgao": num_orgao}
            st, _, corpo = s.pedir(f"{proxy}/?{urllib.parse.urlencode(q)}",
                                   cabecalhos={"Accept": "application/json", "Referer": link})
            if st >= 400:
                raise ConnectionError(f"{proxy} (órgão {num_orgao}, {mes:02d}/{ano}): {st}")
            d = json.loads(corpo or b"{}")
            dados = d.get("data") or []
            vistos += len(dados)
            out += linhas(dados)
            if not dados or vistos >= int(d.get("totalRegistros") or 0) or len(dados) < POR_PAGINA:
                break
            pagina += 1
        # um mês com folha e sem nenhum cargo de mandato ainda é um mês publicado: marca com uma linha vazia
        return out if out or not vistos else [{"nome": "", "cargo": "", "bruto": None, "liquido": None}]

    return percorrer(orgao, "portaisgov", link, meses, buscar)
