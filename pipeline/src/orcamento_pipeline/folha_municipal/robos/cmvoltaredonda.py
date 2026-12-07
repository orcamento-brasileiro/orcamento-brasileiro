"""Robô da Câmara Municipal de Volta Redonda (RJ): PDFs mensais "Subsídio Vereadores" do site da Câmara (Plone).

A Câmara está na PortalTP (cmvoltaredonda-rj.portaltp.com.br), mas lá, em 2026, todas as verbas de todos os
servidores vêm zeradas (a API e a ficha de cada servidor mostram R$ 0,00; só o "valor padrão" do cargo aparece). Os
valores pagos aos vereadores estão no site da Câmara, sem captcha nem login:
- `.../recursos-humanos/vereadores` lista uma pasta por ano ("Subsídio Vereadores exercício de 2026"; o endereço muda
  de ano para ano: `subsidio-vereadores-2024`, `subsidios-vereadores-2023`...);
- a pasta do ano tem uma subpasta por mês (`/janeiro`, `/marco`...), e cada uma tem um PDF (`Vereadores.pdf`,
  às vezes `Vereador.pdf`).
O PDF é uma tabela com matrícula, nome, cargo, local, as verbas, VALOR BRUTO, PREVIDÊNCIA, IRRF, ABATE TETO e
SÁLARIO LÍQUIDO (sic). Há três arranjos:
- tabela com grade numa página só (dez/2025, jan/2026);
- tabela com grade partida em três páginas lado a lado (nome e primeira verba; as outras verbas e o bruto;
  abate-teto e líquido), na mesma ordem de linhas (ago/2026): as páginas se juntam pela ordem das linhas;
- tabela sem grade (mai–jul/2026), em que o pdfplumber não acha tabela: o robô lê o texto, uma linha por pessoa,
  e casa os valores com os títulos do cabeçalho (o valor da diária vem sem o "R$").
Bruto = VALOR BRUTO; líquido = SÁLARIO LÍQUIDO como publicado. A "DIÁRIA PAGA" (fora do bruto) às vezes entra no
líquido publicado (ago/2026) e às vezes não (mai/2026), por isso o robô não mexe no líquido e só anota a diária na
situação. Não há CPF no PDF.
"""

from __future__ import annotations

import html
import io
import re
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("cmvoltaredonda",)
INDICE = ("https://www.voltaredonda.rj.leg.br/transparencia/portal-da-transparencia/recursos-humanos/vereadores")
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
_LINK = re.compile(r'<a[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', re.S)


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def pastas_dos_anos(pagina: str) -> dict[int, str]:
    """{ano: endereço da pasta} das pastas "Subsídio(s) Vereadores ... <ano>" da página dos vereadores."""
    out = {}
    for href, rot in _LINK.findall(pagina):
        t = sem_acento(_txt(rot))
        m = re.search(r"SUBSIDIOS?\s+VEREADORES\b.*?\b(20\d\d)\b", t)
        if m and href.startswith(INDICE + "/") and "/view" not in href:
            out.setdefault(int(m.group(1)), href.rstrip("/"))
    return out


def pastas_dos_meses(pagina: str, pasta_ano: str) -> dict[int, str]:
    """{mês: endereço da subpasta} dentro da pasta do ano."""
    out = {}
    for href, _ in _LINK.findall(pagina):
        m = re.fullmatch(re.escape(pasta_ano) + r"/([a-z\-]+)/?", href)
        if m and m.group(1) in MESES:
            out[MESES.index(m.group(1)) + 1] = href.rstrip("/")
    return out


def pdfs_do_mes(pagina: str, pasta_mes: str) -> list[str]:
    """Os PDFs da subpasta do mês (sem o "/view" do Plone, que é a página de visualização)."""
    out = []
    for href, _ in _LINK.findall(pagina):
        if href.startswith(pasta_mes + "/") and re.search(r"\.pdf(/view)?$", href, re.I):
            u = re.sub(r"/view$", "", href)
            if u not in out:
                out.append(u)
    return out


