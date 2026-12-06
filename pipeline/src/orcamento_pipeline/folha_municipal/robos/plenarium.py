"""Robô do portal das Câmaras da Plenarium Digital (React, API em api-transparencia.plenariumdigital.com.br), visto em
06/12/2026 nas Câmaras de Anamã, Barcelos e Silves (AM), em `cm<cidade>.am.gov.br/servidores-remuneracao`.

Sem captcha nem login. A página não traz dado nenhum; o navegador:
1. acha a Câmara pelo domínio: `GET /api/camaras/publica-por-dominio/<host>` → {"slug", "nome", ...};
2. lê a folha: `GET /api/servidores/remuneracao/publica/<slug>?page=P&limit=N&competencia=<rótulo>` →
   {"servidores": [...], "totalPaginas", "competencias": [rótulos publicados]}. Cada linha traz competência, matrícula,
   nome, cargo, lotação, tipo de folha, remuneração base, vantagens, descontos e líquido.
O próprio portal descreve essa API como pública (página /api-publica). O token `cm_token` do JavaScript é o do painel
administrativo e só vai nas chamadas de quem entrou no painel; o robô não o usa.

O bruto é a remuneração base mais as vantagens (base + vantagens − descontos = líquido nas linhas conferidas). O rótulo
da competência muda de Câmara para Câmara ("Março/2026" em Anamã, "07/2026" em Barcelos).
"""

from __future__ import annotations

import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("plenarium",)
API = "https://api-transparencia.plenariumdigital.com.br/api"
POR_PAGINA = 500
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def competencia(rotulo: str) -> tuple[int, int] | None:
    """(ano, mês) de "Março/2026", "03/2026" ou "2026-03"."""
    r = sem_acento(str(rotulo or "")).upper().strip()
    if m := re.fullmatch(r"(\d{1,2})\s*/\s*(\d{4})", r):
        return int(m.group(2)), int(m.group(1))
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})", r):
        return int(m.group(1)), int(m.group(2))
    if m := re.fullmatch(r"([A-Z]+)\s*/\s*(\d{4})", r):
        if m.group(1) in MESES:
            return int(m.group(2)), MESES.index(m.group(1)) + 1
    return None


def bruto(r: dict) -> float | None:
    base, vant = num(r.get("remuneracaoBase")), num(r.get("vantagens"))
    if base is None and vant is None:
        return None
    return round((base or 0.0) + (vant or 0.0), 2)


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.5, tempo=60)
    host = urllib.parse.urlsplit((orgao.get("link") or "").strip()).netloc.lower()
    if not host:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")

    def pedir(url: str) -> dict | None:
        st, _, corpo = s.pedir(url, cabecalhos={"Accept": "application/json"})
        if st == 404:
            return None
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return json.loads(corpo or b"null")

    camara = None
    for h in dict.fromkeys([host, host[4:] if host.startswith("www.") else "www." + host]):
        camara = pedir(f"{API}/camaras/publica-por-dominio/{urllib.parse.quote(h)}")
        if camara and camara.get("slug"):
            break
    if not camara or not camara.get("slug"):
        raise SemConsulta(f"o portal da Plenarium não tem Câmara com o domínio {host}")
    nome = sem_acento(camara.get("nome") or "").upper()
    if sem_acento(orgao["municipio"]).upper() not in nome or orgao["orgao"] != "camara":
        raise SemConsulta(f"o domínio leva a outro órgão no portal da Plenarium: {camara.get('nome')}")
    fonte = f"{API}/servidores/remuneracao/publica/{camara['slug']}"

    def pagina(rotulo: str | None, p: int, limite: int) -> dict:
        q = {"page": p, "limit": limite}
        if rotulo:
            q["competencia"] = rotulo
        return pedir(fonte + "?" + urllib.parse.urlencode(q)) or {}

    publicados = {}
    for rot in pagina(None, 1, 1).get("competencias") or []:
        if c := competencia(rot):
            publicados[c] = rot
    if not publicados:
        raise SemConsulta("a Câmara não publicou nenhuma folha no portal da Plenarium (/servidores-remuneracao vazio)")

    def buscar(ano: int, mes: int) -> list[dict]:
        rot = publicados.get((ano, mes))
        if not rot:
            return []
        out, p = [], 1
        while True:
            j = pagina(rot, p, POR_PAGINA)
            for r in j.get("servidores") or []:
                if competencia(r.get("competencia")) != (ano, mes):
                    continue
                out.append({"nome": r.get("nome"), "cargo": r.get("cargo"), "bruto": bruto(r),
                            "liquido": num(r.get("liquido")), "situacao": r.get("lotacao") or ""})
            if p >= int(j.get("totalPaginas") or 1) or p >= 50:
                return out
            p += 1

    return percorrer(orgao, "plenarium", fonte, meses, buscar, hoje=hoje)
