#!/usr/bin/env bash
# Faz o vídeo "Sua Cidade" de uma cidade no estilo Vox (o molde de docs/video-vox), na caixa mao. Não publica.
# Mesmo contrato do produzir.sh antigo, para o dia.sh e o publicar.sh não mudarem:
#
#     produzir_vox.sh <ibge>
#
# Deixa em $RAIZ/cidades-vox/<uf-nome>/ tudo o que gerou e, se der certo, a pasta de post pronta em
# $RAIZ/prontos/<uf-nome>/ (reel-sua-cidade-<uf-nome>.mp4, legenda.txt, youtube.json, veredito.json, extra/capa.png, extra/capa_s).
# Códigos de saída: 0 pronto; 2 a cidade não vira vídeo; 3 a voz não saiu certa; 4 o olho recusou; outro: erro.
set -euo pipefail
RAIZ=${RAIZ:-$HOME/work/sua-cidade}
C=$RAIZ/codigo
V=$C/vox
export PATH=$HOME/.local/bin:$PATH
export CHROME_PATH=${CHROME_PATH:-$(command -v google-chrome)}
export VOX_CODIGO=$C VOX_DADOS=$RAIZ/dados VOX_SAIDA=$RAIZ/cidades-vox VOX_COMUM=$V/comum VOX_SKILL=$V/skill
export VOX_GL=${VOX_GL:-swiftshader} PYTHONDONTWRITEBYTECODE=1
set -a; . "$HOME/.config/orcamento-br/openrouter.env"; set +a
IBGE=$1

W=$(uv run --no-project --script "$V/cidade.py" "$IBGE" | tail -1) || exit $?
echo "== $W"
mkdir -p "$W/voz"; cd "$W/voz"

# a voz (Schedar, conferida pelo Whisper) só é refeita se o roteiro mudou
cp ../roteiro.json roteiro.json
if ! { [ -s narracao.wav ] && cmp -s roteiro.json narracao.roteiro.json; }; then
  uv run --no-project --script "$V/voz_vox.py" roteiro.json narracao.wav || exit $?
  cp roteiro.json narracao.roteiro.json
fi
uv run --no-project --script "$C/tempos_whisper.py" roteiro.json narracao.wav tempos.json medium > tempos.txt
cd "$W"
cp voz/narracao.wav.conferencia.json .

# pausa, trilha, mix e o mp4 (WebGL em software: SwiftShader)
"$V/video.sh" "$W"
N=$(basename "$W")
DURV=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$N.mp4")
python3 -c "import sys; d=float('$DURV'); sys.exit(0 if 40 < d < 178 else 1)" || { echo "duração estranha: $DURV"; exit 1; }

# folha de contato (um quadro por momento) e capa (o fim da abertura, com o nome da cidade)
node "$V/render_vertical.mjs" --gl "$VOX_GL" --html index.html --audit "$(node "$V/audita.mjs" "$W")" --out folha.jpg 2> render-folha.err || { cat render-folha.err; exit 1; }
if grep -q "ERRO DA PÁGINA" render-folha.err; then cat render-folha.err; exit 1; fi
ffmpeg -y -loglevel error -i folha.jpg folha.png
CAPA=$(python3 -c "import json;t=json.load(open('voz/tempos.json'));print(round(t['frases'][0]['t1']-0.3,2))")
ffmpeg -y -loglevel error -ss "$CAPA" -i "$N.mp4" -frames:v 1 capa.png

# o olho: um Claude (pelo OpenRouter) confere números, frases e quadros, com as instruções do vídeo Vox
rm -f veredito.json
timeout 900 python3 "$V/olhar_vox.py" "$W" > olhar.log 2>&1 || true
[ -s veredito.json ] || { echo "o olho não deixou veredito"; exit 1; }
python3 -c "import json,sys; v=json.load(open('veredito.json')); print('veredito:', v); sys.exit(0 if v.get('ok') else 4)" || exit $?

P=$RAIZ/prontos/$N
rm -rf "$P"; mkdir -p "$P/extra"
cp "$N.mp4" "$P/reel-sua-cidade-$N.mp4"
cp legenda.txt youtube.json veredito.json "$P/"
cp capa.png "$P/extra/"
echo "$CAPA" > "$P/extra/capa_s"
echo "pronto: $P"
