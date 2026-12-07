"""Robô do portal da transparência da Kalana (kalana.com.br) em Alagoas: `transparencia.<cidade>.al.gov.br/servidores/`.

O portal (PHP; o rodapé leva a kalana.com.br) tem a página "Servidores" com a folha do mês e botões de exportação
(JSON, XLS, CSV, TXT, PDF). O botão JSON é um endereço por mês, aberto, sem captcha nem login, e há duas versões:

- a antiga, `/servidores/servidoresjson.php?ano=AAAA&mes=M`: `{"Servidores": [...]}`, uma linha por pessoa com nome,
  cargo, regime, orgao (a lotação), bruto (ou só salario_base), descontos e líquido, como texto ("6.761,08");
  mês sem folha responde `null`;
- a nova, `/servidores/exportar/servidoresjson.php?ano=AAAA&mes=M` (Prefeitura de Delmiro Gouveia):
  `{"servidores": [...]}`, com cargo, vínculo, situação e `remuneracao` {total_proventos, total_descontos, liquido}.

O arquivo do mês vem inteiro (até ~3 mil linhas): o robô guarda só os cargos de mandato do órgão (comum.mandato).
O bruto é o "bruto" (ou o total de proventos); onde o portal só dá salário-base, o bruto é o líquido mais os
descontos. As duas versões trazem o CPF mascarado; ele nunca é lido nem guardado.
"""

from __future__ import annotations

import json
from datetime import date
from urllib.parse import urlsplit

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("kalana",)
EMPRESA = "kalana"
CAMINHOS = ("/servidores/servidoresjson.php", "/servidores/exportar/servidoresjson.php")


def raiz(orgao: dict) -> str:
    """O endereço do portal (`https://transparencia.<cidade>.al.gov.br`), do link ou do site do órgão."""
    for campo in ("link", "site"):
        u = (orgao.get(campo) or "").strip()
        if not u:
            continue
        if "://" not in u:
            u = "https://" + u
        host = urlsplit(u).hostname or ""
        if host.startswith("transparencia."):
            return "https://" + host
        if host:
            return "https://transparencia." + host.removeprefix("www.")
    raise SemConsulta("sem link do portal da transparência da Kalana")


def linhas(dados) -> list[dict]:
    """As linhas do JSON de um mês, nas duas versões, só com nome, cargo, situação e valores (sem CPF)."""
    if not isinstance(dados, dict):
        return []
    out = []
    for x in dados.get("Servidores") or []:
        liq, desc = num(x.get("liquido")), num(x.get("descontos"))
        bruto = num(x.get("bruto"))
        if bruto is None and liq is not None:
            bruto = round(liq + (desc or 0), 2)
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": bruto, "liquido": liq,
                    "situacao": x.get("regime") or ""})
    for x in dados.get("servidores") or []:
        r = x.get("remuneracao") or {}
        liq = num(r.get("liquido"))
        bruto = num(r.get("total_proventos"))
        if bruto is None and liq is not None:
            bruto = round(liq + (num(r.get("total_descontos")) or 0), 2)
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": bruto, "liquido": liq,
                    "situacao": "; ".join(s for s in (x.get("vinculo"), x.get("situacao_funcional")) if s)})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.5, tempo=60)
    base = raiz(orgao)
    caminho = {"atual": None}

    def ler(c: str, ano: int, mes: int) -> tuple[bool, object]:
        """(o endereço respondeu JSON?, o JSON). Um 404 ou uma página HTML quer dizer que a versão não é essa."""
        st, _, corpo = s.pedir(f"{base}{c}?ano={ano}&mes={mes}")
        if st == 404:
            return False, None
        if st >= 400:
            raise ConnectionError(f"{base}{c}: {st}")
        texto = corpo.decode("utf-8", "replace").strip()
        if not texto.startswith(("{", "null", "[")):
            return False, None
        return True, json.loads(texto, strict=False)

    def buscar(ano: int, mes: int):
        if caminho["atual"]:
            return linhas(ler(caminho["atual"], ano, mes)[1])
        for c in CAMINHOS:   # o primeiro endereço que responde JSON decide a versão do portal
            ok, dados = ler(c, ano, mes)
            if ok:
                caminho["atual"] = c
                return linhas(dados)
        raise SemConsulta(f"{base}: o portal não tem a exportação JSON da folha (servidoresjson.php)")

    out, resumo = percorrer(orgao, EMPRESA, base + "/servidores/", meses, buscar, hoje=hoje)
    if caminho["atual"]:
        resumo["consulta"] = resumo["consulta"].replace(base + "/servidores/", base + caminho["atual"], 1)
    return out, resumo
