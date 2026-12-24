# Aplicativo de celular

O site inteiro dentro de um aplicativo, com a cidade da pessoa a um toque e um aviso quando chega algo novo. Para Android (`android/`) e iPhone (`ios/`).

- **As páginas** são as do próprio site, abertas na hora em `orcamentobrasileiro.com.br` (`Paginas.java`): o que muda no site muda aqui, sem versão nova do aplicativo. Link para fora abre no navegador.
- **A barra de baixo** (Início, Cidade, Menu, Avisos, Enviar) é do aplicativo (`MainActivity.java`). "Menu" abre o ☰ do próprio site.
- **As telas do aplicativo** (`src/`): as boas-vindas, com a escolha da cidade e dos avisos, "Para você" e "não deu para abrir". São páginas simples, sem framework, dentro do [Capacitor](https://capacitorjs.com), e funcionam sem internet. O resto precisa de internet.
- **"Para você"** é o começo do aplicativo: botões que levam direto ao assunto na página da cidade, do estado e do governo federal (`src/assuntos.js` diz onde cada um está no site). As escolhas ficam só no aparelho (`src/dados.js`), sem conta. Todo mundo começa com os assuntos mais comuns; quem quiser troca em "Mudar o que aparece aqui".
- **"Entrar no dinheiro"** (`src/dinheiro.js`) é como o aplicativo mostra a cidade, em vez da página do site. A tela é uma pilha de R$ 100, cada faixa com a altura do que vale; tocar numa faixa entra nela, que se divide de novo sem trocar de conta. Depois vêm as mesmas perguntas, uma resposta por tela: é muito ou pouco, dá resultado, quem recebe, onde sou atendido. A pergunta sem dado naquela cidade some. Por enquanto só a **Saúde** abre assim: as outras áreas e as tabelas levam à página da cidade no site, e a cidade sem arquivo também.
- **Os dados dela** são um arquivo por cidade, com as frases prontas, feito por `node scripts/dinheiro.mjs <pasta>` (40 segundos para o país todo). O script usa as próprias contas do site (`site/src/lib`, com os dados de `site/public/data`), então os números são os mesmos da página. **Ainda não estão no bucket**: até lá, o aplicativo não acha o arquivo e abre o site. Para ir ao ar falta enviar para `explorador/aplicativo/v1/dinheiro/`, refazer junto com o site e deixar o bucket responder ao endereço do aplicativo (`orcamento://app` e `https://localhost`), porque hoje ele só responde ao do site.
- **Planilha e PDF** (`Planilhas.java`): o Android não salva sozinho um arquivo feito na página. O site entrega o arquivo, que vai para Downloads, ou a folha, que vai para a impressão. É só isso que o site pode pedir ao aparelho; nada do Capacitor fica ao alcance dele.
- **O aviso** é feito pelo próprio aparelho: uma vez por dia ele baixa o arquivo da cidade e compara com o que já foi visto (`Conferir.java`, `Novidade.java`). Não há conta nem cadastro, e nenhum servidor nosso guarda quem usa ou que cidade escolheu. No máximo um aviso por semana. Por enquanto só há aviso da cidade; os do estado e do governo federal ainda não existem. Tocar nele abre a página da cidade.
- **Os dados do aviso** são um arquivo pequeno por cidade, feito por `uv run aplicativo` ([aplicativo.py](../pipeline/src/orcamento_pipeline/aplicativo.py)), em `explorador/aplicativo/v1/<código IBGE>.json` no bucket.

No iPhone é tudo igual, com as mesmas telas de `src/`, menos isto:

- Não há Capacitor nem outra dependência: a página, a barra e os avisos são do próprio iPhone (`Tela.swift`, `Ponte.swift`).
- **O aviso** segue a mesma regra (`Conferir.swift`, `Novidade.swift`), mas quem decide a hora de conferir é o iPhone. Para quem abre pouco o aplicativo, pode demorar dias; por isso ele também confere ao ser aberto, uma vez por dia. Aviso com hora certa pediria um servidor nosso.
- **Planilha e PDF** vão para a janela de compartilhar, onde há "Salvar em Arquivos", e para a impressão.
- Voltar é arrastar da beirada da tela, como no Safari.

O site reconhece o aplicativo pelo fim do user agent: `OrcamentoApp/<versão>`.

## Rodar no computador

```bash
npm install
```

```bash
npm run dev
```

Para ver "Entrar no dinheiro", faça os arquivos em `public/din` (fora do git) e rode com `VITE_DINHEIRO=./din`.

No computador aparecem só as telas do aplicativo; o site dentro dele e a barra só existem no aparelho.

```bash
npm test
```

`node scripts/cidades.mjs` refaz a lista de cidades que vai dentro do aplicativo.

## Montar para Android

Precisa do Java 21 (`JAVA_HOME`) e do Android SDK (`ANDROID_HOME`).

```bash
npm run android
```

```bash
./android/gradlew -p android testDebugUnitTest assembleDebug
```

O arquivo fica em `android/app/build/outputs/apk/debug/`.

Para ver no aparelho o site que está no computador, monte com `VITE_SITE=http://localhost:4321 npm run android` e `./android/gradlew -p android -Psite=http://localhost:4321 assembleDebug`, e rode `adb reverse tcp:4321 tcp:4321`.

Para testar os avisos no aparelho com os dados do computador, rode `uv run aplicativo`, monte com `VITE_DADOS=http://localhost:4377 npm run android`, deixe `python3 -m http.server 4377 --directory data/publico/aplicativo/v1` ligado e rode `adb reverse tcp:4377 tcp:4377`. Só a versão de teste aceita esse endereço.

Na versão de teste, este comando faz o aplicativo esquecer um mês e conferir na hora, para o aviso aparecer com os dados de verdade:

```bash
adb shell am broadcast -n br.com.orcamentobrasileiro.app/.TestarAviso --es esquecer 2026-12
```

## Montar para iPhone

Precisa do Xcode 16 ou mais novo, com um simulador instalado (o ícone não monta sem ele).

```bash
npm run iphone
```

Depois, abrir `ios/Orcamento.xcodeproj` no Xcode. Para ver o site que está no computador, monte com `VITE_SITE=http://localhost:4321 npm run iphone` e mude `SITE` para o mesmo endereço nos ajustes do projeto.

Em cada PR, o GitHub monta os dois, usa o do iPhone num simulador e guarda as imagens das telas (.github/workflows/aplicativo.yml).

Os testes da regra do aviso rodam no computador, sem simulador:

```bash
npm run teste-iphone
```
