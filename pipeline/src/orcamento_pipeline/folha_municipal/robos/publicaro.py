"""Robô do portal da transparência da Pública (publica-ro.com.br, Laravel + Inertia), achado em 06/12/2026 na
Prefeitura e na Câmara de Ji-Paraná (RO): transparencia.ji-parana.ro.gov.br/novo/<EXECUTIVO|LEGISLATIVO>/<ano>/<menu>/
recursos-humanos/folha-pagamento.

Sem captcha nem login. A página de folha é do Inertia: com os cabeçalhos `X-Inertia: true` e `X-Inertia-Version`
(a versão vem no `data-page` do HTML), a mesma URL devolve só o JSON. Filtros na URL: `empresa` (a unidade da
folha: "001" é o Município, "002" a Câmara; a lista vem em `empresasSip`, com TIPO 1 prefeitura e 2 Câmara),
`referencia_ano`, `referencia_mes` ("10"), `tipo_referencia` (o código da folha do mês; a lista `referencias` diz
qual é a "Folha Mensal"), `vinculo`, `perPage` (aceita 500) e `page`. `props.servidores` é a página da folha
(paginação do Laravel) com nome, NOMECARGO, VINCULO, MES, ANO, salário-base e TOTALPROVENTOS (o bruto). Não há
líquido na lista; o detalhe do servidor (`/servidor/...`) redireciona para a página inicial.

Na prefeitura o robô pede só o vínculo "AGENTE POLITICO" (o prefeito e o vice); sem esse vínculo (a Câmara), lê a
folha toda do mês (uns 200 nomes) e fica com os cargos de mandato ("VEREADORES"). Mês sem folha volta vazio.
"""

from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("publicaro",)
TIPO = {"prefeitura": 1, "camara": 2}
POR_PAGINA = 500


def pagina_inertia(html: str) -> dict:
    m = re.search(r'data-page="([^"]+)"', html)
    if not m:
        raise SemConsulta("a página da folha não é a do portal Inertia esperado")
    return json.loads(html_mod.unescape(m.group(1)))


def empresa(props: dict, orgao: str) -> str:
    lista = props.get("empresasSip") or []
    for e in lista:
        if e.get("TIPO") == TIPO[orgao]:
            return str(e.get("CODIGO"))
    if lista:
        return str(lista[0].get("CODIGO"))
    raise SemConsulta("o portal não lista a unidade da folha (empresasSip)")


def vinculos_politicos(props: dict) -> list[str]:
    return [str(v["CODIGO"]) for v in props.get("vinculos") or []
            if re.search(r"AGENTE\s+POLITIC", sem_acento(v.get("NOMEVINCULO") or ""))]


def folha_mensal(props: dict) -> str | None:
    for r in props.get("referencias") or []:
        if "MENSAL" in sem_acento(r.get("TIPONOME") or ""):
            return str(r.get("CODIGO"))
    return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    link = (orgao.get("link") or "").strip()
    u = urllib.parse.urlsplit(link)
    if not u.netloc or "/folha-pagamento" not in u.path:
        raise SemConsulta(f"o link não é a folha de pagamento do portal: {link}")
    url = f"{u.scheme or 'https'}://{u.netloc}{u.path}"
    s = s or Sessao(pausa=0.5, tempo=90)
    inicio = pagina_inertia(s.texto(url))
    versao, props = inicio.get("version") or "", inicio.get("props") or {}
    emp = empresa(props, orgao["orgao"])
    vinculos = vinculos_politicos(props) if orgao["orgao"] == "prefeitura" else []

    def pedir(params: dict) -> dict:
        st, _, corpo = s.pedir(url + "?" + urllib.parse.urlencode(params), cabecalhos={
            "X-Inertia": "true", "X-Inertia-Version": versao, "X-Requested-With": "XMLHttpRequest",
            "Accept": "text/html, application/xhtml+xml"})
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return json.loads(corpo).get("props") or {}

    def ler_mes(ano: int, mes: int, extra: dict) -> list[dict]:
        base = {"empresa": emp, "referencia_ano": ano, "referencia_mes": f"{mes:02d}", "perPage": POR_PAGINA} | extra
        out, page = [], 1
        while page <= 30:
            p = pedir(base | {"page": page})
            cod = folha_mensal(p)
            if "tipo_referencia" not in base:
                if not cod:
                    return []
                base["tipo_referencia"] = cod
                if any(str(x.get("REFERENCIA")) != cod for x in (p.get("servidores") or {}).get("data") or []):
                    continue   # veio outra folha do mês: pede de novo com a mensal
            serv = p.get("servidores") or {}
            for x in serv.get("data") or []:
                if str(x.get("ANO")) == str(ano) and int(x.get("MES") or 0) == mes and \
                        str(x.get("REFERENCIA")) == base["tipo_referencia"]:
                    out.append({"nome": x.get("NOME"), "cargo": x.get("NOMECARGO"), "bruto": x.get("TOTALPROVENTOS"),
                                "liquido": None})
            if page >= int(serv.get("last_page") or 1):
                break
            page += 1
        return out

    def buscar(ano: int, mes: int) -> list[dict]:
        if not vinculos:
            return ler_mes(ano, mes, {})
        out = []
        for v in vinculos:
            out += ler_mes(ano, mes, {"vinculo": v})
        return out

    return percorrer(orgao, "publicaro", url, meses, buscar, hoje=hoje)
