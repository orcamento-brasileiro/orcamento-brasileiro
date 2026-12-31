"""Meio ambiente por município e ano, como contexto do índice: aparece ao lado, não entra na nota.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_ambiente.py

Grava saida/ambiente.csv, uma linha por cidade e ano (2015 a 2025):

- area_km2: área do município (IBGE, Censo 2022, tabela 4714).
- desmate_ha: vegetação nativa desmatada no ano, em hectares (MapBiomas, Coleção 11, "Desmatamento - perda de
  vegetação nativa"): a primária (que nunca tinha sido desmatada desde 1985) e a secundária (a que tinha crescido
  de novo). desmate_prim_ha é só a primária.
- queimada_ha: área queimada no ano, em hectares, de qualquer cobertura (MapBiomas Fogo, Coleção 11).
- focos: focos de calor do satélite de referência do Inpe no ano (o que o IPS usa). O Inpe diz o nome da cidade, e
  não o código; o nome casa com o do IBGE depois de tirar acentos.

Por que fica fora da nota: desmatamento e fogo dizem mais do território do que da vida de quem mora na cidade (a
cidade amazônica com área enorme e pouca gente desmata mais hectares por morador do que qualquer outra), e a conta
"por área" ou "por morador" muda quem fica na frente. Como contexto, a página da cidade mostra o número sem dar nota.
"""
import csv
import io
import json
import sys
import unicodedata
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent))
from dados import RAIZ_DADOS, SAIDA, baixar_json, municipios   # noqa: E402
from fonte_infraestrutura import UA   # noqa: E402

ANOS = range(2015, 2026)
MAPBIOMAS = RAIZ_DADOS / "mapbiomas" / "colecao11"
SITE_MB = "https://brasil.mapbiomas.org/wp-content/uploads/sites/3/"
DESMATE = (MAPBIOMAS / "MAPBIOMAS-BRAZIL-DEFORESTATION-ANNUAL-MUNICIPALITY-COLLECTION_11.xlsx",
           SITE_MB + "2026/10/MAPBIOMAS-BRAZIL-DEFORESTATION-ANNUAL-MUNICIPALITY-COLLECTION_11.xlsx")
FOGO = (MAPBIOMAS / "MAPBIOMAS-BRAZIL-FIRE-ANNUAL_BURNED_AREA_BY_COVERAGE-COLLECTION_11-MULTIPLE_TERRITORIES.zip",
        SITE_MB + "2026/12/MAPBIOMAS-BRAZIL-FIRE-ANNUAL_BURNED_AREA_BY_COVERAGE-COLLECTION_11-MULTIPLE_TERRITORIES.zip")
FOGO_MUNICIPIOS = "MAPBIOMAS-BRAZIL-FIRE-ANNUAL_BURNED_AREA_BY_COVERAGE-COLLECTION_11-MUNICIPALITIES.xlsm"
FOCOS = RAIZ_DADOS / "inpe" / "focos"
URL_FOCOS = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/anual/Brasil_sat_ref/focos_br_ref_{}.zip"
URL_AREA = ("https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos/2022/variaveis/6318"
            "?localidades=N6[all]")
PRIMARIA, SECUNDARIA = 4, 6   # classes de desmatamento do MapBiomas
# nomes do Inpe que não batem com o do IBGE depois de tirar acentos (nome antigo ou outra grafia) -> código
NOMES_INPE = {
    ("SANTO ANTONIO DO LEVERGER", "MATO GROSSO"): "5107800", ("SAO LUIZ", "RORAIMA"): "1400605",
    ("GOVERNADOR EDISON LOBAO", "MARANHAO"): "2104552", ("FORTALEZA DO TABOCAO", "TOCANTINS"): "1708254",
    ("ACU", "RIO GRANDE DO NORTE"): "2400208", ("ARES", "RIO GRANDE DO NORTE"): "2401206",
    ("AUGUSTO SEVERO", "RIO GRANDE DO NORTE"): "2401305", ("GRACHO CARDOSO", "SERGIPE"): "2802601",
    ("SAO THOME DAS LETRAS", "MINAS GERAIS"): "3165206", ("BARAO DE MONTE ALTO", "MINAS GERAIS"): "3105509",
    ("DONA EUSEBIA", "MINAS GERAIS"): "3122900",
}


def baixar(destino: Path, url: str) -> Path:
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=900) as r:
            destino.write_bytes(r.read())
    return destino


def sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().upper()
    return " ".join(s.replace("'", "").replace("-", " ").split())


