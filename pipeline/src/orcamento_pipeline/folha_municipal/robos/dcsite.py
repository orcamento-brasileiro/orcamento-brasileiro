"""Robô da página nova de folha da DC Soluções no domínio do próprio órgão (`<site do órgão>/transparenciafolha/`).

A DC Soluções (robô `portaldc`) também instala a sua página nova de folha dentro do site da prefeitura ou da Câmara,
na pasta `/transparenciafolha/` (a página "Folha de pagamento" ou "Pessoal" do site a abre num iframe): Câmaras de
Bom Sucesso, Brejo dos Santos, Catolé do Rocha (PB), Antônio Martins e Macaíba (RN), Prefeituras de Brejo dos Santos,
Mato Grosso e São José do Brejo do Cruz (PB). Sem captcha nem login.

É a mesma página que o `portaldc` lê em portaldcsolucoes.com.br, com outro endereço de exportação:
1. `/transparenciafolha/` traz o filtro de cargo (`<select name="cargo">`, id e nome) e o de mês (`202611`...);
2. `/transparenciafolha/?cargo=<id>&mes=&export=csv` devolve, num CSV só (";", com BOM), todos os meses do cargo:
   Competência, Servidor, Vínculo, Cargo, Tipo, Proventos, Descontos e Líquido (e matrícula, CPF mascarado e
   admissão, que não são lidos).
O robô pede só os cargos de mandato (comum.mandato) e guarda só a folha "Mensal".
"""

from __future__ import annotations

from datetime import date
from urllib.parse import urlsplit

from ..comum import Http, SemConsulta
from ._g1_juntar import juntar
from .portaldc import cargos_novos, linhas_csv

EMPRESAS = ("dcsite",)
EMPRESA = "dcsite"


def base(orgao: dict) -> str:
    u = urlsplit((orgao.get("link") or "").strip())
    if not u.hostname:
        raise SemConsulta("sem link da página de folha da DC Soluções")
    return f"{u.scheme or 'https'}://{u.netloc}/transparenciafolha/"


def coletar(orgao: dict, meses: int, http: Http | None = None, hoje: date | None = None) -> tuple[list, dict]:
    http = http or Http(pausa=0.6, tempo=90)
    b = base(orgao)
    st, corpo = http.chamar(b, cabecalhos={"Accept": "text/html,*/*;q=0.8"})
    if st == 404:
        raise SemConsulta(f"{b} não existe (404)")
    if st >= 400:
        raise ConnectionError(f"dcsite {b}: {st}")
    cargos = cargos_novos(corpo.decode("utf-8", "replace"))
    if not cargos:
        raise SemConsulta(f"{b}: o filtro de cargo não tem cargo de mandato")
    regs = []
    for cid in cargos:
        st, corpo = http.chamar(f"{b}?cargo={cid}&mes=&export=csv", cabecalhos={"Accept": "text/csv,*/*;q=0.8"})
        if st >= 400:
            raise ConnectionError(f"dcsite {b}: exportação do cargo {cid} deu {st}")
        for r in linhas_csv(corpo.decode("utf-8", "replace")):
            if r.pop("tipo").upper() == "MENSAL":
                r["situacao"] = r.pop("vinculo")
                regs.append(r)
    return juntar(orgao, EMPRESA, b, regs, meses, hoje=hoje)
