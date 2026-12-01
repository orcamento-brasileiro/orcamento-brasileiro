"""Dívida pública federal: quanto é, quem empresta, de que tipo, quando vence e quanto custa.

    uv run divida-federal               # baixa o último Relatório Mensal da Dívida e as séries do Banco Central
    uv run divida-federal --sem-baixar  # só copia pipeline/referencia/divida-federal.json (publicação)

Fontes (ver docs/divida-federal.md):
- Tesouro Nacional, anexo do Relatório Mensal da Dívida (RMD), uma planilha com a história mês a mês.
  A página da publicação sempre redireciona para a edição mais recente; nela, o link "Anexo RMD_…zip".
  Abas usadas (dívida pública federal em poder do público, a DPF, em R$ bilhões):
    2.4  composição por indexador (prefixado, índice de preços, taxa flutuante, câmbio, demais)
    2.7  detentores dos títulos da dívida interna (DPMFi): bancos, fundos, previdência, estrangeiros…
    3.1  quanto vence em até 12 meses
    3.7  prazo médio (anos), linha "DPF"
    4.2  custo médio acumulado em 12 meses (% ao ano), linhas "DPF" e "DPMFi" (a dívida interna)
    4.3  custo médio das emissões em oferta pública da DPMFi nos últimos 12 meses (% ao ano), linha "DPMFi":
         até dez/2020, um mês por coluna; de jan/2021 em diante (metodologia nova), a coluna "CME" de cada mês
    3.4  cronograma de vencimentos da DPMFi: quanto vence em cada um dos 60 meses seguintes (R$ milhões)
    6.1  reserva de liquidez do Tesouro (R$ bilhões) e índice de liquidez (meses de vencimentos cobertos)
    2.9  fatores de variação da DPF (R$ milhões): títulos vendidos menos pagos, juros apropriados
         (juros e correção pela inflação, pela Selic e pelo câmbio) e operações com o Banco Central
- Banco Central, séries do SGS (api.bcb.gov.br, sem chave):
    13761  dívida bruta do governo geral (DBGG), R$ milhões
    13762  DBGG, % do PIB
    4607   juros nominais do Governo Federal, fluxo do mês, R$ milhões (NFSP sem desvalorização cambial)
    5751   os mesmos juros, acumulados em 12 meses, % do PIB
    4382   PIB acumulado em 12 meses, R$ milhões (para pôr a DPF em % do PIB)
    4513   dívida líquida do setor público (DLSP), % do PIB
    3546   reservas internacionais, US$ milhões
    432    meta da taxa Selic, % ao ano (diária: fica a do último dia de cada mês)
    13522  IPCA acumulado em 12 meses, %
- Tesouro Nacional, Relatório de Gestão Fiscal (RGF) de cada governo estadual, Anexo 2, fim do último ano
  fechado (API do SICONFI, 27 consultas): a dívida consolidada e, dentro dela, a "Reestruturação da Dívida
  de Estados e Municípios", que é a dívida renegociada com a União. Para comparar com a dívida federal.

Cache do anexo em data/raw/tesouro/rmd/. Saída em site/public/data/federal/divida.json, com cópia
versionada em pipeline/referencia/divida-federal.json (usada com --sem-baixar).

Quando uma fonte falha, o que falta vem da versão anterior mais nova entre duas: a última publicada, que a
publicação deixa no espelho (tratados/federal/divida.json), e a cópia versionada, que só muda quando alguém roda
o programa e commita. Assim uma falha de um dia não devolve a página aos números de meses atrás. Formato:
    {"fonte": …, "rmd": {"mes": "2026-09", "url": …}, "meses": ["2014-01", …],
     "dpf": [R$ bi], "pib12": [R$ bi], "dbgg": [R$ bi], "dbgg_pib": [%],
     "indexador": {"prefixado": [R$ bi], …}, "detentores": {"bancos": [R$ bi], …},
     "vence_12m": [R$ bi], "prazo_medio": [anos], "custo_medio": [% a.a.],
     "juros": {"2025": [R$ bi, % do PIB], …}, "juros_12m": {"ate": "2026-09", "valor": R$ bi, "pib": %},
     "fatores": {"2025": [vendidos menos pagos, juros apropriados, Banco Central], …}, "fatores_ate": "2026-09",
     "dlsp_pib": [%], "reservas": [US$ bi], "selic": [% a.a.], "ipca12": [%],
     "custo_interna": [% a.a.], "custo_emissao": [% a.a.],
     "caixa": {"valor": [R$ bi], "meses": [meses de vencimentos cobertos]},
     "vencimentos": {"fechamento": "2026-10", "anos": {"2027": R$ bi, …}, "meses": [["2027-03", R$ bi], …],
                     "total": R$ bi}}
O ano em andamento entra em "fatores" com os meses até "fatores_ate".
"paises" (opcional) é a comparação com outros países, do World Economic Outlook do FMI (api.imf.org), no último
ano fechado: {"fonte", "url", "ano", "atualizado": "2026-09", "grupo": "G20", "lista": [[código, nome, dívida
bruta do governo geral em % do PIB, juros líquidos em % do PIB], …], "mundo": {"n", "divida", "juros"}}. A lista
são os países do G20 (sem o México), da maior dívida para a menor; "mundo" é a posição do Brasil entre os "n"
países da base com os três números, e "pontos" são esses países: [código do FMI, dívida, juros] de cada um. Os juros líquidos são o
resultado primário menos o resultado nominal (GGXONLB_NGDP − GGXCNL_NGDP). A dívida do Brasil na conta do FMI é
maior que a DBGG do Banco Central porque inclui os títulos do Tesouro na carteira do próprio Banco Central.

"vencimentos" não segue "meses": é a foto do último RMD. "anos" soma os meses de vencimento que a aba 3.4
detalha (60 meses a partir do fechamento: o primeiro e o último ano vêm incompletos), "meses" são os 6
maiores e "total" é a soma do que foi lido (o que vence depois dos 60 meses fica de fora).
Os campos de "dlsp_pib" em diante têm cada um a sua fonte: se uma aba ou uma série dessas falhar, sai um
aviso e o campo fica com o valor da cópia versionada (ver manter_anteriores).
Mais "estados": {"ano": 2025, "fonte": …, "uf": {"35": [dívida consolidada, renegociada com a União,
dívida consolidada líquida, receita corrente líquida ajustada]}} (reais). Se a API do SICONFI falhar,
fica o bloco da cópia versionada.
As listas mensais seguem "meses" (de janeiro de 2014 ao mês do último RMD); null onde falta o dado.
"""

