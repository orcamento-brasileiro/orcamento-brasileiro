"""Robô do portal próprio da Prefeitura de São José do Rio Preto (SP): www.riopreto.sp.gov.br/transparencia/pessoal/remuneracao.

A página "Remuneração dos Servidores" (Next.js) lê uma API JSON aberta, sem captcha nem login (achado em 05/12/2026):

    GET /api/transparencia/remuneracao/registros?page=1&limit=100&company=Prefeitura&year=2026&month=outubro
        &search=prefeito

A resposta traz `registros` (nome, cargo, secretaria, tipoDocumento, vencimentosPermanentes, vantagensEventuais,
totalBruto, totalLiquido, competence "Outubro / 2026", e o link do PDF oficial de onde a linha saiu), `pagination`
(page, totalPages) e `filters.competencias` (os meses publicados, desde 2012). Sem CPF. O próprio portal avisa que os
registros foram extraídos dos PDFs da folha ("extractionNotice"); os valores são os que a página mostra.
A busca (`search`) procura no texto da linha (cargo, secretaria...): "prefeito" traz o prefeito, o vice e o pessoal do
gabinete do prefeito; `comum.mandato` deixa só prefeito e vice. O bruto é o "Total Bruto" e o líquido, o "Total
Líquido" da página. Quando a linha do mandato vem zerada (o vice que é também secretário municipal e recebe por esse
cargo), o valor fica 0, como no portal, e a situação diz o outro cargo e quanto ele paga. A Câmara de Rio Preto tem
outro portal.
"""

from __future__ import annotations

import json
import re
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento, so_letras
from ._mensal import Sessao, percorrer

EMPRESAS = ("riopreto",)
API = "https://www.riopreto.sp.gov.br/api/transparencia/remuneracao/registros"
FONTE = "https://www.riopreto.sp.gov.br/transparencia/pessoal/remuneracao"
EMPRESA_PORTAL = "Prefeitura"
NOMES_MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]


def url(ano: int, mes: int, pagina: int = 1, limite: int = 100, busca: str = "prefeito") -> str:
    return API + "?" + urllib.parse.urlencode({"page": pagina, "limit": limite, "company": EMPRESA_PORTAL,
                                               "year": ano, "month": NOMES_MES[mes - 1], "search": busca})


def competencia(s: str) -> tuple[int, int] | None:
    """'Outubro / 2026' -> (2026, 10)."""
    m = re.match(r"\s*(\w+)\s*/\s*(\d{4})", sem_acento(s or ""))
    if not m:
        return None
    nomes = [sem_acento(n) for n in NOMES_MES]
    return (int(m.group(2)), nomes.index(m.group(1)) + 1) if m.group(1) in nomes else None


def ler(dados: dict, ano: int, mes: int) -> list[dict]:
    out = []
    for x in dados.get("registros") or dados.get("data") or []:
        if competencia(x.get("competence")) != (ano, mes) or x.get("company") != EMPRESA_PORTAL:
            continue
        if mandato(x.get("cargo") or "") not in ("prefeito", "vice-prefeito"):
            continue
        out.append({"nome": x.get("nome"), "cargo": x.get("cargo"), "bruto": x.get("totalBruto"),
                    "liquido": x.get("totalLiquido")})
    return out


def outro_cargo(dados: dict, nome: str, ano: int, mes: int) -> str:
    """Quando a linha do mandato vem zerada, a pessoa pode receber por outro cargo (o vice que é secretário)."""
    outros = [x for x in dados.get("registros") or [] if competencia(x.get("competence")) == (ano, mes)
              and so_letras(x.get("nome") or "") == so_letras(nome) and not mandato(x.get("cargo") or "")
              and x.get("totalBruto")]
    return "; ".join(f"recebe como {x.get('cargo')}: bruto R$ {x['totalBruto']:.2f}".replace(".", ",")
                     for x in outros)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("o portal de remuneração de Rio Preto só tem a Prefeitura e suas empresas")
    s = s or Sessao(pausa=1.0, tempo=120)
    primeira = json.loads(s.texto(url(2000, 1, limite=1)))
    publicadas = {c for c in (competencia(x) for x in (primeira.get("filters") or {}).get("competencias") or []) if c}
    if not publicadas:
        raise SemConsulta("a API de remuneração não lista competências")

    def buscar(ano: int, mes: int) -> list[dict]:
        if (ano, mes) not in publicadas:
            return []
        regs, pagina, total = [], 1, 1
        while pagina <= total:
            d = json.loads(s.texto(url(ano, mes, pagina)))
            regs += ler(d, ano, mes)
            total = int((d.get("pagination") or {}).get("totalPages") or 1)
            pagina += 1
        for r in regs:
            if not r["bruto"]:
                r["situacao"] = outro_cargo(json.loads(s.texto(url(ano, mes, busca=r["nome"]))), r["nome"], ano, mes)
        return regs

    return percorrer(orgao, "riopreto", FONTE, meses, buscar)
