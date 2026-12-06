"""Robô dos portais WordPress da MTransparente (`<órgão>.mtransparente.com.br`), achado em 06/12/2026 na Prefeitura
e na Câmara de Barreiras (BA): portaldatransparencia.barreiras.ba.gov.br/relacao-de-servidores/ e
portaldatransparencia.cmbarreiras.ba.gov.br/relacao-de-servidores/.

Sem captcha nem login. A página "Relação de Servidores" é uma lista de arquivos, um PDF por mês (os 30 mais
novos, uns dois anos): a coluna Título traz "NOVEMBRO - 2026" e a descrição ("RELAÇÃO DOS SERVIDORES - FOLHA
NORMAL 09/2026", "... ADIANTAMENTO 13° SALÁRIO ..."); o link vai para `<órgão>.mtransparente.com.br/admin//data/
SERVIDORES<ddmmaaHHMMSS>.pdf`. Ficam só as folhas normais (13º, férias, adiantamento, complementar e rescisão
saem); quando um mês tem dois arquivos, vale o enviado por último (a data está no nome do arquivo).

O PDF é o relatório do sistema de folha, sem CPF: uma linha por pessoa com matrícula, nome, cargo, regime/vínculo,
lotação e, no fim, provento, desconto e líquido. O cabeçalho diz a folha ("FOLHA.........: 1-Normal, 3-Complementar",
"FOLHA.........: 4-Adiant. 13º", "Tipo de Folha: 1 - Normal"): em 09/2026 a Prefeitura publicou dois arquivos com o
mesmo título, um deles só do adiantamento do 13º; o robô pula o PDF cuja folha não é a normal. Prefeitura ("Listagem Sintética E-TCM", 400 páginas) e Câmara
("Servidores Provento X Desconto X Líquido") usam relatórios diferentes, mas nos dois o mandato vem com o regime
"Agente Político" ("PREFEITO Agente Político", "VEREADOR(A) Agente Político"): o robô lê o texto do PDF e fica com
essas linhas. Nome longo quebra em linhas antes da linha dos valores ("DICIOLA FIGUEIREDO DE ANDRADE" / "BAQUEIRO" /
"38061 VEREADOR(A) Agente Político ..."): o robô junta essas linhas ao nome. Em Barreiras o vice-prefeito está na folha como Procurador-Geral (também "Agente Político"), com o
salário do cargo de secretário: não entra, porque o cargo não é o de vice.
"""

from __future__ import annotations

import html as html_mod
import re
import threading
import urllib.parse
from datetime import date, datetime

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("mtransparente",)
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
FORA = re.compile(r"13|DECIMO|FERIAS|ADIANTAMENTO|COMPLEMENT|RESCIS|SUPLEMENT")
VALOR = r"-?[\d.]+,\d{2}"
LINHA = re.compile(rf"^\s*(\d+)\s+(.+?)\s+Agente\s+Pol[ií]tico\b.*?\s({VALOR})\s+({VALOR})\s+({VALOR})\s*$")
CARGO = re.compile(r"\b(VICE[\s-]*PREFEIT|PREFEIT|VEREADOR|PRESIDENTE\s+(DA\s+)?CAMARA)")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _enviado(url: str) -> datetime:
    m = re.search(r"(\d{12})\.pdf", url, re.I)
    try:
        return datetime.strptime(m.group(1), "%d%m%y%H%M%S") if m else datetime.min
    except ValueError:
        return datetime.min


def arquivos(pagina: str, base: str) -> dict[tuple[int, int], list[str]]:
    """{(ano, mês): links dos PDFs da folha normal}, do enviado por último para o primeiro."""
    por_mes: dict[tuple[int, int], list[str]] = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        t = sem_acento(_texto(tr))
        m = re.search(r"\b(" + "|".join(MESES) + r")\s*-\s*(\d{4})\b", t)
        link = re.search(r'href="([^"]+\.pdf)"', tr, re.I)
        if not m or not link:
            continue
        descricao = t[m.end():]
        if FORA.search(descricao):
            continue
        chave = (int(m.group(2)), MESES.index(m.group(1)) + 1)
        por_mes.setdefault(chave, []).append(urllib.parse.urljoin(base, html_mod.unescape(link.group(1))))
    return {k: sorted(v, key=_enviado, reverse=True) for k, v in por_mes.items()}


_PDFIUM = threading.Lock()   # o pdfium não é seguro entre threads (a coleta roda órgãos em paralelo): um PDF por vez


def texto_pdf(dados: bytes) -> str:
    import pypdfium2 as pdfium

    with _PDFIUM:
        doc = pdfium.PdfDocument(dados)
        try:
            return "\n".join(p.get_textpage().get_text_range() for p in doc)
        finally:
            doc.close()


def folha_normal(texto: str) -> bool:
    """O cabeçalho do PDF diz que a folha é a normal (ou todas)? Sem cabeçalho de folha, aceita."""
    m = re.search(r"(?:FOLHA\.*:|Tipo de Folha:)\s*(.+)", texto[:3000])
    if not m:
        return True
    f = sem_acento(m.group(1))
    return "NORMAL" in f or "TODOS" in f


def ler(texto: str) -> list[dict]:
    """As linhas de agente político cujo cargo é de mandato: {nome, cargo, bruto, liquido}."""
    out, antes = [], []
    for linha in texto.splitlines():
        linha = linha.strip()
        m = LINHA.match(linha)
        if not m:
            # nome que quebrou em linhas antes da linha dos valores; linha de outra pessoa zera
            antes = [] if re.match(r"\d", linha) else (antes + [linha])[-3:]
            continue
        resto, quebrado = m.group(2), antes
        antes = []
        c = CARGO.search(sem_acento(resto))
        if not c:
            continue
        nome, cargo = resto[:c.start()].strip(), resto[c.start():].strip()
        if not nome:
            nome = " ".join(x for x in quebrado if re.fullmatch(r"[A-ZÀ-Ý' .-]+", x))
        if nome and mandato(cargo):
            out.append({"nome": nome, "cargo": cargo, "bruto": m.group(3), "liquido": m.group(5)})
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    link = (orgao.get("link") or "").strip()
    if not urllib.parse.urlsplit(link).netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    s = s or Sessao(pausa=0.5, tempo=120)
    lista = arquivos(s.texto(link), link)
    if not lista:
        raise SemConsulta(f"nenhum PDF de folha normal na lista de {link}")

    def buscar(ano: int, mes: int) -> list[dict]:
        for url in lista.get((ano, mes), []):
            st, _, corpo = s.pedir(url)
            if st >= 400 or not corpo.startswith(b"%PDF"):
                raise ConnectionError(f"{url}: {st}")
            texto = texto_pdf(corpo)
            if folha_normal(texto):
                return ler(texto) or [{"nome": "", "cargo": ""}]   # mês publicado, sem mandato achado
        return []

    return percorrer(orgao, "mtransparente", link, meses, buscar, hoje=hoje)
