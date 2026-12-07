"""Robô da folha de Betim (MG): os arquivos mensais de remuneração da Prefeitura e da Câmara.

Sem captcha nem login (achado em 05/12/2026).

Prefeitura — o Portal da Transparência (`servicos.betim.mg.gov.br/transparencia/#/gestao-pessoas`, Angular sobre uma
API GeneXus) tem a busca de servidores (`rest/APIServidor/ListarResultados`), mas ela traz nome e cargo sem valores.
Os valores estão na aba "Remuneração - PMB" da mesma página: `rest/APIServico/ListarServicosDetalhes?
Servicolink=gestao-pessoas` devolve as abas, e a de link `remuneracao-pmb` tem os links de um PDF e um XLSX por mês
(`sistemas.betim.mg.gov.br/transparencia/docs/remuneracao/remuneracao_<mês>_<ano>.xlsx`, cerca de 5 MB). A planilha
tem uma linha de títulos (Matrícula, Nome, Função, Lotação, ..., "Total Rend. Brutos", ..., "Rend. Líquido. Total") e
cada servidor ocupa duas linhas seguidas: alguns valores (o líquido, a previdência) ficam na segunda. O robô junta as
duas, lê só nome, função e os totais, e guarda o prefeito e o vice ("PREFEITO MUNICIPAL", "VICE-PREFEITO MUNICIPAL").
A matrícula não é guardada.

Câmara — a página "Remuneração" do site da Câmara é um Blazor Server (nada sai sem o navegador), mas os arquivos têm
endereço fixo: `camarabetim.mg.gov.br/downloads/Transparencia/pessoal/despesas/<ano>/despesas_pessoal_<AAAAMM>.pdf`.
Cada PDF tem uma linha por pessoa e tipo de folha: matrícula, nome, data de nomeação, cargo e vínculo ("Vereador - AP"),
lotação, situação (A, E, AP, F, P, L), 14 valores de proventos (colunas V a XVIII), 6 de descontos (XIX a XXIV,
negativos) e o tipo de folha (XXV: 1 normal, 2 férias, 3 acerto ou rescisão, 4 13º, 5 especial). Fica só a folha
normal; bruto = soma dos proventos e líquido = bruto + descontos. O PDF não traz CPF.

O certificado de `sistemas.betim.mg.gov.br` (Sectigo) sobe até a raiz "Sectigo Public Server Authentication Root R46",
que não está na lista de raízes do sistema, mas está na do certifi: o robô verifica o TLS com a lista do certifi.
"""

from __future__ import annotations

import io
import re
import ssl
import unicodedata
import urllib.request
from datetime import date

import certifi

from ..comum import SemConsulta
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("betim",)
PORTAL = "https://servicos.betim.mg.gov.br/transparencia/"
ABAS = PORTAL + "rest/APIServico/ListarServicosDetalhes?Servicolink=gestao-pessoas"
CAMARA = "https://www.camarabetim.mg.gov.br/"
PDF_CAMARA = CAMARA + "downloads/Transparencia/pessoal/despesas/{ano}/despesas_pessoal_{ano}{mes:02d}.pdf"
MESES = {m: i for i, m in enumerate(["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
                                     "setembro", "outubro", "novembro", "dezembro"], 1)}


def _simples(s: str) -> str:
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


# --- Prefeitura ---

def arquivos_pmb(abas: dict) -> dict[tuple[int, int], str]:
    """(ano, mês) → link do XLSX da aba "Remuneração - PMB"."""
    out = {}
    for aba in abas.get("Abas") or []:
        if aba.get("ServicoAbaLink") != "remuneracao-pmb":
            continue
        for href in re.findall(r'href="([^"]+\.xlsx)"', aba.get("ServicoAbaConteudoEstatico") or ""):
            m = re.search(r"remuneracao_([a-zà-ÿ]+)_(\d{4})\.xlsx$", _simples(href))
            if m and m.group(1) in MESES:
                out.setdefault((int(m.group(2)), MESES[m.group(1)]), href)
    return out


