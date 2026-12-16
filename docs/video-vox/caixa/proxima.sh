#!/usr/bin/env bash
# Reserva e imprime a próxima cidade a produzir: a primeira de pedidos.tsv (cidades pedidas nos comentários),
# senão a maior que ainda não foi publicada, nem pulada, nem recusada,
# nem está pronta, nem falhou duas vezes, nem está reservada por outra linha de produção.
# Duas linhas usam isto desde 15/12: o dia.sh (render na caixa) e o mac_render.sh (render no Mac).
# A reserva é um diretório em reservadas/ (mkdir é atômico); quem termina a cidade a apaga.
# Reserva com mais de 4 h é de uma linha que caiu: é descartada.
# Uso: proxima.sh ["ibge ibge ..." a pular]
set -uo pipefail
RAIZ=${RAIZ:-$HOME/work/sua-cidade}
D=$RAIZ/dados
mkdir -p "$RAIZ/reservadas"
find "$RAIZ/reservadas" -mindepth 1 -maxdepth 1 -type d -mmin +240 -exec rmdir {} \; 2>/dev/null
touch "$RAIZ/registro.tsv"
for i in $(python3 - "$RAIZ" "$D" "${1:-}" <<'PY'
import json, os, sys, collections
raiz, dados, pular = sys.argv[1], sys.argv[2], set(sys.argv[3].split())
reg = [l.rstrip("\n").split("\t") for l in open(f"{raiz}/registro.tsv") if l.strip()]
fim = {r[1] for r in reg if len(r) > 2 and r[2] in ("publicado", "pulada", "recusada", "pronto")}
erros = collections.Counter(r[1] for r in reg if len(r) > 2 and r[2] in ("erro", "voz"))
res = set(os.listdir(f"{raiz}/reservadas"))
cid = json.load(open(f"{dados}/cidades/municipios.json"))["cidades"]
n = 0
# cidades pedidas nos comentários (pedidos.tsv, 16/12) vêm antes, na ordem do arquivo; depois, das maiores para as menores
ped = []
if os.path.exists(f"{raiz}/pedidos.tsv"):
    ped = [l.split("\t")[0] for l in open(f"{raiz}/pedidos.tsv") if l.strip() and not l.startswith("#")]
ordem = {i: k for k, i in enumerate(ped)}
for c in sorted(cid, key=lambda c: (ordem.get(str(c["ibge"]), len(ped)), -c["pop"])):
    i = str(c["ibge"])
    if i == "53" or i in pular or i in fim or i in res or erros[i] >= 2:
        continue
    print(i); n += 1
    if n >= 20:
        break
PY
); do
  mkdir "$RAIZ/reservadas/$i" 2>/dev/null && { echo "$i"; exit 0; }
done
exit 0
