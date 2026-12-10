# Teste: "Sua Cidade" de São Paulo no estilo Vox (10/12/2026)

Um trecho de ~21 s do vídeo de São Paulo (frase a, "Para onde foi o dinheiro…", e frase c, "De cada R$ 100…"),
refeito em 1080×1920 com o estilo de mapa explicativo da skill **finn-vox-maps**. É só um teste: nada foi publicado.

## De onde veio a skill

- Origem: `~/Desktop/Apresentação Fribra/finn-vox-maps` (não instalada como skill; não rodei nada lá dentro).
- Cópia de trabalho: `docs/video-vox/skill/`, fora do git (ver `.gitignore`), com `npm install`
  (`puppeteer-core`, que usa o Chrome já instalado) e `three@0.149.0` (`--no-save`), de onde sai o `three.min.js`.
- Da skill usei sem mudar: `scripts/stitch_maps.py` (mosaicos Esri), `scripts/mix_vox_audio.py`
  (`--analyze` para conferir os tempos e a trilha sintetizada). O `render_video.mjs` e o
  `vox_scene_template.html` foram adaptados para vertical nos arquivos abaixo.

## Arquivos (os que estão no git)

| arquivo | o que faz |
|---|---|
| `prepara.py` | corta a narração real (voz Schedar) nas frases a + c, desloca os tempos do `tempos-sao-paulo.json`, copia `geo.js`, `dados.json` e o three.js para `cena/assets/`, confere os números das caixas |
| `mapas-sp.json` | recortes dos mosaicos Esri: Brasil (z6), estado (z8), cidade (z11) e relevo (z11) |
| `cena/sp-vox.html` | a cena: 7 cortes, `window.renderAtTime(t)` determinístico |
| `eventos-trilha.json` | folhas, toques e um grave baixo nos cortes, para a trilha da skill |
| `mixa.sh` | mistura voz + trilha baixinha (com sidechain, como o `produzir.sh`) e a versão só com voz |
| `render_vertical.mjs` | `--audit` (folha de 8 quadros) e o vídeo; `--gl swiftshader` para Linux sem GPU |

Fica fora do git: `skill/`, `cena/assets/` (mosaicos, foto, cópias dos dados) e `saida/`.

## Como refazer

```bash
python3 docs/video-vox/prepara.py
python3 -I docs/video-vox/skill/scripts/stitch_maps.py --config docs/video-vox/mapas-sp.json --out docs/video-vox/cena/assets
# foto: ver "Créditos" abaixo (baixada à mão do Wikimedia Commons para cena/assets/foto_sp.jpg)
python3 -I docs/video-vox/skill/scripts/mix_vox_audio.py --vo docs/video-vox/saida/audio/narracao-ac.wav \
  --out docs/video-vox/saida/audio/trilha --pace 1.0 --pad 0 --events docs/video-vox/eventos-trilha.json
docs/video-vox/mixa.sh
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html \
  --audit 0.9,2.6,5.2,9.9,12.8,16.6,18.6,20.4 --out docs/video-vox/saida/audit-8-quadros.jpg
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html \
  --audio docs/video-vox/saida/audio/mix-com-trilha.wav --duration 21.1 --out docs/video-vox/saida/sp-vox-com-trilha.mp4
```

## Os cortes

| tempo | modo da skill | o que aparece | fala |
|---|---|---|---|
| 0–6,55 | A, satélite inclinado, **um plano só** | descida Brasil → estado → cidade (chega em 3,3 s); o contorno do estado acende e depois se apaga quando o da cidade acende; pino "São Paulo" e, sobre o mesmo mapa, "12,2 milhões de moradores" | frase a inteira |
| 6,55–11 | C, foto + palavras | foto da cidade; "De cada R$ 100, R$ 22 educação, R$ 22 saúde" palavra por palavra | "De cada R$ 100…" |
| 11–14,2 e 14,2–17,7 | A + caixas | satélite da cidade; a barra de R$ 100 se enche e entram as caixas | "R$ 14… R$ 11… R$ 9…" |
| 17,7–21,1 | E, número grande | "O resto: R$ 22" sobre o satélite tingido de vermelho | "O resto se dividiu…" |

