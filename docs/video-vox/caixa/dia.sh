#!/usr/bin/env bash
# Prepara os vídeos do dia: baixa os dados do site e produz cidades, das maiores para as menores, até haver
# $META vídeos prontos esperando publicação. Rodado pelo timer sua-cidade-produzir, de hora em hora desde 15/12
# (META=25 MAX=8 no serviço: 8 cidades × ~75 min cabem nas 12 h do serviço; a rodada seguinte continua).
# Desde 11/12/2026 produz no estilo Vox (codigo/vox/produzir_vox.sh, o molde de docs/video-vox); o antigo fica em
# codigo/agente/produzir.sh (PRODUZIR=$C/agente/produzir.sh SAIDAS=$RAIZ/cidades para voltar a ele).
set -uo pipefail
RAIZ=${RAIZ:-$HOME/work/sua-cidade}
C=$RAIZ/codigo
D=$RAIZ/dados
META=${META:-5}
MAX=${MAX:-10}         # tentativas por dia, para um dia ruim não gastar a noite inteira
PRODUZIR=${PRODUZIR:-$C/vox/produzir_vox.sh}
SAIDAS=${SAIDAS:-$RAIZ/cidades-vox}
POR_CIDADE=${POR_CIDADE:-6600}   # segundos por cidade: voz ~10 min, render ~0,72 s/quadro (~50–65 min), olho; 3 cidades cabem nas 6 h do serviço
MAIL=$HOME/work/linkedin/agent-mail.sh
export PATH=$HOME/.local/bin:$PATH
mkdir -p "$RAIZ/logs" "$RAIZ/prontos" "$SAIDAS"
LOG=$RAIZ/logs/dia-$(date +%F).log
exec >> "$LOG" 2>&1
echo "=== $(date -Is)"
HORA0=$(TZ=America/Sao_Paulo date +%H)  # a hora em que esta rodada começou (o resumo sai só na da madrugada)
[ -e "$RAIZ/PAUSADO" ] && { echo "pausado"; exit 0; }
# um lote por vez: o timer da madrugada e um lote extra (META=12 …) não podem pegar a mesma cidade
exec 9>"$RAIZ/.dia.lock"
flock -n 9 || { echo "outro dia.sh já está rodando"; exit 0; }

# os dados: os mesmos arquivos que o site serve
SITE=https://orcamentobrasileiro.com.br/data
for f in cidades/municipios.json cidades/divida.json mapa/estados.geojson mapa/municipios.geojson \
         indicadores/ideb.json indicadores/saude.json indicadores/saneamento.json indicadores/internacoes.json \
         indicadores/capag.json indicadores/emendas.json indicadores/folha-municipal.json; do
  mkdir -p "$D/$(dirname $f)"
  curl -sSf --retry 3 -o "$D/$f.novo" "$SITE/$f" && mv "$D/$f.novo" "$D/$f" || echo "não baixou $f (fica o de antes)"
done
for ano in $(python3 -c "import json;print(' '.join(sorted({str(c['ano']) for c in json.load(open('$D/cidades/municipios.json'))['cidades'] if c.get('ano')})))"); do
  mkdir -p "$D/mapa/anos"
  curl -sSf --retry 3 -o "$D/mapa/anos/$ano.json.novo" "$SITE/mapa/anos/$ano.json" && mv "$D/mapa/anos/$ano.json.novo" "$D/mapa/anos/$ano.json" || true
done

touch "$RAIZ/registro.tsv"
# sem internet, a cidade parecia "sem dados" e virava pulada para sempre (16/12, queda da rede em casa):
# confere a rede antes de cada cidade e não registra o que falhou enquanto ela estava fora
rede() { curl -sS --max-time 20 -o /dev/null https://orcamentobrasileiro.com.br/ 2>/dev/null; }
feitos=""; tentativas=0; resumo=""
while :; do
  prontos=$(ls -1d "$RAIZ"/prontos/*/ 2>/dev/null | wc -l)
  [ "$prontos" -ge "$META" ] && break
  [ "$tentativas" -ge "$MAX" ] && { echo "chegou a $MAX tentativas"; break; }
  # a próxima cidade: a maior que ainda não foi publicada, nem pulada, nem está pronta, nem falhou duas vezes
  rede || { echo "sem internet: para a rodada $(date +%T)"; break; }
  IBGE=$("$C/agente/proxima.sh" "$feitos")  # reserva a cidade: o Mac também produz (mac_render.sh)
  [ -z "$IBGE" ] && { echo "acabou a lista"; break; }
  feitos="$feitos $IBGE"; tentativas=$((tentativas + 1))
  echo "--- $IBGE $(date +%T)"
  timeout "$POR_CIDADE" "$PRODUZIR" "$IBGE"; st=$?
  case $st in
    0) s=pronto;; 2) s=pulada;; 3) s=voz;; 4) s=recusada;; *) s=erro;;
  esac
  if [ "$s" != pronto ] && ! rede; then
    echo "--- $IBGE: $s com a internet fora: não registra $(date +%T)"
    rmdir "$RAIZ/reservadas/$IBGE" 2>/dev/null; break
  fi
  W=$(ls -1dt "$SAIDAS"/*/ 2>/dev/null | head -1); W=${W%/}
  motivo=""
  [ "$s" = recusada ] && motivo=$(python3 -c "import json;print(json.load(open('$W/veredito.json')).get('motivo',''))" 2>/dev/null)
  printf '%s\t%s\t%s\t%s\n' "$(date -Is)" "$IBGE" "$s" "$motivo" >> "$RAIZ/registro.tsv"
  rmdir "$RAIZ/reservadas/$IBGE" 2>/dev/null
  resumo="$resumo
$IBGE $(basename "$W"): $s $motivo"
  echo "--- $IBGE: $s $(date +%T)"
done

prontos=$(ls -1 "$RAIZ/prontos" 2>/dev/null | tr '\n' ' ')
# desde 15/12 roda de hora em hora (20 por dia no Instagram): o resumo sai só na rodada da madrugada
[ "$HORA0" = 00 ] || exit 0
"$MAIL" send "Sua Cidade: vídeos de $(date +%d/%m)" "Prontos na fila do Instagram: ${prontos:-nenhum}
Feito nesta madrugada:${resumo:- nada}

Log: $LOG
Para pausar: touch $RAIZ/PAUSADO na caixa mao." || true
