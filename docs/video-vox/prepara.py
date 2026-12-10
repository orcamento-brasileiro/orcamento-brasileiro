#!/usr/bin/env python3
"""Prepara o vídeo "Sua Cidade" de São Paulo inteiro (frases a–h) para a cena no estilo Vox.

Lê (só leitura) a pasta do vídeo atual, fora do git:
    docs/divulgacao/videos/cidade/_saida/narracao-sao-paulo.wav  (voz Schedar, a mesma do vídeo publicado)
    docs/divulgacao/videos/cidade/_saida/tempos-sao-paulo.json    (tempos por palavra que o produzir.sh gera)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/geo.js    (contornos dos estados e dos municípios de SP)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/dados.json
e do site: site/public/data/cidades/municipios.json e mapa/municipios.geojson (as cidades da mesma faixa).

Escreve:
    saida/audio/narracao.wav      a narração inteira, com folga no fim para o cartão final
    cena/assets/tempos.js         palavras com tempo
    cena/assets/parecidas.js      as cidades da mesma faixa de população, com um ponto de cada
    cena/assets/geo.js, dados.js, three.min.js

    python3 docs/video-vox/prepara.py
"""
import json
import shutil
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = Path.home() / "Projects/orcamento-br"
CID = RAIZ / "docs/divulgacao/videos/cidade"
SAIDA_ATUAL = CID / "_saida"
PASTA_SP = CID / "_cidades/sp-sao-paulo"
SITE = RAIZ / "site/public/data"
ASSETS = AQUI / "cena/assets"
DURACAO = 79.8  # como o vídeo publicado: a fala acaba em 78,2 s e o cartão final fica mais um pouco


def centro(geom):
    """Centroide de área do maior anel (basta para pôr um ponto no mapa)."""
    aneis = [geom["coordinates"][0]] if geom["type"] == "Polygon" else [p[0] for p in geom["coordinates"]]
    r = max(aneis, key=len)
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
        k = x0 * y1 - x1 * y0
        a += k; cx += (x0 + x1) * k; cy += (y0 + y1) * k
    return [round(cx / (3 * a), 4), round(cy / (3 * a), 4)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    (AQUI / "saida/audio").mkdir(parents=True, exist_ok=True)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(SAIDA_ATUAL / "narracao-sao-paulo.wav"),
                    "-af", f"apad=whole_dur={DURACAO}", "-ar", "48000", str(AQUI / "saida/audio/narracao.wav")], check=True)

    tempos = json.load(open(SAIDA_ATUAL / "tempos-sao-paulo.json"))
    palavras = [{"f": f["id"], "w": p["w"], "t0": p["t0"], "t1": p["t1"]} for f in tempos["frases"] for p in f["palavras"]]
    frases = [{"id": f["id"], "t0": f["t0"], "t1": f["t1"], "legenda": f["legenda"]} for f in tempos["frases"]]
    (ASSETS / "tempos.js").write_text("window.TEMPOS = " + json.dumps(palavras, ensure_ascii=False) + ";\n"
                                      + "window.FRASES = " + json.dumps(frases, ensure_ascii=False) + ";\n"
                                      + f"window.DURACAO = {DURACAO};\n")

    dados = json.load(open(PASTA_SP / "dados.json"))
    mun = json.load(open(SITE / "cidades/municipios.json"))["cidades"]
    faixa = next(c for c in mun if c["ibge"] == dados["ibge"] or str(c["ibge"]) == str(dados["ibge"]))["faixa"]
    grupo = {str(c["ibge"]): c for c in mun if c.get("faixa") == faixa}
    geo = json.load(open(SITE / "mapa/municipios.geojson"))
    pontos = []
    for f in geo["features"]:
        i = str(f["properties"]["id"])
        if i == "5300108":  # no municipios.json o Distrito Federal é "53"
            i = "53"
        if i in grupo:
            pontos.append({"ibge": i, "nome": grupo[i]["nome"].split(" (")[0], "uf": grupo[i]["uf"], "ll": centro(f["geometry"])})
    (ASSETS / "parecidas.js").write_text("window.PARECIDAS = " + json.dumps(pontos, ensure_ascii=False) + ";\n")

    shutil.copy(PASTA_SP / "geo.js", ASSETS / "geo.js")
    (ASSETS / "dados.js").write_text("window.DADOS = " + json.dumps(dados, ensure_ascii=False) + ";\n")
    shutil.copy(AQUI / "skill/node_modules/three/build/three.min.js", ASSETS / "three.min.js")

    # conferência dos números que vão para a tela
    por = {a["nome"]: a["por_cem"] for a in dados["areas"]}
    cinco = ["Educação", "Saúde", "Aposentadorias dos servidores", "Transporte", "Ruas e praças"]
    print("caixas:", {n: por[n] for n in cinco}, "outras:", 100 - sum(por[n] for n in cinco), "| soma:", sum(por.values()))
    print("faixa", faixa, "cidades no grupo:", len(grupo), "pontos:", len(pontos), "| n_parecidas em dados.json:", dados["n_parecidas"])
    print("palavras:", len(palavras), "| fim da fala:", palavras[-1]["t1"], "| duração:", DURACAO)


if __name__ == "__main__":
    main()
