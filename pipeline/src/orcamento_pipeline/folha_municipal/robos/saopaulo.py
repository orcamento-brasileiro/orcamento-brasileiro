"""Robô dos portais próprios de São Paulo (SP): a Prefeitura pelos dados abertos e a Câmara, que pede o CPF.

Prefeitura — dados.prefeitura.sp.gov.br (CKAN), conjunto "remuneracao-servidores-prefeitura-de-sao-paulo":
- `api/3/action/package_show?id=...` lista os recursos; cada mês vem como CSV (~21 MB) e XLSX
  ("mes_ano_folha_202610_criacao_20261023-1.csv"). O mês está no nome do arquivo; um mês pode ter mais de um arquivo
  (republicação, "liminar") e vale o criado por último. Alguns meses antigos só têm XLSX.
- CSV separado por ";", em cp1252 ou cp850 (varia por mês: o cabeçalho "Exceção" diz qual), colunas "Nome completo",
  "Cargo Base", "Cargo em Comissão", "Remuneração do Mês", "Demais Elementos da Remuneração", "Remuneração Bruta",
  "Unidade"... Não há CPF nem líquido. O prefeito e o vice vêm em "Cargo Base" ("PREFEITO", "VICE PREFEITO").
O robô lê cada CSV em fluxo, linha a linha, e guarda só as linhas de prefeito e vice (nome, cargo e bruto).

Câmara — www.saopaulo.sp.leg.br/transparencia/salarios-abertos/: a página de remuneração
(`.../salarios-abertos/remuneracao-dos-servidores-e-afastados/`) só abre depois de um POST com o CPF de quem consulta
(identidade autorizada do requerente, `REQUERENTE_CPF`; o CPF só vai no POST e nunca é gravado). A tabela é por
matrícula e **não tem o nome**: o nome de cada vereador é obtido do gabinete indicado na seção da tabela
("NNº GABINETE DE VEREADOR") pelo serviço SPLEGIS `OcupacaoGabineteJSON` (legislatura 19). Quando o gabinete trocou
de ocupante no mês, a tabela traz uma linha por matrícula e o serviço diz quem é o ocupante atual (primeira linha) e o
anterior (segunda). O bruto e o líquido de cada matrícula vêm da página de detalhe `salarios-detalhes/?serv=...`. A
página publica só o mês corrente (não há histórico), então o robô coleta um mês.
"""

from __future__ import annotations

import csv
import html
import http.cookiejar
import json
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from typing import Iterable, Iterator

import certifi

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("saopaulo",)
# A barreira do portal, para o índice de transparência verificada (comum.BARREIRAS): a Câmara pede o CPF de quem consulta; a Prefeitura publica em dados abertos.
BARREIRA = {"camara": "cpf"}
CKAN = "https://dados.prefeitura.sp.gov.br/api/3/action/package_show?id=remuneracao-servidores-prefeitura-de-sao-paulo"
PAGINA = "https://dados.prefeitura.sp.gov.br/dataset/remuneracao-servidores-prefeitura-de-sao-paulo"
CAMARA = "https://www.saopaulo.sp.leg.br/transparencia/salarios-abertos/"
CAMARA_ATUAL = CAMARA + "salarios-abertos/remuneracao-dos-servidores-e-afastados/"
CAMARA_DETALHE = "https://www.saopaulo.sp.leg.br/salarios-detalhes/?serv=ativ_%s_detalhes"
OCUPACAO = "https://splegisws.saopaulo.sp.leg.br/ws/ws2.asmx/OcupacaoGabineteJSON"
# O servidor manda a raiz Sectigo R46 na cadeia, que falta no repositório do Python do macOS: usa os certificados
# da Mozilla (certifi), com conferência normal.
_SSL = ssl.create_default_context(cafile=certifi.where())
_MES = re.compile(r"folha_(20\d\d)(0[1-9]|1[0-2])_", re.I)


def _abrir(url: str, tentativas: int = 3, tempo: int = 120):
    erro = None
    for i in range(tentativas):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=tempo,
                                          context=_SSL)
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tentativas - 1:
                raise ConnectionError(f"{url}: {e.code}") from e
            erro = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            erro = e
        time.sleep(3 * (i + 1))
    raise ConnectionError(f"{url}: {erro}")


def arquivos_por_mes(pacote: dict) -> dict[str, dict[str, str]]:
    """{"AAAA-MM": {"csv": url, "xlsx": url}} com o arquivo criado por último de cada mês e formato."""
    melhor: dict[tuple[str, str], tuple[str, str]] = {}
    for r in pacote.get("resources") or []:
        url = r.get("url") or ""
        nome = url.rsplit("/", 1)[-1]
        m = _MES.search(nome)
        fmt = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
        if not m or fmt not in ("csv", "xlsx"):
            continue
        comp = f"{m.group(1)}-{m.group(2)}"
        criado = r.get("created") or ""
        if (comp, fmt) not in melhor or criado > melhor[(comp, fmt)][0]:
            melhor[(comp, fmt)] = (criado, url)
    out: dict[str, dict[str, str]] = {}
    for (comp, fmt), (_, url) in melhor.items():
        out.setdefault(comp, {})[fmt] = url
    return out


