"""Robô dos portais Laravel com `/transparencia/pessoal/folha-pagamento`, de prefeituras e Câmaras do Maranhão (Axixá,
Brejo de Areia, Cachoeira Grande, Tutóia, Santa Inês, Zé Doca...) e da Câmara de Palmas de Monte Alto (BA). Achado em
06/12/2026; a empresa não se identifica no site (alguns ficam em `portalv2.<cidade>.ma.gov.br`).

Sem captcha nem login. A página tem um formulário GET com `tipo` (o código da "Folha mensal" muda de um portal para
outro: 2, 43, 93, 208...; os outros tipos são complementar, 13º, férias e rescisão), `ano`, `mes` (1 a 12) e `nome`
(trecho do nome). A resposta é a tabela `#anexos_list` do mês, em geral 10 linhas por página, com `page=N` no mesmo
GET. As colunas mudam um pouco: NOME, CPF (mascarado; o robô não guarda), CARGO, LOTAÇÃO, admissão, PROVENTOS (ou
"Valor Bruto", "BRUTO"), DESCONTOS e LÍQUIDO. Em alguns portais o líquido vem 0,00 nos meses antigos: fica vazio.

Não há filtro de cargo. Quando o mês tem poucas páginas (as Câmaras), o robô lê todas e fica com os cargos de mandato.
Quando tem muitas (as prefeituras, 40 a 350 páginas), procura pelo nome cada eleito de 2024 do órgão (TSE: as duas
primeiras palavras do nome) e fica com as linhas cujo CARGO é de mandato. Assim fica de fora quem não está na lista
do TSE (suplente que assumiu, vice que virou prefeito).

Quando a tabela não traz valor (só nome, cargo e um link "Ver Detalhes"), o órgão fica sem consulta.
"""

from __future__ import annotations

import html as html_mod
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("laravelpessoal",)
CAMINHO = "/transparencia/pessoal/folha-pagamento"
MAX_PAGINAS = 40   # acima disto, busca pelo nome dos eleitos em vez de ler o mês todo
CARGOS_TSE = {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO", "vereador": "VEREADOR"}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def base(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def _opcoes(pagina: str, nome: str) -> list[tuple[str, str, bool]]:
    """(valor, texto, selecionada) das opções do <select name=nome>."""
    sel = re.search(rf'<select[^>]*name="{nome}".*?</select>', pagina, re.S | re.I)
    if not sel:
        return []
    out = []
    for attrs, txt in re.findall(r"<option([^>]*)>([^<]*)", sel.group(0), re.I):
        v = re.search(r'value="([^"]*)"', attrs)
        if v:
            out.append((v.group(1), _texto(txt), "selected" in attrs.lower()))
    return out


def tipo_mensal(pagina: str) -> str:
    for v, txt, _ in _opcoes(pagina, "tipo"):
        if "MENSAL" in sem_acento(txt).upper():
            return v
    raise SemConsulta("sem o tipo \"Folha mensal\" no formulário da folha")


def selecionado(pagina: str, nome: str) -> str | None:
    for v, _, sel in _opcoes(pagina, nome):
        if sel:
            return v
    return None


def ler(pagina: str) -> list[dict]:
    """As linhas da tabela #anexos_list como {coluna sem acento: valor}; a coluna de CPF é descartada."""
    i = pagina.find('id="anexos_list"')
    if i < 0:
        return []
    tabela = pagina[i:pagina.find("</table>", i)]
    cab = re.search(r"<thead.*?</thead>", tabela, re.S | re.I)
    if not cab:
        return []
    nomes = [sem_acento(_texto(x)).upper() for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S | re.I)]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela[cab.end():], re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cels) == len(nomes):
            out.append({n: v for n, v in zip(nomes, cels) if n != "CPF"})
    return out


def _col(r: dict, *prefixos: str) -> str | None:
    for k, v in r.items():
        if any(k.startswith(p) for p in prefixos):
            return v
    return None


def tem_valores(pagina: str) -> bool:
    i = pagina.find('id="anexos_list"')
    cab = re.search(r"<thead.*?</thead>", pagina[i:], re.S | re.I) if i >= 0 else None
    nomes = [sem_acento(_texto(x)).upper() for x in re.findall(r"<th[^>]*>(.*?)</th>", cab.group(0), re.S)] if cab else []
    return any(n.startswith(("PROVENTO", "VALOR BRUTO", "BRUTO", "REMUNERA")) for n in nomes)


def registro(r: dict) -> dict:
    bruto = _col(r, "PROVENTO", "VALOR BRUTO", "BRUTO", "REMUNERA")
    liquido = _col(r, "LIQUIDO", "VALOR LIQUIDO")
    if liquido is not None and re.sub(r"[^\d]", "", liquido).strip("0") == "":
        liquido = None   # "R$ 0,00": o portal não informou o líquido
    return {"nome": _col(r, "NOME") or "", "cargo": _col(r, "CARGO") or "", "bruto": bruto, "liquido": liquido}


def ultima_pagina(pagina: str) -> int:
    return max([int(x) for x in re.findall(r"[?&;]page=(\d+)", pagina)] or [1])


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
    url = base(orgao.get("link") or "") + CAMINHO
    s = s or Sessao(pausa=0.5, tempo=60)
    primeira = s.texto(url)
    if 'name="mes"' not in primeira or 'id="anexos_list"' not in primeira:
        raise SemConsulta(f"sem o formulário da folha (tipo, ano e mês) em {url}")
    tipo = tipo_mensal(primeira)
    if not tem_valores(primeira):
        raise SemConsulta("a tabela da folha não traz valores (só nome, cargo e o link \"Ver Detalhes\")")
    anos = {v for v, _, _ in _opcoes(primeira, "ano")}

    def pedir(ano: int, mes: int, nome: str = "", page: int = 1) -> str:
        q = {"f": "", "tipo": tipo, "ano": str(ano), "mes": str(mes), "nome": nome}
        if page > 1:
            q["page"] = str(page)
        return s.texto(url + "?" + urllib.parse.urlencode(q))

    def ler_tudo(ano: int, mes: int, nome: str, p1: str | None = None) -> list[dict]:
        p1 = p1 if p1 is not None else pedir(ano, mes, nome)
        regs = ler(p1)
        for n in range(2, ultima_pagina(p1) + 1):
            regs += ler(pedir(ano, mes, nome, n))
        return regs

    def buscar(ano: int, mes: int) -> list[dict]:
        if str(ano) not in anos:
            return []
        p1 = pedir(ano, mes)
        if selecionado(p1, "mes") not in (None, str(mes)) or selecionado(p1, "ano") not in (None, str(ano)):
            return []
        if not ler(p1):
            return []
        if ultima_pagina(p1) <= MAX_PAGINAS:
            return [registro(r) for r in ler_tudo(ano, mes, "", p1)]
        nomes = nomes_busca(orgao)
        if not nomes:
            raise SemConsulta("mês grande demais para ler inteiro e sem os eleitos de 2024 (TSE) para buscar pelo nome")
        out = []
        for n in nomes:
            out += [registro(r) for r in ler_tudo(ano, mes, n)]
        return out or [{"nome": "", "cargo": ""}]   # mês publicado, mas sem eleito achado pelo nome

    return percorrer(orgao, "laravelpessoal", url, meses, buscar, hoje=hoje)
