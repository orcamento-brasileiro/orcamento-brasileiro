"""Robô da JP CMS (jpcms.com.br): sites de prefeituras e Câmaras de Alagoas com a seção "Acesso à Informação".

A JP CMS não tem consulta de folha: o órgão publica um arquivo por mês, e o site lista os arquivos. Há dois jeitos,
os dois abertos, sem captcha nem login:
- a categoria "Folha de Pagamento" da LAI (`<site>/lai/12/Folha-de-Pagamento`, ou `/lai/12/categoria/<n>/...`): uma
  tabela com uma linha por arquivo (divisão, descrição, data, competência "MM/AAAA" ou "MM-AAAA") e os botões XLS, CSV
  e PDF (`/arquivo/<n>/12/<id>/csv`). O CSV é o texto do PDF que o órgão enviou, linha a linha: o formato muda de
  órgão para órgão (Limoeiro de Anadia usa o relatório "Bruto / Líquido" do sistema Kalana: nome com a matrícula
  grudada, "CPF CARGO" e "proventos descontos líquido");
- uma página do menu com a lista de planilhas (`/pagina/<n>/<id>/Servidores`, links para
  `img.jpcms.com.br/links_lai/<id>/<arquivo>.xlsx`), cada uma com o mês no título ("... - 12.2025"; "13.2025" é o
  13º). A planilha tem as colunas NOME COMPLETO, FUNÇÃO, SALÁRIO BRUTO e SALÁRIO LÍQUIDO (Barra de Santo Antônio).

O robô lê as duas listas, abre o arquivo de cada mês (do mais novo para trás) e fica com as linhas cujo cargo é de
mandato (comum.mandato). Arquivos de 13º, férias ou adiantamento ficam de fora. Os arquivos trazem o CPF (às vezes
inteiro): o robô não guarda o arquivo, e da linha só tira nome, cargo e valores (o CPF é apagado antes de ler o nome).

Os servidores da JP CMS respondem 429 quando os pedidos vêm depressa: o robô faz um pedido a cada 3 s e, no 429,
espera e tenta de novo.

Órgãos cuja folha publicada não tem os eleitos (Branquinha só publica os servidores; Maribondo só os servidores da
Câmara, sem os vereadores) ficam `sem-eleitos`.
"""

from __future__ import annotations

import csv
import html
import io
import re
import time
from urllib.parse import urljoin, urlsplit

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("outra:jpcms.com.br",)
EMPRESA = "jpcms"
LISTA_LAI = "/lai/12/Folha-de-Pagamento"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_CPF = re.compile(r"[\d*.]{3}\.[\d*.]{3}\.[\d*.]{3}-[\d*.]{2}|\.\.\.\d{3}\.\d{3}\.\.|\*{3}\.\d{3}\.\d{3}-\*{2}")
_DINHEIRO = re.compile(r"-?\d{1,3}(?:\.\d{3})*,\d{2}")
ESPERA = 30   # segundos de espera depois de um 429 (multiplicada pela tentativa)
_OUTRA_FOLHA = re.compile(r"13\s*[ºo°]?\s*SAL|DECIMO|FERIAS|ADIANTAMENTO|RESCIS", re.I)   # sem_acento: 13º → 13O


def site(orgao: dict) -> str:
    """https://<host> do site do órgão (o link, ou a coluna `site` quando o link é do jpcms.com.br)."""
    for u in (orgao.get("link"), orgao.get("site")):
        p = urlsplit((u if "://" in (u or "") else "http://" + (u or "")).strip())
        if p.netloc and "jpcms.com.br" not in p.netloc:
            return f"{p.scheme}://{p.netloc}"
    raise SemConsulta(f"órgão sem site próprio: {orgao.get('link')!r}")