def _codificacao(cabecalho: bytes) -> str:
    if b"\x87\xc6" in cabecalho:   # "çã" em cp850
        return "cp850"
    try:
        cabecalho.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


def _num(s) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s or "").strip().replace("R$", "").replace(".", "").replace(",", ".").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _colunas(cab: list[str]) -> dict[str, int]:
    c = [sem_acento(x).strip() for x in cab]
    achar = lambda *ps: next((i for i, x in enumerate(c) if all(p in x for p in ps)), None)  # noqa: E731
    i = {"nome": achar("NOME"), "base": achar("CARGO", "BASE"), "comissao": achar("CARGO", "COMISS"),
         "bruto": achar("REMUNERACAO", "BRUTA")}
    if i["nome"] is None or i["base"] is None or i["bruto"] is None:
        raise SemConsulta(f"o arquivo mensal mudou de colunas: {cab}")
    return i


def _eleitos(linhas: Iterable[list]) -> Iterator[tuple[str, str, str, float | None]]:
    """(mandato, nome, cargo, bruto) das linhas de prefeito e vice de uma tabela (cabeçalho na 1ª linha)."""
    it = iter(linhas)
    i = _colunas([str(x or "") for x in next(it)])
    for r in it:
        if len(r) <= max(v for v in i.values() if v is not None):
            continue
        for k in ("base", "comissao"):
            if i[k] is None:
                continue
            cargo = str(r[i[k]] or "").strip()
            m = mandato(cargo)
            if m in ("prefeito", "vice-prefeito"):
                yield m, str(r[i["nome"]] or "").strip(), cargo, _num(r[i["bruto"]])
                break


def ler_csv(fluxo: Iterable[bytes]) -> list[tuple[str, str, str, float | None]]:
    """Lê o CSV do mês em fluxo (linhas em bytes) e devolve só prefeito e vice."""
    it = iter(fluxo)
    primeira = next(it, b"")
    cod = _codificacao(primeira)

    def texto():
        yield primeira.decode(cod, "replace")
        for b in it:
            yield b.decode(cod, "replace")

    return list(_eleitos(csv.reader(texto(), delimiter=";")))


def ler_xlsx(caminho) -> list[tuple[str, str, str, float | None]]:
    from openpyxl import load_workbook
    wb = load_workbook(caminho, read_only=True, data_only=True)
    try:
        return list(_eleitos(wb.worksheets[0].iter_rows(values_only=True)))
    finally:
        wb.close()


def baixar_mes(urls: dict[str, str]) -> list[tuple[str, str, str, float | None]]:
    if "csv" in urls:
        with _abrir(urls["csv"]) as r:
            return ler_csv(r)
    with _abrir(urls["xlsx"]) as r, tempfile.NamedTemporaryFile(suffix=".xlsx") as f:
        while bloco := r.read(1 << 20):
            f.write(bloco)
        f.flush()
        return ler_xlsx(f.name)


def _abrir_sessao():
    cookies = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies),
                                       urllib.request.HTTPSHandler(context=_SSL))


def _post_cpf(abridor, cpf: str) -> str:
    corpo = urllib.parse.urlencode({"cpf": cpf}).encode()
    req = urllib.request.Request(CAMARA_ATUAL, data=corpo, headers={
        "User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded", "Referer": CAMARA_ATUAL})
    with abridor.open(req, timeout=120) as r:
        return r.read().decode("utf-8", "replace")


def _tabela_camara(texto: str) -> tuple[str, dict[int, list[tuple[str, str]]]]:
    """(competência "AAAA-MM", {gabinete: [(matrícula, texto da remuneração)]}) da tabela da Câmara. Só as seções
    "NNº GABINETE DE VEREADOR": as da Mesa, vice, secretarias e suplentes repetem matrículas dos mesmos gabinetes."""
    m = re.search(r"Remunera[^<]*l[ií]quida do m[eê]s de (\d{2})/(\d{4})", texto, re.I)
    comp = f"{m.group(2)}-{m.group(1)}" if m else ""
    tabela = re.search(r"<table\b.*?</table>", texto, re.S | re.I)
    if not tabela:
        return comp, {}
    secao, secoes = "", {}
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela.group(0), re.S):
        celulas = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                   for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", linha, re.S)]
        if len(celulas) == 1 and celulas[0]:
            secao = celulas[0]
            continue
        if len(celulas) >= 6 and "VEREADOR" in celulas[1].upper():
            g = re.match(r"(\d{2})º GABINETE DE VEREADOR", secao)
            if g:
                secoes.setdefault(int(g.group(1)), []).append((celulas[0], celulas[5]))
    return comp, secoes