from __future__ import annotations

import argparse
import functools
import io
import json
import re
import shutil
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timezone

import openpyxl

from . import cidades as c
from . import espelho
from .fontes import CONTEXTO_TLS, USER_AGENT

PAGINA_RMD = "https://www.tesourotransparente.gov.br/publicacoes/relatorio-mensal-da-divida-rmd"
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados?formato=json&dataInicial=01/01/{ano}&dataFinal=31/12/{fim}"
PASTA_BRUTO = c.RAIZ / "data" / "raw" / "tesouro" / "rmd"
SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "divida.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "divida-federal.json"
# A última versão publicada: a publicação manda site/public/data para "tratados/" no espelho.
PUBLICADA = f"{espelho.URL}/tratados/federal/divida.json"
PRIMEIRO_ANO = 2014
FONTE = ("Tesouro Nacional, Relatório Mensal da Dívida (anexo); Banco Central, séries 13761, 13762, 4607, 5751, "
         "4382, 4513, 3546, 432 e 13522 do SGS; FMI, World Economic Outlook (comparação com outros países)")

MESES_PT = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9,
            "out": 10, "nov": 11, "dez": 12}
NOMES_MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
             "outubro", "novembro", "dezembro"]

# Rótulo da coluna (sem acento, minúsculo, sem as notas de rodapé) → chave no JSON.
INDEXADORES = {"prefixado": "prefixado", "indice precos": "inflacao", "taxa flutuante": "selic",
               "cambio": "cambio", "demais": "demais", "total": "total"}
DETENTORES = {"instituicoes financeiras": "bancos", "fundos de investimento": "fundos", "previdencia": "previdencia",
              "nao-residentes": "estrangeiros", "tesouro direto": "tesouro_direto", "governo": "governo",
              "seguradoras": "seguradoras", "outros": "outros", "total": "total"}


# Fatores de variação (aba 2.9): rótulo da linha (início, sem acento) → chave.
FATORES = {"emissao": "i.1 - emissao/resgate liquido", "juros": "i.2 - juros apropriados",
           "bc": "ii - operacoes do mercado com o banco central"}

# Reserva de liquidez (aba 6.1): rótulo da coluna → chave.
CAIXA = {"reserva de liquidez": "valor", "indice de liquidez": "meses"}

# Séries do SGS que entraram depois (campo no JSON → série). Cada uma é opcional: ver manter_anteriores.
SERIES_NOVAS = {"dlsp_pib": 4513, "reservas": 3546, "selic": 432, "ipca12": 13522}
DIARIAS = {432}
MENSAIS_NOVOS = (*SERIES_NOVAS, "custo_interna", "custo_emissao")
# Os campos que têm fonte própria e podem faltar: ver manter_anteriores.
OPCIONAIS = (*MENSAIS_NOVOS, "caixa", "vencimentos", "paises")

