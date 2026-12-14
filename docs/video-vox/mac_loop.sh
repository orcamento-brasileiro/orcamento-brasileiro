#!/bin/bash
# para cada cidade preparada na caixa: traz, renderiza no Mac, devolve e confere na caixa
# uso: docs/video-vox/mac_loop.sh <ibge>:<uf-nome> ...  (antes, na caixa: prepara_mac.sh de cada uma, com "<ibge> saiu 0" em logs/prepara2.log)
# o render precisa de docs/video-vox/skill (finn-vox-maps com node_modules): no Mac, render ~0,06 s por quadro; na caixa ~0,75
W=$(cd "$(dirname "$0")" && pwd); S=$W/saida/cidades
for par in "$@"; do
  ibge=${par%%:*}; n=${par#*:}
  until ssh claude@claude-browser "grep -q '^$ibge saiu' ~/work/sua-cidade/logs/prepara2.log" 2>/dev/null; do sleep 20; done
  if ! ssh claude@claude-browser "grep -q '^$ibge saiu 0' ~/work/sua-cidade/logs/prepara2.log" 2>/dev/null; then echo "$n: preparo falhou"; continue; fi
  rsync -a --exclude "*.mp4" --exclude "voz/" --exclude "audio/trilha/" --exclude "folha.*" claude@claude-browser:work/sua-cidade/cidades-vox/$n $S/ 2>/dev/null
  P=$S/$n
  caffeinate -i -s node $W/render_vertical.mjs --html $P/index.html --audio $P/audio/mix-com-trilha.wav --out $P/$n.mp4 > $P/render.log 2>&1 || { echo "$n: render falhou"; continue; }
  scp -q $P/$n.mp4 claude@claude-browser:work/sua-cidade/cidades-vox/$n/ || { echo "$n: envio falhou"; continue; }
  st=$(ssh claude@claude-browser "R=~/work/sua-cidade; \$R/codigo/agente/fecha_mac.sh $ibge $n > \$R/logs/fecha-$ibge.log 2>&1; s=\$?; if [ \$s = 4 ]; then printf '%s\t%s\trecusada\t%s\n' \"\$(date -Is)\" $ibge \"\$(python3 -c \"import json;print(json.load(open('\$R/cidades-vox/$n/veredito.json')).get('motivo',''))\")\" >> \$R/registro.tsv; fi; echo \$s" 2>/dev/null | tail -1)
  echo "$n: fecha saiu $st $(date +%T)"
done
echo FIM