Notas:
- Os números vêm de `dados.json` (Educação 22, Saúde 22, Aposentadorias 14, Transporte 11, Ruas e praças 9;
  "Outras áreas" = 100 − 78 = 22, que bate com a soma das 9 áreas menores).
- Nas caixas usei as palavras da narração ("Educação", "Transporte"), não "Escola" e "Ônibus": a função
  Transporte inclui mais que ônibus, e a caixa não deve dizer mais do que o dado.
- Os tempos vêm do `tempos-sao-paulo.json` (Whisper), deslocados −13,15 s na frase c. O `--analyze` da skill
  (silencedetect, que soma 0,18 s) mostrou que o Whisper adianta "R$ 14" em ~0,2 s; corrigi esse ponto à mão.
- A legenda de baixo só aparece na abertura; nos outros o texto da tela já é a fala.
- A primeira versão cortava em 1,75 s e 3,3 s e punha o atlas de papel (modo B) em "A cidade tem 12,2 milhões".
  Trocamos por uma descida contínua: a fala continua o mesmo assunto, e o corte quebrava a ida até a cidade.
  Na abertura os três satélites (Brasil z6, estado z8, cidade z11) ficam no mesmo espaço, um sobre o outro,
  com a borda esfumada e a opacidade pela distância da câmera. O código do atlas está no commit 564e6215.
- Nas cenas da cidade, o satélite do estado fica num plano por baixo do da cidade, para a câmera inclinada
  não mostrar a borda do mosaico (a regra de "bleed" da skill).

## Créditos e licenças (conferir antes de publicar)

- **Esri World_Imagery e World_Shaded_Relief**: crédito na tela ("Satélite: Esri, Maxar, Earthstar Geographics
  e GIS User Community"; o relevo só entrava no atlas da primeira versão). Os mosaicos foram baixados direto do servidor de tiles, fora do
  ArcGIS. **Os termos da Esri (Esri Master License Agreement, página do item World_Imagery) precisam ser
  conferidos para uso em vídeo de rede social antes de publicar**; não achei texto da Esri que libere isso
  de forma clara.
- Alternativa com licença clara: **Sentinel-2 cloudless da EOX, camada de 2016, CC BY 4.0**
  (crédito: "Sentinel-2 cloudless – https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus
  Sentinel data 2016)"). As camadas de 2018 em diante são CC BY-NC-SA 4.0 (não comercial e compartilha igual).
  A resolução é de 10 m: serve para Brasil, estado e cidade grande; para bairro fica borrado.
- Relevo alternativo sem Esri: dá para fazer o sombreado a partir do SRTM/Copernicus DEM (domínio público /
  licença Copernicus), com `gdaldem hillshade`.
- **Foto**: "Sao Paulo Brazil Skyline Aerial, December 2024", de Spicypepper999, **CC0**, Wikimedia Commons
  (https://commons.wikimedia.org/wiki/File:Sao_Paulo_Brazil_Skyline_Aerial,_December_2024.jpg). O crédito vai
  na tela mesmo sem ser exigido.
- Contornos: IBGE (via `geo.js` do vídeo atual). Dados: Tesouro Nacional (DCA), como no site.
- Trilha: sintetizada localmente pelo `mix_vox_audio.py` (sem amostras de terceiros).

## Render

- Mac M1 Pro, Chrome com ANGLE/Metal: 633 quadros (21,1 s a 30 fps) em 43 s, ou 0,068 s por quadro.
  O `--audit` de 8 quadros leva ~6 s. Um vídeo inteiro de 80 s levaria ~2,5 min.
- WebGL em software (SwiftShader, `--gl swiftshader`), testado no mesmo Mac: 0,69 s por quadro, ~11× mais
  lento, e o quadro sai igual. Para 21 s, ~7 min; para 80 s, ~28 min (numa caixa Linux o número muda com a CPU).
- Linux sem GPU (caixa mao): o Chrome roda o WebGL em software com `--gl swiftshader` (SwiftShader). A cena é
  leve para a GPU (um plano texturizado); o custo está no 2D (redesenhar a textura 2048² com filtro a cada
  quadro) e no screenshot. Fontes: a cena usa Helvetica Neue, que não existe no Linux; lá cairia em Arial —
  trocar por uma fonte do projeto (Inter/Archivo) antes de automatizar.