# Comparação com outros países: World Economic Outlook do FMI, pela API de dados (SDMX 2.1).
# Sem código de país na chave, a resposta traz todos (e os grupos, que têm código com número e ficam de fora).
FMI = "https://api.imf.org/external/sdmx/2.1/data/WEO/.{indicadores}.A?startPeriod={ano}&endPeriod={ano}"
FMI_PAGINA = "https://www.imf.org/en/Publications/WEO/weo-database"
# Dívida bruta, resultado nominal e resultado primário do governo geral, em % do PIB.
FMI_INDICADORES = {"GGXWDG_NGDP": "divida", "GGXCNL_NGDP": "nominal", "GGXONLB_NGDP": "primario"}
# A lista que a página mostra são os países do G20 (as maiores economias; um grupo que não fomos nós que
# escolhemos), e a posição do Brasil é calculada também entre todos os países da base.
# O México fica de fora dos dois: para ele, primário menos nominal não dá os juros. O resultado nominal do FMI é
# o de todo o setor público, com requisitos financeiros que não são juros, e a conta dá 5,9% do PIB em 2024,
# contra 3,9% de juros pagos pelo governo central (Banco Mundial, GC.XPN.INTP.CN). Nos outros países conferidos
# as duas fontes ficam perto (ver docs/divida-federal.md).
PAISES = {"BRA": "Brasil", "JPN": "Japão", "ITA": "Itália", "USA": "Estados Unidos", "FRA": "França",
          "CAN": "Canadá", "GBR": "Reino Unido", "CHN": "China", "IND": "Índia", "ARG": "Argentina",
          "ZAF": "África do Sul", "DEU": "Alemanha", "KOR": "Coreia do Sul", "AUS": "Austrália",
          "IDN": "Indonésia", "SAU": "Arábia Saudita", "TUR": "Turquia", "RUS": "Rússia"}
SEM_JUROS_COMPARAVEIS = {"MEX"}


def _get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout, context=CONTEXTO_TLS) as resp:
        return resp.read()


def _normal(s: object) -> str:
    """'Instituições Financeiras 1' → 'instituicoes financeiras'."""
    t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+\d+$", "", re.sub(r"\s+", " ", t).strip())


def _mes(v: object) -> str | None:
    """Uma data da planilha (datetime, 'Set/26' ou 'mar/18*', com a marca de dado corrigido) como '2026-09'."""
    if isinstance(v, (datetime, date)):
        return f"{v.year}-{v.month:02d}"
    if isinstance(v, str) and (m := re.fullmatch(r"\s*([A-Za-zç]{3})/(\d{2})\*?\s*", v)) and m.group(1).lower() in MESES_PT:
        return f"{2000 + int(m.group(2))}-{MESES_PT[m.group(1).lower()]:02d}"
    return None


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) else None


# ── Tesouro: anexo do RMD ────────────────────────────────────────────────────────────────────────

def baixar_anexo() -> tuple[bytes, str, str]:
    """(planilha .xlsx, nome do arquivo, endereço da edição) do RMD mais recente."""
    pagina = urllib.request.urlopen(urllib.request.Request(PAGINA_RMD, headers={"User-Agent": USER_AGENT}),
                                    timeout=120, context=CONTEXTO_TLS)
    url_edicao, html = pagina.geturl(), pagina.read().decode("utf-8", "replace")
    achado = re.search(r'href="(https://thot-arquivos\.tesouro\.gov\.br/publicacao-anexo/\d+)"[^>]*title="(Anexo[^"]*\.(?:zip|xlsx))"', html, re.I)
    if not achado:
        raise ValueError(f"link do anexo não encontrado em {url_edicao}")
    url, nome = achado.groups()
    cache = PASTA_BRUTO / nome
    if cache.exists():
        dados = cache.read_bytes()
    else:
        print(f"  baixando {nome}", flush=True)
        dados = _get(url, timeout=300)
        PASTA_BRUTO.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(dados)
    if nome.lower().endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            planilha = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
            dados = z.read(planilha)
    return dados, nome, url_edicao


def serie_longa(ws, rotulos: dict[str, str]) -> dict[str, dict[str, float]]:
    """Aba com um mês por linha e, para cada rótulo do cabeçalho, uma coluna de valor (e outra de %).

    Lê só o primeiro bloco (na aba 3.1, o da DPF; os blocos seguintes são da DPMFi e da DPFe)."""
    colunas: dict[str, int] = {}
    saida: dict[str, dict[str, float]] = {}
    for linha in ws.iter_rows(values_only=True):
        if not colunas:
            if _normal(linha[0]) == "mes":
                colunas = {rotulos[_normal(v)]: i for i, v in enumerate(linha) if _normal(v) in rotulos}
            continue
        mes = _mes(linha[0])
        if mes is None:
            if saida:
                break
            continue
        if int(mes[:4]) >= PRIMEIRO_ANO:
            saida[mes] = {k: v for k, i in colunas.items() if (v := _num(linha[i])) is not None}
    if not saida:
        raise ValueError(f"aba {ws.title}: nenhuma linha de dados")
    return saida