def _texto(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def competencia(s: str) -> tuple[int, int] | None:
    """(ano, mês) de "07/2026", "10-2026", "12.2025" ou "JUNHO 2026"; None para o 13º e o que não for mês."""
    t = sem_acento(s)
    m = re.search(r"\b(\d{1,2})\s*[/.\-]\s*(20\d{2})\b", t)
    if m:
        mes, ano = int(m.group(1)), int(m.group(2))
        return (ano, mes) if 1 <= mes <= 12 else None
    m = re.search(r"\b(%s)\b\D{0,5}(20\d{2})" % "|".join(MESES), t)
    return (int(m.group(2)), MESES.index(m.group(1)) + 1) if m else None


def arquivos(pagina: str, url: str) -> list[tuple[tuple[int, int], str]]:
    """[((ano, mês), endereço)] dos arquivos de folha listados na página (CSV da LAI ou planilhas links_lai)."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S):
        hrefs = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', tr)]
        csvs = [h for h in hrefs if re.search(r"/arquivo/\d+/\d+/\d+/csv$", h)]
        planilhas = [h for h in hrefs if re.search(r"links_lai/.*\.(xlsx|csv)$", h, re.I)]
        texto = _texto(tr)
        if _OUTRA_FOLHA.search(sem_acento(texto)):
            continue
        celulas = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        comp = next((c for c in (competencia(x) for x in reversed(celulas)) if c), None) or competencia(texto)
        if comp and (csvs or planilhas):
            out.append((comp, urljoin(url, (planilhas or csvs)[0])))
    return out


# --- leitura dos arquivos ------------------------------------------------------------------------------------------

def _linha(celulas: list[str]) -> dict | None:
    """Uma linha de folha a partir das células de texto, se uma delas for um cargo de mandato."""
    limpas = [re.sub(r"\s+", " ", _CPF.sub(" | ", c)).strip() for c in celulas]
    cargo = None
    for c in limpas:
        for parte in c.split("|"):
            parte = re.sub(r"^[\s\d]+(?=[A-Z])", "", parte.strip())   # sem a matrícula na frente
            parte = _DINHEIRO.split(parte)[0].strip()
            if parte and mandato(parte):
                cargo = parte
                break
        if cargo:
            break
    if not cargo:
        return None
    valores = [num(v) for v in _DINHEIRO.findall(" ".join(celulas))]
    if not valores:
        return None
    nome = limpas[0].split("|")[0]
    nome = re.sub(r"^\s*\d+\s+", "", nome)            # matrícula na frente
    nome = re.sub(r"\d+\s*$", "", nome).strip()        # matrícula grudada no fim (relatório da Kalana)
    nome = _DINHEIRO.split(nome)[0].strip()
    if not nome or mandato(nome):
        return None
    return {"nome": nome, "cargo": cargo, "bruto": valores[0], "liquido": valores[-1] if len(valores) >= 3 else None}


def ler_csv(texto: str) -> list[dict]:
    if _OUTRA_FOLHA.search(sem_acento(" ".join(texto.splitlines()[:12]))):
        return []
    out = []
    for celulas in csv.reader(io.StringIO(texto)):
        r = _linha(celulas)
        if r:
            out.append(r)
    return out


def ler_planilha(dados: bytes) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(dados), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        cols = None
        for valores in ws.iter_rows(values_only=True):
            cel = [sem_acento(str(v or "")).strip() for v in valores]
            if cols is None:
                if any("NOME" in c for c in cel) and any("BRUTO" in c or "LIQUIDO" in c for c in cel):
                    cols = {
                        "nome": next(i for i, c in enumerate(cel) if "NOME" in c),
                        "cargo": next((i for i, c in enumerate(cel) if re.search("FUNCAO|CARGO", c)), None),
                        "bruto": next((i for i, c in enumerate(cel) if "BRUTO" in c), None),
                        "liquido": next((i for i, c in enumerate(cel) if "LIQUIDO" in c), None)}
                continue
            if cols["cargo"] is None:
                continue
            pega = lambda k: valores[cols[k]] if cols[k] is not None and cols[k] < len(valores) else None  # noqa
            out.append({"nome": str(pega("nome") or ""), "cargo": str(pega("cargo") or ""),
                        "bruto": num(pega("bruto")), "liquido": num(pega("liquido"))})
    wb.close()
    return out


def pedir(s: Sessao, url: str, espera: float = ESPERA) -> tuple[int, bytes]:
    """GET que espera e tenta de novo quando o servidor responde 429 (pedidos demais)."""
    for i in range(4):
        st, _, corpo = s.pedir(url)
        if st != 429:
            break
        time.sleep(espera * (i + 1))
    return st, corpo


def ler_arquivo(url: str, s: Sessao, espera: float = ESPERA) -> list[dict]:
    st, corpo = pedir(s, url, espera)
    if st >= 400:
        raise ConnectionError(f"{url}: {st}")
    if corpo[:2] == b"PK":   # xlsx
        return ler_planilha(corpo)
    try:
        texto = corpo.decode("utf-8")
    except UnicodeDecodeError:
        texto = corpo.decode("latin-1")
    return ler_csv(texto)


# --- a coleta ------------------------------------------------------------------------------------------------------

def listas(orgao: dict, raiz: str) -> list[str]:
    """As páginas que podem listar a folha: o link do PNTP (se for página do site) e a categoria da LAI."""
    out = []
    link = (orgao.get("link") or "").strip()
    if urlsplit(link).netloc and "jpcms.com.br" not in link and urlsplit(link).path.strip("/"):
        out.append(link)
    out.append(raiz + LISTA_LAI)
    return list(dict.fromkeys(out))


def coletar(orgao: dict, meses: int, s: Sessao | None = None, espera: float = ESPERA) -> tuple[list, dict]:
    raiz = site(orgao)
    s = s or Sessao(pausa=3, tempo=60)
    por_mes: dict[tuple[int, int], list[str]] = {}
    vistas = []
    for url in listas(orgao, raiz):
        st, corpo = pedir(s, url, espera)
        if st >= 400:
            continue
        achados = arquivos(corpo.decode("utf-8", "replace"), url)
        if achados:
            vistas.append(url)
        for comp, arq in achados:
            por_mes.setdefault(comp, [])
            if arq not in por_mes[comp]:
                por_mes[comp].append(arq)
    if not por_mes:
        raise SemConsulta(f"o site não lista arquivos de folha ({', '.join(listas(orgao, raiz))})")

    def buscar(ano, mes):
        if (ano, mes) not in por_mes:
            return []
        out = []
        for arq in por_mes[(ano, mes)]:
            out += ler_arquivo(arq, s, espera)
        # o mês foi publicado mesmo sem eleitos no arquivo: uma linha vazia faz o `percorrer` contá-lo
        return out or [{"nome": "", "cargo": ""}]

    return percorrer(orgao, EMPRESA, vistas[0], meses, buscar)