def areas() -> dict[str, float]:
    dados = baixar_json(URL_AREA, RAIZ_DADOS / "ibge" / "censo2022-area-4714.json")
    return {s["localidade"]["id"]: float(s["serie"]["2022"]) for s in dados[0]["resultados"][0]["series"]}


def colunas_dos_anos(cabecalho) -> dict[int, int]:
    return {a: cabecalho.index(f"y{a}") for a in ANOS}


def desmatamento() -> tuple[dict, dict]:
    """({ibge: {ano: ha}} de toda a vegetação nativa, o mesmo só da primária)."""
    wb = openpyxl.load_workbook(baixar(*DESMATE), read_only=True)
    linhas = wb["ANNUAL_DEFORESTATION"].iter_rows(values_only=True)
    cab = list(next(linhas))
    i_cod, i_classe, anos = cab.index("GEOCODE"), cab.index("TRANSITION_CLASS_ID"), colunas_dos_anos(cab)
    tudo: dict = defaultdict(lambda: defaultdict(float))
    prim: dict = defaultdict(lambda: defaultdict(float))
    for r in linhas:
        if r[i_cod] is None or r[i_classe] not in (PRIMARIA, SECUNDARIA):
            continue
        cod = str(int(r[i_cod]))
        for a, i in anos.items():
            tudo[cod][a] += r[i] or 0
            if r[i_classe] == PRIMARIA:
                prim[cod][a] += r[i] or 0
    return tudo, prim


def queimadas() -> dict:
    """{ibge: {ano: ha}}, somando todas as coberturas. A cidade que não aparece não teve queimada nenhuma."""
    with zipfile.ZipFile(baixar(*FOGO)) as z:
        wb = openpyxl.load_workbook(io.BytesIO(z.read(FOGO_MUNICIPIOS)), read_only=True)
    linhas = wb["ANNUAL_FIRE_BY_COVERAGE"].iter_rows(values_only=True)
    cab = list(next(linhas))
    i_cod, anos = cab.index("GEOCODE"), colunas_dos_anos(cab)
    out: dict = defaultdict(lambda: defaultdict(float))
    for r in linhas:
        if r[i_cod] is None:
            continue
        for a, i in anos.items():
            out[str(int(r[i_cod]))][a] += r[i] or 0
    return out


def focos() -> tuple[dict, int]:
    """({ibge: {ano: focos}}, focos sem cidade casada)."""
    locais = json.loads((RAIZ_DADOS / "ibge" / "localidades-municipios.json").read_text())
    por_nome = {(sem_acento(m["nome"]), sem_acento(m["regiao-imediata"]["regiao-intermediaria"]["UF"]["nome"])):
                str(m["id"]) for m in locais} | NOMES_INPE
    out: dict = defaultdict(lambda: defaultdict(int))
    sem: dict = defaultdict(int)
    for a in ANOS:
        arq = baixar(FOCOS / f"focos_br_ref_{a}.zip", URL_FOCOS.format(a))
        with zipfile.ZipFile(arq) as z:
            for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8")):
                cod = por_nome.get((sem_acento(r["municipio"]), sem_acento(r["estado"])))
                if cod:
                    out[cod][a] += 1
                else:
                    sem[(r["municipio"], r["estado"])] += 1
    if sem:
        print("focos sem cidade:", sum(sem.values()), sorted(sem.items(), key=lambda x: -x[1])[:10])
    return out, sum(sem.values())


def main() -> None:
    mun, area = municipios(), areas()
    tudo, prim = desmatamento()
    fogo = queimadas()
    fc, _ = focos()
    with (SAIDA / "ambiente.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "area_km2", "desmate_ha", "desmate_prim_ha", "queimada_ha", "focos"])
        for c in sorted(mun):
            for a in ANOS:
                w.writerow([c, a, area.get(c, ""), round(tudo[c][a], 1) if c in tudo else 0,
                            round(prim[c][a], 1) if c in prim else 0, round(fogo[c][a], 1) if c in fogo else 0,
                            fc[c][a] if c in fc else 0])
    faltam = {"área": set(mun) - set(area), "desmatamento": set(mun) - set(tudo), "fogo": set(mun) - set(fogo)}
    print({k: (len(v), sorted(v)[:5]) for k, v in faltam.items()})
    for a in (2015, 2020, 2024, 2025):
        print(f"{a}: desmatamento {sum(t[a] for t in tudo.values()) / 100:,.0f} km² "
              f"(primária {sum(t[a] for t in prim.values()) / 100:,.0f}); "
              f"queimada {sum(t[a] for t in fogo.values()) / 100:,.0f} km²; focos {sum(t[a] for t in fc.values()):,}")


if __name__ == "__main__":
    main()