def serie_larga(ws, rotulo: str, prefixo: bool = False) -> dict[str, float]:
    """Aba com um mês por coluna ('Set/26' no cabeçalho): os valores da linha cujo rótulo é `rotulo`
    (ou começa com ele, com `prefixo`)."""
    cabecalho: list[str | None] = []
    for linha in ws.iter_rows(values_only=True):
        meses = [_mes(v) for v in linha]
        if sum(m is not None for m in meses) > 12:
            cabecalho = meses
        elif cabecalho and (_normal(linha[0]).startswith(rotulo.lower()) if prefixo else _normal(linha[0]) == rotulo.lower()):
            return {m: v for m, x in zip(cabecalho, linha) if m and int(m[:4]) >= PRIMEIRO_ANO and (v := _num(x)) is not None}
    raise ValueError(f"aba {ws.title}: linha {rotulo!r} não encontrada")


def custo_emissao(ws, rotulo: str = "DPMFi") -> dict[str, float]:
    """Aba 4.3: a linha `rotulo`, juntando os dois blocos de meses.

    Até dez/2020, um mês por coluna. De jan/2021 em diante (metodologia nova), cada mês ocupa três colunas
    (taxa média, variação do indexador e CME, o custo médio de emissão): fica a CME."""
    colunas: dict[str, int] = {}
    cme: list[int] = []
    for linha in ws.iter_rows(values_only=True):
        meses = [_mes(v) for v in linha]
        if sum(m is not None for m in meses) > 12:
            colunas.update({m: i for i, m in enumerate(meses) if m})
            cme += [i for i, v in enumerate(linha) if _normal(v) == "cme"]
        elif colunas and _normal(linha[0]) == rotulo.lower():
            saida = {}
            for mes, i in colunas.items():
                i = next((j for j in cme if i <= j <= i + 2), i)
                if int(mes[:4]) >= PRIMEIRO_ANO and i < len(linha) and (v := _num(linha[i])) is not None:
                    saida[mes] = v
            if saida:
                return saida
    raise ValueError(f"aba {ws.title}: linha {rotulo!r} não encontrada")


def cronograma(ws) -> dict:
    """Aba 3.4: quanto da DPMFi vence em cada mês (coluna TOTAL, R$ milhões → bilhões), na posição do
    "Fechamento de …". Só as linhas com data: os resumos ("Em 12 meses", "Após 5 anos", "Total") ficam de fora."""
    fechamento, coluna = None, None
    por_mes: dict[str, float] = {}
    for linha in ws.iter_rows(values_only=True):
        if coluna is None:
            for v in linha:
                if isinstance(v, str) and (m := re.search(r"fechamento de \d{1,2}/(\d{2})/(\d{4})", v, re.I)):
                    fechamento = f"{m.group(2)}-{m.group(1)}"
            if linha and _normal(linha[0]) == "data de vencimento":
                coluna = next((i for i, v in enumerate(linha) if _normal(v) == "total"), None)
            continue
        if linha and isinstance(linha[0], (datetime, date)) and (v := _num(linha[coluna])) is not None:
            por_mes[_mes(linha[0])] = por_mes.get(_mes(linha[0]), 0.0) + v / 1000
    if not por_mes or fechamento is None:
        raise ValueError(f"aba {ws.title}: cronograma não encontrado")
    anos: dict[str, float] = {}
    for mes, v in sorted(por_mes.items()):
        anos[mes[:4]] = anos.get(mes[:4], 0.0) + v
    maiores = sorted(por_mes.items(), key=lambda mv: (-mv[1], mv[0]))[:6]
    return {"fechamento": fechamento, "anos": {a: round(v, 1) for a, v in anos.items()},
            "meses": [[m, round(v, 1)] for m, v in maiores], "total": round(sum(por_mes.values()), 1)}


