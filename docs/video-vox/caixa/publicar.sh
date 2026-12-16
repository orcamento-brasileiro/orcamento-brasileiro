#!/usr/bin/env bash
# Publica o próximo vídeo pronto. Desde 15/12/2026 o Instagram e o YouTube andam em filas separadas:
#   MODO=ig   (timer sua-cidade-publicar-ig, 20 por dia) pega o mais antigo de prontos/, posta no Instagram
#             e passa a pasta para yt-fila/;
#   MODO=yt   (timer sua-cidade-publicar, 5 por dia: a cota da API do YouTube) pega o mais antigo de yt-fila/,
#             posta o Short e move para publicados/;
#   MODO=tudo (o de antes) faz os dois com a mesma pasta.
# Cada passo é feito uma vez só: ig.txt guarda o link do Reel; youtube.json ganha o id do Short.
set -uo pipefail
RAIZ=${RAIZ:-$HOME/work/sua-cidade}
C=$RAIZ/codigo
MODO=${MODO:-tudo}
export PATH=$HOME/.local/bin:$PATH
MAIL=$HOME/work/linkedin/agent-mail.sh
mkdir -p "$RAIZ/publicados" "$RAIZ/logs" "$RAIZ/yt-fila"
exec >> "$RAIZ/logs/publicar.log" 2>&1
echo "=== $(date -Is) $MODO"

if [ -e "$RAIZ/PAUSADO" ]; then echo "pausado"; exit 0; fi
FILA=$RAIZ/prontos
[ "$MODO" = yt ] && FILA=$RAIZ/yt-fila
P=$(ls -1dtr "$FILA"/*/ 2>/dev/null | head -1)
P=${P%/}
if [ -z "$P" ]; then
  echo "nada em $FILA"
  # com 20 horários por dia a fila pode secar: avisa uma vez por dia, só pela fila do Instagram
  marca=$RAIZ/logs/.nada-$(date +%F)
  if [ "$MODO" != yt ] && [ ! -e "$marca" ]; then
    touch "$marca"
    "$MAIL" send "Sua Cidade: fila do Instagram vazia" "O horário $(date +%H:%M) passou sem vídeo: prontos/ está vazia. Os próximos horários publicam assim que a produção entregar. Veja $RAIZ/logs/." || true
  fi
  exit 0
fi
NOME=$(basename "$P")
echo "publicando $NOME"

ig=""
if [ "$MODO" != yt ] && [ ! -s "$P/ig.txt" ]; then
  uv run --no-project --script "$C/publicar_instagram.py" "$P" --enviar || { echo "falhou o envio ao bucket"; exit 1; }
  CAPA_MS=$(python3 -c "print(int(float(open('$P/extra/capa_s').read())*1000))")
  python3 - "$P/midia.json" "$CAPA_MS" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1])); m["capa_ms"] = int(sys.argv[2]); json.dump(m, open(sys.argv[1], "w"), ensure_ascii=False, indent=2)
EOF
  python3 "$C/agente/local.py" "$P" || true  # teste do local (16/12): metade dos posts com a cidade marcada
  out=$(uv run --no-project --script "$C/publicar_instagram.py" "$P" --postar 2>&1); echo "$out"
  ig=$(echo "$out" | sed -n 's/^Publicado: //p' | tail -1)
  [ -n "$ig" ] && echo "$ig" > "$P/ig.txt"
fi
ig=$(cat "$P/ig.txt" 2>/dev/null || true)

if [ "$MODO" = ig ]; then
  if [ -n "$ig" ]; then
    mv "$P" "$RAIZ/yt-fila/$NOME"
    # o rascunho (voz, quadros, ~420 MB) sai já aqui: o YouTube publica do mp4 da yt-fila, e o bucket guarda uma
    # cópia. Com 20 no Instagram e 5 no YouTube por dia, esperar o YouTube enchia o disco (ok dele, 15/12)
    rm -rf "${RAIZ:?}/cidades-vox/$NOME"
    printf '%s\t%s\tinstagram\t%s\t\n' "$(date -Is)" "$NOME" "$ig" >> "$RAIZ/registro.tsv"
    # cidades pedidas nos comentários (16/12, ok dele): lê pedidos novos, refaz pedidos.tsv e responde
    # quem pediu esta cidade
    uv run -q --no-project --script "$C/agente/pedidos.py" ler || true
    uv run -q --no-project --script "$C/agente/pedidos.py" responder "$RAIZ/yt-fila/$NOME" "$ig" || true
    uv run -q --no-project --script "$C/agente/seguidores.py" >> "$RAIZ/logs/seguidores.tsv" 2>/dev/null || true
    exit 0
  fi
  "$MAIL" send "Sua Cidade: falha no Instagram ($NOME)" "Log: $RAIZ/logs/publicar.log. O próximo horário tenta de novo a mesma pasta." || true
  exit 1
fi

yt=$(python3 -c "import json;print(json.load(open('$P/youtube.json')).get('id',''))")
if [ -z "$yt" ]; then
  cp "$P/extra/capa.png" "$P/capa.png"
  out=$(uv run --no-project --script "$C/publicar_youtube.py" "$P" --postar 2>&1); echo "$out"
  rm -f "$P/capa.png"
  yt=$(python3 -c "import json;print(json.load(open('$P/youtube.json')).get('id',''))")
fi

if [ -n "$ig" ] && [ -n "$yt" ]; then
  D=$RAIZ/publicados/$(date +%F-%H%M)-$NOME
  mv "$P" "$D"
  # no ar nas duas redes (MODO=tudo): o rascunho sai; o vídeo final fica em publicados/ (ok dele, 15/12)
  rm -rf "${RAIZ:?}/cidades-vox/$NOME"
  printf '%s\t%s\tpublicado\t%s\thttps://youtube.com/shorts/%s\n' "$(date -Is)" "$NOME" "$ig" "$yt" >> "$RAIZ/registro.tsv"
  [ "$MODO" = yt ] && exit 0  # com 20 por dia, um e-mail por vídeo vira ruído; falhas continuam avisando
  "$MAIL" send "Sua Cidade: $NOME no ar" "Instagram: $ig
YouTube: https://youtube.com/shorts/$yt

Veredito do olho: $(cat "$D/veredito.json")

Para pausar: touch $RAIZ/PAUSADO na caixa mao." || true
else
  "$MAIL" send "Sua Cidade: falha ao publicar $NOME ($MODO)" "Instagram: ${ig:-falhou}
YouTube: ${yt:-falhou}
Log: $RAIZ/logs/publicar.log. Rodar de novo completa só o que faltou." || true
  exit 1
fi