def ler_xlsx_pmb(corpo: bytes) -> list[dict]:
    """{nome, cargo, bruto, liquido} de cada servidor da planilha (as duas linhas de cada um juntas)."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(corpo), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    col, out, atual = None, [], None

    def fechar():
        if atual and atual.get("nome"):
            out.append({"nome": atual["nome"], "cargo": atual.get("cargo"), "bruto": atual.get("bruto"),
                        "liquido": atual.get("liquido")})

    anterior: list[str] = []
    for row in ws.iter_rows(values_only=True):
        if col is None:
            titulos = [_simples(x).replace("\n", " ") for x in row]
            if "nome" in titulos and any(t.startswith("funcao") for t in titulos):
                # em alguns meses (01/2026) os títulos dos valores ficam na linha de cima
                titulos = [t or (anterior[i] if i < len(anterior) else "") for i, t in enumerate(titulos)]
                col = {k: next((i for i, t in enumerate(titulos) if t.startswith(p)), None)
                       for k, p in (("nome", "nome"), ("cargo", "funcao"), ("bruto", "total rend"),
                                    ("liquido", "rend. liquido"))}
                if None in col.values():
                    raise ConnectionError(f"a planilha de remuneração não tem os títulos esperados: {col}")
                # os títulos são células mescladas: o valor pode cair uma ou duas colunas à direita do título,
                # então cada campo vale da coluna do título até a coluna do título seguinte
                inicios = [i for i, t in enumerate(titulos) if t] + [len(titulos)]
                col = {k: range(i, next(j for j in inicios if j > i)) for k, i in col.items()}
            else:
                anterior = titulos
            continue
        nome = row[col["nome"].start] if len(row) > col["nome"].start else None
        if nome not in (None, ""):
            fechar()
            atual = {}
        if atual is None:
            continue
        for k, faixa in col.items():
            v = next((row[i] for i in faixa if i < len(row) and row[i] not in (None, "")), None)
            if v is not None and k not in atual:
                atual[k] = v if k in ("nome", "cargo") else num(v)
    fechar()
    wb.close()
    if col is None:
        raise ConnectionError("a planilha de remuneração não tem a linha de títulos esperada")
    return out


def coletar_pmb(orgao: dict, meses: int, s: Sessao, hoje: date | None) -> tuple[list, dict]:
    import json
    arquivos = arquivos_pmb(json.loads(s.texto(ABAS)))
    if not arquivos:
        raise SemConsulta("a aba Remuneração - PMB não tem planilhas mensais")

    def buscar(ano: int, mes: int) -> list[dict]:
        url = arquivos.get((ano, mes))
        if not url:
            return []
        st, _, corpo = s.pedir(url)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return ler_xlsx_pmb(corpo)

    return percorrer(orgao, EMPRESAS[0], PORTAL + "#/gestao-pessoas/remuneracao-pmb", meses, buscar, hoje=hoje)


# --- Câmara ---

_NUM = r"-?[\d.]*\d,\d{1,2}"   # o PDF às vezes corta o zero final ("19742,7")
_LINHA = re.compile(r"^\d{5,}\s+(?P<nome>.+?)\s+\d{2}/\d{2}/\d{4}\s+(?P<cargo>.+?)\s+-\s+(?:AP|C|E)\s+.*?\s+"
                    r"(?:A|E|AP|F|P|L)\s+(?P<valores>(?:" + _NUM + r"\s+){20})(?P<tipo>\d)\s*$")


def ler_pdf_camara(paginas: list[str]) -> list[dict]:
    """{nome, cargo, bruto, liquido} das linhas da folha normal (tipo 1) do PDF."""
    out = []
    for pagina in paginas:
        for linha in (pagina or "").splitlines():
            m = _LINHA.match(linha.strip())
            if not m or m.group("tipo") != "1":
                continue
            v = [num(x) or 0.0 for x in m.group("valores").split()]
            bruto = round(sum(v[:14]), 2)
            out.append({"nome": m.group("nome"), "cargo": m.group("cargo"), "bruto": bruto,
                        "liquido": round(bruto + sum(v[14:20]), 2)})
    return out


def coletar_camara(orgao: dict, meses: int, s: Sessao, hoje: date | None) -> tuple[list, dict]:
    import pdfplumber

    def buscar(ano: int, mes: int) -> list[dict]:
        url = PDF_CAMARA.format(ano=ano, mes=mes)
        st, tipo, corpo = s.pedir(url)
        if st == 404 or not corpo.startswith(b"%PDF"):
            return []
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        with pdfplumber.open(io.BytesIO(corpo)) as pdf:
            return ler_pdf_camara([p.extract_text() or "" for p in pdf.pages])

    return percorrer(orgao, EMPRESAS[0], CAMARA + "Transparência/Execução Orçamentária/Informação de pessoal civil e "
                     "encargos/Remuneração", meses, buscar, hoje=hoje)


def sessao() -> Sessao:
    """Uma Sessao que verifica o TLS com as raízes do certifi."""
    s = Sessao(pausa=1.0, tempo=180)
    tls = ssl.create_default_context(cafile=certifi.where())
    s._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(s.cookies),
                                        urllib.request.HTTPSHandler(context=tls))
    return s


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    s = s or sessao()
    if orgao.get("orgao") == "camara":
        return coletar_camara(orgao, meses, s, hoje)
    return coletar_pmb(orgao, meses, s, hoje)