def ler_fmi(xml: bytes, ano: int) -> dict:
    """A resposta do FMI (SDMX 2.1, uma <Series> por país e indicador) como o bloco "paises" do JSON: de cada
    país de PAISES, a dívida bruta e os juros líquidos (primário menos nominal) de `ano`, em % do PIB, e, em
    "mundo", a posição do Brasil entre todos os países da base que têm os três números.
    País sem um dos três números fica de fora; sem o Brasil, não há comparação."""
    nome = lambda el: el.tag.rsplit("}", 1)[-1]
    valores: dict[str, dict[str, float]] = {}
    atualizado = ""
    for serie in ET.fromstring(xml).iter():
        cod = serie.get("COUNTRY") or ""
        # só países (três letras; os grupos do FMI têm número no código) com juros que dá para comparar
        if nome(serie) != "Series" or not re.fullmatch(r"[A-Z]{3}", cod) or cod in SEM_JUROS_COMPARAVEIS:
            continue
        chave = FMI_INDICADORES.get(serie.get("INDICATOR", ""))
        for obs in serie:
            if chave and obs.get("TIME_PERIOD") == str(ano) and obs.get("OBS_VALUE") not in (None, "", "NaN"):
                valores.setdefault(cod, {})[chave] = float(obs.get("OBS_VALUE"))
        if cod in PAISES and (m := re.fullmatch(r"(\d{1,2})/\d{1,2}/(\d{4})", serie.get("COUNTRY_UPDATE_DATE", ""))):
            atualizado = max(atualizado, f"{m.group(2)}-{int(m.group(1)):02d}")
    todos = {cod: (v["divida"], v["primario"] - v["nominal"]) for cod, v in valores.items() if len(v) == len(FMI_INDICADORES)}
    if "BRA" not in todos:
        raise ValueError(f"FMI: sem os números do Brasil em {ano}")
    lista = [[cod, PAISES[cod], round(divida, 1), round(juros, 1)] for cod, (divida, juros) in todos.items() if cod in PAISES]
    lista.sort(key=lambda linha: (-linha[2], linha[1]))
    # posição do Brasil no mundo: quantos países têm mais dívida, ou pagam mais juros, que ele
    posicao = lambda k: 1 + sum(1 for v in todos.values() if v[k] > todos["BRA"][k])
    return {"fonte": "FMI, World Economic Outlook", "url": FMI_PAGINA, "ano": ano, "atualizado": atualizado,
            "grupo": "G20", "lista": lista,
            "mundo": {"n": len(todos), "divida": posicao(0), "juros": posicao(1),
                      # um ponto por país, para a dispersão: [código do FMI, dívida, juros], da menor dívida para a
                      # maior. O nome em português é posto pelo site (lib/paises.ts).
                      "pontos": sorted(([cod, round(divida, 1), round(juros, 1)] for cod, (divida, juros) in todos.items()),
                                       key=lambda ponto: (ponto[1], ponto[0]))}}


def paises_fmi(ano: int) -> dict:
    """A comparação com outros países em `ano`, baixada do FMI."""
    return ler_fmi(_get(FMI.format(indicadores="+".join(FMI_INDICADORES), ano=ano), timeout=300), ano)


def _opcional(nome: str, ler):
    """O que `ler()` devolve; se a fonte falhar, um aviso e None (o campo fica com o valor da cópia versionada)."""
    try:
        return ler()
    except Exception as erro:   # fonte nova não derruba o resto
        print(f"  aviso: {nome} falhou ({type(erro).__name__}: {erro})", flush=True)
        return None


def ler_anexo(xlsx: bytes) -> dict:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True)
    venc = serie_longa(wb["3.1"], {"ate 12 meses": "ate12", "total": "total"})
    return {
        "custo_interna": _opcional("aba 4.2, linha DPMFi", lambda: serie_larga(wb["4.2"], "DPMFi")),
        "custo_emissao": _opcional("aba 4.3", lambda: custo_emissao(wb["4.3"])),
        "caixa": _opcional("aba 6.1", lambda: serie_longa(wb["6.1"], CAIXA)),
        "vencimentos": _opcional("aba 3.4", lambda: cronograma(wb["3.4"])),
        "indexador": serie_longa(wb["2.4"], INDEXADORES),
        "detentores": serie_longa(wb["2.7"], DETENTORES),
        "vence_12m": {m: v["ate12"] for m, v in venc.items() if "ate12" in v},
        "prazo_medio": serie_larga(wb["3.7"], "DPF"),
        "custo_medio": serie_larga(wb["4.2"], "DPF"),
        "fatores": {k: serie_larga(wb["2.9"], rotulo, prefixo=True) for k, rotulo in FATORES.items()},
    }


# ── Banco Central: SGS ───────────────────────────────────────────────────────────────────────────

def ultimo_do_mes(pontos: list[dict]) -> dict[str, float]:
    """Pontos do SGS ({'data': '30/09/2026', 'valor': '15.00'}) como {'2026-09': valor}. Numa série diária,
    fica o valor do último dia de cada mês, venham os pontos na ordem que vierem."""
    dia: dict[str, int] = {}
    saida: dict[str, float] = {}
    for p in pontos:
        d, m, a = p["data"].split("/")
        if p.get("valor") not in (None, "") and int(d) >= dia.get(f"{a}-{m}", 0):
            dia[f"{a}-{m}"] = int(d)
            saida[f"{a}-{m}"] = float(p["valor"])
    return saida


