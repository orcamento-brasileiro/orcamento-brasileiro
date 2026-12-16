"""Teste de 16/12/2026: marcar a cidade como local do Reel faz o vídeo chegar a quem mora lá?

Entre as cidades que têm página de local no Facebook (dados/locais-facebook.tsv, do Wikidata P1997),
um post sim, um post não: grava "local" no midia.json da pasta e anota o grupo em logs/local.tsv
(medido, pasta, ibge, grupo), que a análise junta ao logs/metricas.tsv. Cidade sem código fica fora do teste.
Para desligar: apague o bloco que chama este script no publicar.sh (backup *.antes-local).

    python3 local.py <pasta do post>
"""
import json, os, re, sys, time, unicodedata
from pathlib import Path

raiz = Path(os.environ.get("RAIZ", Path.home() / "work/sua-cidade"))
pasta = Path(sys.argv[1])
nome = pasta.name
reg = raiz / "logs/local.tsv"


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


if reg.exists() and any(l.split("\t")[1:2] == [nome] for l in reg.read_text().splitlines()):
    sys.exit(0)  # já decidido (nova tentativa do mesmo post)
cid = json.load(open(raiz / "dados/cidades/municipios.json"))["cidades"]
ibge = next((str(c["ibge"]) for c in cid if f"{c['uf'].lower()}-{slug(c['nome'])}" == nome), "")
locais = dict(l.split("\t") for l in (raiz / "dados/locais-facebook.tsv").read_text().splitlines()
              if l and not l.startswith("#"))
fb = locais.get(ibge, "")
if not fb:
    grupo = "sem-codigo"
else:
    antes = [l.split("\t")[3] for l in reg.read_text().splitlines() if l.split("\t")[3:4] in (["com"], ["sem"])] \
        if reg.exists() else []
    grupo = "sem" if antes and antes[-1] == "com" else "com"
m = json.load(open(pasta / "midia.json"))
if grupo == "com":
    m["local"] = fb
else:
    m.pop("local", None)
json.dump(m, open(pasta / "midia.json", "w"), ensure_ascii=False, indent=2)
with open(reg, "a") as f:
    f.write("\t".join([time.strftime("%Y-%m-%dT%H:%M:%S%z"), nome, ibge, grupo, fb]) + "\n")
print(f"local: {nome} {ibge} {grupo} {fb}")
