"""Troca uma frase da narração por uma regravada sozinha, sem mexer no resto da voz.

    python3 docs/video-vox/emenda.py <voz-antiga> <frase> <narracao-frase.wav> <tempos-frase.json> <voz-nova>

<voz-antiga> e <voz-nova> são pastas com narracao.wav e tempos.json (os do tempos_whisper.py).
A frase nova entra no lugar da antiga, com as mesmas pausas antes e depois; o que vem depois
anda junto. Ex.: em 10/12 a frase d (bebês → água encanada) foi regravada assim.
"""
import json
import subprocess
import sys
from pathlib import Path

BORDA = 0.04  # o tanto de som antes da 1ª palavra e depois da última que se guarda da gravação nova


def main():
    antiga, fid, wav_n, tempos_n, nova = sys.argv[1:]
    antiga, nova = Path(antiga), Path(nova)
    nova.mkdir(parents=True, exist_ok=True)
    T = json.load(open(antiga / "tempos.json"))
    N = json.load(open(tempos_n))
    fs = T["frases"]
    i = next(k for k, f in enumerate(fs) if f["id"] == fid)
    velha, fn = fs[i], next(f for f in N["frases"] if f["id"] == fid)
    a = (fs[i - 1]["t1"] + velha["t0"]) / 2 if i else 0.0
    b = (velha["t1"] + fs[i + 1]["t0"]) / 2 if i + 1 < len(fs) else T["dur"]
    antes, depois = velha["t0"] - a, b - velha["t1"]
    n0, n1 = max(0.0, fn["t0"] - BORDA), fn["t1"] + BORDA
    meio = antes + (fn["t1"] - fn["t0"]) + depois
    delta = meio - (b - a)

    grafo = (f"[0]atrim=0:{a},asetpts=PTS-STARTPTS[p];"
             f"anullsrc=r=24000:cl=mono,atrim=0:{antes - (fn['t0'] - n0):.4f}[s1];"
             f"[1]aresample=24000,aformat=channel_layouts=mono,atrim={n0}:{n1},asetpts=PTS-STARTPTS[f];"
             f"anullsrc=r=24000:cl=mono,atrim=0:{depois - (n1 - fn['t1']):.4f}[s2];"
             f"[0]atrim=start={b},asetpts=PTS-STARTPTS[r];"
             f"[p][s1][f][s2][r]concat=n=5:v=0:a=1")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(antiga / "narracao.wav"), "-i", wav_n,
                    "-filter_complex", grafo, "-ar", "24000", "-ac", "1", str(nova / "narracao.wav")], check=True)

    desloca = a + antes - fn["t0"]
    r3 = lambda x: round(x, 3)
    novas = []
    for k, f in enumerate(fs):
        if k == i:
            g = dict(fn, t0=r3(fn["t0"] + desloca), t1=r3(fn["t1"] + desloca),
                     palavras=[dict(p, t0=r3(p["t0"] + desloca), t1=r3(p["t1"] + desloca)) for p in fn["palavras"]])
        elif k > i:
            g = dict(f, t0=r3(f["t0"] + delta), t1=r3(f["t1"] + delta),
                     palavras=[dict(p, t0=r3(p["t0"] + delta), t1=r3(p["t1"] + delta)) for p in f["palavras"]])
        else:
            g = f
        novas.append(g)
    json.dump(dict(T, dur=r3(T["dur"] + delta), frases=novas), open(nova / "tempos.json", "w"), ensure_ascii=False, indent=1)
    print(f"frase {fid}: {velha['t1'] - velha['t0']:.2f} s → {fn['t1'] - fn['t0']:.2f} s; o resto anda {delta:+.2f} s")


if __name__ == "__main__":
    main()
