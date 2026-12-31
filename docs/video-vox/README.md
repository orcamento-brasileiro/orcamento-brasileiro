# "Sua Cidade" no estilo Vox: o molde de todas as cidades (11/12/2026)

O vídeo de São Paulo (versão 2, abaixo) virou o molde: `cidade.py <código IBGE>` gera roteiro, mapas, foto e cena de
qualquer cidade a partir dos dados do site, sem nada escrito à mão para a cidade. Decisões de 11/12: satélite Esri
sem crédito na tela; foto do Wikimedia escolhida sozinha, só com licença livre; o agente da caixa mao fica pausado
(`~/work/sua-cidade/PAUSADO`) até ele trocar para este molde.

```bash
cd docs/video-vox
(cd ../../pipeline && uv run python ../docs/video-vox/aluno.py --todas 2025)   # uma vez por ano: gasto por aluno de todas
uv run --no-project --script cidade.py 1302603          # Manaus → saida/cidades/am-manaus/ (imprime o roteiro)
./voz_caixa.sh saida/cidades/am-manaus                   # voz Schedar + tempos do Whisper, na caixa mao
./video.sh saida/cidades/am-manaus                       # pausa, trilha, mix e saida/cidades/am-manaus/am-manaus.mp4
node render_vertical.mjs --html saida/cidades/am-manaus/index.html \
  --audit $(node audita.mjs saida/cidades/am-manaus) --out saida/cidades/am-manaus/audit.jpg   # folha para conferir
```

| arquivo | o que faz |
|---|---|
| `cidade.py` | dados da cidade (os mesmos do vídeo publicado + água/esgoto, gasto por aluno, receita por origem da DCA), roteiro com as variantes (sobrou pouco ou muito, acima ou abaixo das outras, sem dívida, sem Capag, sem emendas, sem salário do prefeito; salário do prefeito pela posição só entre os 10 maiores ou menores, no resto perto, acima ou abaixo do salário do meio), prefeitura pelo OpenStreetMap (Overpass, prédio dentro do município, nunca a Câmara), centro e foto pelo Wikidata, mosaicos Esri (estado, cidade, bairro e prédio), e a cena |
| `molde.html` | a cena genérica: `{{marcas}}` (âncoras na fala que dependem do roteiro), blocos `<!--se:x-->` que somem quando a cidade não tem a parte, e a câmera de SP levada para a cidade (escala pelo tamanho da cidade e do estado) |
| `icones.py` | os desenhos das áreas (escola, hospital, aposentado, ônibus, praça, aluno e mais 12) |
| `voz_caixa.sh` | manda o `roteiro.json` para a caixa mao, grava e traz `voz/` (só regrava se o roteiro mudou) |
| `voz_vox.py` | o `voz.py` do agente com a conferência mais justa ("pra" = "para", "12º", "97%"); sem isso o Whisper recusava áudio certo |
| `video.sh` | depois da voz: `cidade.py --audio`, eventos da trilha, trilha da skill, `mixa.sh <pasta>` e o mp4 |
| `audita.mjs` | os instantes da folha de contato de uma cidade, tirados das marcas |
| `aluno-todas-2025.json` | gasto por aluno (com conveniadas) de 5.509 cidades e a mediana de cada faixa |

Fontes da cena (11/12): Nimbus Sans (URW, o Helvetica livre; pacote Debian `fonts-urw-base35`) e Source Serif 4
(Google Fonts, OFL), em `cena/assets/fontes/` (fora do git), carregadas pela própria cena: o vídeo sai igual no Mac e na caixa.

Na caixa mao: `caixa/produzir_vox.sh <ibge>` faz o mesmo que o `produzir.sh` do agente (mesmos códigos de saída e a
mesma pasta em `prontos/`), com o olho lendo `caixa/agente/olhar.md`; `caixa/dia.sh` é o dia.sh do agente chamando ele.
Instalado em `~/work/sua-cidade/codigo/vox/` (com `comum/` = brasil.jpg, sat_meta.js, three.min.js e fontes/). **Ainda
não ligado**: em 11/12 o render em software (SwiftShader, 2 núcleos) levou 4,4 s por quadro, ~5 h por vídeo.

Foto: primeiro a do Wikidata (P18); se não servir (PNG, colagem, estreita), uma busca por vista da cidade no Commons.
Só entra JPEG deitado, largo, de 1990 para cá, com CC0, domínio público, CC BY ou CC BY-SA; `foto.json` guarda
arquivo, autor e licença, e CC BY/BY-SA levam o crédito pequeno no canto da foto (a licença exige). Sem foto boa,
o corte da pergunta "E para onde foi?" fica sem foto.

---

# São Paulo, o vídeo que virou o molde (10/12/2026)