def sgs(serie: int, diaria: bool = False) -> dict[str, float]:
    """Série do SGS como {'2026-09': valor}. As diárias só saem em janelas de até 10 anos: uma consulta
    por janela, e de cada mês fica o último dia."""
    janelas = [(a, a + 9) for a in range(PRIMEIRO_ANO, date.today().year + 1, 10)] if diaria else [(PRIMEIRO_ANO, 2099)]
    pontos: list[dict] = []
    for ano, fim in janelas:
        pontos += json.loads(_get(SGS.format(serie=serie, ano=ano, fim=fim)))
    saida = ultimo_do_mes(pontos)
    if not saida:
        raise ValueError(f"série {serie} do SGS veio vazia")
    return saida


# ── Montagem ─────────────────────────────────────────────────────────────────────────────────────

UFS = (11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27, 28, 29, 31, 32, 33, 35, 41, 42, 43, 50, 51, 52, 53)
FONTE_ESTADOS = "Tesouro Nacional, Relatório de Gestão Fiscal dos estados (Anexo 2), 3º quadrimestre"
FIM_DO_ANO = re.compile(r"(3º|3°|3o)\s*quadrimestre", re.I)


def _rgf_estado(ano: int, ibge: int) -> list[float] | None:
    """[DC, renegociada com a União, DCL, RCL ajustada] no fim do ano; None se o estado não entregou."""
    d = c._get("rgf", {"an_exercicio": ano, "in_periodicidade": "Q", "nr_periodo": 3, "co_tipo_demonstrativo": "RGF",
                       "no_anexo": "RGF-Anexo 02", "co_esfera": "E", "co_poder": "E", "id_ente": ibge})
    v: dict[str, float] = {}
    for i in d.get("items", []):
        if not FIM_DO_ANO.search(i.get("coluna") or ""):
            continue
        conta, valor = c._so_letras(i["conta"]), float(i.get("valor") or 0)
        if conta.startswith("dividaconsolidadaliquida"):
            v.setdefault("dcl", valor)
        elif conta.startswith("dividaconsolidada"):
            v.setdefault("dc", valor)
        elif conta.startswith("reestruturacaodadivida"):
            v.setdefault("uniao", valor)
        elif conta.startswith("receitacorrenteliquidaajustada"):
            v.setdefault("rcl", valor)
    if "dc" not in v:
        return None
    return [round(v["dc"]), round(v.get("uniao", 0)), round(v.get("dcl", 0)), round(v.get("rcl", 0))]


def estados() -> dict:
    """A dívida de cada governo estadual no fim do último ano com o RGF de todos (ou quase todos) os estados."""
    for ano in (date.today().year - 1, date.today().year - 2):
        uf = {}
        for ibge in UFS:
            if (linha := _rgf_estado(ano, ibge)) is not None:
                uf[str(ibge)] = linha
        if len(uf) >= 25:
            print(f"  estados: RGF de {ano}, {len(uf)} de 27", flush=True)
            return {"ano": ano, "fonte": FONTE_ESTADOS, "uf": uf}
        print(f"  estados: só {len(uf)} RGFs de {ano}; tentando o ano anterior", flush=True)
    raise ValueError("RGF dos estados incompleto")


