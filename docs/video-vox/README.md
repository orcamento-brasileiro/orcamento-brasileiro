# "Sua Cidade" de São Paulo no estilo Vox (10/12/2026)

O vídeo de São Paulo inteiro (~80 s, frases a–h, a mesma narração do vídeo publicado), refeito em 1080×1920
com o estilo de mapa explicativo da skill **finn-vox-maps**. Começou como teste de ~21 s (frases a e c,
commits 564e6215 e 288cdf5c) e virou o vídeo completo. É só um teste: nada foi publicado.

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
| `prepara.py` | copia a narração real (voz Schedar) com folga até 79,8 s, passa os tempos do `tempos-sao-paulo.json` para `tempos.js`, tira um ponto de cada uma das 44 cidades da faixa (do `municipios.json` e `municipios.geojson` do site), copia `geo.js`, `dados.json` e o three.js para `cena/assets/`, confere os números das caixas |
| `mapas-sp.json` | recortes dos mosaicos Esri: Brasil (z6), estado (z8), cidade (z11) e centro (z16, em volta do Edifício Matarazzo, sede da prefeitura) |
| `cena/sp-vox.html` | a cena inteira: textos declarados no HTML (`data-in` = quando entra), câmera por quadros-chave, `window.renderAtTime(t)` determinístico |
| `eventos-trilha.json` | folhas, toques e um grave baixo nos cortes, para a trilha da skill |
| `mixa.sh` | mistura voz + trilha baixinha (com sidechain, como o `produzir.sh`) e a versão só com voz |
| `roteiro-proposta.md` | roteiro novo proposto: trecho de onde vem o dinheiro e frases reescritas (ainda não gravado) |
| `render_vertical.mjs` | `--audit` (folha de 8 quadros) e o vídeo; `--gl swiftshader` para Linux sem GPU |

Fica fora do git: `skill/`, `cena/assets/` (mosaicos, foto, cópias dos dados) e `saida/`.

## Como refazer

```bash
python3 docs/video-vox/prepara.py
python3 -I docs/video-vox/skill/scripts/stitch_maps.py --config docs/video-vox/mapas-sp.json --out docs/video-vox/cena/assets
# foto: ver "Créditos" abaixo (baixada à mão do Wikimedia Commons para cena/assets/foto_sp.jpg)
python3 -I docs/video-vox/skill/scripts/mix_vox_audio.py --vo docs/video-vox/saida/audio/narracao.wav \
  --out docs/video-vox/saida/audio/trilha --pace 1.0 --pad 0 --events docs/video-vox/eventos-trilha.json
docs/video-vox/mixa.sh
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html \
  --audit 2.2,9.6,18.8,28.5,45.8,55.0,61.0,78.5 --out docs/video-vox/saida/audit-8-quadros.jpg
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html \
  --audio docs/video-vox/saida/audio/mix-com-trilha.wav --duration 79.8 --out docs/video-vox/saida/sp-vox-inteiro-com-trilha.mp4
```

## Os cortes

| tempo | o que aparece | fala |
|---|---|---|
| 0–6,4 | descida contínua Brasil → estado → cidade; contorno do estado e depois o da cidade; pinos "São Paulo" e "12,2 milhões de moradores" | a |
| 6,4–11,9 | a câmera segue descendo até o prédio da prefeitura (satélite z16); "recebeu R$ 112,3 bi", "gastou quase tudo", "sobraram R$ 75 milhões" | b |
| 11,9–15 | sobe de volta à cidade; "R$ 9.202 por morador" | b |
| 15–19,7 | sobe até o Brasil, que fica cinza; as 44 cidades com mais de 500 mil moradores acendem em onda; "R$ 150 para cada R$ 100"; barras SP × a do meio | b |
| 19,7–33,7 | foto + palavras; a barra de R$ 100 com as caixas; "O resto: R$ 22" (como no teste) | c |
| 33,7–46,5 | voo baixo sobre a cidade; "E a cidade, como está?"; nota das escolas 5,8 (PERTO de 5,9); cartões de bebês, esgoto e internações com selo | d |
| 46,5–55,7 | de novo a prefeitura, tingida de vermelho: "deve R$ 19,8 bi"; barra de 20% da receita com o limite de 120%; selo da nota B do Tesouro | e |
| 55,7–64,4 | Brasil cinza com a rota Congresso → São Paulo; "R$ 362 milhões em emendas"; barras R$ 30 × R$ 86, carimbo "MENOS DA METADE" | f |
| 64,4–71,4 | desce até a prefeitura; "R$ 40.824 por mês"; "2º" e uma fileira de 36 quadradinhos com o 2º aceso | g |
| 71,4–79,8 | a barra de R$ 100 volta com a pergunta; a câmera sobe para o Brasil e entra o cartão verde: comentários, "segue a página", o mote e a marca | h |

Notas:
- Os números vêm todos de `dados.json` (nada escrito à mão no HTML; selos PERTO/ACIMA/ABAIXO calculados).
  Caixas: Educação 22, Saúde 22, Aposentadorias 14, Transporte 11, Ruas e praças 9; "Outras áreas" = 100 − 78 = 22.
- Nas caixas usei as palavras da narração ("Educação", "Transporte"), não "Escola" e "Ônibus": a função
  Transporte inclui mais que ônibus, e a caixa não deve dizer mais do que o dado.
- Os tempos vêm do `tempos-sao-paulo.json` (Whisper). O `--analyze` da skill (silencedetect, que soma 0,18 s)
  mostrou que o Whisper adianta "R$ 14" em ~0,2 s; corrigi esse ponto à mão.
- "Parecidas": 44 cidades na faixa de mais de 500 mil moradores (São Paulo e as 43 de `n_parecidas`). No
  `municipios.json` o Distrito Federal tem o código "53", e no geojson "5300108"; o `prepara.py` casa os dois.
- A legenda de baixo só aparece na abertura; nos outros cortes o texto da tela já é a fala.
- Os quatro satélites (Brasil z6, estado z8, cidade z11, centro z16) ficam no mesmo espaço, um sobre o outro,
  com a borda esfumada e a opacidade pela distância da câmera; por isso a câmera pode ir do país até o prédio
  sem corte. O código do atlas de papel (modo B), que saiu da abertura, está no commit 564e6215.

## Créditos e licenças (conferir antes de publicar)

- **Esri World_Imagery**: sem crédito na tela (decisão de 10/12: na tela vai só a fonte dos dados). Os mosaicos foram baixados direto do servidor de tiles, fora do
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
  (https://commons.wikimedia.org/wiki/File:Sao_Paulo_Brazil_Skyline_Aerial,_December_2024.jpg). Sem crédito na tela (CC0 não exige).
- Contornos: IBGE (via `geo.js` do vídeo atual). Dados e fontes no rodapé de cada corte, os mesmos do vídeo
  publicado: Tesouro Nacional (Siconfi, DCA, RGF, Capag), INEP, Ministério da Saúde, IBGE, CGU, folha da prefeitura.
- Pontos de lugar: Edifício Matarazzo e Congresso Nacional geocodificados no Nominatim (OpenStreetMap, ODbL);
  só a coordenada, nenhum mapa do OSM aparece.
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
