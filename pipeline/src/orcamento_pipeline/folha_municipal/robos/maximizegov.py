"""Robô do portal da MaximizeGov na Prefeitura de Caxias (MA): transparencia.caxias.ma.gov.br/transparencia/servidores/
remuneracao. Achado em 06/12/2026.

Sem captcha nem login. A página "Remuneração Nominal" traz, já no HTML, a lista do mês inteiro ("LISTA DE
FUNCIONÁRIOS - COMPETÊNCIA: Julho/2026"): NOME, CARGO/FUNCAO, REND. (bruto), DESC. e LIQUIDO. As abas de mês são
links `?ano=AAAA&mes=M`; um mês ainda não publicado volta a página sem a tabela. O 13º fica numa aba à parte
(`mes=13`), que o robô não pede. Não há filtro de cargo: o mês vem todo (uns 3.500 nomes) e só os cargos de
mandato ficam. A Câmara de Caxias não está neste portal.

O mesmo portal está no site de outras prefeituras e Câmaras do Maranhão (Buriti, Chapadinha, Colinas, Pastos Bons...),
sempre em `<site>/transparencia/servidores/remuneracao` (olhado em 06/12/2026); a Câmara tem o seu, no site dela.
Em alguns a tabela tem só três colunas (RELAÇÃO DE SERVIDORES, CARGO/FUNÇÃO e TOTALPROVENTOS): o líquido fica vazio.
Em outros a terceira coluna é VALOR_LIQUIDO (Dom Pedro): aí o bruto fica vazio.

Em alguns meses (09 e 11/2025) a tabela mistura folhas sem dizer qual é qual: cada pessoa aparece duas ou três vezes.
O prefeito e o vice vêm duas vezes com o mesmo bruto, e a segunda linha desconta metade do salário a mais. O robô
fica com a primeira linha de cada pessoa no mês, a de descontos iguais aos dos outros meses (olhado em 06/12/2026).
"""

from __future__ import annotations

import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, percorrer
from ._tabela import linhas, texto

EMPRESAS = ("maximizegov",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]


def competencia(pagina: str) -> tuple[int, int] | None:
    """(ano, mês) do título "COMPETÊNCIA: Julho/2026" da tabela."""
    m = re.search(r"COMPET[ÊE]NCIA:\s*([A-Za-zçÇ]+)\s*/\s*(\d{4})", texto(pagina), re.I)
    if not m:
        return None
    nome = sem_acento(m.group(1))
    return (int(m.group(2)), MESES.index(nome) + 1) if nome in MESES else None


def ler(pagina: str) -> list[dict]:
    """Uma linha por pessoa e cargo: a primeira da tabela (ver a nota sobre 09 e 11/2025 no começo do arquivo)."""
    out, vistos = [], set()
    # 3 colunas: a terceira é o total de proventos (Pastos Bons) ou o líquido ("VALOR_LIQUIDO", Dom Pedro, dez/2026)
    cabecalho = " ".join(sem_acento(texto(h)) for h in re.findall(r"<th[^>]*>(.*?)</th>", pagina, re.S | re.I))
    so_liquido = "LIQUIDO" in cabecalho and "PROVENTO" not in cabecalho and "REND" not in cabecalho
    for c in linhas(pagina):
        if len(c) in (3, 5) and re.search(r"\d", c[2]) and (c[0], c[1]) not in vistos:
            vistos.add((c[0], c[1]))
            if len(c) == 5:
                out.append({"nome": c[0], "cargo": c[1], "bruto": c[2], "liquido": c[4]})
            elif so_liquido:
                out.append({"nome": c[0], "cargo": c[1], "bruto": None, "liquido": c[2]})
            else:
                out.append({"nome": c[0], "cargo": c[1], "bruto": c[2], "liquido": None})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    u = urllib.parse.urlsplit((orgao.get("link") or "").strip())
    if orgao.get("orgao") != "prefeitura" and "caxias.ma.gov.br" in u.netloc:
        raise SemConsulta("o portal da MaximizeGov em Caxias é o da Prefeitura; a Câmara não está nele")
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {orgao.get('link')}")
    url = f"{u.scheme or 'https'}://{u.netloc}{u.path}"
    s = s or Sessao(pausa=0.5, tempo=90)

    def buscar(ano: int, mes: int) -> list[dict]:
        pagina = s.texto(f"{url}?ano={ano}&mes={mes}")
        if competencia(pagina) != (ano, mes):
            return []
        return ler(pagina)

    return percorrer(orgao, "maximizegov", url, meses, buscar, hoje=hoje)