def montar(anexo: dict, bc: dict[int, dict[str, float]], nome: str, url: str) -> dict:
    ultimo = max(anexo["indexador"])
    a0, m0 = PRIMEIRO_ANO, 1
    meses = []
    while (a0, m0) <= (int(ultimo[:4]), int(ultimo[5:])):
        meses.append(f"{a0}-{m0:02d}")
        a0, m0 = (a0 + 1, 1) if m0 == 12 else (a0, m0 + 1)

    r = lambda v, n=2: None if v is None else round(v, n)
    lista = lambda d, n=2: [r(d.get(m), n) for m in meses]
    dpf = {m: v["total"] for m, v in anexo["indexador"].items() if "total" in v}
    mi = lambda serie: {m: v / 1000 for m, v in bc[serie].items()}  # R$ milhões → bilhões

    juros_mes = mi(4607)
    juros: dict[str, list] = {}
    for ano in range(PRIMEIRO_ANO, int(ultimo[:4]) + 1):
        doze = [juros_mes.get(f"{ano}-{m:02d}") for m in range(1, 13)]
        if all(v is not None for v in doze):
            juros[str(ano)] = [round(sum(doze), 1), r(bc[5751].get(f"{ano}-12"))]
    fim_juros = max(juros_mes)
    a, m = int(fim_juros[:4]), int(fim_juros[5:])
    ultimos12 = [juros_mes.get(f"{a - (k > m - 1)}-{(m - 1 - k) % 12 + 1:02d}") for k in range(12)]

    fatores: dict[str, list[float]] = {}
    fim_fatores = max(anexo["fatores"]["juros"])
    for chave_mes in sorted(anexo["fatores"]["juros"]):
        ano = chave_mes[:4]
        if int(ano) >= PRIMEIRO_ANO:
            soma = fatores.setdefault(ano, [0.0, 0.0, 0.0])
            for j, k in enumerate(FATORES):
                soma[j] += anexo["fatores"][k].get(chave_mes, 0) / 1000   # R$ milhões → bilhões

    doc = {
        "fonte": FONTE,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rmd": {"mes": ultimo, "arquivo": nome, "url": url,
                "titulo": f"Relatório Mensal da Dívida de {NOMES_MES[int(ultimo[5:]) - 1]} de {ultimo[:4]}"},
        "meses": meses,
        "dpf": lista(dpf),
        "pib12": lista(mi(4382), 1),
        "dbgg": lista(mi(13761), 1),
        "dbgg_pib": lista(bc[13762]),
        "indexador": {k: lista({mm: v.get(k) for mm, v in anexo["indexador"].items()})
                      for k in INDEXADORES.values() if k != "total"},
        "detentores": {k: lista({mm: v.get(k) for mm, v in anexo["detentores"].items()})
                       for k in DETENTORES.values()},
        "vence_12m": lista(anexo["vence_12m"]),
        "prazo_medio": lista(anexo["prazo_medio"]),
        "custo_medio": lista(anexo["custo_medio"]),
        "juros": juros,
        "juros_12m": {"ate": fim_juros, "valor": round(sum(ultimos12), 1) if None not in ultimos12 else None,
                      "pib": r(bc[5751].get(fim_juros))},
        "fatores": {a: [round(v, 1) for v in vs] for a, vs in fatores.items()},
        "fatores_ate": fim_fatores,
    }
    # Campos que chegaram depois: só entram se a fonte veio (senão, main põe o da cópia versionada).
    novos = {campo: bc.get(serie) for campo, serie in SERIES_NOVAS.items()}
    if novos["reservas"]:
        novos["reservas"] = mi(SERIES_NOVAS["reservas"])   # US$ milhões → bilhões
    novos |= {"custo_interna": anexo.get("custo_interna"), "custo_emissao": anexo.get("custo_emissao")}
    for campo, serie in novos.items():
        if serie:
            doc[campo] = lista(serie, 1 if campo == "reservas" else 2)
    if caixa := anexo.get("caixa"):
        doc["caixa"] = {k: lista({mm: v.get(k) for mm, v in caixa.items()}) for k in CAIXA.values()}
    if anexo.get("vencimentos"):
        doc["vencimentos"] = anexo["vencimentos"]
    return doc


def manter_anteriores(doc: dict, anterior: dict | None) -> list[str]:
    """Põe em `doc` os campos novos que faltaram (a fonte falhou) com o valor de `anterior`, uma versão
    anterior do arquivo: as listas mensais realinhadas a doc["meses"], com null nos meses que ela não tinha.
    Devolve os campos mantidos."""
    anterior = anterior or {}
    de = lambda vetor: [dict(zip(anterior.get("meses", []), vetor)).get(m) for m in doc["meses"]]
    mantidos = []
    for campo in OPCIONAIS:
        if campo in doc or campo not in anterior:
            continue
        velho = anterior[campo]
        doc[campo] = (velho if campo in ("vencimentos", "paises") else
                      {k: de(v) for k, v in velho.items()} if campo == "caixa" else de(velho))
        mantidos.append(campo)
    return mantidos


def resumo(doc: dict) -> str:
    i = len(doc["meses"]) - 1
    while doc["dpf"][i] is None:
        i -= 1
    det = doc["detentores"]
    tot = det["total"][i]
    fatias = ", ".join(f"{k} {det[k][i] / tot:.1%}" for k in det if k != "total" and det[k][i] is not None)
    return (f"{doc['meses'][i]}: DPF R$ {doc['dpf'][i]:,.2f} bi ({doc['dpf'][i] / doc['pib12'][i]:.1%} do PIB); "
            f"vence em 12 meses {doc['vence_12m'][i] / doc['dpf'][i]:.2%}; prazo médio {doc['prazo_medio'][i]} anos; "
            f"custo médio {doc['custo_medio'][i]}% a.a.; DBGG {doc['dbgg_pib'][i]}% do PIB\n  detentores: {fatias}\n"
            f"  juros (governo federal, 12 meses até {doc['juros_12m']['ate']}): R$ {doc['juros_12m']['valor']} bi, "
            f"{doc['juros_12m']['pib']}% do PIB\n  " + "; ".join(_novos(doc)))


def _ultimo(doc: dict, vetor: list) -> str:
    """'valor (mês)' do último mês com dado."""
    i = max((j for j, v in enumerate(vetor) if v is not None), default=None)
    return "sem dado" if i is None else f"{vetor[i]} ({doc['meses'][i]})"