def _gabinetes(ano: int, mes: int) -> dict[int, list[str]]:
    """{gabinete: [nome atual, nome anterior...]} pelo SPLEGIS, para o mês pedido."""
    req = urllib.request.Request(OCUPACAO, data=b"", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60, context=_SSL) as r:
        dados = json.loads(r.read() or b"[]")
    inicio, fim = f"{ano}-{mes:02d}-01", f"{ano}-{mes:02d}-31"
    por: dict[int, list[dict]] = {}
    for x in dados:
        if x.get("gabinete") is None:
            continue
        if x["inicio"][:10] <= fim and (not x.get("fim") or x["fim"][:10] >= inicio):
            por.setdefault(int(x["gabinete"]), []).append(x)
    out = {}
    for g, itens in por.items():
        itens.sort(key=lambda x: x["inicio"])
        nomes = []
        for x in itens:
            if not nomes or nomes[-1] != x["vereador"]:
                nomes.append(x["vereador"])
        out[g] = nomes
    return out


def _detalhe(abridor, matricula: str) -> tuple[float | None, float | None]:
    """(bruto, líquido) da página de detalhe da matrícula."""
    req = urllib.request.Request(CAMARA_DETALHE % matricula, headers={"User-Agent": UA})
    with abridor.open(req, timeout=90) as r:
        texto = r.read().decode("utf-8", "replace")
    bruto = liquido = None
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", texto, re.S):
        celulas = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                   for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", linha, re.S)]
        if len(celulas) < 2:
            continue
        rotulo, valor = sem_acento(celulas[0]), _num(celulas[1])
        if rotulo == "REMUNERACAO BRUTA":
            bruto = valor
        elif rotulo == "REMUNERACAO LIQUIDA":
            liquido = valor
    return bruto, liquido


def _coletar_camara(orgao: dict, hoje: date) -> tuple[list[Linha], dict]:
    cpf = (os.environ.get("REQUERENTE_CPF") or "").strip()
    if not cpf:
        raise SemConsulta("a Câmara de São Paulo pede o CPF de quem consulta (identidade.env)")
    abridor = _abrir_sessao()
    texto = _post_cpf(abridor, cpf)
    comp, secoes = _tabela_camara(texto)
    if not comp or not secoes:
        raise SemConsulta("a Câmara de São Paulo não devolveu a tabela de remuneração depois do CPF")
    nomes = _gabinetes(int(comp[:4]), int(comp[5:7]))
    out = []
    for gabinete in sorted(secoes):
        lista = list(reversed(nomes.get(gabinete, [])))   # a tabela lista o ocupante atual antes do anterior
        for i, (matricula, texto_valor) in enumerate(secoes[gabinete]):
            nome = lista[i] if i < len(lista) else (lista[-1] if lista else "")
            if not nome:
                continue
            try:
                bruto, liquido = _detalhe(abridor, matricula)
            except Exception:  # noqa: BLE001 — a página de detalhe de uma matrícula não derruba as outras
                bruto, liquido = None, None
            if liquido is None:
                achado = re.search(r"R\$\s*([\d.,]+)", texto_valor)
                liquido = _num(achado.group(1)) if achado else None
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="saopaulo", mandato="vereador", nome=nome, cargo="VEREADOR",
                competencia=comp, bruto=bruto, liquido=liquido, situacao="", fonte=CAMARA_ATUAL,
                coletado_em=hoje.isoformat()))
    if not out:
        raise SemConsulta("a Câmara de São Paulo não devolveu nenhum vereador na tabela")
    return out, {"consulta": CAMARA_ATUAL, "ultimo_mes": comp, "meses_publicados": 1, "cargos": "VEREADOR"}


def coletar(orgao: dict, meses: int, pacote: dict | None = None, baixar=baixar_mes) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") == "camara":
        return _coletar_camara(orgao, date.today())
    if orgao.get("orgao") != "prefeitura":
        raise SemConsulta("a página de salários da Câmara de São Paulo pede o CPF de quem consulta antes de mostrar "
                          "a tabela, e não há arquivo aberto com os salários")
    if pacote is None:
        with _abrir(CKAN, tempo=60) as r:
            pacote = json.load(r)["result"]
    por_mes = arquivos_por_mes(pacote)
    if not por_mes:
        raise SemConsulta("o conjunto de dados abertos não tem arquivo mensal de remuneração")
    hoje = date.today().isoformat()
    out, publicados = [], []
    for comp in sorted(por_mes, reverse=True):
        if len(publicados) >= meses:
            break
        achados = baixar(por_mes[comp])
        vistos = set()
        for m, nome, cargo, bruto in achados:
            if (nome, cargo) in vistos:
                continue
            vistos.add((nome, cargo))
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="saopaulo", mandato=m, nome=nome, cargo=cargo, competencia=comp,
                bruto=bruto, liquido=None, situacao="", fonte=PAGINA, coletado_em=hoje))
        if vistos:
            publicados.append(comp)
    if not publicados:
        raise SemConsulta("nenhum mês do arquivo de remuneração tem prefeito ou vice-prefeito")
    return out, {"consulta": PAGINA, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
