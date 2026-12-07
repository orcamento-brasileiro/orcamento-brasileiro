"""Análise: o juro alto segura a inflação?

    uv run analise-juro-inflacao              # baixa tudo das fontes (uns 5 minutos) e roda
    uv run analise-juro-inflacao --sem-baixar # roda com os insumos guardados no repositório, sem rede

Fontes (todas públicas, sem chave):

- Banco Central, séries mensais do SGS (api.bcb.gov.br), de janeiro de 2001 em diante:
    4189   Selic, média do mês, ao ano
    433    IPCA, variação no mês;   13522 IPCA em 12 meses
    11428  IPCA, preços livres;     10844 serviços;   4447 comercializáveis (o que se importa ou exporta)
    4448   não comercializáveis;    4449  preços administrados pelo governo (luz, ônibus, combustível em parte)
    20714  juro médio de todos os empréstimos;   20740 com recursos livres, pessoas físicas
    20718  com recursos livres, pessoas jurídicas;   20756 com recursos direcionados (com regra do governo)
    3698   dólar, média do mês (venda);   27574 índice de commodities em reais (IC-Br)
    24364  atividade da economia (IBC-Br, com ajuste sazonal)
    5760   juros nominais do setor público consolidado em 12 meses, % do PIB
- Banco Central, séries diárias do SGS: 1 (dólar, venda) e 7801 e 7806 (swap DI × pré de 30 e de 360 dias, que
  param em setembro de 2019). Só ficam os dias em volta de cada reunião do Copom.
- Banco Central, pesquisa Focus (Olinda): a inflação que o mercado espera para os 12 meses seguintes (média do mês
  da mediana diária) e a Selic que ele espera para cada reunião do Copom (a mediana da última pesquisa antes dela).
- Banco Central, histórico das reuniões do Copom (bcb.gov.br/api/servico/sitebcb/historicotaxasjuros).
- BIS: a taxa básica de juros de cada país (WS_CBPOL, fim de cada mês) e a inflação anual (WS_LONG_CPI).

Saída: data/analises/juro-inflacao/{insumos,resultados}.json, com cópia em analises/juro-inflacao/. O README da
análise explica cada conta.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import time
import urllib.error
import urllib.parse
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from . import cidades as c
from .divida_federal import _get

PASTA = c.RAIZ / "data" / "analises" / "juro-inflacao"
COPIA = c.RAIZ / "analises" / "juro-inflacao"
INSUMOS = "insumos.json"
RESULTADOS = "resultados.json"

INICIO = 2001
SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados?formato=json&dataInicial=01/01/{ano}&dataFinal=31/12/{fim}"
MENSAIS = {
    "selic": 4189, "ipca": 433, "ipca12": 13522, "livres": 11428, "servicos": 10844, "comercializaveis": 4447,
    "nao_comercializaveis": 4448, "administrados": 4449, "credito_total": 20714, "credito_familias": 20740,
    "credito_empresas": 20718, "credito_com_regra": 20756, "dolar": 3698, "commodities": 27574,
    "atividade": 24364, "juros_setor_publico": 5760,
}
DIARIAS = {"dolar": 1, "swap30": 7801, "swap360": 7806}
OLINDA = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
COPOM = "https://www.bcb.gov.br/api/servico/sitebcb/historicotaxasjuros"
BIS_TAXA = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/M.?format=csv"
BIS_INFLACAO = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_LONG_CPI/1.0/A..771?format=csv"
PAISES_DE = 2010
PAISES_ATE = 2024


# ── Download ─────────────────────────────────────────────────────────────────────────────────────

def _baixar(url: str, tentativas: int = 4) -> bytes:
    for i in range(tentativas):
        try:
            return _get(url, timeout=180)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i == tentativas - 1:
                raise
            print(f"  de novo ({e})", flush=True)
            time.sleep(5 * (i + 1))
    raise AssertionError


def _dia(texto: str) -> date:
    d, m, a = texto.split("/")
    return date(int(a), int(m), int(d))


def sgs_mensal(serie: int) -> dict[str, float]:
    pontos = json.loads(_baixar(SGS.format(serie=serie, ano=INICIO, fim=2099)))
    saida = {}
    for p in pontos:
        if p.get("valor") in (None, ""):
            continue
        d = _dia(p["data"])
        saida[f"{d.year}-{d.month:02d}"] = float(p["valor"])
    if not saida:
        raise ValueError(f"a série {serie} do SGS veio vazia")
    return saida


def sgs_diaria(serie: int, de: int, ate: int) -> dict[str, float]:
    """Séries diárias só saem em janelas de até 10 anos."""
    saida = {}
    for ano in range(de, ate + 1, 10):
        for p in json.loads(_baixar(SGS.format(serie=serie, ano=ano, fim=min(ano + 9, ate)))):
            if p.get("valor") not in (None, ""):
                saida[_dia(p["data"]).isoformat()] = float(p["valor"])
    return saida


def _olinda(recurso: str, filtro: str, campos: str) -> list[dict]:
    linhas, pulo = [], 0
    while True:
        q = urllib.parse.urlencode({"$filter": filtro, "$select": campos, "$top": 10000, "$skip": pulo,
                                    "$orderby": "Data asc", "$format": "json"}, quote_via=urllib.parse.quote)
        bloco = json.loads(_baixar(f"{OLINDA}{recurso}?{q}"))["value"]
        linhas += bloco
        if len(bloco) < 10000:
            return linhas
        pulo += 10000


def focus_inflacao_12m() -> dict[str, float]:
    """A inflação esperada para os 12 meses seguintes: média, no mês, da mediana de cada dia (série suavizada)."""
    linhas = _olinda("ExpectativasMercadoInflacao12Meses",
                     "Indicador eq 'IPCA' and Suavizada eq 'S' and baseCalculo eq 0", "Data,Mediana")
    por_mes = defaultdict(list)
    for l in linhas:
        por_mes[l["Data"][:7]].append(float(l["Mediana"]))
    return {m: round(sum(v) / len(v), 3) for m, v in sorted(por_mes.items())}


def reunioes_copom() -> list[dict]:
    """Cada reunião: número, dia, se foi extraordinária e a meta decidida. Em ordem de data."""
    saida = []
    for r in json.loads(_baixar(COPOM))["conteudo"]:
        saida.append({"numero": int(r["NumeroReuniaoCopom"]), "dia": r["DataReuniaoCopom"][:10],
                      "extraordinaria": bool(r["ReuniaoExtraordinaria"]), "meta": r["MetaSelic"]})
    return sorted(saida, key=lambda r: (r["dia"], r["numero"]))


def rotulos_focus(reunioes: list[dict]) -> dict[int, str]:
    """O Focus chama as reuniões de 'R<k>/<ano>': a k-ésima reunião ordinária do ano."""
    rotulo, conta = {}, defaultdict(int)
    for r in reunioes:
        if r["extraordinaria"]:
            continue
        ano = int(r["dia"][:4])
        conta[ano] += 1
        rotulo[r["numero"]] = f"R{conta[ano]}/{ano}"
    return rotulo


def focus_por_reuniao(reunioes: list[dict]) -> dict[str, dict]:
    """Para cada reunião ordinária desde 2006: a mediana da Selic esperada na última pesquisa antes do dia dela."""
    rotulos = rotulos_focus(reunioes)
    saida = {}
    for r in reunioes:
        if r["extraordinaria"] or r["dia"] < "2006-01-01" or r["numero"] not in rotulos:
            continue
        dia = date.fromisoformat(r["dia"])
        de = (dia - timedelta(days=15)).isoformat()
        linhas = _olinda("ExpectativasMercadoSelic",
                         f"Reuniao eq '{rotulos[r['numero']]}' and baseCalculo eq 0 and Data ge '{de}' and Data lt '{r['dia']}'",
                         "Data,Mediana")
        if linhas:
            ultima = max(linhas, key=lambda l: l["Data"])
            saida[str(r["numero"])] = {"reuniao": rotulos[r["numero"]], "pesquisa": ultima["Data"],
                                       "mediana": float(ultima["Mediana"])}
    return saida


def dias_em_volta(serie: dict[str, float], reunioes: list[dict]) -> dict[str, float]:
    """Da série diária, só o dia de cada reunião e os dois dias úteis depois (o que a conta usa)."""
    dias = sorted(serie)
    guardar = set()
    for r in reunioes:
        i = next((k for k, d in enumerate(dias) if d >= r["dia"]), None)
        if i is None:
            continue
        if dias[i] > r["dia"] and i > 0:
            i -= 1   # sem cotação no dia: vale a do dia útil anterior
        guardar.update(dias[max(i - 1, 0):i + 3])
    return {d: serie[d] for d in sorted(guardar)}


def _bis(url: str) -> dict[str, dict[str, list[float]]]:
    """CSV do BIS como {país: {ano: [valores]}}, de PAISES_DE a PAISES_ATE."""
    saida: dict = defaultdict(lambda: defaultdict(list))
    for l in csv.DictReader(io.StringIO(_baixar(url).decode("utf-8-sig"))):
        periodo, valor = l.get("TIME_PERIOD", ""), l.get("OBS_VALUE", "")
        if valor not in ("", "NaN") and periodo[:4].isdigit() and PAISES_DE <= int(periodo[:4]) <= PAISES_ATE:
            saida[l["REF_AREA"]][periodo[:4]].append(float(valor))
    return saida


def paises() -> dict:
    """Taxa básica (média dos 12 meses) e inflação (de dezembro a dezembro) de cada país, ano a ano."""
    taxa = {a: {ano: round(sum(v) / 12, 3) for ano, v in anos.items() if len(v) == 12}
            for a, anos in _bis(BIS_TAXA).items()}
    inflacao = {a: {ano: round(v[0], 3) for ano, v in anos.items()} for a, anos in _bis(BIS_INFLACAO).items()}
    return {"taxa_basica": taxa, "inflacao": inflacao}


def baixar() -> dict:
    insumos: dict = {"baixado_em": date.today().isoformat(), "mensais": {}}
    for nome, serie in MENSAIS.items():
        print(f"SGS {serie} ({nome})", flush=True)
        insumos["mensais"][nome] = sgs_mensal(serie)
    print("Focus: inflação esperada em 12 meses", flush=True)
    insumos["mensais"]["inflacao_esperada"] = focus_inflacao_12m()
    print("Copom: reuniões", flush=True)
    reunioes = reunioes_copom()
    insumos["copom"] = reunioes
    print("Focus: Selic esperada para cada reunião", flush=True)
    insumos["focus_reuniao"] = focus_por_reuniao(reunioes)
    insumos["diarias"] = {}
    for nome, serie in DIARIAS.items():
        print(f"SGS {serie} ({nome}, diária)", flush=True)
        ate = 2019 if nome.startswith("swap") else date.today().year
        insumos["diarias"][nome] = dias_em_volta(sgs_diaria(serie, 2002, ate), reunioes)
    print("BIS: países", flush=True)
    try:
        insumos["paises"] = paises()
    except Exception as e:   # opcional: sem os países, fica a comparação da última rodada
        print(f"  países: falhou ({e})", flush=True)
    return insumos



# ── Ferramentas ──────────────────────────────────────────────────────────────────────────────────

Serie = dict[str, float]   # {'2026-09': valor}


def mes_mais(mes: str, k: int) -> str:
    a, m = map(int, mes.split("-"))
    t = a * 12 + m - 1 + k
    return f"{t // 12}-{t % 12 + 1:02d}"


def ate_mes_fechado(serie: Serie, hoje: date) -> Serie:
    """Tira o mês corrente: a Selic média do mês sai antes de o mês acabar."""
    return {m: v for m, v in serie.items() if m < f"{hoje.year}-{hoje.month:02d}"}


def indice(variacao: Serie) -> Serie:
    """Variações no mês (em %) viram um índice de nível (o primeiro mês vale 100 × (1 + variação))."""
    saida, nivel = {}, 100.0
    for m in sorted(variacao):
        nivel *= 1 + variacao[m] / 100
        saida[m] = nivel
    return saida


def em_12_meses(variacao: Serie) -> Serie:
    nivel = indice(variacao)
    return {m: (v / nivel[mes_mais(m, -12)] - 1) * 100 for m, v in nivel.items() if mes_mais(m, -12) in nivel}


def variacao(serie: Serie, de: str, ate: str) -> float:
    return (serie[ate] / serie[de] - 1) * 100


def mqo(colunas: list[np.ndarray], y: np.ndarray, defasagens: int) -> tuple[np.ndarray, np.ndarray]:
    """Mínimos quadrados com constante; erro-padrão de Newey-West (os meses vizinhos se repetem nas janelas de
    12 a 36 meses, e o erro comum subestimaria a margem)."""
    X = np.column_stack([np.ones(len(y))] + colunas)
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    u = y - X @ b
    inv = np.linalg.inv(X.T @ X)
    s = (X * u[:, None]).T @ (X * u[:, None])
    for k in range(1, defasagens + 1):
        g = (X[k:] * u[k:, None]).T @ (X[:-k] * u[:-k, None])
        s += (1 - k / (defasagens + 1)) * (g + g.T)
    return b, np.sqrt(np.diag(inv @ s @ inv))


def r2(colunas: list[np.ndarray], y: np.ndarray) -> float:
    X = np.column_stack([np.ones(len(y))] + colunas)
    u = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    return float(1 - u.var() / y.var())


def _r(x: float, casas: int = 1) -> float:
    return round(float(x), casas)


def viradas(serie: Serie, minimo: float = 2.0) -> list[str]:
    """Os meses em que a Selic parou de subir ou de descer. Uma virada só conta se o juro andar pelo menos
    `minimo` pontos para o outro lado; de um patamar, vale o primeiro mês nele."""
    meses = sorted(serie)
    saida: list[str] = []
    baixo = alto = 0
    sentido = 0
    for i, m in enumerate(meses):
        v = serie[m]
        if sentido == 0:
            if v < serie[meses[baixo]]:
                baixo = i
            if v > serie[meses[alto]]:
                alto = i
            if v - serie[meses[baixo]] >= minimo:
                saida, sentido, alto = [meses[baixo]], 1, i
            elif serie[meses[alto]] - v >= minimo:
                saida, sentido, baixo = [meses[alto]], -1, i
        elif sentido == 1:
            if v > serie[meses[alto]]:
                alto = i
            elif serie[meses[alto]] - v >= minimo:
                saida.append(meses[alto])
                sentido, baixo = -1, i
        else:
            if v < serie[meses[baixo]]:
                baixo = i
            elif v - serie[meses[baixo]] >= minimo:
                saida.append(meses[baixo])
                sentido, alto = 1, i
    if sentido:
        saida.append(meses[alto] if sentido == 1 else meses[baixo])
    return saida


# ── As contas ────────────────────────────────────────────────────────────────────────────────────

CREDITO = {"total": "credito_total", "familias": "credito_familias", "empresas": "credito_empresas",
           "com_regra": "credito_com_regra"}


def credito(s: dict[str, Serie]) -> dict:
    """Quanto o juro dos empréstimos muda em 12 meses para cada ponto que a Selic muda em 12 meses, e em quantos
    meses ele foi para o mesmo lado quando a Selic andou 1 ponto ou mais."""
    selic = s["selic"]
    meses = [m for m in sorted(s["credito_total"]) if mes_mais(m, -12) in s["credito_total"] and m in selic]
    x = np.array([selic[m] - selic[mes_mais(m, -12)] for m in meses])
    repasse, mesmo_lado = {}, {}
    andou = np.abs(x) >= 1
    for nome, serie in CREDITO.items():
        y = np.array([s[serie][m] - s[serie][mes_mais(m, -12)] for m in meses])
        repasse[nome] = _r(np.polyfit(x, y, 1)[0], 2)
        mesmo_lado[nome] = _r((np.sign(x[andou]) == np.sign(y[andou])).mean() * 100, 1)
    inicio = min(s["credito_total"])
    pontos = viradas(selic)
    episodios = []
    for de, ate in zip(pontos, pontos[1:]):
        if de < inicio:
            continue
        episodios.append({"de": de, "ate": ate, "selic": _r(selic[ate] - selic[de]),
                          **{n: _r(s[CREDITO[n]][ate] - s[CREDITO[n]][de]) for n in ("familias", "empresas", "com_regra")}})
    return {"de": meses[0], "ate": meses[-1], "repasse": repasse, "mesmo_lado_pct": mesmo_lado,
            "meses_selic_andou": int(andou.sum()), "episodios": episodios}


def altas(s: dict[str, Serie]) -> dict:
    """Cada alta da Selic desde 2001: a inflação de 12 meses no começo, no fim e um e dois anos depois."""
    selic, ipca = s["selic"], s["ipca12"]
    pontos = viradas(selic)
    lista = []
    for de, ate in zip(pontos, pontos[1:]):
        if selic[ate] <= selic[de]:
            continue
        lista.append({"de": de, "ate": ate, "selic_de": _r(selic[de]), "selic_ate": _r(selic[ate]),
                      "inflacao_inicio": ipca[de], "inflacao_fim": ipca[ate],
                      "inflacao_1_ano": ipca.get(mes_mais(ate, 12)), "inflacao_2_anos": ipca.get(mes_mais(ate, 24))})
    completas = [a for a in lista if a["inflacao_1_ano"] is not None]
    return {"lista": lista,
            "subiu_durante": sum(a["inflacao_fim"] > a["inflacao_inicio"] for a in lista),
            "menor_1_ano": sum(a["inflacao_1_ano"] < a["inflacao_fim"] for a in completas),
            "com_1_ano": len(completas)}


JANELA = 24          # meses entre o juro e a inflação que se compara
DESDE = "2005-01"    # antes disso a expectativa do Focus é curta e 2003-04 é a saída da crise do dólar
PRECOS = {"geral": "ipca", "comercializaveis": "comercializaveis", "livres": "livres", "servicos": "servicos"}


def _meses_janela(s: dict[str, Serie], fim: str) -> list[str]:
    selic, esperada, ativ = s["selic"], s["inflacao_esperada"], s["atividade"]
    return [m for m in sorted(selic) if DESDE <= m and mes_mais(m, JANELA) <= fim and m in esperada
            and mes_mais(m, -12) in ativ and m in ativ]


def grupos_juro_real(s: dict[str, Serie], fim: str) -> dict:
    """Os meses de 2005 em diante em três grupos do mesmo tamanho, pelo juro acima da inflação esperada; em cada
    um, a inflação no mês, a de dois anos depois e o que o dólar fez nesses dois anos."""
    meses = _meses_janela(s, fim)
    real = np.array([s["selic"][m] - s["inflacao_esperada"][m] for m in meses])
    cortes = np.quantile(real, [1 / 3, 2 / 3])
    grupos = []
    for nome, de, ate in (("perto", -np.inf, cortes[0]), ("meio", cortes[0], cortes[1]), ("acima", cortes[1], np.inf)):
        sel = [m for m, r in zip(meses, real) if de <= r < ate]
        grupos.append({"grupo": nome, "meses": len(sel),
                       "juro_real": _r(np.mean([s["selic"][m] - s["inflacao_esperada"][m] for m in sel])),
                       "inflacao_mes": _r(np.mean([s["ipca12"][m] for m in sel])),
                       "inflacao_2_anos": _r(np.mean([s["ipca12"][mes_mais(m, JANELA)] for m in sel])),
                       "dolar_2_anos": _r(np.mean([variacao(s["dolar"], m, mes_mais(m, JANELA)) for m in sel]))})
    return {"de": meses[0], "ate": meses[-1], "cortes": [_r(c) for c in cortes], "grupos": grupos}


def descontando_dolar(s: dict[str, Serie], fim: str) -> list[dict]:
    """Para cada ponto a mais de juro acima da inflação esperada, quanto muda a inflação de 12 meses dois anos
    depois. Controles: a inflação do mesmo tipo de preço no mês, a atividade nos 12 meses antes e o dólar e as
    commodities em reais nos 12 meses antes. A segunda conta põe também o dólar e as commodities dos dois anos."""
    meses = _meses_janela(s, fim)
    dolar, comm, ativ = s["dolar"], s["commodities"], s["atividade"]
    real = np.array([s["selic"][m] - s["inflacao_esperada"][m] for m in meses])
    antes = [np.array([variacao(ativ, mes_mais(m, -12), m) for m in meses]),
             np.array([variacao(dolar, mes_mais(m, -12), m) for m in meses]),
             np.array([variacao(comm, mes_mais(m, -12), m) for m in meses])]
    durante = [np.array([variacao(dolar, m, mes_mais(m, JANELA)) for m in meses]),
               np.array([variacao(comm, m, mes_mais(m, JANELA)) for m in meses])]
    saida = []
    for nome, serie in PRECOS.items():
        p12 = em_12_meses(s[serie])
        y = np.array([p12[mes_mais(m, JANELA)] for m in meses])
        partida = np.array([p12[m] for m in meses])
        b1, e1 = mqo([real, partida] + antes, y, JANELA)
        b2, e2 = mqo([real, partida] + antes + durante, y, JANELA)
        saida.append({"preco": nome, "sem_dolar": _r(b1[1], 2), "margem_sem": _r(1.96 * e1[1], 2),
                      "com_dolar": _r(b2[1], 2), "margem_com": _r(1.96 * e2[1], 2),
                      # o dólar dos dois anos na segunda conta: por 10% de alta, em pontos de inflação
                      "dolar_10pct": _r(b2[-2] * 10, 2), "margem_dolar_10pct": _r(1.96 * e2[-2] * 10, 2)})
    return saida


ALTA_DOLAR = 20.0   # alta do dólar em 12 meses que conta como grande
SEPARA = 6          # meses entre duas altas para contar como episódios diferentes


def altas_do_dolar(s: dict[str, Serie]) -> dict:
    """Cada vez que o dólar subiu ALTA_DOLAR% ou mais em 12 meses: a inflação de 12 meses dos comercializáveis e a
    dos serviços no primeiro mês e seis meses depois."""
    dolar = s["dolar"]
    com, serv = em_12_meses(s["comercializaveis"]), em_12_meses(s["servicos"])
    episodios: list[list[str]] = []
    for m in sorted(dolar):
        if mes_mais(m, -12) in dolar and variacao(dolar, mes_mais(m, -12), m) >= ALTA_DOLAR:
            if episodios and m <= mes_mais(episodios[-1][1], SEPARA):
                episodios[-1][1] = m
            else:
                episodios.append([m, m])
    lista = []
    for de, ate in episodios:
        if de in com and mes_mais(de, 6) in com:
            lista.append({"de": de, "ate": ate, "comercializaveis": _r(com[mes_mais(de, 6)] - com[de]),
                          "servicos": _r(serv[mes_mais(de, 6)] - serv[de])})
    return {"limite_pct": ALTA_DOLAR, "lista": lista, "total": len(lista),
            "comercializaveis_aceleraram": sum(e["comercializaveis"] > 0 for e in lista),
            "servicos_media": _r(np.mean([e["servicos"] for e in lista]))}


def quanto_explica(s: dict[str, Serie], de: str) -> dict:
    """De cada 100 do sobe e desce da inflação de 12 meses, quanto acompanha: o dólar e as commodities em reais
    (a variação em 12 meses, seis meses antes), só o dólar, e o juro acima da inflação esperada de 18 meses antes."""
    ipca, dolar, comm, esperada, selic = em_12_meses(s["ipca"]), s["dolar"], s["commodities"], s["inflacao_esperada"], s["selic"]
    meses = [m for m in sorted(ipca) if m >= de and mes_mais(m, -18) in esperada and mes_mais(m, -18) in comm]
    y = np.array([ipca[m] for m in meses])
    dol = np.array([variacao(dolar, mes_mais(m, -18), mes_mais(m, -6)) for m in meses])
    cm = np.array([variacao(comm, mes_mais(m, -18), mes_mais(m, -6)) for m in meses])
    real = np.array([selic[mes_mais(m, -18)] - esperada[mes_mais(m, -18)] for m in meses])
    return {"de": meses[0], "ate": meses[-1], "dolar_e_mundo": round(r2([dol, cm], y) * 100),
            "so_dolar": round(r2([dol], y) * 100), "juro": round(r2([real], y) * 100)}


# Teste das surpresas do Copom.
SURPRESA = 0.1   # diferença entre a decisão e a mediana do Focus que conta como surpresa (elas vêm de 0,25 em 0,25)
HORIZONTES = (12, 24, 36)
DEFASAGENS_Y = 12
DEFASAGENS_SELIC = 6
RESPOSTAS = {"geral": "ipca", "livres": "livres", "servicos": "servicos", "atividade": "atividade", "dolar": "dolar"}
MEDIDAS = {"focus": ("2006-01", None), "swap30": ("2003-01", "2019-09"), "swap360": ("2003-01", "2019-09")}


def _no_dia_seguinte(serie: dict[str, float], dia: str) -> float | None:
    """Variação do dia da reunião (o Copom anuncia depois do fechamento) para o dia útil seguinte."""
    antes = [d for d in serie if d <= dia]
    depois = [d for d in serie if d > dia]
    if not antes or not depois:
        return None
    return serie[min(depois)] - serie[max(antes)], serie[max(antes)], serie[min(depois)]


def surpresas(insumos: dict) -> dict:
    """Cada reunião ordinária desde 2006: a decisão menos a Selic que o Focus esperava."""
    lista = []
    for r in insumos["copom"]:
        f = insumos["focus_reuniao"].get(str(r["numero"]))
        if f and r["meta"] is not None:
            lista.append({"dia": r["dia"], "decisao": r["meta"], "esperado": f["mediana"],
                          "surpresa": round(r["meta"] - f["mediana"], 2)})
    s = np.array([x["surpresa"] for x in lista])
    fora = np.abs(s) >= SURPRESA
    return {"reunioes": len(lista), "desde": lista[0]["dia"][:4], "como_esperado_pct": _r((~fora).mean() * 100, 1),
            "surpresas": int(fora.sum()), "para_cima": int((s >= SURPRESA).sum()), "para_baixo": int((s <= -SURPRESA).sum()),
            "tamanhos": sorted({float(round(abs(x) * 4) / 4) for x in s[fora]}),
            # surpresas para cima nos anos da crise mundial (2008) e do começo da recessão (2014)
            "para_cima_em_2008_e_2014": sum(x["surpresa"] >= SURPRESA and x["dia"][:4] in ("2008", "2014") for x in lista),
            "lista": lista}


def medidas_mensais(insumos: dict, lista: list[dict]) -> dict[str, Serie]:
    """As três medidas de surpresa, somadas por mês: a do Focus e o pulo do swap de 30 e de 360 dias."""
    saida = {k: defaultdict(float) for k in MEDIDAS}
    for x in lista:
        saida["focus"][x["dia"][:7]] += x["surpresa"]
    for r in insumos["copom"]:
        if r["dia"] > "2019-09-20":
            continue
        for k in ("swap30", "swap360"):
            v = _no_dia_seguinte(insumos["diarias"][k], r["dia"])
            if v is not None:
                saida[k][r["dia"][:7]] += v[0]
    return {k: dict(v) for k, v in saida.items()}


def resposta(s: dict[str, Serie], choque: Serie, de: str, ate: str, nome: str, h: int) -> tuple[float, float]:
    """Projeção local: o quanto a variável (em log, ×100) andou de um mês antes da surpresa até h meses depois,
    para cada ponto de surpresa. Controles: 12 variações mensais anteriores da própria variável, 6 mudanças
    anteriores da Selic, e a inflação, o dólar e a atividade dos 12 meses antes."""
    serie = s[RESPOSTAS[nome]]
    nivel = indice(serie) if nome in ("geral", "livres", "servicos") else serie
    y = {m: math.log(v) * 100 for m, v in nivel.items()}
    selic, ipca, dolar, ativ = s["selic"], s["ipca12"], s["dolar"], s["atividade"]
    fim = min(max(y), max(ipca))
    meses = [m for m in sorted(y) if de <= m <= ate and mes_mais(m, h) <= fim and mes_mais(m, -DEFASAGENS_Y - 1) in y
             and mes_mais(m, -DEFASAGENS_SELIC - 1) in selic and mes_mais(m, -13) in dolar and mes_mais(m, -13) in ativ]
    x = np.array([choque.get(m, 0.0) for m in meses])
    alvo = np.array([y[mes_mais(m, h)] - y[mes_mais(m, -1)] for m in meses])
    ctrl = [np.array([y[mes_mais(m, -k)] - y[mes_mais(m, -k - 1)] for m in meses]) for k in range(1, DEFASAGENS_Y + 1)]
    ctrl += [np.array([selic[mes_mais(m, -k)] - selic[mes_mais(m, -k - 1)] for m in meses]) for k in range(1, DEFASAGENS_SELIC + 1)]
    ctrl += [np.array([ipca[mes_mais(m, -1)] for m in meses]),
             np.array([variacao(dolar, mes_mais(m, -13), mes_mais(m, -1)) for m in meses]),
             np.array([variacao(ativ, mes_mais(m, -13), mes_mais(m, -1)) for m in meses])]
    b, e = mqo([x] + ctrl, alvo, h)
    return float(b[1]), float(1.96 * e[1])


def teste_surpresas(s: dict[str, Serie], medidas: dict[str, Serie], fim: str) -> dict:
    efeitos: dict = {}
    for medida, (de, ate) in MEDIDAS.items():
        efeitos[medida] = {}
        for nome in RESPOSTAS:
            efeitos[medida][nome] = {}
            for h in HORIZONTES:
                b, margem = resposta(s, medidas[medida], de, ate or fim, nome, h)
                # por surpresa de 0,25 ponto, o tamanho de quase todas
                efeitos[medida][nome][str(h)] = {"efeito": _r(b / 4, 2), "margem": _r(margem / 4, 2),
                                                 "passa": abs(b) > margem}
    resumo = {}
    for nome, h in (("geral", 36), ("livres", 36), ("servicos", 36), ("atividade", 24), ("dolar", 24)):
        v = [efeitos[m][nome][str(h)] for m in MEDIDAS]
        resumo[nome] = {"meses": h, "passam": sum(x["passa"] for x in v), "medidas": len(v),
                        "menor": min(x["efeito"] for x in v), "maior": max(x["efeito"] for x in v),
                        "todas_negativas": all(x["efeito"] < 0 for x in v)}
    return {"por_surpresa_de": 0.25, "efeitos": efeitos, "resumo": resumo}


def dolar_no_dia(insumos: dict, lista: list[dict]) -> dict:
    """O dólar do dia da reunião para o dia útil seguinte, conforme a surpresa do Focus."""
    dolar = insumos["diarias"]["dolar"]
    x, y = [], []
    for r in lista:
        v = _no_dia_seguinte(dolar, r["dia"])
        if v is not None:
            x.append(r["surpresa"])
            y.append((v[2] / v[1] - 1) * 100)
    x, y = np.array(x), np.array(y)
    cima, baixo, nada = x >= SURPRESA, x <= -SURPRESA, np.abs(x) < SURPRESA
    b, e = mqo([x], y, 0)
    return {"reunioes": len(x), "depois_de_surpresa_para_cima": _r(y[cima].mean(), 2),
            "caiu_depois_de_surpresa_para_cima_pct": _r((y[cima] < 0).mean() * 100),
            "depois_de_surpresa_para_baixo": _r(y[baixo].mean(), 2),
            "sem_surpresa_variacao_tipica": _r(np.abs(y[nada]).mean(), 2),
            "por_ponto_de_surpresa": _r(b[1], 2), "margem": _r(1.96 * e[1], 2)}


def custo(s: dict[str, Serie]) -> list[dict]:
    """Juros pagos pelo setor público em cada ano (12 meses até dezembro, % do PIB) e a Selic média do ano."""
    saida = []
    for ano in range(2015, 2100):
        meses = [f"{ano}-{k:02d}" for k in range(1, 13)]
        if not all(m in s["selic"] for m in meses) or f"{ano}-12" not in s["juros_setor_publico"]:
            break
        saida.append({"ano": ano, "juros_pib": s["juros_setor_publico"][f"{ano}-12"],
                      "selic_media": _r(sum(s["selic"][m] for m in meses) / 12)})
    return saida


NAO_PAIS = {"XM"}   # zona do euro


def comparar_paises(p: dict) -> dict:
    """Juro acima da inflação (taxa básica média do ano menos a inflação do ano), de PAISES_DE a PAISES_ATE, nos
    países com todos os anos."""
    anos = [str(a) for a in range(PAISES_DE, PAISES_ATE + 1)]
    lista = []
    for pais, taxa in p["taxa_basica"].items():
        inf = p["inflacao"].get(pais, {})
        if pais in NAO_PAIS or not all(a in taxa and a in inf for a in anos):
            continue
        lista.append({"pais": pais, "juro_real": _r(np.mean([taxa[a] - inf[a] for a in anos])),
                      "inflacao": _r(np.mean([inf[a] for a in anos]))})
    lista.sort(key=lambda x: x["juro_real"])
    por_inflacao = sorted(lista, key=lambda x: -x["inflacao"])
    return {"de": PAISES_DE, "ate": PAISES_ATE, "paises": len(lista),
            "juro_mais_baixo": [x["pais"] for x in lista[:2]], "inflacao_mais_alta": [x["pais"] for x in por_inflacao[:2]],
            "brasil_posicao_juro_mais_alto": len(lista) - next(i for i, x in enumerate(lista) if x["pais"] == "BR"),
            "lista": lista}


def analisar(insumos: dict, hoje: date) -> dict:
    s = {k: ate_mes_fechado(v, hoje) for k, v in insumos["mensais"].items()}
    fim = max(s["ipca12"])
    sur = surpresas(insumos)
    ipca_desde = {m: v for m, v in s["ipca12"].items() if m >= DESDE}
    return {
        "dados_ate": fim,
        "insumos_baixados_em": insumos["baixado_em"],
        "credito": credito(s),
        "altas": altas(s),
        "grupos_juro_real": grupos_juro_real(s, fim),
        "descontando_dolar": descontando_dolar(s, fim),
        "altas_do_dolar": altas_do_dolar(s),
        "quanto_explica": {"tudo": quanto_explica(s, "2003-01"), "sem_2003_2004": quanto_explica(s, DESDE)},
        "surpresas": {k: v for k, v in sur.items() if k != "lista"},
        "teste_surpresas": teste_surpresas(s, medidas_mensais(insumos, sur["lista"]), fim),
        "dolar_no_dia": dolar_no_dia(insumos, sur["lista"]),
        "custo": custo(s),
        "inflacao_desde_2005": {"menor": min(ipca_desde.values()), "maior": max(ipca_desde.values())},
        "paises": comparar_paises(insumos["paises"]) if insumos.get("paises") else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sem-baixar", action="store_true", help="usa os insumos guardados em analises/juro-inflacao")
    a = ap.parse_args()
    PASTA.mkdir(parents=True, exist_ok=True)
    COPIA.mkdir(parents=True, exist_ok=True)
    if a.sem_baixar:
        insumos = json.loads((COPIA / INSUMOS).read_text())
    else:
        insumos = baixar()
        if "paises" not in insumos and (COPIA / INSUMOS).exists():
            insumos["paises"] = json.loads((COPIA / INSUMOS).read_text()).get("paises")
    hoje = date.fromisoformat(insumos["baixado_em"])
    resultados = analisar(insumos, hoje)
    for pasta in (PASTA, COPIA):
        (pasta / INSUMOS).write_text(json.dumps(insumos, ensure_ascii=False, separators=(",", ":")) + "\n")
        (pasta / RESULTADOS).write_text(json.dumps(resultados, ensure_ascii=False, indent=1) + "\n")
    print(f"resultados em {(COPIA / RESULTADOS).relative_to(c.RAIZ)}")
