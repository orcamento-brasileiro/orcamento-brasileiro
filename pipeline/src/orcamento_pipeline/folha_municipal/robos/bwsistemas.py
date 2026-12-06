"""Robô do portal da transparência da BW Sistemas (bwinformatica.com.br, "BW Folha Pagamento"), ASP.NET MVC em
servidores dos próprios órgãos (`http://<ip>:<porta>/`). Achado em 06/12/2026 em quatro órgãos paulistas do lote G2:
Câmara de Estrela d'Oeste, Prefeituras de Três Fronteiras e São João de Iracema e Câmara de Turiúba.

Sem captcha nem login. A folha não é uma consulta: são PDFs gerados pelo sistema de folha da BW, um por mês:
1. `/G1?IDMENU=7` ("Gestão Pessoal") lista as pastas de arquivos (`/G1/GA?idMenu=7&idSubMenu=N&tipo=...`: "Gestão
   Pessoal", "Cargos e Salários", "Efetivos"...).
2. Cada pasta é uma tabela (Grid.Mvc) com Exercício, Mês, Descrição e o link do PDF
   (`\\Content\\Arquivos\\<tipo>\\<ano>\\<mês>\\<uuid>-<nome>.pdf`).
3. O PDF é um de três relatórios do sistema, conforme o órgão:
   - "Folha de Pagamento" (holerite de cada pessoa: `18 - NOME Data Nascimento: ...`, as verbas,
     `LÍQUIDO A RECEBER: x VENCIMENTOS: y DESCONTOS: z`, `SEÇÃO: ... - VEREADOR` e `FUNÇÃO: 5 - PRESIDENTE ...`);
   - "Relação de Líquido do Mês" (uma linha por pessoa: `1519 - NOME 188 - PREFEITO MUNICIPAL PREF 15.326,22
     15.326,22 11.303,89`, com faixa, salário base, bruto e líquido);
   - "Portal da Transparência - Folha Mensal", com "Total Bruto" e "Total Líquido" (`18 - NOME 120 - <ÓRGÃO>
     VEREADOR Ativo R$ 4.644,34 R$ 0,00 R$ 4.192,64`; o nome do órgão é o do cabeçalho do PDF). Na Câmara, a função
     "PRESIDENTE" sozinha é o vereador presidente ("VEREADOR (PRESIDENTE)", que `mandato` reconhece);
   - a mesma "Folha Mensal" em versão resumida (só nome e cargo, sem valor) ou tabelas de cargos e salários: não dão o
     valor de cada pessoa, e o órgão fica `SemConsulta` se só houver isso.
O holerite traz a data de nascimento: o robô lê só nome, cargo e totais, e não guarda o PDF.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("bwsistemas",)
_PASTA = re.compile(r'class="elemento-subitens">([^<]*)</p>\s*<a[^>]*href="(/G1/GA\?[^"]*)"', re.S)
_LINHA = re.compile(r'data-name="Exercicio">\s*(\d{4})\s*</td>\s*<td[^>]*data-name="Mes">\s*(\d{1,2})\s*</td>\s*'
                    r'<td[^>]*data-name="Descricao">([^<]*)</td>\s*<td[^>]*>\s*<a href="([^"]+)"', re.S)
_PAGINAS = re.compile(r"P[áa]gina\s+\d+\s+de\s+(\d+)")
_V = r"(\d{1,3}(?:\.\d{3})*,\d{2})"
_RELACAO = re.compile(rf"^\d+ - (.+?) \d+ - (.+) {_V} {_V} {_V}$")
_PESSOA = re.compile(r"^\d+ - (.+?)\s+Data Nascimento:")
_TOTAIS = re.compile(rf"L[ÍI]QUIDO A RECEBER:\s*{_V}\s+VENCIMENTOS:\s*{_V}")
_FUNCAO = re.compile(r"FUN[ÇC][ÃA]O:\s*\d+ - (.+?)\s+FAIXA SALARIAL")
_SECAO = re.compile(r"SE[ÇC][ÃA]O:\s*\d+ - (.+?)\s+V[ÍI]NCULO")
_MENSAL = re.compile(rf"^\d+ - (.+?) \d+ - (.+) (\S+) R\$ ?{_V} R\$ ?{_V} R\$ ?{_V}$")
_MESA = re.compile(r"^(PRESIDENTE|VICE[- ]PRESIDENTE|\d?[ºª°]? ?SECRET[AÁ]RIO)$", re.I)
_TABELA = ("CARGOS E SAL", "SUBSIDIO", "ESTAGI")   # pastas e arquivos que não são a folha nominal


def base(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"órgão sem endereço: {link!r}")
    return f"{u.scheme or 'http'}://{u.netloc}"


def texto_pdf(dados: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def ler_relacao(texto: str) -> list[dict]:
    """"Relação de Líquido do Mês": nome, cargo (sem a faixa), bruto e líquido."""
    out = []
    for l in texto.splitlines():
        m = _RELACAO.match(l.strip())
        if m:
            nome, resto, _base, bruto, liq = m.groups()
            cargo = resto.rsplit(" ", 1)[0] if " " in resto else resto   # o último pedaço é a faixa salarial
            out.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liq})
    return out


def ler_folha_mensal(texto: str, orgao: str = "") -> list[dict]:
    """"Folha Mensal" com valores: nome, cargo (sem o nome do órgão, que vem antes), situação, bruto e líquido."""
    linhas = texto.splitlines()
    entidade = sem_acento(re.split(r"\s+P[áa]gina:", linhas[0])[0]).upper().strip() if linhas else ""
    out = []
    for l in linhas:
        m = _MENSAL.match(l.strip())
        if not m:
            continue
        nome, meio, situacao, bruto, _mes, liq = m.groups()
        cargo = meio
        if entidade and sem_acento(meio).upper().startswith(entidade):
            cargo = meio[len(entidade):].strip()
        if orgao == "camara" and _MESA.match(cargo):
            cargo = f"VEREADOR ({cargo})"
        out.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liq, "situacao": situacao})
    return out


def ler_holerites(texto: str) -> list[dict]:
    """"Folha de Pagamento" (holerites): uma pessoa por bloco; o cargo é a função, com a seção quando a função é da
    Mesa ("PRESIDENTE", na seção "VEREADOR")."""
    out, atual = [], None
    for l in texto.splitlines():
        l = l.strip()
        p = _PESSOA.match(l)
        if p:
            atual = {"nome": p.group(1).strip(), "cargo": "", "bruto": None, "liquido": None, "secao": ""}
            out.append(atual)
            continue
        if atual is None:
            continue
        t = _TOTAIS.search(l)
        if t:
            atual["liquido"], atual["bruto"] = t.group(1), t.group(2)
        s = _SECAO.search(l)
        if s:
            atual["secao"] = s.group(1).strip()
        f = _FUNCAO.search(l)
        if f:
            atual["cargo"] = f.group(1).strip()
    for r in out:
        secao = r.pop("secao")
        if not mandato(r["cargo"]) and "VEREADOR" in sem_acento(secao).upper():
            r["cargo"] = f"{secao} ({r['cargo']})".strip()
    return out


def ler(texto: str, orgao: str = "") -> list[dict] | None:
    """As pessoas do PDF; None se o relatório não tem o valor de cada pessoa."""
    if "Data Nascimento" in texto and "QUIDO A RECEBER" in texto:
        return ler_holerites(texto)
    if "Total Bruto" in texto:
        return ler_folha_mensal(texto, orgao) or None
    return ler_relacao(texto) or None


def arquivos(s: Sessao, b: str) -> dict[tuple[int, int], list[str]]:
    """(ano, mês) -> PDFs da folha, de todas as pastas de "Gestão Pessoal" que não são tabela de cargos."""
    st, _, corpo = s.pedir(f"{b}/G1?IDMENU=7")
    if st >= 400:
        raise ConnectionError(f"{b}/G1?IDMENU=7: {st}")
    pastas = [(html.unescape(t), html.unescape(h)) for t, h in _PASTA.findall(corpo.decode("utf-8", "replace"))]
    if not pastas:
        raise SemConsulta(f"o portal da BW não tem pastas em Gestão Pessoal ({b}/G1?IDMENU=7)")
    out: dict[tuple[int, int], list[str]] = {}
    for titulo, href in pastas:
        if any(x in sem_acento(titulo).upper() for x in _TABELA[2:]):
            continue
        pagina, total = 1, 1
        while pagina <= total:
            url = b + href + (f"&grid-page={pagina}" if pagina > 1 else "")
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            t = corpo.decode("utf-8", "replace")
            m = _PAGINAS.search(t)
            total = min(int(m.group(1)), 10) if m else 1
            for ano, mes, desc, pdf in _LINHA.findall(t):
                if any(x in sem_acento(html.unescape(desc)).upper() for x in _TABELA):
                    continue
                caminho = html.unescape(pdf).replace("\\", "/")
                out.setdefault((int(ano), int(mes)), []).append(urllib.parse.urljoin(b + "/", urllib.parse.quote(caminho)))
            pagina += 1
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, ler_pdf=texto_pdf) -> tuple[list, dict]:
    s = s or Sessao(pausa=0.8, tempo=60)
    b = base(orgao.get("link") or "")
    pdfs = arquivos(s, b)
    if not pdfs:
        raise SemConsulta(f"o portal da BW não tem PDF de folha mensal em Gestão Pessoal ({b})")
    sem_valor = []

    def buscar(ano, mes):
        regs = []
        for url in pdfs.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400:
                raise ConnectionError(f"{url}: {st}")
            r = ler(ler_pdf(corpo), orgao.get("orgao", ""))
            if r is None:
                sem_valor.append(url)
            else:
                regs += r
        return regs

    try:
        return percorrer(orgao, "bwsistemas", f"{b}/G1?IDMENU=7", meses, buscar)
    except SemConsulta:
        if sem_valor:
            raise SemConsulta(f"os PDFs de folha do portal da BW só têm nome e cargo, ou a tabela de cargos e "
                              f"salários, sem o valor de cada pessoa (ex.: {sem_valor[0]})") from None
        raise
