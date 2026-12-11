#!/usr/bin/env bash
# Grava a voz (Schedar, Gemini TTS pelo OpenRouter) e os tempos (Whisper medium) de uma cidade na caixa mao,
# com o voz.py (por voz_vox.py: "pra" conta como "para") e o tempos_whisper.py do agente, e traz para <pasta>/voz/. Não publica nada.
#     docs/video-vox/voz_caixa.sh docs/video-vox/saida/cidades/rj-rio-de-janeiro
set -euo pipefail
P=$1; N=$(basename "$P"); R=work/sua-cidade/vox/$N
ssh claude@claude-browser "mkdir -p ~/$R"
scp -q "$P/roteiro.json" "claude@claude-browser:$R/roteiro.json"
scp -q "$(dirname "$0")/voz_vox.py" "claude@claude-browser:work/sua-cidade/vox/voz_vox.py"
ssh claude@claude-browser "cd ~/$R && export PATH=\$HOME/.local/bin:\$PATH && set -a && . ~/.config/orcamento-br/openrouter.env && set +a &&
  if ! { [ -s narracao.wav ] && cmp -s roteiro.json narracao.roteiro.json; }; then
    uv run --no-project --script ../voz_vox.py roteiro.json narracao.wav && cp roteiro.json narracao.roteiro.json; fi &&
  uv run --no-project --script ../../codigo/tempos_whisper.py roteiro.json narracao.wav tempos.json medium > tempos.txt"
mkdir -p "$P/voz"
for f in narracao.wav tempos.json tempos.txt; do scp -q "claude@claude-browser:$R/$f" "$P/voz/"; done
echo "voz: $P/voz"
