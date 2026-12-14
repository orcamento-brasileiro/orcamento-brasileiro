#!/usr/bin/env bash
# Refaz cidades já tentadas (ex.: recusadas), uma depois da outra, com a trava do dia.sh. Acrescenta a linha nova no registro.
#     refazer.sh <ibge> [<ibge> ...]
set -uo pipefail
RAIZ=${RAIZ:-$HOME/work/sua-cidade}
exec 9>"$RAIZ/.dia.lock"; flock 9
for ibge in "$@"; do
  echo "=== $ibge $(date -Is)"
  "$RAIZ/codigo/vox/produzir_vox.sh" "$ibge" > "$RAIZ/logs/refazer-$ibge.log" 2>&1; st=$?
  case $st in
    0) printf "%s\t%s\tpronto\t\n" "$(date -Is)" "$ibge" >> "$RAIZ/registro.tsv" ;;
    4) W=$(grep "^== " "$RAIZ/logs/refazer-$ibge.log" | tail -1 | cut -c4-)
       printf "%s\t%s\trecusada\t%s\n" "$(date -Is)" "$ibge" "$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('motivo',''))" "$W/veredito.json" 2>/dev/null)" >> "$RAIZ/registro.tsv" ;;
  esac
  echo "saiu $st"
done
echo FIM
