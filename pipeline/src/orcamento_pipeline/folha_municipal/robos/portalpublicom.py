"""Robô dos portais da Publicom (`<órgão>.portalpublicom.com.br` e `<órgão>.portaldomunicipio.com.br`), achado em
05/12/2026 na Câmara de Valença (BA) e na Prefeitura de Bela Vista do Maranhão (MA).

Sem captcha nem login: `GET /transparencia/pessoal/folha-pagamento?f=&tipo=<código>&ano=AAAA&mes=M&nome=&page=N`
traz a folha do mês em páginas (50 ou 10 linhas): matrícula (mascarada), nome, cargo ("0101005 - VEREADOR"),
lotação, admissão, total de vencimentos, descontos e líquido. Não há filtro de cargo: o robô lê as páginas todas. O
`tipo` (a folha) é o do link do PNTP ou o primeiro do campo `tipo` da página.

O mesmo sistema está no domínio próprio de algumas prefeituras do Maranhão (DOMINIOS_PROPRIOS, achados em 06/12/2026),
com mais dois modelos de tabela:
- Paço do Lumiar: Nome, Cargo, Lotação, Admissão, Demissão, Horas Semanais e Proventos (só o bruto), 10 linhas por
  página e uns 650 páginas por mês. O campo `nome` acha por trecho do nome (não do cargo). Quando o mês passa de
  MAX_PAGINAS páginas, o robô procura cada eleito de 2024 do órgão (TSE: as duas primeiras palavras do nome) em vez
  de ler o mês todo, e fica com as linhas de cargo de mandato.
- Açailândia: NOME, CPF (mascarado; não lido), CARGO, PROVENTOS ("Base: R$ ... Descontos R$ ... Líquido: R$ ..."
  numa célula), LOTAÇÃO, CARGA HORÁRIA, ADMISSÃO e DESLIGAMENTO; o mês vem inteiro numa página só (6 MB).
"""

from __future__ import annotations

import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento
from ._mensal import DO_ORGAO, Sessao, percorrer
from ._tabela import linhas

EMPRESAS = ("outra:portalpublicom.com.br", "outra:portaldomunicipio.com.br")
CAMINHO = "/transparencia/pessoal/folha-pagamento"
TIPOS = {"camaravalenca.portalpublicom.com.br": "213", "belavista.portaldomunicipio.com.br": "198"}
DOMINIOS_PROPRIOS = {"pacodolumiar.ma.gov.br", "acailandia.ma.gov.br"}
MAX_PAGINAS = 40   # acima disto, procura os eleitos pelo nome em vez de ler o mês todo
CARGOS_TSE = {"prefeito": "PREFEITO", "vice-prefeito": "VICE-PREFEITO", "vereador": "VEREADOR"}


def host(link: str) -> str:
    h = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if h.removeprefix("www.") in DOMINIOS_PROPRIOS:
        return h
    if not re.search(r"portalpublicom\.com\.br$|portaldomunicipio\.com\.br$", h):
        raise SemConsulta(f"o link não é de um portal da Publicom: {link}")
    return h


def ler(pagina: str) -> list[dict]:
    """Quatro modelos de tabela: com matrícula (Matrícula, Nome, cargo, ..., Total Vencimento, Descontos, Total
    Líquido); sem (NOME, CARGO, LOTAÇÃO, ADMISSÃO, DEMISSÃO, HORAS SEMANAIS, PROVENTOS, LÍQUIDOS); o de Paço do Lumiar,
    sem o líquido (Nome, Cargo, Lotação, Admissão, Demissão, Horas Semanais, Proventos); e o de Açailândia (NOME, CPF,
    CARGO, "Base: ... Descontos ... Líquido: ...", LOTAÇÃO, CARGA HORÁRIA, ADMISSÃO, DESLIGAMENTO)."""
    out = []
    for c in linhas(pagina):
        if len(c) == 8 and "BASE:" in c[3].upper():
            v = re.findall(r"[\d.]+,\d{2}", c[3])
            if len(v) >= 3:
                out.append({"nome": c[0], "cargo": re.sub(r"^\d+\s*-\s*", "", c[2]), "bruto": v[0], "liquido": v[2]})
            continue
        if len(c) == 7 and re.search(r"\d,\d{2}", c[-1]):
            out.append({"nome": c[0], "cargo": re.sub(r"^\d+\s*-\s*", "", c[1]), "bruto": c[-1], "liquido": None})
            continue
        if len(c) >= 10 and re.search(r"\d,\d{2}", c[-1]):
            out.append({"nome": c[1], "cargo": re.sub(r"^\d+\s*-\s*", "", c[2]), "bruto": c[-3], "liquido": c[-1]})
        elif len(c) == 8 and re.search(r"\d,\d{2}", c[-1]):
            out.append({"nome": c[0], "cargo": re.sub(r"^\d+\s*-\s*", "", c[1]), "bruto": c[-2], "liquido": c[-1]})
    return out


def ultima_pagina(pagina: str) -> int:
    return max([int(x) for x in re.findall(r"[?&;]page=(\d+)", pagina)] or [1])


def nomes_busca(orgao: dict) -> list[str]:
    """As duas primeiras palavras do nome de cada eleito de 2024 do órgão, sem acento."""
    quero = {CARGOS_TSE[m] for m in DO_ORGAO[orgao["orgao"]]}
    out = []
    for cargo, nome in eleitos_2024(orgao["uf"], orgao["municipio"]):
        n = " ".join(sem_acento(nome).split()[:2])
        if cargo in quero and n and n not in out:
            out.append(n)
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    h = host(orgao["link"])
    url = f"https://{h}{CAMINHO}"
    s = s or Sessao(pausa=0.5)
    tipo = TIPOS.get(h)
    if not tipo:
        m = re.search(r'name="tipo"[^>]*>.*?<option[^>]*value="(\d+)"', s.texto(url), re.S)
        if not m:
            raise SemConsulta(f"sem a folha de pagamento em {url}")
        tipo = m.group(1)

    def abrir(ano, mes, nome, page) -> str:
        """A página da folha; mês ainda sem folha dá 404 em alguns portais (Açailândia): volta vazio."""
        q = url + "?" + urllib.parse.urlencode({"f": "", "tipo": tipo, "ano": ano, "mes": mes, "nome": nome,
                                                "page": page})
        st, _, corpo = s.pedir(q)
        if st == 404:
            return ""
        if st >= 400:
            raise ConnectionError(f"{q}: {st}")
        return corpo.decode("utf-8", "replace")

    def ler_paginas(ano, mes, nome="", primeira=None):
        out, page = [], 1
        while page <= 200:
            pagina = primeira if (page == 1 and primeira is not None) else abrir(ano, mes, nome, page)
            regs = ler(pagina)
            if not regs or (out and regs[0] in out):
                break
            out += regs
            if page >= ultima_pagina(pagina):
                break
            page += 1
        return out

    def buscar(ano, mes):
        p1 = abrir(ano, mes, "", 1)
        if not ler(p1):
            return []
        if ultima_pagina(p1) <= MAX_PAGINAS:
            return ler_paginas(ano, mes, primeira=p1)
        nomes = nomes_busca(orgao)
        if not nomes:
            raise SemConsulta("folha grande demais para ler toda e sem os eleitos de 2024 (TSE) para buscar")
        out = []
        for n in nomes:
            out += ler_paginas(ano, mes, n)
        return out or [{"nome": "", "cargo": ""}]   # mês publicado, sem eleito achado pelo nome

    return percorrer(orgao, orgao.get("empresa") or EMPRESAS[0], url, meses, buscar, hoje=hoje)
