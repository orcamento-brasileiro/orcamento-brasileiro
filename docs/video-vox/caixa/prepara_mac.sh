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
# o video.sh sem o render final (o mp4 sai no Mac)
P=$W; A=$P/audio; D=$V
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --script "$D/cidade.py" --audio "$P"
node "$D/render_vertical.mjs" --gl "$VOX_GL" --html "$P/index.html" --info "$P/info.json"
python3 -c "import json,sys; json.dump(json.load(open(sys.argv[1]))[\"eventos\"], open(sys.argv[2],\"w\"))" "$P/info.json" "$P/eventos-trilha.json"
python3 -I "$D/skill/scripts/mix_vox_audio.py" --vo "$A/narracao.wav" --out "$A/trilha" --pace 1.0 --pad 0 --events "$P/eventos-trilha.json"
"$D/mixa.sh" "$A"
echo "preparado: $W"