**Versão 2**: roteiro novo (`roteiro-sp-v2.json`) com o trecho de onde vem o dinheiro e frases reescritas, voz nova
(Schedar, conferida pelo Whisper), 121 s. A receita por origem vem do Siconfi (DCA Anexo I-C), pelo `prepara.py`.

O vídeo de São Paulo inteiro (~80 s, frases a–h, a mesma narração do vídeo publicado), refeito em 1080×1920
com o estilo de mapa explicativo da skill **finn-vox-maps**. Começou como teste de ~21 s (frases a e c,
commits 564e6215 e 288cdf5c) e virou o vídeo completo. É só um teste: nada foi publicado.

## De onde veio a skill

- Origem: `~/Desktop/Apresentação Fribra/finn-vox-maps` (não instalada como skill; não rodei nada lá dentro).
- Cópia de trabalho: `docs/video-vox/skill/`, fora do git (ver `.gitignore`), com `npm install`
  (`puppeteer-core`, que usa o Chrome já instalado) e `three@0.149.0` (`--no-save`), de onde sai o `three.min.js`.
- Da skill usei sem mudar: `scripts/stitch_maps.py` (mosaicos Esri), `scripts/mix_vox_audio.py`
  (`--analyze` para conferir os tempos e a trilha sintetizada).
- O que está no git é código nosso. O `render_vertical.mjs` e as cenas (`molde.html` e `cena/sp-vox.html`) começaram
  como adaptação de arquivos da skill, que não diz a licença, e as partes que vinham dela foram reescritas em
  31/12/2026: o render inteiro e, nas cenas, o palco, o mapa em 3D, a câmera, os contornos, a rota, os pinos e os
  desenhos deles. O estilo (cores, tamanhos, tempos) continua o mesmo. Não trazer de volta trecho da skill.

## Arquivos (os que estão no git)

| arquivo | o que faz |
|---|---|
| `prepara.py` | copia a narração real (voz Schedar) com folga até 79,8 s, passa os tempos do `tempos-sao-paulo.json` para `tempos.js`, tira um ponto de cada uma das 44 cidades da faixa (do `municipios.json` e `municipios.geojson` do site), copia `geo.js`, `dados.json` e o three.js para `cena/assets/`, confere os números das caixas |
| `mapas-sp.json` | recortes dos mosaicos Esri: Brasil (z6), estado (z8), cidade (z11) e centro (z16, em volta do Edifício Matarazzo, sede da prefeitura) |
| `cena/sp-vox.html` | a cena inteira: textos declarados no HTML (`data-in` = quando entra), câmera por quadros-chave, `window.renderAtTime(t)` determinístico |
| `eventos-trilha.json` | folhas, toques e um grave baixo nos cortes, para a trilha da skill |
| `mixa.sh` | mistura voz + trilha baixinha (com sidechain, como o `produzir.sh`) e a versão só com voz |
| `roteiro-proposta.md` | o porquê do roteiro novo: trecho de onde vem o dinheiro e frases reescritas |
| `aluno.py` | gasto em educação por aluno contando as creches e escolas conveniadas (Censo Escolar, aba 1.3), para a cidade e as do mesmo porte |
| `aluno-3550308-2025.json` | o resultado do aluno.py para São Paulo |
| `emenda.py` | troca uma frase da narração por outra gravada sozinha, com as mesmas pausas |
| `roteiro-sp-v2.json` | o roteiro novo (frases a, b, r, c–h), no formato do `voz.py` |
| `render_vertical.mjs` | `--info` (duração e sons da trilha), `--audit` (folha de quadros para conferir) e o vídeo; `--gl swiftshader` para Linux sem GPU. Usa o `puppeteer-core` instalado aqui ou em `skill/` |

Fica fora do git: `skill/`, `cena/assets/` (mosaicos, foto, cópias dos dados) e `saida/`.

## Como refazer

A voz sai na caixa mao (lá ficam a chave do OpenRouter e o `voz.py`/`tempos_whisper.py` do agente), numa pasta à parte:

```bash
ssh claude@claude-browser 'mkdir -p ~/work/sua-cidade/teste-vox'
scp docs/video-vox/roteiro-sp-v2.json claude@claude-browser:work/sua-cidade/teste-vox/roteiro.json
ssh claude@claude-browser 'cd ~/work/sua-cidade/teste-vox && export PATH=$HOME/.local/bin:$PATH && set -a && . ~/.config/orcamento-br/openrouter.env && set +a &&
  uv run --no-project --script ../codigo/voz.py roteiro.json narracao.wav &&
  uv run --no-project --script ../codigo/tempos_whisper.py roteiro.json narracao.wav tempos.json medium'
mkdir -p docs/video-vox/saida/voz-v2
for f in narracao.wav tempos.json; do scp claude@claude-browser:work/sua-cidade/teste-vox/$f docs/video-vox/saida/voz-v2/; done
```

