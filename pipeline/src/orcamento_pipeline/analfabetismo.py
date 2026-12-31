"""Quantas pessoas de 15 anos ou mais não sabem ler e escrever, em cada cidade, em cada estado e no Brasil (IBGE).

    uv run analfabetismo            # a PNAD de novo; o Censo vem da cópia versionada
    uv run analfabetismo --censo    # baixa também os dois Censos (não mudam: só para refazer a cópia)

Duas pesquisas, que não se misturam numa conta só:
- Censo 2010 e 2022: a única com cidade. Conta todo mundo, por idade. É a que serve para comparar cidades.
  2022 vem da tabela 9542. 2010 vem da 1379, que é de 5 anos ou mais: aqui somam-se só as idades de 15 em diante.
- PNAD Contínua, tabelas 7111 e 7113: todo ano desde 2016 (sem 2020 e 2021, por causa da pandemia), só por estado e
  Brasil. É a que serve para a evolução no tempo.
Em 2022, o ano das duas, o Censo dá 7,0% no Brasil e a PNAD dá 5,6%: pôr uma do lado da outra inventaria uma queda.

Cuidados:
- A PNAD é uma amostra. Nos estados com pouca gente analfabeta, a diferença de um ano para o outro pode ser só o
  sorteio; por isso vem junto o coeficiente de variação que o IBGE publica (cv, em %).
- A taxa junta quem está na escola hoje e quem deixou de estudar há décadas. Não é nota da prefeitura atual; as faixas
  de idade do Censo separam uma coisa da outra.
- Cinco cidades foram instaladas em 2013 e não têm Censo 2010.

Saída em site/public/data/indicadores/analfabetismo.json, com cópia versionada em
pipeline/referencia/analfabetismo.json (usada se a API falhar):
    {"censo": {"fonte": …, "faixas": ["15 a 24 anos", …],
               "br": {"2010": [pessoas, analfabetas, pessoas, analfabetas, …], "2022": […]},   # um par por faixa
               "uf": {código: {…}}, "mun": {ibge: {…}}},
     "pnad": {"fonte": …, "anos": [2016, …],
              "br": {"taxa": [%…], "mil": [mil pessoas analfabetas…], "cv": [%…]}, "uf": {código: {…}}}}
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request

from . import cidades as c
from .fontes import CONTEXTO_TLS, USER_AGENT

API = "https://servicodados.ibge.gov.br/api/v3/agregados/{tabela}/periodos/{anos}/variaveis/{var}?localidades={nivel}[all]&classificacao={cls}"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "analfabetismo.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "analfabetismo.json"
FONTE_CENSO = "IBGE, Censos Demográficos 2010 (tabela 1379) e 2022 (tabela 9542), pessoas de 15 anos ou mais"
FONTE_PNAD = "IBGE, PNAD Contínua anual (tabelas 7111 e 7113), pessoas de 15 anos ou mais"
NIVEIS = {"br": "N1", "uf": "N3", "mun": "N6"}
MINIMO = {"br": 1, "uf": 27, "mun": 5_565}   # uma resposta com menos lugares veio pela metade
FAIXAS = ("15 a 24 anos", "25 a 44 anos", "45 a 64 anos", "65 anos ou mais")
TOTAL, ALFABETIZADAS = "93024", "1023"   # as analfabetas saem da diferença
# ano → (tabela, variável, o "total" das outras classificações, as categorias de idade de cada faixa)
CENSOS = {
    "2010": (1379, 138, "86[0]|1[0]", (
        (93086, 93087), (93088, 93089, 93090, 93091), (93092, 93093, 93094, 93095),
        (93096, 93097, 93098, 93099, 93100, 6653))),
    "2022": (9542, 950, "2[6794]|86[95251]", ((93086, 93087), (2999, 9482), (9483, 9484), (3000,))),
}


def consultar(tabela: int, anos: str, var: str, nivel: str, cls: str) -> list[dict]:
    """As variáveis da resposta da API do IBGE."""
    req = urllib.request.Request(API.format(tabela=tabela, anos=anos, var=var, nivel=nivel, cls=cls), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300, context=CONTEXTO_TLS) as resp:
        return json.loads(resp.read())


def contagem(v: str | None) -> int:
    """Um número de pessoas do Censo. O traço do IBGE quer dizer zero; qualquer outro sinal é dado que falta."""
    if v == "-":
        return 0
    if v is None or not v.isdigit():
        raise ValueError(f"valor inesperado no Censo: {v!r}")
    return int(v)


def somar_faixa(resposta: list[dict], ano: str) -> dict[str, list[int]]:
    """{lugar: [pessoas, analfabetas]} de uma faixa, somando as idades que vieram na resposta."""
    lugares: dict[str, list[int]] = {}
    for r in resposta[0]["resultados"]:
        alfabetizacao = next(iter(next(x for x in r["classificacoes"] if x["id"] == "59")["categoria"]))
        for s in r["series"]:
            if s["serie"][ano] in ("...", ".."):   # a cidade não existia naquele Censo
                continue
            par = lugares.setdefault(s["localidade"]["id"], [0, 0])
            n = contagem(s["serie"][ano])
            if alfabetizacao == TOTAL:
                par[0] += n
                par[1] += n
            else:
                par[1] -= n
    return lugares


def baixar_censo() -> dict:
    saida: dict = {"fonte": FONTE_CENSO, "faixas": list(FAIXAS)}
    for chave, nivel in NIVEIS.items():
        lugares: dict[str, dict[str, list[int]]] = {}
        for ano, (tabela, var, fixas, faixas) in CENSOS.items():
            # uma consulta por faixa: a API recusa respostas com mais de 100 mil valores
            partes = [somar_faixa(consultar(tabela, ano, str(var), nivel,
                                            f"59[{TOTAL},{ALFABETIZADAS}]|{fixas}|287[{','.join(map(str, f))}]"), ano) for f in faixas]
            if len(partes[0]) < MINIMO[chave] or any(p.keys() != partes[0].keys() for p in partes):
                raise ValueError(f"Censo {ano}, {nivel}: a resposta veio incompleta")
            for k in partes[0]:
                lugares.setdefault(k, {})[ano] = [n for p in partes for n in p[k]]
        saida[chave] = lugares["1"] if chave == "br" else dict(sorted(lugares.items()))
    return saida


def baixar_pnad() -> dict:
    def numero(v: str | None) -> float | None:
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    saida: dict = {"fonte": FONTE_PNAD}
    for chave in ("br", "uf"):
        series: dict[str, dict[str, dict[str, float | None]]] = {}
        for tabela, variaveis in ((7113, {"10267": "taxa", "10268": "cv"}), (7111, {"10265": "mil"})):
            for v in consultar(tabela, "all", "|".join(variaveis), NIVEIS[chave], "2[6794]|58[2795]"):
                for s in v["resultados"][0]["series"]:
                    series.setdefault(s["localidade"]["id"], {})[variaveis[v["id"]]] = {a: numero(x) for a, x in s["serie"].items()}
        if len(series) < MINIMO[chave]:
            raise ValueError(f"PNAD, {chave}: a resposta veio incompleta")
        anos = sorted(next(iter(series.values()))["taxa"])
        saida["anos"] = [int(a) for a in anos]
        lugares = {k: {m: [s[m].get(a) for a in anos] for m in ("taxa", "mil", "cv")} for k, s in sorted(series.items())}
        saida[chave] = lugares["1"] if chave == "br" else lugares
    return saida


def taxa(linha: list[int], faixas: slice = slice(None)) -> float:
    """A parte analfabeta de uma linha do Censo, em todas as faixas ou só em algumas."""
    return sum(linha[1::2][faixas]) / sum(linha[0::2][faixas])


def main() -> None:
    ap = argparse.ArgumentParser(description="Analfabetismo por cidade, estado e Brasil (IBGE)")
    ap.add_argument("--censo", action="store_true", help="baixa também os Censos, em vez de usar a cópia versionada")
    args = ap.parse_args()

    copia = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else {}
    saida = {}
    for parte, baixar in (("censo", baixar_censo), ("pnad", baixar_pnad)):
        if parte == "censo" and parte in copia and not args.censo:
            saida[parte] = copia[parte]
            continue
        try:
            saida[parte] = baixar()
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as erro:
            if parte not in copia:
                raise
            print(f"  aviso: {parte} indisponível no IBGE ({erro}); usando a cópia versionada", flush=True)
            saida[parte] = copia[parte]

    censo, pnad = saida["censo"], saida["pnad"]
    print(f"Censo: {len(censo['mun'])} cidades; Brasil: {taxa(censo['br']['2010']):.1%} em 2010, {taxa(censo['br']['2022']):.1%} em 2022")
    print(f"PNAD: {len(pnad['uf'])} estados; Brasil: {pnad['br']['taxa'][0]}% em {pnad['anos'][0]}, {pnad['br']['taxa'][-1]}% em {pnad['anos'][-1]}")
    texto = json.dumps(saida, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e3:.0f} KB) e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
