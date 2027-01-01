"""Juros e Banco Central (página /juros): a Selic, a inflação, a meta, o crédito e o juro dos títulos longos.

    uv run juros               # baixa tudo, monta site/public/data/federal/juros.json e a cópia de referência
    uv run juros --sem-baixar  # só copia pipeline/referencia/juros.json (publicação)
    uv run juros --td arquivo.csv --eua arquivo.csv   # usa cópias locais dos dois arquivos grandes

Fontes (todas públicas, sem chave):

- Banco Central, séries do SGS (api.bcb.gov.br):
    432    meta da taxa Selic, dia a dia, desde 1999 (cada mudança vale a partir do dia seguinte à decisão)
    13522  IPCA acumulado em 12 meses
    13521  meta de inflação de cada ano
    20716  taxa média de juros do crédito a pessoas físicas (todas as operações), % ao ano
    20740  o mesmo, só no crédito com recursos livres
    20593 e 20539  saldo do crédito com recursos direcionados e saldo total
- Banco Central, histórico das taxas de juros (bcb.gov.br): o dia de cada reunião do Copom e a taxa decidida. A
  série 432 só mostra as mudanças; daqui saem as reuniões que mantiveram a taxa.
- Tesouro Nacional, Tesouro Direto: taxas dos títulos em cada dia (taxa de compra da manhã).
- Federal Reserve Bank of St. Louis (FRED), série DFII10: juro de verdade (acima da inflação) dos títulos de
  10 anos do Tesouro dos Estados Unidos.

Calculados aqui:

- cada mudança da Selic e a data da decisão (o dia útil anterior ao da série), a média de cada ano, a menor
  taxa da história e a maior dos últimos anos, com o ano em que ela tinha sido tão alta pela última vez;
- o juro dos títulos longos: o prefixado de vencimento mais distante e o Tesouro IPCA+ mais perto de 10 anos,
  na média do último mês e na do mês em que a Selic chegou ao mínimo;
- a relação com os Estados Unidos: média mensal do Tesouro IPCA+ de 8 a 12 anos contra a DFII10;
- o juro longo na semana de sete notícias sobre as contas do governo (EVENTOS): o mesmo título antes e cinco
  pregões depois, descontada a mudança do juro americano. As notícias foram escolhidas por nós, depois do
  fato: a página diz isso.

A meta de inflação de hoje e a regra de descumprimento (REGRA) são de norma, não de série: Resolução CMN
nº 5.141 e Decreto nº 12.079, os dois de 26 de junho de 2024.

As listas mensais seguem "meses" (de janeiro de 2014 ao último mês com Selic); null onde falta o dado.
Se uma fonte opcional falhar (reuniões, crédito, Tesouro Direto, FRED), fica o bloco da cópia versionada.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import shutil
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from . import cidades as c
from .divida_federal import SGS, _get, ultimo_do_mes

URL_TD = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
          "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")
URL_COPOM = "https://www.bcb.gov.br/api/servico/sitebcb/historicotaxasjuros"
URL_EUA = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10"
SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "juros.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "juros.json"
PRIMEIRO_ANO = 2014          # começo das listas mensais
PRIMEIRO_ANO_SELIC = 1999    # a meta da Selic existe desde março de 1999
FONTE = ("Banco Central, séries 432, 13522, 13521, 20716, 20740, 20593 e 20539 do SGS; Tesouro Nacional, taxas do "
         "Tesouro Direto; Federal Reserve Bank of St. Louis, série DFII10")

REGRA = {
    "meta": 3.0, "tolerancia": 1.5, "meses_seguidos": 6, "desde": "2025-01",
    "norma": "Resolução CMN nº 5.141, de 26 de junho de 2024",
    "decreto": "Decreto nº 12.079, de 26 de junho de 2024",
    "decreto_url": "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/decreto/D12079.htm",
    "autonomia": "Lei Complementar nº 179, de 24 de fevereiro de 2021",
    "autonomia_url": "https://www.planalto.gov.br/ccivil_03/leis/lcp/Lcp179.htm",
    # quem define a meta: o Conselho Monetário Nacional (Lei nº 9.069, de 1995, art. 8º)
    "conselho_url": "https://www.planalto.gov.br/ccivil_03/leis/l9069.htm",
    "copom_url": "https://www.bcb.gov.br/controleinflacao/copom",
    # cartas abertas do presidente do Banco Central desde que a meta passou a ser conferida todo mês
    "cartas": [{"data": "2025-07-10",
                "url": "https://www.bcb.gov.br/content/controleinflacao/controleinflacao_docs/carta_aberta/OF_CIO_17431_2025_BCB_SECRE_01.pdf"}],
}

# Notícias sobre as contas do governo: (dia, saiu depois do pregão?, o que foi). Quando a notícia sai à noite,
# a taxa da manhã daquele dia ainda é "antes"; senão, "antes" é o pregão anterior.
EVENTOS = [
    ("2015-09-09", True, "A agência S&P tira do Brasil o selo de bom pagador"),
    ("2015-12-16", False, "A agência Fitch também tira o selo"),
    ("2016-12-15", False, "O teto de gastos entra na Constituição"),
    ("2019-10-22", False, "O Senado aprova a reforma da Previdência"),
    ("2022-11-10", False, "O presidente eleito critica o teto de gastos em discurso"),
    ("2023-03-30", False, "O governo apresenta a regra fiscal nova"),
    ("2024-11-27", True, "O governo anuncia corte de gastos junto com isenção do imposto de renda"),
]
PREGOES = 5

Titulo = tuple[str, date, date, float]   # (tipo, vencimento, dia, taxa de compra da manhã em % ao ano)


# ── Selic ────────────────────────────────────────────────────────────────────────────────────────

def _dia(texto: str) -> date:
    return datetime.strptime(texto, "%d/%m/%Y").date()


def diaria(pontos: list[dict]) -> list[tuple[date, float]]:
    """Pontos do SGS ({'data': '30/09/2026', 'valor': '15.00'}) como [(dia, valor)], em ordem de dia."""
    return sorted((_dia(p["data"]), float(p["valor"])) for p in pontos if p.get("valor") not in (None, ""))


def decisao(vigora: date) -> date:
    """A taxa nova vale a partir do dia útil seguinte ao da decisão: devolve o dia útil anterior."""
    d = vigora - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def mudancas(serie: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """Cada vez que a meta da Selic mudou: (dia da decisão, taxa nova). O primeiro ponto da série não conta."""
    saida: list[tuple[date, float]] = []
    anterior: float | None = None
    for dia, valor in serie:
        if anterior is not None and valor != anterior:
            saida.append((decisao(dia), valor))
        anterior = valor
    return saida


def ler_reunioes(dados: bytes, desde: str, ate: date) -> list[list]:
    """As reuniões do Copom de `desde` (o dia da última mudança da Selic) até `ate`: [[dia, taxa decidida], …], em
    ordem. Com mais de uma, a taxa foi mantida nas que vieram depois da primeira. Só entram as decisões que já valem."""
    saida = []
    for r in json.loads(dados)["conteudo"]:
        dia, vigora, taxa = (r["DataReuniaoCopom"] or "")[:10], (r["DataInicioVigencia"] or "")[:10], r["MetaSelic"]
        if taxa is not None and dia >= desde and vigora and vigora <= ate.isoformat():
            saida.append([dia, float(taxa)])
    if not saida:
        raise ValueError(f"nenhuma reunião do Copom desde {desde}")
    return sorted(saida)


def medias_por_ano(serie: list[tuple[date, float]], desde: int) -> dict[str, float]:
    """Média da meta da Selic nos dias de cada ano (o ano em andamento vai até o último dia da série)."""
    soma: dict[int, list[float]] = {}
    for dia, valor in serie:
        if dia.year >= desde:
            soma.setdefault(dia.year, []).append(valor)
    return {str(ano): round(sum(v) / len(v), 2) for ano, v in sorted(soma.items())}


def _periodo(serie: list[tuple[date, float]], valor: float, ate: date) -> tuple[date, date]:
    """O trecho seguido em que a série ficou em `valor`, terminando em `ate`."""
    dias = [d for d, _ in serie]
    i = dias.index(ate)
    while i > 0 and serie[i - 1][1] == valor:
        i -= 1
    return dias[i], ate


def recordes(serie: list[tuple[date, float]], anos: int = 5) -> dict:
    """A menor taxa da história e a maior dos últimos `anos` anos, com o ano em que a Selic tinha sido tão
    alta pela última vez antes disso (None se nunca foi)."""
    menor = min(v for _, v in serie)
    ultimo_menor = max(d for d, v in serie if v == menor)
    de, ate = _periodo(serie, menor, ultimo_menor)
    corte = serie[-1][0] - timedelta(days=365 * anos)
    recentes = [(d, v) for d, v in serie if d >= corte]
    maior = max(v for _, v in recentes)
    ultimo_maior = max(d for d, v in recentes if v == maior)
    pde, pate = _periodo(serie, maior, ultimo_maior)
    antes = [d for d, v in serie if d < pde and v >= maior]
    return {
        "minimo": {"valor": menor, "de": decisao(de).isoformat(), "ate": ate.isoformat()},
        "pico": {"valor": maior, "de": decisao(pde).isoformat(), "ate": pate.isoformat(),
                 "maior_desde": max(antes).year if antes else None},
    }


def baixar_selic() -> list[tuple[date, float]]:
    """A meta da Selic dia a dia desde 1999. O SGS só entrega séries diárias em janelas de até 10 anos, e a
    série avança alguns dias no futuro (a meta já decidida): ficam só os dias até hoje."""
    pontos: list[dict] = []
    for ano in range(PRIMEIRO_ANO_SELIC, date.today().year + 1, 10):
        pontos += json.loads(_get(SGS.format(serie=432, ano=ano, fim=ano + 9)))
    serie = [(d, v) for d, v in diaria(pontos) if d <= date.today()]
    if not serie:
        raise ValueError("a série 432 do SGS veio vazia")
    return serie


def mensal(serie: int) -> dict[str, float]:
    saida = ultimo_do_mes(json.loads(_get(SGS.format(serie=serie, ano=PRIMEIRO_ANO, fim=2099))))
    if not saida:
        raise ValueError(f"a série {serie} do SGS veio vazia")
    return saida


def metas_por_ano() -> dict[str, float]:
    pontos = json.loads(_get(SGS.format(serie=13521, ano=PRIMEIRO_ANO, fim=2099)))
    return {p["data"][-4:]: float(p["valor"]) for p in pontos if p.get("valor") not in (None, "")}


# ── Tesouro Direto e Estados Unidos ──────────────────────────────────────────────────────────────

def ler_td(dados: bytes) -> list[Titulo]:
    """O arquivo do Tesouro Direto (CSV com ';' e vírgula decimal) como [(tipo, vencimento, dia, taxa)]."""
    leitor = csv.reader(io.StringIO(dados.decode("latin-1")), delimiter=";")
    cab = [x.strip() for x in next(leitor)]
    i_tipo, i_venc, i_dia, i_taxa = (cab.index(n) for n in ("Tipo Titulo", "Data Vencimento", "Data Base", "Taxa Compra Manha"))
    saida: list[Titulo] = []
    for linha in leitor:
        try:
            saida.append((linha[i_tipo].strip(), _dia(linha[i_venc]), _dia(linha[i_dia]), float(linha[i_taxa].replace(",", "."))))
        except (ValueError, IndexError):
            continue
    if not saida:
        raise ValueError("o arquivo do Tesouro Direto veio vazio")
    return saida


def ler_eua(dados: bytes) -> dict[date, float]:
    """A série DFII10 do FRED (CSV 'observation_date,DFII10'; dia sem dado vem vazio ou com ponto)."""
    saida: dict[date, float] = {}
    for linha in csv.reader(io.StringIO(dados.decode("utf-8"))):
        try:
            saida[date.fromisoformat(linha[0])] = float(linha[1])
        except (ValueError, IndexError):
            continue
    if not saida:
        raise ValueError("a série DFII10 veio vazia")
    return saida


def _anos(t: Titulo) -> float:
    return (t[1] - t[2]).days / 365.25


def _eh_ipca(t: Titulo) -> bool:
    return t[0].startswith("Tesouro IPCA+")


def _eh_prefixado(t: Titulo) -> bool:
    return t[0].startswith("Tesouro Prefixado")


def no_dia(titulos: list[Titulo], ate: date) -> list[Titulo]:
    """Os títulos do último pregão até `ate` (inclusive)."""
    dias = [t[2] for t in titulos if t[2] <= ate]
    if not dias:
        return []
    ultimo = max(dias)
    return [t for t in titulos if t[2] == ultimo]


def longos(titulos: list[Titulo], ate: date) -> dict | None:
    """O prefixado de vencimento mais distante e o IPCA+ mais perto de 10 anos no último pregão até `ate`,
    com a taxa média de cada um nos pregões daquele mês ("taxa") e a do último pregão ("taxa_no_dia"). A média
    do mês evita que um dia de mercado agitado vire o número da página."""
    hoje = no_dia(titulos, ate)
    pre = [t for t in hoje if _eh_prefixado(t)]
    ipca = [t for t in hoje if _eh_ipca(t)]
    if not pre or not ipca:
        return None
    mes = hoje[0][2].isoformat()[:7]

    def bloco(alvo: Titulo) -> dict:
        no_mes = [t[3] for t in titulos if t[0] == alvo[0] and t[1] == alvo[1] and t[2].isoformat()[:7] == mes and t[2] <= alvo[2]]
        return {"vence": alvo[1].isoformat(), "anos": round(_anos(alvo), 1), "taxa": round(sum(no_mes) / len(no_mes), 2),
                "taxa_no_dia": alvo[3]}

    return {"data": hoje[0][2].isoformat(), "mes": mes,
            "prefixado": bloco(max(pre, key=lambda t: t[1])), "ipca": bloco(min(ipca, key=lambda t: abs(_anos(t) - 10)))}


def _fim_do_mes(mes: str) -> date:
    ano, m = int(mes[:4]), int(mes[5:7])
    return date(ano + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def media_diaria(titulos: list[Titulo], minimo: float, maximo: float) -> dict[date, float]:
    """Taxa média, em cada dia, dos Tesouro IPCA+ que vencem entre `minimo` e `maximo` anos depois."""
    soma: dict[date, list[float]] = {}
    for t in titulos:
        if _eh_ipca(t) and minimo <= _anos(t) <= maximo:
            soma.setdefault(t[2], []).append(t[3])
    return {d: sum(v) / len(v) for d, v in sorted(soma.items())}


def _por_mes(serie: dict[date, float]) -> dict[str, float]:
    soma: dict[str, list[float]] = {}
    for d, v in serie.items():
        soma.setdefault(d.isoformat()[:7], []).append(v)
    return {m: sum(v) / len(v) for m, v in soma.items()}


def relacao_eua(titulos: list[Titulo], eua: dict[date, float], desde: str = "2006-12") -> dict:
    """Juro de verdade de ~10 anos no Brasil (Tesouro IPCA+ de 8 a 12 anos) contra o dos Estados Unidos, mês a
    mês: a inclinação da reta (quanto o brasileiro é maior quando o americano é 1 ponto maior), quanto da
    variação ela explica e a diferença média entre os dois."""
    br, us = _por_mes(media_diaria(titulos, 8, 12)), _por_mes(eua)
    meses = sorted(m for m in br if m in us and m >= desde)
    if len(meses) < 24:
        raise ValueError("meses demais sem dado para comparar o juro do Brasil com o dos Estados Unidos")
    x, y = np.array([us[m] for m in meses]), np.array([br[m] for m in meses])
    inclinacao, _ = np.polyfit(x, y, 1)
    r2 = float(np.corrcoef(x, y)[0, 1] ** 2)
    return {"de": meses[0], "ate": meses[-1], "meses": len(meses), "inclinacao": round(float(inclinacao), 2),
            "r2": round(r2, 2), "diferenca": round(float(np.mean(y - x)), 1),
            "brasil": round(br[meses[-1]], 2), "eua": round(us[meses[-1]], 2)}


def _mudou_titulo(titulos_por_dia: dict[date, list[Titulo]], dias: list[date], dia: date, noite: bool, depois: int) -> int | None:
    """Quanto mudou, em centésimos de ponto, a taxa do Tesouro IPCA+ mais perto de 10 anos: do último pregão
    antes da notícia até `depois` pregões adiante, sempre o mesmo título."""
    antes = [d for d in dias if (d <= dia if noite else d < dia)]
    if not antes:
        return None
    d0 = antes[-1]
    seguintes = [d for d in dias if d > d0][:depois]
    if len(seguintes) < depois:
        return None
    candidatos = [t for t in titulos_por_dia[d0] if _eh_ipca(t)]
    if not candidatos:
        return None
    alvo = min(candidatos, key=lambda t: abs(_anos(t) - 10))
    fim = [t for t in titulos_por_dia[seguintes[-1]] if t[0] == alvo[0] and t[1] == alvo[1]]
    return round((fim[0][3] - alvo[3]) * 100) if fim else None


def _mudou_serie(serie: dict[date, float], dia: date, noite: bool, depois: int) -> int | None:
    dias = sorted(serie)
    antes = [d for d in dias if (d <= dia if noite else d < dia)]
    if not antes:
        return None
    seguintes = [d for d in dias if d > antes[-1]][:depois]
    if len(seguintes) < depois:
        return None
    return round((serie[seguintes[-1]] - serie[antes[-1]]) * 100)


def estudo_eventos(titulos: list[Titulo], eua: dict[date, float]) -> dict:
    """O juro longo do Brasil na semana de cada notícia de EVENTOS, descontado o dos Estados Unidos, e o
    tamanho de uma semana comum (mediana e o que 9 de cada 10 semanas não passam), em centésimos de ponto."""
    por_dia: dict[date, list[Titulo]] = {}
    for t in titulos:
        por_dia.setdefault(t[2], []).append(t)
    dias = sorted(por_dia)
    eventos = []
    for texto_dia, noite, texto in EVENTOS:
        dia = date.fromisoformat(texto_dia)
        brasil = _mudou_titulo(por_dia, dias, dia, noite, PREGOES)
        fora = _mudou_serie(eua, dia, noite, PREGOES)
        if brasil is None or fora is None:
            continue
        eventos.append({"dia": texto_dia, "texto": texto, "brasil": brasil, "eua": fora, "liquido": brasil - fora,
                        "primeiro_dia": _mudou_titulo(por_dia, dias, dia, noite, 1)})
    media = media_diaria(titulos, 8, 13)
    valores = list(media.values())
    semanas = np.abs(np.array([(valores[i] - valores[i - PREGOES]) * 100 for i in range(PREGOES, len(valores))]))
    return {"pregoes": PREGOES, "eventos": eventos,
            "semana_comum": {"mediana": round(float(np.median(semanas))), "p90": round(float(np.quantile(semanas, 0.9)))}}


# ── Montagem ─────────────────────────────────────────────────────────────────────────────────────

def _alinhar(serie: dict[str, float], meses: list[str], casas: int = 2) -> list[float | None]:
    return [round(serie[m], casas) if m in serie else None for m in meses]


def montar(selic: list[tuple[date, float]], ipca12: dict[str, float], metas: dict[str, float]) -> dict:
    """O bloco obrigatório: Selic, inflação e meta. Os blocos opcionais (crédito e juro longo) entram depois."""
    por_mes: dict[str, float] = {}
    for dia, valor in selic:
        por_mes[dia.isoformat()[:7]] = valor     # a série vem em ordem: fica o último dia de cada mês
    meses = sorted(m for m in por_mes if m >= f"{PRIMEIRO_ANO}-01")
    ultima_meta = metas[max(metas)]
    return {
        "fonte": FONTE,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "regra": REGRA,
        "meses": meses,
        "selic": [por_mes[m] for m in meses],
        "ipca12": _alinhar(ipca12, meses),
        "meta": [metas.get(m[:4], ultima_meta) for m in meses],
        "selic_media": medias_por_ano(selic, PRIMEIRO_ANO),
        "mudancas": [[d.isoformat(), v] for d, v in mudancas(selic) if d.year >= PRIMEIRO_ANO],
        "recordes": recordes(selic),
    }


def bloco_credito(meses: list[str], series: dict[int, dict[str, float]]) -> dict:
    total, direcionado = series[20539], series[20593]
    parte = {m: direcionado[m] / total[m] for m in direcionado if total.get(m)}
    return {"familias": _alinhar(series[20716], meses), "familias_livre": _alinhar(series[20740], meses),
            "direcionado": _alinhar(parte, meses, 4)}


def bloco_longo(doc: dict, titulos: list[Titulo], eua: dict[date, float] | None) -> dict:
    hoje = longos(titulos, max(t[2] for t in titulos))
    if hoje is None:
        raise ValueError("o último pregão do Tesouro Direto não tem prefixado e IPCA+")
    bloco: dict = {"hoje": hoje}
    minimo = doc["recordes"]["minimo"]
    no_minimo = longos(titulos, _fim_do_mes(minimo["de"][:7]))
    if no_minimo:
        bloco["no_minimo"] = {**no_minimo, "selic": minimo["valor"]}
    if eua:
        bloco["eua"] = relacao_eua(titulos, eua)
        bloco["estudo"] = estudo_eventos(titulos, eua)
    return bloco


def conferir(doc: dict) -> list[str]:
    """Os erros de coerência do arquivo, um por linha. Lista vazia quer dizer que está tudo certo."""
    erros: list[str] = []
    meses = doc["meses"]
    if meses != sorted(set(meses)):
        erros.append("os meses não estão em ordem ou se repetem")
    for i in range(1, len(meses)):
        a, m = int(meses[i - 1][:4]), int(meses[i - 1][5:])
        if meses[i] != f"{a + (m == 12)}-{m % 12 + 1:02d}":
            erros.append(f"falta um mês entre {meses[i - 1]} e {meses[i]}")
            break
    for campo in ("selic", "ipca12", "meta"):
        if len(doc[campo]) != len(meses):
            erros.append(f"'{campo}' tem {len(doc[campo])} valores para {len(meses)} meses")
    if any(v is None or not 0 < v < 50 for v in doc["selic"]):
        erros.append("a Selic tem mês sem valor ou valor fora do razoável")
    datas = [d for d, _ in doc["mudancas"]]
    if datas != sorted(datas):
        erros.append("as mudanças da Selic não estão em ordem de data")
    if any(doc["mudancas"][i][1] == doc["mudancas"][i - 1][1] for i in range(1, len(doc["mudancas"]))):
        erros.append("duas mudanças seguidas da Selic têm a mesma taxa")
    if doc["mudancas"] and doc["mudancas"][-1][1] != doc["selic"][-1]:
        erros.append("a última mudança da Selic não bate com a taxa do último mês")
    if doc.get("reunioes"):
        if doc["reunioes"][0][0] != doc["mudancas"][-1][0]:
            erros.append("as reuniões do Copom não começam na última mudança da Selic")
        if any(taxa != doc["selic"][-1] for _, taxa in doc["reunioes"]):
            erros.append("uma reunião do Copom depois da última mudança tem outra taxa")
    for campo in ("familias", "familias_livre", "direcionado"):
        if "credito" in doc and len(doc["credito"][campo]) != len(meses):
            erros.append(f"'credito.{campo}' não segue os meses")
    return erros


def resumo(doc: dict) -> str:
    i = len(doc["meses"]) - 1
    j = max(k for k, v in enumerate(doc["ipca12"]) if v is not None)
    linhas = [
        f"  Selic em {doc['meses'][i]}: {doc['selic'][i]}% ao ano; última mudança em {doc['mudancas'][-1][0]}",
        f"  inflação em 12 meses ({doc['meses'][j]}): {doc['ipca12'][j]}%; meta de {doc['meta'][j]}%",
        f"  menor Selic: {doc['recordes']['minimo']['valor']}% ({doc['recordes']['minimo']['de']}); "
        f"pico recente: {doc['recordes']['pico']['valor']}%, a maior desde {doc['recordes']['pico']['maior_desde']}",
    ]
    if "credito" in doc:
        k = max(n for n, v in enumerate(doc["credito"]["familias"]) if v is not None)
        linhas.append(f"  crédito às famílias ({doc['meses'][k]}): {doc['credito']['familias'][k]}% ao ano; "
                      f"direcionado: {doc['credito']['direcionado'][k]:.0%} do crédito")
    if "longo" in doc:
        h = doc["longo"]["hoje"]
        linhas.append(f"  títulos longos, média de {h['mes']}: prefixado {h['prefixado']['vence'][:4]} a {h['prefixado']['taxa']}% "
                      f"({h['prefixado']['taxa_no_dia']}% em {h['data']}); IPCA+ {h['ipca']['vence'][:4]} a {h['ipca']['taxa']}%")
        if "eua" in doc["longo"]:
            e = doc["longo"]["eua"]
            linhas.append(f"  Brasil contra EUA ({e['de']} a {e['ate']}): inclinação {e['inclinacao']}, R² {e['r2']}, diferença média {e['diferenca']}")
            for ev in doc["longo"]["estudo"]["eventos"]:
                linhas.append(f"    {ev['dia']}: Brasil {ev['brasil']:+d}, EUA {ev['eua']:+d}, líquido {ev['liquido']:+d}  {ev['texto']}")
    return "\n".join(linhas)


def _opcional(nome: str, fazer):
    try:
        return fazer()
    except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as erro:
        print(f"  aviso: {nome} falhou ({erro})", flush=True)
        return None


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    p.add_argument("--td", type=Path, help="cópia local do arquivo de taxas do Tesouro Direto")
    p.add_argument("--eua", type=Path, help="cópia local da série DFII10 do FRED")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    try:
        doc = montar(baixar_selic(), mensal(13522), metas_por_ano())
    except (urllib.error.URLError, OSError, ValueError, KeyError) as erro:
        if REFERENCIA.exists():
            print(f"  aviso: download falhou ({erro}); usando a cópia versionada", flush=True)
            copiar_referencia()
            return
        raise
    anterior = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else {}

    reunioes = _opcional("reuniões do Copom", lambda: ler_reunioes(_get(URL_COPOM), doc["mudancas"][-1][0], date.today()))
    if reunioes:
        doc["reunioes"] = reunioes
    elif anterior.get("mudancas") and anterior["mudancas"][-1] == doc["mudancas"][-1] and "reunioes" in anterior:
        doc["reunioes"] = anterior["reunioes"]   # a taxa não mudou desde a cópia versionada: as reuniões dela valem

    series = _opcional("crédito (SGS)", lambda: {s: mensal(s) for s in (20716, 20740, 20593, 20539)})
    if series:
        doc["credito"] = bloco_credito(doc["meses"], series)
    titulos = _opcional("Tesouro Direto", lambda: ler_td(args.td.read_bytes() if args.td else _get(URL_TD, timeout=300)))
    eua = _opcional("FRED (DFII10)", lambda: ler_eua(args.eua.read_bytes() if args.eua else _get(URL_EUA)))
    longo = _opcional("juro longo", lambda: bloco_longo(doc, titulos, eua)) if titulos else None
    if longo:
        # sem o FRED, a comparação com os Estados Unidos e o estudo das notícias ficam os da cópia versionada
        for campo in ("eua", "estudo"):
            if campo not in longo and campo in anterior.get("longo", {}):
                longo[campo] = anterior["longo"][campo]
        doc["longo"] = longo
    mantidos = [campo for campo in ("credito", "longo") if campo not in doc and campo in anterior]
    for campo in mantidos:
        doc[campo] = anterior[campo]
        if campo == "credito":   # a cópia antiga pode ter menos meses: completa com null
            for nome, lista in doc[campo].items():
                doc[campo][nome] = (lista + [None] * len(doc["meses"]))[:len(doc["meses"])]
    if mantidos:
        print(f"  aviso: mantidos da cópia versionada: {', '.join(mantidos)}", flush=True)

    if erros := conferir(doc):
        raise SystemExit("juros.json não fecha:\n  " + "\n  ".join(erros))
    print(resumo(doc), flush=True)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
