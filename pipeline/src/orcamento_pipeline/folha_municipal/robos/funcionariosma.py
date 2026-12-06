"""Robô dos portais Laravel com a página de funcionários por mês, no Maranhão: Prefeitura de Timon
(transparencia.timon.ma.gov.br/servidores-func) e Câmaras de Timon (timon.ma.leg.br/funcionarios) e de Açailândia
(www.cmacailandia.ma.gov.br/funcionarios). Achado em 06/12/2026; a empresa não se identifica no site.

Sem captcha nem login. A página traz um formulário POST com o `_token` do Laravel (vem na própria página, com o
cookie da sessão), `psq` (trecho do nome), `mes_ano` (a lista de folhas: "10-2026", "09-2026", "13º SALÁRIO-2025"...)
e, nas Câmaras, `exibicao=pagina`. A resposta é a tabela do mês, 25 linhas por página; o número da página vai no
mesmo POST (`page=N`; o link "?page=N" da tela volta ao mês mais novo). A tabela tem NOME, matrícula ou CPF
(mascarado; o robô não guarda), admissão, CARGO, lotação, BRUTO e, nas Câmaras, DESCONTO e LIQUIDO.

Não há filtro de cargo. Quando o mês tem poucas páginas (as Câmaras), o robô lê todas e fica com os cargos de
mandato. Quando tem muitas (a Prefeitura de Timon, 117 páginas), procura pelo nome cada eleito de 2024 do órgão
(TSE: as duas primeiras palavras do nome) e fica com as linhas cujo CARGO é de mandato. Só as folhas mensais
("MM-AAAA") entram; a do 13º fica de fora. A exportação em Excel da tela dá erro 500. Na Câmara de Açailândia algumas
páginas dão erro 500 sempre (06-2026 página 1, 07-2026 página 3, vistas em 06/12/2026; as outras páginas do mês
abrem): quando uma página do mês dá 500, o robô procura os eleitos pelo nome, como nos meses grandes. Assim fica de
fora quem não está na lista do TSE (suplente que assumiu).
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("funcionariosma",)
MAX_PAGINAS = 40   # acima disto, busca pelo nome dos eleitos em vez de ler o mês todo
CARGOS_TSE = {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO", "vereador": "VEREADOR"}


class PaginaComErro(ConnectionError):
    """Página da folha que o portal não consegue mostrar (erro 500)."""


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def formulario(pagina: str, base: str) -> tuple[str, dict, list[str]]:
    """(endereço do POST, campos escondidos, meses "MM-AAAA" da lista) do formulário que tem `mes_ano`."""
    for m in re.finditer(r"<form[^>]*action=\"([^\"]+)\"[^>]*method=\"POST\"[^>]*>(.*?)</form>", pagina, re.S | re.I):
        corpo = m.group(2)
        if 'name="mes_ano"' not in corpo:
            continue
        ocultos = dict(re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', corpo))
        sel = re.search(r'name="mes_ano".*?</select>', corpo, re.S)
        meses = re.findall(r'value="(\d{2}-\d{4})"', sel.group(0)) if sel else []
        return urllib.parse.urljoin(base, html_mod.unescape(m.group(1))), ocultos, meses
    raise SemConsulta(f"sem o formulário da folha (mes_ano) em {base}")


def ler(pagina: str) -> list[dict]:
    """As linhas da tabela como {coluna: valor}, pelas colunas do cabeçalho; a coluna de CPF é descartada."""
    i = pagina.find("<table")
    if i < 0:
        return []
    tabela = pagina[i:pagina.find("</table>", i)]
    cab = re.search(r"<thead.*?</thead>", tabela, re.S | re.I)
    if not cab:
        return []
    nomes = [sem_acento(_texto(x)) for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S | re.I)]
    corpo = tabela[cab.end():]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", corpo, re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if len(cels) != len(nomes):
            continue
        r = {n: v for n, v in zip(nomes, cels) if n != "CPF"}
        if r.get("NOME"):
            out.append(r)
    return out


def ultima_pagina(pagina: str) -> int:
    return max([int(x) for x in re.findall(r"[?&;]page=(\d+)", pagina)] or [1])   # "&amp;page=2"


def _registro(r: dict) -> dict:
    return {"nome": r.get("NOME"), "cargo": r.get("CARGO"), "bruto": r.get("BRUTO"),
            "liquido": r.get("LIQUIDO") or None}


def nomes_busca(orgao: dict) -> list[str]:
    """As duas primeiras palavras do nome de cada eleito de 2024 do órgão, sem acento."""
    quero = {CARGOS_TSE[m] for m in DO_ORGAO[orgao["orgao"]]}
    out = []
    for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"]):
        if cargo in quero:
            n = " ".join(sem_acento(nome).split()[:2])
            if n and n not in out:
                out.append(n)
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    link = (orgao.get("link") or "").strip()
    if not urllib.parse.urlsplit(link).netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    s = s or Sessao(pausa=0.5, tempo=60)
    pagina = s.texto(link)
    acao, ocultos, lista = formulario(pagina, link)
    if not lista:
        raise SemConsulta(f"a lista de meses da folha está vazia em {link}")

    def postar(mes_ano: str, psq: str = "", page: int = 1) -> str:
        st, _, corpo = s.pedir(acao, {**ocultos, "psq": psq, "mes_ano": mes_ano, "page": str(page)},
                               cabecalhos={"Referer": link})
        if st >= 500:
            raise PaginaComErro(f"{acao} ({mes_ano}, {psq or 'todos'}, página {page}): {st}")
        if st >= 400:
            raise ConnectionError(f"{acao} ({mes_ano}, página {page}): {st}")
        return corpo.decode("utf-8", "replace")

    def ler_tudo(mes_ano: str, psq: str, primeira: str | None = None) -> list[dict]:
        p1 = primeira if primeira is not None else postar(mes_ano, psq)
        regs, ultima = ler(p1), ultima_pagina(p1)
        for n in range(2, ultima + 1):
            regs += ler(postar(mes_ano, psq, n))
        return regs

    def por_nome(mes_ano: str) -> list[dict]:
        nomes = nomes_busca(orgao)
        if not nomes:
            raise SemConsulta("sem ler o mês todo (grande demais ou página com erro) e sem os eleitos de 2024 (TSE) "
                              "para buscar pelo nome")
        out = []
        for n in nomes:
            out += [_registro(r) for r in ler_tudo(mes_ano, n)]
        return out or [{"nome": "", "cargo": ""}]   # mês publicado, mas sem eleito achado pelo nome

    def buscar(ano: int, mes: int) -> list[dict]:
        mes_ano = f"{mes:02d}-{ano}"
        if mes_ano not in lista:
            return []
        try:
            p1 = postar(mes_ano)
            if not ler(p1):
                return []
            if ultima_pagina(p1) <= MAX_PAGINAS:
                return [_registro(r) for r in ler_tudo(mes_ano, "", p1)]
        except PaginaComErro:
            pass   # uma página do mês não abre: procura os eleitos pelo nome
        return por_nome(mes_ano)

    return percorrer(orgao, "funcionariosma", link, meses, buscar, hoje=hoje)