def _novos(doc: dict) -> list[str]:
    """Uma frase por campo novo, para conferir no terminal."""
    frases = [f"{campo} {_ultimo(doc, doc[campo])}" for campo in MENSAIS_NOVOS if campo in doc]
    if "caixa" in doc:
        frases.append(f"caixa R$ {_ultimo(doc, doc['caixa']['valor'])} bi, {_ultimo(doc, doc['caixa']['meses'])} meses")
    if v := doc.get("vencimentos"):
        frases.append(f"vencimentos (fechamento {v['fechamento']}): R$ {v['total']} bi em {len(v['anos'])} anos, "
                      f"maior mês {v['meses'][0][0]} com R$ {v['meses'][0][1]} bi")
    if p := doc.get("paises"):
        brasil = next(linha for linha in p["lista"] if linha[0] == "BRA")
        m = p.get("mundo") or {}
        frases.append(f"países (FMI, {p['ano']}): {len(p['lista'])} na lista; no mundo ({m.get('n')}), o Brasil é o "
                      f"{m.get('divida')}º em dívida e o {m.get('juros')}º em juros; Brasil com dívida de {brasil[2]}% e juros de "
                      f"{brasil[3]}% do PIB")
    return frases


def versao_publicada() -> dict | None:
    """A última versão publicada, lida do espelho; None se não der para ler ou se não for o arquivo esperado."""
    doc = _opcional("a versão publicada no espelho", lambda: json.loads(_get(PUBLICADA, timeout=60)))
    return doc if isinstance(doc, dict) and {"rmd", "meses", "dpf"} <= doc.keys() else None


def anteriores(versionada: dict | None, publicada: dict | None) -> list[tuple[str, dict]]:
    """As versões anteriores que existem, (de onde veio, arquivo), da mais nova para a mais velha: vale o mês
    do relatório do Tesouro e, no empate, quando o arquivo foi gerado."""
    idade = lambda par: (par[1].get("rmd", {}).get("mes", ""), par[1].get("gerado_em", ""))
    versoes = [("do espelho", publicada), ("da cópia versionada", versionada)]
    return sorted(((origem, v) for origem, v in versoes if v), key=idade, reverse=True)


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return

    @functools.cache
    def versoes_anteriores() -> list[tuple[str, dict]]:
        """Lidas só se alguma fonte falhar, e uma vez só."""
        versionada = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else None
        return anteriores(versionada, versao_publicada())

    etapa = "no Tesouro"
    try:
        xlsx, nome, url = baixar_anexo()
        anexo = ler_anexo(xlsx)
        etapa = "no Banco Central"
        bc = {s: sgs(s) for s in (13761, 13762, 4607, 5751, 4382)}
    except (urllib.error.URLError, OSError, ValueError, KeyError, StopIteration, zipfile.BadZipFile) as erro:
        if versoes := versoes_anteriores():
            origem, anterior = versoes[0]
            print(f"  aviso: download falhou {etapa} ({erro}); usando a versão {origem}, de {anterior['rmd']['mes']}", flush=True)
            # A mais nova pode ser de antes de um campo existir: o que ela não tiver vem da outra.
            anterior = dict(anterior)
            for outra_origem, outra in versoes[1:]:
                mantidos = manter_anteriores(anterior, outra)
                if "estados" not in anterior and outra.get("estados"):
                    anterior["estados"] = outra["estados"]
                    mantidos.append("estados")
                if mantidos:
                    print(f"  aviso: completada com a versão {outra_origem}: {', '.join(mantidos)}", flush=True)
            SAIDA.parent.mkdir(parents=True, exist_ok=True)
            SAIDA.write_text(json.dumps(anterior, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"saída: {SAIDA.relative_to(c.RAIZ)} (versão {origem})")
            return
        raise
    for serie in SERIES_NOVAS.values():
        bc[serie] = _opcional(f"série {serie} do SGS", lambda: sgs(serie, diaria=serie in DIARIAS))
    doc = montar(anexo, bc, nome, url)
    # O último ano fechado: o anterior ao do relatório.
    if paises := _opcional("FMI (outros países)", lambda: paises_fmi(int(doc["rmd"]["mes"][:4]) - 1)):
        doc["paises"] = paises
    # O que faltou vem da versão anterior mais nova; o que ela não tiver, da outra.
    if any(campo not in doc for campo in OPCIONAIS):
        for origem, anterior in versoes_anteriores():
            if mantidos := manter_anteriores(doc, anterior):
                print(f"  aviso: mantidos da versão {origem}: {', '.join(mantidos)}", flush=True)
    try:
        doc["estados"] = estados()
    except Exception as erro:   # a API do SICONFI às vezes falha: fica o bloco da versão anterior
        origem, anterior = next(((o, v["estados"]) for o, v in versoes_anteriores() if v.get("estados")), ("", None))
        print(f"  aviso: RGF dos estados falhou ({erro}); {f'mantendo o da versão {origem}' if anterior else 'sem o bloco'}", flush=True)
        if anterior:
            doc["estados"] = anterior
    print(resumo(doc), flush=True)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
