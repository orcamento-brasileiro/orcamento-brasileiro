"""Robô do i7SGP (i7sgp.app.br): prefeituras e Câmaras de Mato Grosso (Colniza, Cotriguaçu, Nova Canaã do Norte).

Cada cidade tem um endereço próprio (`tcloud-<cidade>.i7sgp.app.br`) e cada órgão um "slug" no caminho:
`/dashboard/<slug>/servidores`. A página é um app Next.js que lê uma API JSON aberta, sem captcha nem login:
- `GET /api/entidade/<slug>`: nome e tipo do órgão e o `empresaSip`, o número da empresa no sistema de folha, que vai
  em todos os pedidos da folha.
- `GET /api/firebird/<slug>/pessoal/servidores?exercicio=AAAA&empresa=N&mes=MM&page=P&limit=L&referencia=Folha Mensal`
  (`&cargo=trecho` filtra a coluna cargo): a folha do mês, com nome, cargo, vínculo, proventos e descontos.
  `TOTAL_PAGINAS` vem 0 quando há filtro, por isso a paginação vai até uma página vir incompleta.

Bruto = PROVENTOS; líquido = PROVENTOS − DESCONTOS (a tela mostra os dois e a diferença). A API manda também um CPF
mascarado (3 primeiros e 2 últimos dígitos), data de admissão e outros campos: nada disso é lido nem guardado.

Na prefeitura, busca-se pelo cargo (comum.BUSCA_CARGOS). Na Câmara a folha é pequena e vem inteira: é vereador quem
tem cargo de mandato ou vínculo de vereador ("VEREADORES", "CORPO LEGISLATIVO"), o que pega o "PRESIDENTE" da Mesa.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import date

from ..comum import BUSCA_CARGOS, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:i7sgp.app.br",)
POR_PAGINA = 100
MAX_PAGINAS = 60
MESES_VAZIOS = 12          # meses seguidos sem folha antes de desistir
REFERENCIA = "Folha Mensal"
# Vínculo de vereador na Câmara (Colniza: "VEREADORES"; Nova Canaã do Norte: "CORPO LEGISLATIVO").
_VINCULO_VEREADOR = re.compile(r"VEREAD|CORPO\s+LEGISLATIVO|ELETIV|AGENTE\s+POLITIC")


def ler_link(link: str) -> tuple[str, str]:
    """(origem, slug) a partir do link do PNTP: https://tcloud-x.i7sgp.app.br/dashboard/<slug>/servidores."""
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc.lower().endswith("i7sgp.app.br"):
        raise SemConsulta(f"link fora do i7SGP: {link}")
    m = re.match(r"/dashboard/([\w-]+)", u.path or "")
    if not m:
        raise SemConsulta(f"link sem o órgão (/dashboard/<órgão>/...): {link}")
    return f"https://{u.netloc.lower()}", m.group(1)


class Portal:
    def __init__(self, origem: str, slug: str, http: Http | None = None):
        self.origem, self.slug = origem, slug
        self.http = http or Http(pausa=0.4, tempo=60)
        ent = self.json(f"{origem}/api/entidade/{slug}")
        if not isinstance(ent, dict) or not ent.get("slug"):
            raise SemConsulta(f"o portal não reconhece o órgão {slug}")
        if ent.get("empresaSip") in (None, "", 0):
            raise SemConsulta("o órgão não tem o sistema de folha (empresaSip) ligado no portal")
        self.empresa = str(ent["empresaSip"])
        self.nome = ent.get("nome") or ""

    @property
    def consulta(self) -> str:
        return f"{self.origem}/dashboard/{self.slug}/servidores"

    def json(self, url: str):
        st, corpo = self.http.chamar(url)
        if st >= 400:
            raise ConnectionError(f"i7SGP {url}: {st} {corpo[:150]!r}")
        return json.loads(corpo or b"null")

    def folha(self, ano: int, mes: int, cargo: str | None = None, limite: int = POR_PAGINA,
              uma_pagina: bool = False) -> list[dict]:
        """As linhas da folha mensal do mês (só nome, cargo, vínculo, referência e valores)."""
        out = []
        for pag in range(1, MAX_PAGINAS + 1):
            q = {"exercicio": ano, "empresa": self.empresa, "mes": f"{mes:02d}", "page": pag, "limit": limite,
                 "referencia": REFERENCIA}
            if cargo:
                q["cargo"] = cargo
            d = self.json(f"{self.origem}/api/firebird/{self.slug}/pessoal/servidores?{urllib.parse.urlencode(q)}")
            dados = (d or {}).get("DADOS") if isinstance(d, dict) else None
            dados = dados or []
            out += [_limpar(r) for r in dados]
            total = int((d or {}).get("TOTAL_PAGINAS") or 0) if isinstance(d, dict) else 0
            if uma_pagina or len(dados) < limite or (total and pag >= total):
                break
        return out


def _limpar(r: dict) -> dict:
    """Só o que se guarda (o resto da linha, CPF mascarado incluído, fica para trás)."""
    def txt(k):
        return re.sub(r"\s+", " ", str(r.get(k) or "")).strip()

    def num(k):
        v = r.get(k)
        return float(v) if isinstance(v, (int, float)) else None

    return {"chave": (r.get("ID"), r.get("CONTRATO"), r.get("REFERENCIA")), "nome": txt("NOME"),
            "cargo": txt("CARGO"), "vinculo": txt("VINCULO"), "referencia": txt("REFERENCIA_NOME"),
            "proventos": num("PROVENTOS"), "descontos": num("DESCONTOS")}


def _mandato(r: dict, camara: bool) -> str | None:
    m = mandato(r["cargo"])
    if m or not camara:
        return m
    return "vereador" if _VINCULO_VEREADOR.search(sem_acento(r["vinculo"])) else None


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    origem, slug = ler_link(orgao["link"])
    p = portal or Portal(origem, slug)
    camara = orgao.get("orgao") == "camara"
    hoje = hoje or date.today()
    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS:
            break
        if camara:
            achados = p.folha(ano, mes)          # a folha da Câmara é pequena: vem inteira
            if not achados:
                vazios += 1
                continue
        else:
            if not p.folha(ano, mes, limite=1, uma_pagina=True):
                vazios += 1
                continue
            achados, vistos = [], set()
            for termo in BUSCA_CARGOS:
                for r in p.folha(ano, mes, cargo=termo):
                    if r["chave"] not in vistos:
                        vistos.add(r["chave"])
                        achados.append(r)
        vazios = 0
        publicados.append((ano, mes))
        for r in achados:
            m = _mandato(r, camara)
            if not m:
                continue
            cargos.add(r["cargo"])
            bruto = round(r["proventos"], 2) if r["proventos"] is not None else None
            liq = (round(r["proventos"] - r["descontos"], 2)
                   if r["proventos"] is not None and r["descontos"] is not None else None)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="i7sgp", mandato=m,
                nome=r["nome"], cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liq,
                situacao=r["vinculo"] or r["referencia"], fonte=p.consulta, coletado_em=date.today().isoformat()))
    resumo = {"consulta": p.consulta, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