def _cel(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def ler_tabelas(tabelas: list[list[list]]) -> list[dict]:
    """As linhas da folha a partir das tabelas do pdfplumber (na ordem das páginas).

    Uma tabela com a coluna "NOME FUNCIONÁRIO" começa um bloco; as tabelas seguintes sem essa coluna são as outras
    colunas das mesmas linhas, na mesma ordem."""
    blocos: list[list[dict]] = []
    for t in tabelas:
        if not t or not t[0]:
            continue
        cab = [sem_acento(_cel(c)) for c in t[0]]
        linhas = [r for r in t[1:] if any(_cel(c) for c in r)]
        if "NOME FUNCIONARIO" in cab:
            blocos.append([{cab[i]: _cel(r[i]) for i in range(min(len(cab), len(r))) if cab[i]} for r in linhas])
        elif blocos:
            bloco = blocos[-1]
            if len(linhas) != len(bloco):
                raise ValueError(f"página com {len(linhas)} linhas para um bloco de {len(bloco)}")
            for d, r in zip(bloco, linhas):
                d.update({cab[i]: _cel(r[i]) for i in range(min(len(cab), len(r))) if cab[i]})
    out = []
    for d in (x for b in blocos for x in b):
        nome = d.get("NOME FUNCIONARIO", "")
        if not nome:
            continue
        out.append(_registro(d))
    return out


def _registro(d: dict) -> dict:
    diaria = num(d.get("DIARIA PAGA")) or 0.0
    return {"nome": d.get("NOME FUNCIONARIO", ""), "cargo": d.get("NOME CARGO", ""), "bruto": num(d.get("VALOR BRUTO")),
            "liquido": num(d.get("SALARIO LIQUIDO")), "mes_ano": d.get("MES/ANO", ""),
            "situacao": ("diária paga no mês: R$ " + f"{diaria:,.2f}".replace(",", "_").replace(".", ",")
                         .replace("_", ".")) if diaria else ""}


# Títulos das colunas de valor, na forma sem acento do cabeçalho (para ler a tabela sem grade pelo texto).
TITULOS = [r"VENC/GRAT\S*", r"ATS", r"AD\. INSALUBRIDADE", r"GNS/GNT", r"RETIDE", r"GSE I II III",
           r"V\. C(?:ESTA)? BASICA", r"DIARIA PAGA", r"AJ\.\s?FINANCEIRA", r"VALOR BRUTO", r"PREVIDENCIA", r"IRRF",
           r"ABATE TETO", r"SALARIO LIQUIDO"]
_VALOR = r"(?:R\$\s*)?-?\d{1,3}(?:\.\d{3})*,\d{2}"
_LINHA = re.compile(r"^(?:\d+\s+(\d\d/\d{4})\s+)?\d+(?:\s*-\s*\d+)?\s+(.+?)\s+((?:" + _VALOR + r"\s*)+)$")
_CARGO = re.compile(r"\s(VEREADORA?|PRESIDENTE)\b")


def titulos_do_cabecalho(cab: str) -> list[str]:
    """Os títulos das colunas de valor, na ordem, a partir da linha de cabeçalho (sem acento)."""
    i = cab.find("NOME LOCAL")
    if i < 0:
        raise ValueError(f"cabeçalho sem NOME LOCAL: {cab[:80]}")
    resto, out = cab[i + len("NOME LOCAL"):].strip(), []
    while resto:
        for rx in TITULOS:
            m = re.match(rx + r"(\s+|$)", resto)
            if m:
                out.append(m.group(0).strip())
                resto = resto[m.end():]
                break
        else:
            raise ValueError(f"título de coluna desconhecido: {resto[:40]}")
    return out


def ler_texto(texto: str) -> list[dict]:
    """A folha a partir do texto da tabela sem grade: cabeçalho e uma linha por pessoa."""
    linhas = texto.splitlines()
    cab = next((sem_acento(x) for x in linhas if "NOME FUNCION" in sem_acento(x)), None)
    if cab is None:
        return []
    titulos = [_titulo(t) for t in titulos_do_cabecalho(cab)]
    out: list[dict] = []
    for x in linhas:
        m = _LINHA.match(x.strip())
        if not m:
            continue
        valores = re.findall(_VALOR, m.group(3))
        if len(valores) != len(titulos):
            raise ValueError(f"{len(valores)} valores para {len(titulos)} colunas: {x[:60]}")
        c = _CARGO.search(" " + m.group(2))
        if not c:
            continue
        d = {"NOME FUNCIONARIO": (" " + m.group(2))[:c.start()].strip(), "NOME CARGO": c.group(1),
             "MES/ANO": m.group(1) or ""}
        d.update(dict(zip(titulos, valores)))
        out.append(_registro(d))
    return out


def _titulo(t: str) -> str:
    """O título na forma das tabelas com grade ("V. C BASICA" e "V. CESTA BASICA" são o mesmo)."""
    return re.sub(r"\s+", " ", t).strip()


def ler_pdf(corpo: bytes) -> list[dict]:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        regs = ler_tabelas([t for p in pdf.pages for t in p.extract_tables()])
        if not regs:  # tabela sem grade
            regs = ler_texto("\n".join(p.extract_text() or "" for p in pdf.pages))
    return regs


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o site da Câmara de Volta Redonda só tem a folha dos vereadores")
    s = s or Sessao(pausa=0.8, tempo=60)
    anos = pastas_dos_anos(s.texto(INDICE))
    if not anos:
        raise SemConsulta(f"nenhuma pasta 'Subsídio Vereadores' em {INDICE}")
    meses_do_ano: dict[int, dict[int, str]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            return []
        if ano not in meses_do_ano:
            meses_do_ano[ano] = pastas_dos_meses(s.texto(anos[ano]), anos[ano])
        pasta = meses_do_ano[ano].get(mes)
        if not pasta:
            return []
        regs = []
        for u in pdfs_do_mes(s.texto(pasta), pasta):
            if re.search(r"13|decimo|ferias", sem_acento(u.rsplit("/", 1)[-1]), re.I):
                continue
            st, _, corpo = s.pedir(u)
            if st >= 400 or not corpo.startswith(b"%PDF"):
                raise ConnectionError(f"{u}: {st}")
            for r in ler_pdf(corpo):
                # a coluna MÊS/ANO, quando vem, tem de bater com a pasta
                if r["mes_ano"] and r["mes_ano"] != f"{mes:02d}/{ano}":
                    continue
                regs.append(r)
        return regs

    return percorrer(orgao, EMPRESAS[0], INDICE, meses, buscar, hoje=hoje)
