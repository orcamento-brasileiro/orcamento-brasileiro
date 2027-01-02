# Aplicativo de celular

O dinheiro da cidade, do estado e do governo federal em telas feitas para o celular, com o resto do site dentro do aplicativo e um aviso quando chega algo novo. Para Android (`android/`) e iPhone (`ios/`).

- **As páginas dos políticos, as buscas em listas do país inteiro e as outras páginas** são as do próprio site, abertos na hora em `orcamento.com.br` (`Paginas.java`): o que muda no site muda aqui, sem versão nova do aplicativo. Link para fora abre no navegador.
- **A barra de baixo** (Início, Mapa, Participar) é do aplicativo (`MainActivity.java`). Numa página do site aparece mais um botão, Enviar, porque ela não tem o dela; as telas do aplicativo têm o botão de mandar no alto. Nas perguntas a barra some, e no lugar dela ficam as três ações da pergunta: Guardar, De onde vem e Mandar (`barraDeBaixo`, em `src/avisos.js`; cada tela diz ao telefone, ao abrir, se a barra aparece).
- **As telas do aplicativo** (`src/`): as boas-vindas, com a escolha da cidade e dos avisos, o Início e "não deu para abrir". São páginas simples, sem framework, dentro do [Capacitor](https://capacitorjs.com), e funcionam sem internet. A cidade, o estado e o governo federal também abrem sem internet depois da primeira vez, porque o último arquivo de cada tipo fica no aparelho (`src/dados.js`). As páginas do site precisam de internet.
- **O Início** (`src/inicio.js`) é tudo sobre a cidade. No alto fica a busca (`src/busca.js`), numa barra fina, que acha um assunto, uma cidade, um político ou uma obra parada; ela é feita no aparelho, e o que a pessoa escreve não sai dele. Com o ajudante ligado, no iPhone, a barra tem também uma onda, que abre a conversa já ouvindo. Depois, numa linha só, a bandeira e o nome, quanta gente mora ali, a nota e, se houver, quantas perguntas a pessoa guardou. Embaixo, logo acima da barra do aplicativo, outra barra troca entre a cidade, o estado e o país, cada um com a bandeira. O mapa tem a busca e a barra nos mesmos lugares. Os R$ 100 são uma faixa recolhida: um toque mostra as duas áreas maiores, todo o resto e o caminho para a lista inteira, e o aparelho lembra como a pessoa a deixou. Depois vêm os assuntos, todos à vista. Os mais procurados vêm primeiro (`PRIMEIRO`), e antes deles os que a pessoa marcou nos Ajustes. Trocar de lugar não deixa um passo no "voltar". Outra cidade abre na mesma tela, sem a barra dos lugares, em `#/de/<código IBGE>/tudo`, sem trocar a cidade escolhida.
- **A comparação** (`src/comparar.js`) fica dentro de cada assunto: "Comparar com Minas Gerais e o Brasil" abre a cidade, o estado e o país juntos (`#/comparar/saude`). Em cima vem quanto custou para todos os moradores, juntos; embaixo, de onde saem R$ 100 desse dinheiro. Nada aparece por morador, porque pareceria a conta de cada um, e não o dinheiro de todos. Nas dívidas, cada governo vem com a dele inteira; nas emendas e nas obras, uma parte está dentro da outra. `CAPITULOS` (`src/assuntos.js`) diz que assunto do lugar se compara com o quê.
- **O movimento** é só estilo (`src/estilo.css`), sem biblioteca: o desenho pula e as barras crescem quando a pergunta entra, e os desenhos do Início reagem ao dedo. Com "reduzir movimento" ligado no aparelho, nada se mexe.
- **Os Ajustes** (`src/ajustes.js`), no alto do Início, trocam a cidade, os assuntos que vêm primeiro e os avisos, e levam ao resto do site. As escolhas ficam só no aparelho (`src/dados.js`), sem conta.
- **Os números da comparação** são feitos por `node --max-old-space-size=6000 scripts/juntos.mjs <pasta> [código IBGE…]`, em meio minuto: `juntos/<ibge>.json`, um por cidade. Um assunto não se soma com outro: o salário do médico já está na Saúde.
  - Na saúde e na educação cada governo entra só com o dinheiro dele: do gasto da prefeitura sai o que veio do governo federal e do estado (`somar.mjs` tem as linhas), para não contar duas vezes. Salários (sem os aposentados), compras e impostos são o que cada um paga ou cobra direto.
  - O estado e o governo federal entram pela média dos moradores deles ou, na saúde e na educação, pelo que mandaram para a prefeitura, se foi mais do que isso. Sem essa regra, numa cidade pequena com o hospital da região, os três juntos gastariam menos do que a prefeitura sozinha.
  - As partes de R$ 100 dão sempre 100, porque as pessoas somam o que veem.
  - Quando as contas da prefeitura não deixam fazer a conta, ela sai do total e a tela diz por quê (`FALTA`, em `src/comparar.js`); o que os outros dois mandaram para ela continua valendo para a parte deles. Na saúde isso vale também para a parte que dá menos da metade do que a lei manda, ou menos de 60% do que ela declarou ter posto: quase sempre é dinheiro do SUS que chegou e não foi gasto no ano, e mostrar esse número seria acusar sem prova. Nos salários e nas compras, sai a prefeitura que lançou o gasto na linha errada: os salários dão menos da metade do que diz o relatório de pessoal dela, ou quase tudo está como despesa de anos anteriores.
  - Antes, uma vez por ano: `scripts/natureza.py` baixa do Tesouro os salários e as compras de cada governo, e a receita das cidades que entregaram a conta depois (uma hora e meia: a consulta aceita uma por segundo); `scripts/uniao.py` tira os aposentados do fundo que o governo federal paga para Brasília e busca a dívida federal no Banco Central.
  - As emendas são as da página da cidade, e a comparação leva à página de emendas, que vem de outra carga. O script avisa se as duas não batem: refaça o explorador das emendas antes de publicar. Publique `juntos/` sempre com os arquivos da cidade do mesmo dia.
- **A cidade** fica inteira no aplicativo, sem abrir o site. `src/dinheiro.js` é a entrada: uma pilha de R$ 100, cada faixa com a altura do que vale. Tocar numa faixa entra na área, que se divide de novo sem trocar de conta, e depois vêm as mesmas perguntas, uma resposta por tela: é muito ou pouco, dá resultado, mudou com os anos, quem recebe. A pergunta sem dado naquela cidade some.
- **Todas as outras perguntas da página da cidade** estão em `src/perguntas.js`: por assunto ou pela busca, a partir do Início, e em cada área, nas que são dela. Cada pergunta é uma tela, com a resposta primeiro. As perguntas do mesmo assunto ficam lado a lado e passam como nos Stories (`leitura`, em `src/telas.js`): sozinhas, com o dedo, num toque do lado da tela ou no nome da próxima, no pé. A que é maior do que a tela rola para baixo dentro dela. No gráfico de anos e no palpite, o dedo de lado é deles (`touch-action: pan-y`). Só as perguntas passam de lado: listas, abas e mapas, não. As emendas (com escolha de ano) e os contratos (com escolha de tipo) abrem inteiros, um por um, com busca. `src/pecas.js` desenha cada tipo de pedaço (medida, lista, colunas de anos, quadro…) e `src/telas.js` cuida do voltar e de passar as perguntas.
  - **O relógio** (`src/relogio.js`): a barrinha do alto enche no tempo de ler as palavras à vista, de 6 a 25 segundos, e a próxima entra. Segurar o dedo para. Rolar, mexer no gráfico, dar o palpite ou mandar param naquela pergunta; o botão do alto para em todas, e o aparelho lembra. Com "reduzir movimento" ou com o leitor de tela ligado, nada passa sozinho.
  - **Guardar** (`src/guardar.js`, `src/guardadas.js`): a pergunta guardada fica só no aparelho e aparece no Início. O endereço dela diz de que cidade ou estado é (`#/de/<ibge>/…`, `#/uf/<UF>/…`), e ela continua a mesma quando a pessoa troca de cidade.
  - **Mandar** (`src/mandar.js`): uma imagem em pé, de 1080 por 1920, para o Stories ou o Status, com o endereço copiado para a figurinha de link; ou a imagem com o texto e o endereço, para uma conversa. O que não cabe na imagem em pé sai nesta ordem: as explicações, as linhas do fim (numa lista de anos, as do começo) e, por último, a figura. A resposta, o ano e os avisos sobre as contas não saem.
- **O estado e Brasília** usam as mesmas telas da cidade. `src/lugar.js` diz de quem é a tela pelo endereço (`#/dinheiro` é a cidade, `#/estado/dinheiro` é o estado dela) e guarda as palavras que mudam: quem gasta, com quem se compara. Brasília é cidade e estado ao mesmo tempo: as telas são uma só, sem comparação, com as perguntas das duas páginas do site. Os contratos do estado, um por um, ainda só estão no site.
- **Os dados da cidade** são feitos por `node scripts/dados.mjs <pasta> [código IBGE…]` (uns 15 minutos e 8 GB de memória para o país todo; com `JUNTOS=1`, 4 GB e o dobro do tempo). Por cidade: `<ibge>.json` (a pilha e as áreas), `tudo/<ibge>.json` (as perguntas), `anos/<ibge>.json` (os outros anos), `emendas/<ibge>.json` (com `EXTRAS`, a pasta com os arquivos de emendas por cidade) e `contratos/<ibge>.json`. O script monta a própria página da cidade na memória (`site.mjs`), com os dados de `site/public/data`, e tira dela os textos e os números (`converter.mjs`); as áreas saem das contas de `site/src/lib` (`areas.mjs`). `lapidar.mjs` arruma o texto para uma tela por pergunta, sem mexer nos números. Assim não há uma segunda conta. Um pedaço novo na página que ele não conheça para o script com um erro, em vez de sumir calado.
- **O contato da ouvidoria**, em "Apontar um problema", é feito por `node scripts/ouvidorias.mjs <pasta>`, num segundo: `ouvidorias/<ibge>.json`, um por cidade, com o que a prefeitura publica no próprio site ([docs/ouvidorias.md](../docs/ouvidorias.md)). Cidade sem contato não tem arquivo, e a tela oferece a procura na internet.
- **Os dados dos estados e de Brasília** são feitos por `node --max-old-space-size=6000 scripts/estados.mjs <pasta> [siglas…]`, em meio minuto, do mesmo jeito: das páginas do estado montadas na memória. O nome do arquivo é o código do estado no IBGE (`35.json`, `tudo/35.json`, `anos/35.json`); o de Brasília é o da cidade (`5300108`). Vão na mesma pasta das cidades; `dados.mjs` não faz Brasília. O script para se uma pergunta nova da página não tiver assunto em `CAPITULOS`. A página do site só mostra os impostos do estado somados; a pergunta "Que impostos o governo do estado cobra?" é feita aqui, das mesmas contas do Tesouro.
- **O governo federal** usa as mesmas telas, em `#/brasil/…`. Os dados são feitos por `node --max-old-space-size=4000 scripts/federal.mjs <pasta>`, em meio minuto: `brasil.json` e `tudo/brasil.json`, na mesma pasta das cidades.
  - A pilha é o gasto do ano (o empenhado) no explorador do site, sem a dívida antiga trocada por dívida nova. O que o orçamento chama de "encargos especiais" é dividido pelo que é: a dívida, os repasses a estados e cidades, o Banco Central, os empréstimos.
  - As perguntas vêm das páginas do site que já são feitas de perguntas (`PAGINAS`, em `scripts/federal/assuntos.mjs`), convertidas por `paginas.mjs`. Os assuntos que no site são uma tabela ou uma busca (emendas, obras, salários) têm um arquivo cada em `scripts/federal/`, com as contas de `site/src/lib`.
  - `assuntos.mjs` diz em que assunto cada pergunta fica, quais abrem dentro de cada área e os nomes que mudam. `ajustes.mjs` tem o que só uma pergunta precisa: um aviso que tem de ficar à vista, a parte de cada cor de uma barra. Nenhum número é escrito nele nem tirado do tamanho de uma barra. Uma pergunta nova no site sem lugar, uma figura que o aplicativo não desenha ou uma ligação para uma tela que não existe param o script.
  - Nenhum número daqui se soma com os da cidade e do estado: o que o governo federal repassa já está no gasto deles. Quem junta os três é a comparação.
- **Participar** (`src/participar.js`) leva ao que a pessoa pode fazer pela cidade: sugerir o orçamento e apontar um problema.
- **O mapa do dinheiro** (`src/mapas.js`) é um só, que se arrasta e se aproxima com os dedos, do país até a rua, com seis assuntos: a nota, a saúde, a educação, as emendas, as obras paradas e de onde vem o dinheiro. A folha de baixo diz o que as cores querem dizer e o número do lugar que está no meio ou que a pessoa tocou; puxada para cima, mostra a lista. Na cidade da pessoa, o botão "Apontar um problema" começa no lugar em que o mapa está.
  - Quem desenha o país e as cidades é `src/terra.js`, com os contornos que vêm dentro do aplicativo, e por isso abre sem internet. De perto, as ruas (`src/ruas.js`) aparecem por baixo, na mesma medida. De longe, o chão fica pintado num quadro à parte, que só muda de lugar enquanto o dedo arrasta: pintar milhares de cidades a cada passo travaria os telefones mais simples.
  - Os postos e as escolas que aparecem de perto são de `node scripts/pontos.mjs <pasta> <cnes> <escolas> <localidades>`, um arquivo por cidade (`pontos/<ibge>.json`), com o centro dela. Os três arquivos de entrada são públicos: o cadastro do Ministério da Saúde, o Catálogo de Escolas do Inep e as Localidades do IBGE. Sem o arquivo da cidade, o mapa abre do mesmo jeito, sem os pontos.
  - Os números são feitos por `node --max-old-space-size=4000 scripts/mapas.mjs <pasta>`, **depois** das cidades, dos estados e de Brasília, na mesma pasta: `mapa/brasil.json`, `rostos/brasil.json` (as fotos) e `busca/brasil.json` (o que a busca procura).
  - A saúde e a educação de cada cidade são as da tela dela, para o mapa não dizer outra coisa.
- **As notas** (`src/notas.js`) são as do IBDM, o índice do site, e vêm da pergunta que já está em cada cidade: nenhuma conta é feita aqui. Aparecem ao lado do nome da cidade (só o número; um toque diz o que é o IBDM e mostra as seis partes dele), na grade do Início e no alto da Saúde e da Educação, e a pessoa pode desligá-las nos Ajustes. A nota é da vida na cidade, e não do trabalho da prefeitura. No estado e no país, é a da cidade do meio.
- **Sugerir o orçamento** (`src/sugerir.js`): a pessoa divide os R$ 100 da prefeitura do jeito dela. Para pôr num assunto, tira de outro, e a conta fecha sempre em R$ 100. As dívidas e as aposentadorias não podem diminuir. Nada sai do aparelho: o resultado é uma imagem, que ela manda para quem quiser. Quanto vale cada R$ 1 vem de `total`, no arquivo da cidade (`areas.mjs`).
- **Apontar um problema** (`src/apontar.js`, `src/folha.js`, `src/problemas.js`), pelo mapa: as ruas ficam na tela inteira e só a folha de baixo muda, do que a pessoa viu até a foto. A localização só é pedida no toque em "Onde estou"; quem já deixou abre o mapa no lugar, se está na cidade escolhida. Sem o mapa, ela escreve o endereço. No fim, quem cuida, quanto a área gastou e o texto pronto para ela mandar à ouvidoria da prefeitura, com a foto e o prazo da lei. O aplicativo não manda nada sozinho e não guarda o que foi escrito; a foto é redesenhada antes de sair, sem o lugar e a hora que a câmera grava nela.
  - O mapa das ruas (`src/ruas.js`) é do OpenStreetMap, entregue pelo OpenFreeMap. Precisa de internet, e quem entrega o desenho recebe o pedido da região que está na tela. Sem internet, dá para continuar e escrever o endereço.
  - O lugar do aparelho só é pedido quando a pessoa toca em "Usar onde estou" (`AvisosPlugin.java`, `Ponte.swift`), e fica no aparelho.
- **Os contratos** são feitos antes, por `scripts/contratos.py`, do mesmo arquivo do explorador do site (`contratos-<ano>.parquet`). Os valores que não podem estar certos ficam fora da soma pela regra da página da cidade. A página da cidade também mostra os maiores contratos, com o texto como foi publicado: `contratos.py` escreve os mesmos textos já limpos em `do-site.json`, e `dados.mjs` os põe no lugar (sem esse arquivo, ele para).
- **Nenhuma pessoa atendida aparece.** O portal nacional publica textos de compra com o nome de quem está doente, foi acolhido ou recebe ajuda. Em `contratos.py`, o texto que fala de alguém assim é trocado inteiro por um neutro, como "Remédio ou tratamento para uma pessoa" (na dúvida, troca). Dos outros saem CPF, identidade, telefone, e-mail, conta de banco e número de processo na Justiça, e o nome de quem foi contratado como pessoa. A regra é a do site, em `pipeline/src/orcamento_pipeline/` (`textos_contratos.py`, `pessoas.py` e `cpf.py`): não há cópia dela aqui. O script para se sobrar algum, e escreve no fim quantos trocou. O CPF das outras listas sai em `cpf.mjs`, que segue a mesma regra de `cpf.py`: mudou um, muda o outro.
- **Telefone e e-mail de pessoas também não.** Alguns textos de emendas e de contratos trazem o celular de quem pediu ou assinou. A regra é uma só, `contatos.py`, no pipeline: ela limpa os arquivos do site, de onde saem os textos das emendas, e os contratos daqui. `semContato` (`cpf.mjs`) é uma segunda conferência, mais simples, e `dados.mjs` para se sobrar algum. O e-mail de um órgão público fica.
- **Conta que pode estar errada**: o site põe um aviso no alto da página; aqui cada pergunta é uma tela, e `lapidar.mjs` (`duvidar`) põe o aviso em cada uma que usa as contas daquele ano, e tira o que não dá para concluir delas.
- **Esses dados ainda não estão no bucket.** Para ir ao ar falta enviar para `explorador/aplicativo/v1/cidades/`, refazer junto com o site e deixar o bucket responder ao endereço do aplicativo (`orcamento://app` e `https://localhost`), porque hoje ele só responde ao do site.
- **Planilha e PDF** (`Planilhas.java`): o Android não salva sozinho um arquivo feito na página. O site entrega o arquivo, que vai para Downloads, ou a folha, que vai para a impressão. É só isso que o site pode pedir ao aparelho; nada do Capacitor fica ao alcance dele.
- **O aviso** é feito pelo próprio aparelho: uma vez por dia ele baixa o arquivo da cidade e compara com o que já foi visto (`Conferir.java`, `Novidade.java`). Não há conta nem cadastro, e nenhum servidor nosso guarda quem usa ou que cidade escolheu. No máximo um aviso por semana. Por enquanto só há aviso da cidade; os do estado e do governo federal ainda não existem. Tocar nele abre a tela da cidade de que ele fala.
- **Os dados do aviso** são um arquivo pequeno por cidade, feito por `uv run aplicativo` ([aplicativo.py](../pipeline/src/orcamento_pipeline/aplicativo.py)), em `explorador/aplicativo/v1/<código IBGE>.json` no bucket.

## O que está desligado

Está escrito e testado, mas não aparece para ninguém (`src/ligado.js`): nem botão, nem pedido de microfone, nem conversa com servidor. Ligar é decisão do dono do projeto. Para experimentar numa cópia de teste, monte com `VITE_LIGAR=conversa,ajudante,vizinhos` (ou só o que quiser ver) e os endereços de um servidor de teste (`VITE_CONVERSA`, `VITE_CONVERSA_EMPRESA`, `VITE_VIZINHOS`; `VITE_CONVERSA_POR_DIA` muda o limite de perguntas). `teste/ligado.test.js` confere que tudo continua desligado.

- **Perguntar do seu jeito** (`src/conversa.js`): a pessoa escreve a pergunta e uma inteligência artificial responde com os nossos dados. O que o servidor recebe e devolve está no alto do arquivo. Quem escreve os números da resposta é o programa, com os que o servidor tirou dos dados; se a inteligência artificial escrever um por conta própria, a resposta não aparece. Um número por extenso (dois, três, metade) também só vale se vier na lista do servidor. É só para maiores de 18 anos: quem pede a permissão diz isso, e tocar em "Pode mandar" vale como o sim. Falta:
  - o servidor, com a chave da empresa escolhida só nele;
  - decidir a empresa, quem paga e quantas perguntas por dia (`POR_DIA`);
  - escrever na página de privacidade quem recebe a pergunta e por quanto tempo guarda;
  - a voz, só quando a conversa for ligada: o pedido de microfone tem de vir escrito no aplicativo, e as lojas o mostram mesmo com ela desligada.
- **As duas juntas** (`conversa,ajudante`): é uma tela só, a de Conversar. Antes da primeira pergunta, ela pede a permissão. Com o sim, responde o servidor; com "Agora não", sem internet ou depois do limite do dia, responde o próprio telefone, e a tela avisa. Guardar, mandar, trocar de cidade e o que mais é ação no aplicativo, o telefone faz sozinho, sem mandar a frase.
- **Perguntar sem servidor** (`src/ajudante.js`): a mesma conversa, mas quem entende a pergunta é um modelo pequeno que vem dentro do aplicativo (`src/ajudante.json`, 1,5 MB). Nada sai do telefone, e funciona em qualquer aparelho. Mesmo desligado, o modelo vai junto no aplicativo: 1,5 MB, ou 0,65 MB comprimido. Como funciona:
  - `src/sabe.js` é a lista fechada do que ele sabe responder e fazer, e do que ele recusa;
  - `src/entende.js` acha o lugar, o ano e o político por regra, e o assunto pelo modelo. Com pouca certeza, mostra até três opções ou diz que não sabe;
  - `src/responde.js` monta a resposta com a frase e o número que a própria tela mostra. Nenhum texto é inventado;
  - `scripts/ajudante/exemplos.tsv` são as frases com que o modelo aprende. Depois de mudar uma, ou de criar uma pergunta nova no aplicativo, rode `node scripts/ajudante.mjs` (uns 10 segundos);
  - `teste/ajudante/ajuste.jsonl` são perguntas para ajustar, e `reservada.jsonl`, para medir: não ajuste nada olhando para ela, senão a medida deixa de valer.
  - A voz, no iPhone: o botão "Conversar", com uma onda de voz, no centro da barra (`ios/Orcamento/BotaoDoMeio.swift`), abre com um toque a conversa já ouvindo, e os Ajustes descem para a barra. A conversa nunca sai da tela: só a barra de baixo muda (`src/escuta.js`). O microfone dita (a fala vira texto no campo), e a onda conversa: a pergunta vai quando a pessoa se cala, a resposta é lida com a voz do próprio telefone (`src/fala.js`, `ios/Orcamento/Fala.swift`), e ele volta a ouvir. O iPhone passa a fala para texto sozinho, sem gravar nem mandar o som (`ios/Orcamento/Voz.swift`), e para quando a pessoa se cala. Isso só existe na cópia que tem no `Info.plist` as duas frases do pedido (`NSMicrophoneUsageDescription` e `NSSpeechRecognitionUsageDescription`), que o projeto não tem. No iPhone simulado, que não sabe ouvir, abra com `-voz-de-teste "Quanto vai para a saúde?"`.
  - No Android não há esse botão: a pergunta se escreve, ou se fala pelo microfone do teclado, e a barra fica como está.
- **O mapa dos vizinhos** (`src/vizinhos.js`, `src/meus.js`): o que os moradores apontaram, num mapa, a pergunta "ainda está assim?" e a lista do que a própria pessoa apontou, de onde ela tira um ponto do mapa ou vê por que a foto não entrou. Não há conta nem nome: o aparelho sorteia um código, que só vai no corpo dos pedidos. Falta:
  - o servidor que guarda os pontos e as fotos e cumpre o que as regras prometem (o que ele recebe e devolve está no alto de `src/vizinhos.js`);
  - quem confere cada foto antes de ela aparecer, e em quanto tempo;
  - a leitura das regras de uso (`src/regras.js`) por um advogado, e a data delas (`REGRAS.data`). Quando o texto mudar, some 1 em `REGRAS.sim`, e o aplicativo pede o sim de novo;
  - a página de privacidade, com o lugar, a câmera e quem entrega o desenho das ruas;
  - escolher em que cidades começa.

## As diferenças do iPhone

No iPhone é tudo igual, com as mesmas telas de `src/`, menos isto:

- Não há Capacitor nem outra dependência: a página, a barra e os avisos são do próprio iPhone (`Tela.swift`, `Ponte.swift`).
- **O aviso** segue a mesma regra (`Conferir.swift`, `Novidade.swift`), mas quem decide a hora de conferir é o iPhone. Para quem abre pouco o aplicativo, pode demorar dias; por isso ele também confere ao ser aberto, uma vez por dia. Aviso com hora certa pediria um servidor nosso.
- **Planilha e PDF** vão para a janela de compartilhar, onde há "Salvar em Arquivos", e para a impressão.
- Voltar é arrastar da beirada da tela, como no Safari. Nas perguntas, isso vale na primeira; da segunda em diante, o mesmo gesto volta uma pergunta, e o da beirada direita passa para a próxima (`beirada`, em `src/telas.js`, e em `Tela.swift`). O teste de tela não consegue arrastar da beirada: confira à mão no simulador. E não troque `allowsBackForwardNavigationGestures` no meio do caminho, porque o gesto não volta mais.

O site reconhece o aplicativo pelo fim do user agent: `OrcamentoApp/<versão>`.

## Rodar no computador

```bash
npm install
```

```bash
npm run dev
```

Para ver a cidade e o estado, faça os arquivos em `public/din` (fora do git) e rode com `VITE_CIDADES=./din`. Por exemplo, para Uberlândia e Minas Gerais: `node scripts/dados.mjs public/din 3170206` e `node --max-old-space-size=6000 scripts/estados.mjs public/din MG`. Para Brasília, só o segundo, com `DF`. O Início precisa também de `node --max-old-space-size=6000 scripts/juntos.mjs public/din 3170206`. Os mapas e a busca do Menu precisam dos arquivos do país inteiro: faça-os na pasta completa e copie `mapa/`, `rostos/` e `busca/`.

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
