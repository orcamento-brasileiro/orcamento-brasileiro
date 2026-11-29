"""Rodovias federais: o traçado de cada BR dentro de cada estado, para o mapa das obras.

Boa parte das obras do TCU não tem cidade: o cadastro registra só o estado. São sobretudo rodovias do
DNIT, e o nome diz qual ("…na Rodovia BR-364/AC…"). Num mapa por cidade elas somem — R$ 56 bi em 1.007
obras. Com o traçado da rodovia, cada uma vira um traço no estado, que é o que a obra de fato cobre: a
maioria é manutenção da BR inteira naquele estado (o PATO do DNIT), sem quilometragem.

Fonte: IBGE, Base Cartográfica Contínua do Brasil ao Milionésimo (BCIM, versão 2016), camada
`tra_trecho_rodoviario_l`, com a jurisdição federal e a sigla da BR; os estados saem da camada
`lim_unidade_federacao_a` do mesmo arquivo, então o recorte por estado é da mesma base. É 1:1.000.000:
serve para desenhar o país, não para apontar um quilômetro. A quilometragem exata está no SNV do DNIT,
que só sai em shapefile pelo VGeo — quando entrar, dá para recortar os trechos que trazem "do km X ao
km Y" (336 das 1.007).

Saída: site/public/data/mapa/rodovias.json, um GeoJSON com uma feição por BR × estado
({"br": "BR-364", "uf": "AC"}), lido por /obras/mapa/, com cópia em pipeline/referencia/.

A carga é à mão (são 355 MB do IBGE para 600 KB de saída, e o traçado das BRs não muda de um mês para o
outro): `uv run rodovias` aqui, de vez em quando. Na publicação roda `--sem-baixar`, que só põe a cópia
de referência no site.

Uso: uv run rodovias [--sem-baixar] [--forcar]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
from pathlib import Path

import duckdb

from .cidades import RAIZ
from .fontes import CONTEXTO_TLS, USER_AGENT

URL = ("https://geoftp.ibge.gov.br/cartas_e_mapas/bases_cartograficas_continuas/bcim/versao2016/"
       "geopackage/bcim_2016_21_11_2018.gpkg")
FONTE = "IBGE, Base Cartográfica Contínua do Brasil ao Milionésimo (BCIM), versão 2016"
PASTA = RAIZ / "data" / "raw" / "ibge-bcim"
ARQUIVO = PASTA / "bcim.gpkg"
SAIDA = RAIZ / "site" / "public" / "data" / "mapa" / "rodovias.json"
REFERENCIA = RAIZ / "pipeline" / "referencia" / "rodovias.json"
CAMADA_ROD = "tra_trecho_rodoviario_l"
CAMADA_UF = "lim_unidade_federacao_a"
# 0,005° ≈ 550 m: abaixo de um pixel no Brasil inteiro e ainda honesto ao aproximar.
TOLERANCIA = 0.005
# 4 casas ≈ 11 m. Mais do que isso só engorda o arquivo.
CASAS = 4


def baixar(forcar: bool = False) -> Path:
    if ARQUIVO.exists() and not forcar:
        return ARQUIVO
    PASTA.mkdir(parents=True, exist_ok=True)
    print(f"baixando a base do IBGE ({URL.rsplit('/', 1)[-1]}, ~355 MB)…", flush=True)
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    tmp = ARQUIVO.with_suffix(".tmp")
    with urllib.request.urlopen(req, context=CONTEXTO_TLS, timeout=1800) as r, tmp.open("wb") as saida:
        while bloco := r.read(1 << 20):
            saida.write(bloco)
    tmp.replace(ARQUIVO)
    return ARQUIVO


def _arredondar(g: dict) -> dict:
    """Corta as casas decimais das coordenadas, recursivamente."""
    def coords(c):
        if isinstance(c[0], (int, float)):
            return [round(c[0], CASAS), round(c[1], CASAS)]
        return [coords(x) for x in c]
    g["coordinates"] = coords(g["coordinates"])
    return g


def montar(arq: Path = ARQUIVO) -> dict:
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    con.execute(f"create table ufs as select sigla, geom from st_read('{arq}', layer='{CAMADA_UF}')")
    con.execute(f"""create table tr as select codtrechorodov as br, geom from st_read('{arq}', layer='{CAMADA_ROD}')
                    where jurisdicao = 'Federal' and codtrechorodov like 'BR-%'""")
    # O trecho é cortado pelo estado: a obra é da BR naquele estado, não da BR inteira.
    # st_collectionextract(…, 2) fica só com as linhas (um cruzamento pode devolver pontos junto).
    linhas = con.execute(f"""
        select t.br, u.sigla,
               st_asgeojson(st_simplify(st_union_agg(st_collectionextract(st_intersection(t.geom, u.geom), 2)),
                                        {TOLERANCIA}))
        from tr t join ufs u on st_intersects(t.geom, u.geom)
        group by 1, 2
        order by 1, 2
    """).fetchall()
    feicoes = []
    for br, uf, g in linhas:
        if not g:
            continue
        geo = json.loads(g)
        if not geo.get("coordinates"):
            continue
        feicoes.append({"type": "Feature", "properties": {"br": br, "uf": uf}, "geometry": _arredondar(geo)})
    # O contorno do país, para a máscara que cobre o que não é Brasil no mapa. Um furo por estado não serve: os
    # estados encostam uns nos outros, o polígono fica inválido e o mapa erra o preenchimento em alguns blocos.
    # Fica só a borda de fora de cada pedaço (continente e ilhas); lagoas e furos internos saem.
    g = json.loads(con.execute(f"select st_asgeojson(st_simplify(st_union_agg(geom), {TOLERANCIA})) from ufs").fetchone()[0])
    pedacos = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    brasil = _arredondar({"type": "MultiPolygon", "coordinates": [[p[0]] for p in pedacos if len(p[0]) >= 4]})
    # "brasil" vai junto no mesmo arquivo: é da mesma base e só o mapa das obras lê.
    return {"type": "FeatureCollection", "fonte": FONTE, "url": URL, "brasil": brasil, "features": feicoes}


def gravar(doc: dict, arq: Path = SAIDA) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_name(arq.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(arq)


def main() -> None:
    p = argparse.ArgumentParser(prog="rodovias", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true",
                   help="não lê a base do IBGE: copia a cópia de referência para o site")
    p.add_argument("--forcar", action="store_true", help="baixa a base do IBGE de novo")
    args = p.parse_args()
    if args.sem_baixar:
        if not REFERENCIA.exists():
            sys.exit(f"sem cópia de referência em {REFERENCIA}")
        SAIDA.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REFERENCIA, SAIDA)
        print(f"copiado {REFERENCIA.relative_to(RAIZ)} → {SAIDA.relative_to(RAIZ)}")
        return
    arq = baixar(args.forcar)
    doc = montar(arq)
    gravar(doc)
    gravar(doc, REFERENCIA)
    brs = {f["properties"]["br"] for f in doc["features"]}
    print(f"rodovias: {len(doc['features'])} trechos de {len(brs)} BRs em "
          f"{SAIDA.relative_to(RAIZ)} ({SAIDA.stat().st_size / 1e3:.0f} KB) e na cópia de referência")


if __name__ == "__main__":
    main()
