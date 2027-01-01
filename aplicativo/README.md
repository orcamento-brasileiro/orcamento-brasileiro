# Aplicativo de celular

O dinheiro da cidade e do estado em telas feitas para o celular, com o resto do site dentro do aplicativo e um aviso quando chega algo novo. Para Android (`android/`) e iPhone (`ios/`).

- **O governo federal, os políticos, o mapa e as outras páginas** são os do próprio site, abertos na hora em `orcamento.com.br` (`Paginas.java`): o que muda no site muda aqui, sem versão nova do aplicativo. Link para fora abre no navegador.
- **A barra de baixo** (Início, Cidade, Menu, Avisos, Enviar) é do aplicativo (`MainActivity.java`). "Menu" abre o ☰ do próprio site.
- **As telas do aplicativo** (`src/`): as boas-vindas, com a escolha da cidade e dos avisos, "Para você" e "não deu para abrir". São páginas simples, sem framework, dentro do [Capacitor](https://capacitorjs.com), e funcionam sem internet. A cidade e o estado também abrem sem internet depois da primeira vez, porque o último arquivo de cada tipo fica no aparelho (`src/dados.js`). As páginas do site precisam de internet.
- **"Para você"** é o começo do aplicativo: botões que levam direto ao assunto da cidade, do estado e do governo federal (`src/assuntos.js` diz onde cada um está, no aplicativo ou no site). As escolhas ficam só no aparelho (`src/dados.js`), sem conta. Todo mundo começa com os assuntos mais comuns; quem quiser troca em "Mudar o que aparece aqui".
- **A cidade** fica inteira no aplicativo, sem abrir o site. `src/dinheiro.js` é a entrada: uma pilha de R$ 100, cada faixa com a altura do que vale. Tocar numa faixa entra na área, que se divide de novo sem trocar de conta, e depois vêm as mesmas perguntas, uma resposta por tela: é muito ou pouco, dá resultado, mudou com os anos, quem recebe. A pergunta sem dado naquela cidade some.
- **Todas as outras perguntas da página da cidade** estão em `src/perguntas.js`: em "Tudo sobre a cidade", por assunto ou pela busca, e em cada área, nas que são dela. Cada pergunta é uma tela, com a resposta primeiro. As emendas (com escolha de ano) e os contratos (com escolha de tipo) abrem inteiros, um por um, com busca. `src/pecas.js` desenha cada tipo de pedaço (medida, lista, colunas de anos, quadro…) e `src/telas.js` cuida do voltar e da "Próxima". O governo federal ainda abre no site.
- **O estado e Brasília** usam as mesmas telas da cidade. `src/lugar.js` diz de quem é a tela pelo endereço (`#/dinheiro` é a cidade, `#/estado/dinheiro` é o estado dela) e guarda as palavras que mudam: quem gasta, com quem se compara. Brasília é cidade e estado ao mesmo tempo: as telas são uma só, sem comparação, com as perguntas das duas páginas do site. Os contratos do estado, um por um, ainda só estão no site.
- **Os dados da cidade** são feitos por `node scripts/dados.mjs <pasta> [código IBGE…]` (uns 15 minutos e 8 GB de memória para o país todo; com `JUNTOS=1`, 4 GB e o dobro do tempo). Por cidade: `<ibge>.json` (a pilha e as áreas), `tudo/<ibge>.json` (as perguntas), `anos/<ibge>.json` (os outros anos), `emendas/<ibge>.json` (com `EXTRAS`, a pasta com os arquivos de emendas por cidade) e `contratos/<ibge>.json`. O script monta a própria página da cidade na memória (`site.mjs`), com os dados de `site/public/data`, e tira dela os textos e os números (`converter.mjs`); as áreas saem das contas de `site/src/lib` (`areas.mjs`). `lapidar.mjs` arruma o texto para uma tela por pergunta, sem mexer nos números. Assim não há uma segunda conta. Um pedaço novo na página que ele não conheça para o script com um erro, em vez de sumir calado.
- **Os dados dos estados e de Brasília** são feitos por `node --max-old-space-size=6000 scripts/estados.mjs <pasta> [siglas…]`, em meio minuto, do mesmo jeito: das páginas do estado montadas na memória. O nome do arquivo é o código do estado no IBGE (`35.json`, `tudo/35.json`, `anos/35.json`); o de Brasília é o da cidade (`5300108`). Vão na mesma pasta das cidades; `dados.mjs` não faz Brasília. O script para se uma pergunta nova da página não tiver assunto em `CAPITULOS`.
- **Os contratos** são feitos antes, por `scripts/contratos.py`, do mesmo arquivo do explorador do site (`contratos-<ano>.parquet`). Os valores que não podem estar certos ficam fora da soma pela regra da página da cidade. A página da cidade também mostra os maiores contratos, com o texto como foi publicado: `contratos.py` escreve os mesmos textos já limpos em `do-site.json`, e `dados.mjs` os põe no lugar (sem esse arquivo, ele para).
- **Nenhuma pessoa atendida aparece.** O portal nacional publica textos de compra com o nome de quem está doente, foi acolhido ou recebe ajuda. Em `contratos.py`, o texto que fala de alguém assim é trocado inteiro por um neutro, como "Remédio ou tratamento para uma pessoa" (na dúvida, troca). Dos outros saem CPF, identidade, telefone, e-mail, conta de banco e número de processo na Justiça, e o nome de quem foi contratado como pessoa. A regra é a do site, em `pipeline/src/orcamento_pipeline/` (`textos_contratos.py`, `pessoas.py` e `cpf.py`): não há cópia dela aqui. O script para se sobrar algum, e escreve no fim quantos trocou. O CPF das outras listas sai em `cpf.mjs`, que segue a mesma regra de `cpf.py`: mudou um, muda o outro.
- **Telefone e e-mail de pessoas também não.** Alguns textos de emendas e de contratos trazem o celular de quem pediu ou assinou. A regra é uma só, `contatos.py`, no pipeline: ela limpa os arquivos do site, de onde saem os textos das emendas, e os contratos daqui. `semContato` (`cpf.mjs`) é uma segunda conferência, mais simples, e `dados.mjs` para se sobrar algum. O e-mail de um órgão público fica.
- **Conta que pode estar errada**: o site põe um aviso no alto da página; aqui cada pergunta é uma tela, e `lapidar.mjs` (`duvidar`) põe o aviso em cada uma que usa as contas daquele ano, e tira o que não dá para concluir delas.
- **Esses dados ainda não estão no bucket.** Para ir ao ar falta enviar para `explorador/aplicativo/v1/cidades/`, refazer junto com o site e deixar o bucket responder ao endereço do aplicativo (`orcamento://app` e `https://localhost`), porque hoje ele só responde ao do site.
- **Planilha e PDF** (`Planilhas.java`): o Android não salva sozinho um arquivo feito na página. O site entrega o arquivo, que vai para Downloads, ou a folha, que vai para a impressão. É só isso que o site pode pedir ao aparelho; nada do Capacitor fica ao alcance dele.
- **O aviso** é feito pelo próprio aparelho: uma vez por dia ele baixa o arquivo da cidade e compara com o que já foi visto (`Conferir.java`, `Novidade.java`). Não há conta nem cadastro, e nenhum servidor nosso guarda quem usa ou que cidade escolheu. No máximo um aviso por semana. Por enquanto só há aviso da cidade; os do estado e do governo federal ainda não existem. Tocar nele abre a tela da cidade de que ele fala.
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

Para ver a cidade e o estado, faça os arquivos em `public/din` (fora do git) e rode com `VITE_CIDADES=./din`. Por exemplo, para Uberlândia e Minas Gerais: `node scripts/dados.mjs public/din 3170206` e `node --max-old-space-size=6000 scripts/estados.mjs public/din MG`. Para Brasília, só o segundo, com `DF`.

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
