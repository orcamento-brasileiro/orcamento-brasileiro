#!/usr/bin/env python3
"""Prepara o trecho a + c do vídeo "Sua Cidade" de São Paulo para a cena no estilo Vox.

Lê (só leitura) a pasta do vídeo atual, fora do git:
    docs/divulgacao/videos/cidade/_saida/narracao-sao-paulo.wav  (voz Schedar, a mesma do vídeo publicado)
    docs/divulgacao/videos/cidade/_saida/tempos-sao-paulo.json    (tempos por palavra que o produzir.sh gera)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/geo.js    (contornos dos estados e dos municípios de SP)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/dados.json

Escreve:
    saida/audio/narracao-ac.wav   frase a, 0,2 s de pausa, frase c
    cena/assets/tempos.js         palavras com o tempo já no trecho novo
    cena/assets/geo.js, dados.js, three.min.js

    python3 docs/video-vox/prepara.py
"""
import json
import shutil
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CID = Path.home() / "Projects/orcamento-br/docs/divulgacao/videos/cidade"
SAIDA_ATUAL = CID / "_saida"
PASTA_SP = CID / "_cidades/sp-sao-paulo"
ASSETS = AQUI / "cena/assets"

# a frase a fica no lugar; a c começa 0,2 s depois do fim do corte da a
A_FIM = 6.20
C_INI, C_FIM = 19.55, 33.55
C_NOVO = A_FIM + 0.20
DESLOC_C = C_NOVO - C_INI  # -13,15 s


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    (AQUI / "saida/audio").mkdir(parents=True, exist_ok=True)

    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(SAIDA_ATUAL / "narracao-sao-paulo.wav"), "-filter_complex",
        f"[0]atrim=0:{A_FIM},asetpts=PTS-STARTPTS,afade=t=out:st={A_FIM - 0.15}:d=0.15[a];"
        f"[0]atrim={C_INI}:{C_FIM},asetpts=PTS-STARTPTS,afade=t=in:d=0.05[c];"
        "anullsrc=r=24000:cl=mono,atrim=0:0.20[s];[a][s][c]concat=n=3:v=0:a=1,apad=pad_dur=0.7",
        "-ar", "48000", str(AQUI / "saida/audio/narracao-ac.wav")], check=True)

    tempos = json.load(open(SAIDA_ATUAL / "tempos-sao-paulo.json"))
    palavras = []
    for f in tempos["frases"]:
        if f["id"] not in ("a", "c"):
            continue
        d = 0.0 if f["id"] == "a" else DESLOC_C
        for p in f["palavras"]:
            palavras.append({"f": f["id"], "w": p["w"], "t0": round(p["t0"] + d, 3), "t1": round(p["t1"] + d, 3)})
    (ASSETS / "tempos.js").write_text("window.TEMPOS = " + json.dumps(palavras, ensure_ascii=False) + ";\n")

    shutil.copy(PASTA_SP / "geo.js", ASSETS / "geo.js")
    dados = json.load(open(PASTA_SP / "dados.json"))
    (ASSETS / "dados.js").write_text("window.DADOS = " + json.dumps(dados, ensure_ascii=False) + ";\n")
    shutil.copy(AQUI / "skill/node_modules/three/build/three.min.js", ASSETS / "three.min.js")

    # conferência dos números das caixas
    por = {a["nome"]: a["por_cem"] for a in dados["areas"]}
    cinco = ["Educação", "Saúde", "Aposentadorias dos servidores", "Transporte", "Ruas e praças"]
    resto = 100 - sum(por[n] for n in cinco)
    print("caixas:", {n: por[n] for n in cinco}, "outras:", resto, "| soma de todas as áreas:", sum(por.values()))
    print("palavras:", len(palavras), "| fim da frase c no trecho novo:", palavras[-1]["t1"])


if __name__ == "__main__":
    main()