Depois, no Mac:

```bash
# a frase d foi regravada sozinha (roteiro só com ela) e emendada no lugar da antiga:
python3 docs/video-vox/emenda.py docs/video-vox/saida/voz-v2 d saida/voz-d2/narracao-d2.wav saida/voz-d2/tempos-d2.json docs/video-vox/saida/voz-v4
(cd pipeline && uv run python ../docs/video-vox/aluno.py)   # gasto por aluno com as conveniadas → aluno-3550308-2025.json
python3 docs/video-vox/prepara.py --voz docs/video-vox/saida/voz-v4 --respiro r:1.0   # 1 s a mais depois da frase r
python3 -I docs/video-vox/skill/scripts/stitch_maps.py --config docs/video-vox/mapas-sp.json --out docs/video-vox/cena/assets
# foto: ver "Créditos" abaixo (baixada à mão do Wikimedia Commons para cena/assets/foto_sp.jpg)
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html --info docs/video-vox/saida/info.json
#   (a cena calcula a duração e os eventos da trilha; copie info.json → eventos para eventos-trilha.json)
python3 -I docs/video-vox/skill/scripts/mix_vox_audio.py --vo docs/video-vox/saida/audio/narracao.wav \
  --out docs/video-vox/saida/audio/trilha --pace 1.0 --pad 0 --events docs/video-vox/eventos-trilha.json
docs/video-vox/mixa.sh
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html --audit 6,13.8,23,31.5,50.8,74.5,101.8,120.5 --out docs/video-vox/saida/audit.jpg
node docs/video-vox/render_vertical.mjs --html docs/video-vox/cena/sp-vox.html \
  --audio docs/video-vox/saida/audio/mix-com-trilha.wav --out docs/video-vox/saida/sp-vox-v2-com-trilha.mp4
```

Os tempos da cena são **âncoras na fala**, não segundos: `data-in="r:61"` é quando a frase r diz "61", `"c:22#2"` a 2ª vez
que a frase c diz "22", `"b|r"` o meio da pausa entre b e r, `"b:dá-0.3"` 0,3 s antes. Trocar a voz (ou o roteiro, desde
que as palavras-âncora continuem) não pede mexer em número nenhum; uma âncora que sumiu da fala dá erro no render.

## Os cortes (versão 2: roteiro novo, 121 s)

| frase | o que aparece |
|---|---|
| a | descida contínua Brasil → estado → cidade; contornos do estado e da cidade; pinos "São Paulo" e "12,2 milhões de moradores" |
| b | a câmera desce até o prédio da prefeitura (satélite z16): "recebeu R$ 112,3 bi", "quase tudo", "sobraram R$ 75 milhões"; sobe para "R$ 9.202 por morador"; sobe até o Brasil cinza, as 44 cidades com mais de 500 mil moradores acendem, "1,5 vez" e as barras |
| r (nova) | "De onde veio esse dinheiro?" e a barra "de cada R$ 100 que entraram": na cidade, R$ 61 dos impostos dela (ISS, IPTU); a câmera sobe ao estado, que acende: R$ 11 (ICMS, IPVA) e R$ 7 do Fundeb; sobe ao Brasil, com Brasília e a rota até São Paulo: R$ 4 do governo federal |
| c | foto + "E para onde foi? De cada R$ 100 gastos…"; depois, para cada área, um desenho animado (escola, hospital, aposentado, ônibus, praça) com o valor, enquanto a barra do que saiu enche embaixo; "Os outros R$ 22" no vermelho |
| d | "E a cidade, como está?"; gasto por aluno (R$ 25.273, com as creches conveniadas) contra o das outras grandes (R$ 15.069), em barras; nota das escolas 5,8; cartões de água encanada, esgoto e internações com selo (a frase dos bebês saiu em 10/12) |
| e | prefeitura no vermelho: "deve R$ 19,8 bi"; barra de 20% com o limite do Senado de 120%; selo da nota B do Tesouro |
| f | Brasil cinza com a rota Congresso → São Paulo; "R$ 362 milhões"; barras R$ 30 × R$ 86 e "MENOS DA METADE" |
| g | desce até a prefeitura: "R$ 40.824 por mês, antes dos descontos"; "2º" e 36 quadradinhos |
| h | a barra do que saiu volta com a pergunta e fica até o fim; em cima, "Deixa nos comentários", "Comenta e segue: a sua cidade pode ser a próxima" (15/12), a marca e o mote (sem tela verde) |

A primeira versão (narração do vídeo publicado, 79,8 s, frases a–h) está no commit c0d5228e.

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
