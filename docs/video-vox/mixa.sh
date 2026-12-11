#!/usr/bin/env bash
# Mixa a narração (o vídeo inteiro) com a trilha local da skill, baixinha e abafada pela voz; e uma versão só com a voz.
# Antes: python3 docs/video-vox/prepara.py e
#   python3 -I docs/video-vox/skill/scripts/mix_vox_audio.py --vo saida/audio/narracao.wav --out saida/audio/trilha \
#     --pace 1.0 --pad 0 --events docs/video-vox/eventos-trilha.json
# (--pace 1.0: sem acelerar a voz, para os tempos do tempos.js continuarem valendo)
set -euo pipefail
A=${1:-$(dirname "$0")/saida/audio}  # a pasta de áudio (a de SP, se não vier nada)
ffmpeg -v error -y -i "$A/narracao.wav" -i "$A/trilha/vox_bed.wav" -filter_complex \
  "[0]aresample=48000,asplit[v][sc];[1]aresample=48000,volume=0.5[m];[m][sc]sidechaincompress=threshold=0.05:ratio=3:attack=15:release=300[md];[v][md]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5" \
  -ar 48000 -ac 2 "$A/mix-com-trilha.wav"
ffmpeg -v error -y -i "$A/narracao.wav" -af "loudnorm=I=-14:TP=-1.5" -ar 48000 -ac 2 "$A/mix-sem-trilha.wav"
echo "ok: $A/mix-com-trilha.wav $A/mix-sem-trilha.wav"
