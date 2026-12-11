#!/usr/bin/env bash
# O vídeo de uma cidade, depois de cidade.py <ibge> e voz_caixa.sh <pasta>:
# encaixa a voz (pausa depois do "de onde veio"), calcula a duração e os sons da trilha a partir da fala,
# faz a trilha da skill, mixa (trilha baixinha, abafada pela voz) e renderiza o mp4. Não publica nada.
#     docs/video-vox/video.sh docs/video-vox/saida/cidades/am-manaus
set -euo pipefail
D=$(cd "$(dirname "$0")" && pwd); P=$(cd "$1" && pwd); N=$(basename "$P"); A=$P/audio
G=(); [ -n "${VOX_GL:-}" ] && G=(--gl "$VOX_GL")   # na caixa Linux: VOX_GL=swiftshader
PYTHONDONTWRITEBYTECODE=1 uv run --no-project --script "$D/cidade.py" --audio "$P"
node "$D/render_vertical.mjs" ${G[@]+"${G[@]}"} --html "$P/index.html" --info "$P/info.json"
python3 -c "import json,sys; json.dump(json.load(open(sys.argv[1]))['eventos'], open(sys.argv[2],'w'))" "$P/info.json" "$P/eventos-trilha.json"
python3 -I "$D/skill/scripts/mix_vox_audio.py" --vo "$A/narracao.wav" --out "$A/trilha" --pace 1.0 --pad 0 --events "$P/eventos-trilha.json"
"$D/mixa.sh" "$A"
node "$D/render_vertical.mjs" ${G[@]+"${G[@]}"} --html "$P/index.html" --audio "$A/mix-com-trilha.wav" --out "$P/$N.mp4"
echo "vídeo: $P/$N.mp4"
