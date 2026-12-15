#!/bin/bash
# Segunda linha de produção do Sua Cidade, com o render no Mac (desde 15/12/2026).
# Em laço: reserva a próxima cidade na caixa (proxima.sh), a caixa prepara (roteiro, voz, tempos, trilha),
# o Mac renderiza (~4 min, contra ~50 na caixa), a caixa confere (folha, capa, olho) e põe em prontos/.
# Para quando prontos/ chega a META; volta a olhar a cada 10 min. Para de vez com: touch ~/.sua-cidade-mac/PARAR
# Com um código IBGE como argumento, faz só essa cidade (mesmo recusada antes) e sai: mac_render.sh 3534401
# Roda pelo LaunchAgent br.orcamento.sua-cidade-mac (caixa/launchd/), dentro de caffeinate.
set -uo pipefail
export PATH=/opt/homebrew/bin:/usr/local/bin:/run/current-system/sw/bin:/etc/profiles/per-user/$USER/bin:$HOME/.nix-profile/bin:/usr/bin:/bin:/usr/sbin:/sbin
CAIXA=${CAIXA:-claude@claude-browser}
R=work/sua-cidade                       # relativo ao HOME da caixa
AQUI=$(cd "$(dirname "$0")" && pwd)     # render_vertical.mjs e skill/ (node_modules do finn-vox-maps)
BASE=${BASE:-$HOME/.sua-cidade-mac}
S=$BASE/cidades
META=${META:-25}
UMA=${1:-}; FEITA=""
mkdir -p "$S"
log() { echo "$(date '+%F %T') $*"; }
cx() { ssh -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 "$CAIXA" "$@"; }

# roda um passo longo na caixa como unidade própria (sobrevive a uma queda do ssh) e espera o código de saída
passo() {  # passo <nome> <comando>
  local nome=$1 cmd=$2 st
  cx "rm -f /tmp/$nome.st; systemd-run --user --unit=$nome --collect -p Nice=5 bash -c '$cmd; echo \$? > /tmp/$nome.st'" >/dev/null || return 90
  for _ in $(seq 1 360); do  # até 3 h
    sleep 20
    st=$(cx "cat /tmp/$nome.st 2>/dev/null") || continue
    [ -n "$st" ] && { echo "$st"; return 0; }
  done
  echo 91
}

registra() {  # registra <ibge> <situação> [motivo]
  cx "printf '%s\t%s\t%s\t%s\n' \"\$(date -Is)\" $1 $2 '${3:-}' >> ~/$R/registro.tsv; rmdir ~/$R/reservadas/$1 2>/dev/null; true"
}

while :; do
  [ -n "$FEITA" ] && exit 0
  [ -e "$BASE/PARAR" ] && [ -z "$UMA" ] && { log "PARAR: saio"; exit 0; }
  if [ -n "$UMA" ]; then
    IBGE=$UMA; FEITA=1
    cx "mkdir -p ~/$R/reservadas/$IBGE" || exit 1
    log "--- $IBGE (só esta)"
  else
  est=$(cx "[ -e ~/$R/PAUSADO ] && echo pausado || ls -1d ~/$R/prontos/*/ 2>/dev/null | wc -l") || { log "caixa fora do ar"; sleep 300; continue; }
  if [ "$est" = pausado ] || [ "$est" -ge "$META" ]; then sleep 600; continue; fi
  IBGE=$(cx "~/$R/codigo/agente/proxima.sh") || { sleep 300; continue; }
  [ -z "$IBGE" ] && { log "acabou a lista"; sleep 3600; continue; }
  log "--- $IBGE (prontos: $est)"
  fi

  st=$(passo "macprep-$IBGE" "~/$R/codigo/agente/prepara_mac.sh $IBGE > ~/$R/logs/prepara-$IBGE.log 2>&1")
  if [ "$st" != 0 ]; then
    case $st in 2) s=pulada;; 3) s=voz;; 4) s=recusada;; *) s=erro;; esac
    log "$IBGE: preparo saiu $st ($s)"; registra "$IBGE" "$s" "preparo no Mac saiu $st"; continue
  fi
  W=$(cx "sed -n 's/^preparado: //p' ~/$R/logs/prepara-$IBGE.log | tail -1"); N=$(basename "$W")
  [ -z "$N" ] && { log "$IBGE: sem pasta"; registra "$IBGE" erro "preparo sem pasta"; continue; }

  rsync -a --exclude "*.mp4" --exclude "voz/" --exclude "audio/trilha/" --exclude "folha.*" "$CAIXA:$R/cidades-vox/$N" "$S/" || { log "$N: rsync falhou"; registra "$IBGE" erro "rsync"; continue; }
  P=$S/$N
  t0=$(date +%s)
  node "$AQUI/render_vertical.mjs" --html "$P/index.html" --audio "$P/audio/mix-com-trilha.wav" --out "$P/$N.mp4" > "$P/render.log" 2>&1 \
    || { log "$N: render falhou"; tail -3 "$P/render.log"; registra "$IBGE" erro "render no Mac"; continue; }
  log "$N: render em $(( $(date +%s) - t0 )) s"
  scp -q "$P/$N.mp4" "$CAIXA:$R/cidades-vox/$N/" || { log "$N: envio falhou"; registra "$IBGE" erro "envio do mp4"; continue; }

  st=$(passo "macfecha-$IBGE" "~/$R/codigo/agente/fecha_mac.sh $IBGE $N > ~/$R/logs/fecha-$IBGE.log 2>&1")
  case $st in
    0) log "$N: pronto"; cx "rmdir ~/$R/reservadas/$IBGE 2>/dev/null; true";;   # fecha_mac.sh já escreveu "pronto"
    4) m=$(cx "python3 -c \"import json;print(json.load(open('$W/veredito.json')).get('motivo','').replace(chr(9),' ').replace(chr(39),''))\"")
       log "$N: recusada: $m"; registra "$IBGE" recusada "$m";;
    *) log "$N: conferência saiu $st"; registra "$IBGE" erro "conferência saiu $st";;
  esac
  rm -rf "$P"
done
