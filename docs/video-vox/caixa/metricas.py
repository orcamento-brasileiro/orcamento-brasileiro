# /// script
# dependencies = ["certifi"]
# ///
"""Mede cada Reel do Instagram em idades fixas (1, 3, 6, 12, 24, 48, 72 h e 7 dias) e grava em logs/metricas.tsv.

Roda de hora em hora (timer sua-cidade-metricas). Só leitura na API. Cada vídeo é medido só quando passa de uma
idade nova, para caber no limite de chamadas: ~8 medições por vídeo. Os seguidores da conta vão para
logs/seguidores.tsv a cada rodada. Serve para o modelo da curva de crescimento (15/12/2026).

Colunas de metricas.tsv: medido, publicado, idade_h, cidade, link, views, reach, shares, saved, likes, comments,
total_interactions, avg_watch_ms, seguidores_da_conta.
"""
import csv
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publicar_instagram as ig  # noqa: E402

RAIZ = Path.home() / "work/sua-cidade"
LOGS = RAIZ / "logs"
IDADES = [1, 3, 6, 12, 24, 48, 72, 168]
MET = "views,reach,shares,saved,likes,comments,total_interactions,ig_reels_avg_watch_time"
COLS = ["medido", "publicado", "idade_h", "cidade", "link", "views", "reach", "shares", "saved", "likes", "comments",
        "total_interactions", "avg_watch_ms", "seguidores_da_conta"]


def main():
    tk = ig.token()
    agora = dt.datetime.now().astimezone()
    conta = ig.chama("GET", ig.CONTA, tk, fields="followers_count,media_count")
    seg = conta["followers_count"]
    with open(LOGS / "seguidores.tsv", "a") as f:
        f.write(f"{agora.isoformat(timespec='seconds')}\t{seg}\t{conta['media_count']}\n")

    # o nome da cidade de cada link, pelo registro
    cidade = {}
    for linha in open(RAIZ / "registro.tsv"):
        c = linha.rstrip("\n").split("\t")
        if len(c) > 3 and c[3].startswith("https://www.instagram.com/"):
            cidade[c[3]] = c[1]

    arq = LOGS / "metricas.tsv"
    novo = not arq.exists()
    ja = {}  # link -> maior idade de controle já medida
    if not novo:
        for r in csv.DictReader(open(arq), delimiter="\t"):
            k = max([i for i in IDADES if i <= float(r["idade_h"])], default=0)
            ja[r["link"]] = max(ja.get(r["link"], 0), k)

    midia = ig.chama("GET", f"{ig.CONTA}/media", tk, fields="id,timestamp,permalink,media_product_type", limit=100)["data"]
    linhas = []
    for m in midia:
        if m.get("media_product_type") != "REELS":
            continue
        pub = dt.datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))
        idade = (agora - pub).total_seconds() / 3600
        if idade > IDADES[-1] + 24:
            continue
        devida = max([i for i in IDADES if i <= idade], default=0)
        if devida == 0 or devida <= ja.get(m["permalink"], 0):
            continue
        try:
            r = ig.chama("GET", f"{m['id']}/insights", tk, metric=MET)
        except Exception as e:  # um vídeo sem insights não para a rodada
            print(f"{m['permalink']}: {e}", file=sys.stderr)
            continue
        v = {d["name"]: d["values"][0]["value"] for d in r["data"]}
        linhas.append([agora.isoformat(timespec="seconds"), pub.astimezone().isoformat(timespec="seconds"), f"{idade:.1f}",
                       cidade.get(m["permalink"], ""), m["permalink"], v.get("views"), v.get("reach"), v.get("shares"),
                       v.get("saved"), v.get("likes"), v.get("comments"), v.get("total_interactions"),
                       v.get("ig_reels_avg_watch_time"), seg])
    with open(arq, "a", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        if novo:
            w.writerow(COLS)
        w.writerows(linhas)
    print(f"{agora:%F %T}: {len(linhas)} medições, {seg} seguidores")


if __name__ == "__main__":
    main()
