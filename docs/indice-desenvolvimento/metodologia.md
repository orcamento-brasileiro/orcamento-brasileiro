# IBDM, Índice Brasileiro de Desenvolvimento Municipal: metodologia (rascunho v1)

O índice de desenvolvimento das cidades do Orçamento Brasileiro.

Dezembro de 2026. Rascunho para discussão: nada disso está no site ainda, os números de corte são propostas a
calibrar no protótipo, e as decisões tomadas estão em "Decisões".

## Resposta curta

- **O que é:** um índice anual de **resultados para quem mora na cidade** (vida longa, saúde, educação, renda e
  trabalho, segurança), para os 5.570 municípios, a partir de 2015.
- **O que não é:** não mede a prefeitura. Gasto, folha, comissionados e transparência ficam em outros dois
  produtos (gestão e transparência), mostrados **ao lado** do índice, nunca dentro dele. Assim dá para perguntar
  se gastar mais melhora o resultado sem que a resposta já esteja na conta.
- **Por que mais um índice:** os quatro que existem para município (IDHM, IFDM, IPS Brasil, IDSC-BR) deixam
  lacunas que dá para fechar com o que o pipeline já baixa:
  - longevidade medida todo ano (o IDHM só mede quando há Censo; o IFDM não mede);
  - renda de quem mora, em vez de PIB (o IPS exclui renda; IFDM e IDSC usam PIB per capita);
  - correção para cidades pequenas e margem de erro na posição (nenhum dos quatro publica);
  - cálculo refazível por qualquer um, com código e dados intermediários abertos (só o IFDM publica as
    fórmulas, e não o código).
- **Nome:** sem "IDH", para não parecer o índice do PNUD. Sai com selo de experimental até passar pela
  validação descrita abaixo.

## Os quatro índices que existem, em uma tabela

| | IDHM | IFDM | IPS Brasil | IDSC-BR |
|---|---|---|---|---|
| Quem faz | PNUD, Ipea, FJP | Firjan | Imazon, Fundação Avina e outras | Instituto Cidades Sustentáveis, SDSN |
| Periodicidade municipal | Censo (1991, 2000, 2010) | anual, 2013–2023 | anual desde 2024 | anual |
| Dimensões | renda, educação, longevidade | emprego e renda, saúde, educação | 12 componentes sociais e ambientais, sem renda | 17 ODS, 100 indicadores |
| Agregação | média geométrica | média simples | média simples | média simples |
| Pesos | iguais | PCA ajustada por julgamento | PCA por componente | iguais |
| Cidades pequenas | não se aplica | sem correção | média móvel de 5 anos nas taxas | não informado |
| Dá para refazer? | só com microdados do Censo | sim, fórmulas publicadas | em parte: planilha com os 57 indicadores, sem código IBGE | em parte |

Fontes: anexo metodológico do IFDM 2025 (Firjan), metodologia do IDSC-BR (Instituto Cidades Sustentáveis),
páginas de metodologia do IPS Brasil, séries `ADH_IDHM`, `IDHM` e `FIRJAN_IFDM` do Ipeadata.

## Princípios

1. **Só resultado, nunca insumo.** Entra o que acontece com as pessoas (morrer cedo, aprender, ter renda, ser
   assassinado), não o que o governo tem (gasto, médicos, escolas). Cobertura de serviço que a pessoa recebe
   (pré-natal, vacina, creche) conta como resultado.
2. **Pela cidade onde a pessoa mora**, não onde foi atendida ou onde fica a sede da empresa.
3. **Só fontes oficiais, públicas, com dado para pelo menos 95% das cidades.** Anuais; bienais (Saeb) entram
   com a regra do último valor, marcado.
4. **Não depende da prefeitura publicar nada.** Tudo vem de sistemas nacionais. Assim o índice cobre todas as
   cidades, inclusive as que escondem dados.
5. **Metas fixas e absolutas.** Cada indicador tem um piso (nota 0) e uma meta (nota 1) fixos e escritos aqui,
   todos pela mesma regra (décima terceira rodada): o pior e o melhor que 1% das cidades ou dos brasileiros vivem,
   ou a meta que a lei fixa para cada cidade. Uma cidade sobe quando melhora, não quando as outras pioram, e a
   série é comparável no tempo.
6. **Cidades pequenas tratadas.** Taxas de eventos raros usam três anos somados e são aproximadas da média da
   região (ver "Cálculo"). Sem isso, duas mortes a mais numa cidade de 3 mil habitantes viram um salto.
7. **Incerteza à vista.** Toda posição sai com faixa ("entre a 120ª e a 180ª").
8. **Refazível.** Um comando do pipeline, dados intermediários publicados, versão da metodologia gravada no
   arquivo de saída. Mudou o método, recalcula a série inteira.

## Dimensões e indicadores (v0)

"Temos" = o pipeline já baixa a fonte (o módulo entre parênteses). Os pisos e metas são propostas.

### 1. Vida longa

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Esperança de vida ao nascer | tábua de vida abreviada com óbitos por idade e população por idade, 3 anos somados | SIM + população por idade | SIM sim (`saude`); população por idade não | 65 → 80 anos |
| Mortalidade prematura por doenças crônicas | óbitos de 30 a 69 anos por doenças cardiovasculares, câncer, diabetes e respiratórias crônicas, por 100 mil, padronizada por idade | SIM | sim | a calibrar |

O ponto difícil é a **população por idade em cada cidade, ano a ano**: o IBGE só dá por idade no Censo. Proposta:
o método do IFDM (anexo, Box 2): a parte de cada cidade no seu estado, por idade e sexo, no Censo 2010 e no 2022,
interpolada entre os dois e aplicada às projeções do IBGE por estado. A esperança de vida de cidade pequena tem
erro grande mesmo assim; por isso entra suavizada e com faixa.

### 2. Saúde

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Mortalidade infantil | óbitos de menores de 1 ano por mil nascidos vivos, 3 anos | SIM + SINASC | sim (`saude`) | 25 → 5 |
| Pré-natal adequado | nascidos vivos com 7 ou mais consultas | SINASC | sim | 50% → 100% |
| Gravidez na adolescência | nascidos de mães até 19 anos por mil mulheres de 10 a 19 anos | SINASC + população por idade | parcial | a calibrar → 0 |
| Cobertura vacinal | média de 4 vacinas do primeiro ano (como o IFDM) | SI-PNI | não (ver `docs/levantamento-sisab.md`) | 50% → 95% |
| Internações evitáveis | internações por condições sensíveis à atenção primária, sobre o total de internações clínicas | SIH | parcial (`internacoes` já lê o SIH pela residência; falta separar as causas da Portaria 221/2008) | a calibrar → 0 |
| Suicídio | lesões autoprovocadas (X60–X84 e Y87.0) por 100 mil, pela residência, 3 anos, com a parte que cabe das mortes de intenção indeterminada | SIM | sim (décima primeira rodada) | 20 → 0 |

### 3. Educação

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Aprendizado | proficiência do Saeb em português e matemática, anos iniciais e finais, todas as redes, padronizada | Inep (Saeb) | sim (`data/raw/inep/saeb`) | a calibrar |
| Atraso escolar | distorção idade-série no fundamental e no médio | Inep (indicadores) | sim | 40% → 0 |
| Abandono | taxa de abandono no fundamental e no médio | Inep (indicadores) | sim | a calibrar → 0 |
| Creche | matrículas em creche (todas as redes) sobre as crianças de 0 a 3 anos | Censo Escolar (Sinopse) + população por idade | sim, 2015–2025 (`fonte_creche.py`) | 5% → 50% (meta do PNE) |
| Adultos com superior completo | pessoas de 25 anos ou mais com superior completo | Censos 2010 e 2022 (tabelas 3547 e 10153), ligados ano a ano | sim (nona rodada) | 4% → 40% |

Entram todas as redes, inclusive a estadual: o índice mede o que a criança da cidade recebe, não quem é o
responsável. Quem é o responsável aparece no índice de gestão.

### 4. Renda e trabalho

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Renda declarada por habitante | rendimentos declarados no IR pelos moradores, por habitante | Receita, Grandes Números do IRPF, Tabela 13 | sim (`irpf`), **só desde 2022** | a calibrar |
| Pobreza | pessoas no CadÚnico com renda por pessoa de até meio salário mínimo, sobre a população | CadÚnico (MDS) | não | a calibrar → 0 |
| Emprego formal | vínculos ativos em 31/12 sobre a população de 15 anos ou mais, somados no arranjo populacional | RAIS | sim, 2015–2025 | 0 → 36% (o teto do IFDM desde 2022) |
| Massa salarial formal por habitante | salários de dezembro, em R$ de dez/2024, por habitante, somados no arranjo populacional | RAIS | sim, 2015–2025 | R$ 100 → R$ 2.500, em log |

Emprego e massa salarial fazem uma nota só, **trabalho formal** (a média das duas), e a renda é a média dessa
nota com a da pobreza (décima rodada).

PIB per capita fica fora: mede a produção que acontece na cidade, não a renda de quem mora (uma refinaria ou
royalties de petróleo inflam o PIB sem mudar a vida da maioria). O Bolsa Família também fica fora como
indicador, porque muda com a regra do programa (como na ampliação de 2023), não só com a pobreza.

A Tabela 13 do IRPF por município só existe desde o ano-calendário 2022. Para 2015–2021 a dimensão de renda
usaria só CadÚnico e RAIS, e isso precisa ficar marcado na série.

### 5. Segurança

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Homicídios | agressões (X85–Y09) e intervenções legais (Y35–Y36) por 100 mil, pela residência, 3 anos | SIM | sim (`seguranca`, hoje por estado e cidades acima de 50 mil) | 86 → 4,7 |
| Mortes no trânsito | acidentes de transporte (V01–V99) por 100 mil, 3 anos | SIM | sim | 47 → 7,1 |

Os anos mais recentes do SIM são preliminares, e muitas mortes violentas ficam sem causa definida
(Y10–Y34). Mesma regra do `seguranca.py`: a série vai até o ano retrasado. As mortes de intenção indeterminada
são repartidas entre homicídio, trânsito, suicídio e acidente, na proporção do estado (décima primeira rodada).

### 6. Moradia e infraestrutura

Entrou na sexta rodada (abaixo); a casa, na nona; o trajeto longo, na décima segunda; a cultura por perto, na
décima quinta. Nove notas; a dimensão é a média das que a cidade tem.

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Água | moradores com água encanada dentro de casa, da rede, de poço, de nascente ou de cisterna (definição do Plansab) | Censo 2022, tabela 6909 | sim | 33% → 99% (Marco do Saneamento) |
| Esgoto | rede geral, pluvial ou fossa séptica | Censo 2022, tabela 7555 | sim | 1% → 90% (Marco do Saneamento) |
| Lixo | coletado em casa ou em caçamba | Censo 2022, tabela 9541 | sim | 27% → 100% |
| Rua | média das notas de rua pavimentada (29% → 100%), calçada (17% → 99%), bueiro (0 → 95%), iluminação (79% → 100%) e arborização (pelo menos uma árvore na face da quadra, 11% → 99%) | Censo 2022, Pesquisa do Entorno, tabela 6591 | sim, só setores urbanos | (em cada item) |
| Internet | média das notas de banda larga fixa por domicílio (0,01 → 1,08) e de moradores com sinal 4G (5% → 100%) | Anatel: Meu Município e o arquivo histórico de densidade | banda larga anual desde 2007; sinal 4G só desde 2021 | (em cada item) |
| Parto longe de casa | nascidos de mães que moram a 50 km ou mais (em linha reta, de sede municipal a sede municipal) da cidade onde o bebê nasceu | SINASC e Localidades 2022 do IBGE | sim, anual | 99% → 0 |
| Casa | média das notas de parede boa (alvenaria, taipa rebocada ou madeira de obra; 82% → 100%) e de casa com até 3 moradores por dormitório (aperto de 20% → 0) | Censos 2010 e 2022 (tabelas 1617, 3508, 9928 e 9933) | sim | (em cada item) |
| Trajeto longo | trabalhadores que levam mais de uma hora de casa até o trabalho, entre os que trabalham fora de casa, pela cidade onde moram | Censos 2010 (tabela 3422) e 2022 (tabela 10330) | sim | 38% → 0 |
| Cultura por perto | quantos de cinco tipos de equipamento cultural (biblioteca pública, museu, teatro ou sala de espetáculo, centro cultural e cinema) existem na cidade ou em outra com sede a até 30 km, em linha reta; média dos anos da janela | Munic do IBGE (2014, 2018 e 2021) e cadastro de salas de exibição da Ancine (cinema, ano a ano) | sim; a Munic só perguntou sobre cultura nessas três edições | 0,33 → 5 |

Pisos e metas pela regra da décima terceira rodada. Os itens do Censo ligam
2010 a 2022 em linha reta, ano a ano, e ficam no valor de 2022 dali em diante (oitava rodada, abaixo).

### Contexto, fora da nota

Aparecem ao lado do índice, mas não entram na conta, porque não são anuais, não são resultado para a população
ou o dado não aguenta: meio ambiente (desmatamento e fogo do MapBiomas, num cartão da página da cidade; ver "Meio
ambiente, como contexto"), desigualdade de renda (até haver um método anual), distância até
a internação (conferência do parto, ver a sexta rodada), falta d'água e perdas (Sinisa, ver "Falta d'água e
perdas"). A escolaridade dos adultos e o aperto na casa, que estavam aqui, entraram na nona rodada. Praças,
parques e verde urbano não entram nem como contexto: não há dado confiável para todas as cidades (décima quinta
rodada). O analfabetismo foi testado e também fica fora da nota (ver "Analfabetismo: fica fora da nota"); por ora, só
os dados estão no projeto, sem cartão na página da cidade.

## Cálculo

1. **Taxas de eventos raros** (óbitos, homicídios, gravidez na adolescência): três anos somados (o ano e os dois
   anteriores), pela residência.
2. **Suavização para cidades pequenas:** estimador bayesiano empírico (Marshall, 1991), que puxa a taxa de cada
   cidade para a média da sua região geográfica imediata (IBGE, 2017) tanto mais quanto menor a população. Em
   cidade grande quase não muda nada.
3. **Normalização:** nota = (valor − piso) / (meta − piso), presa entre 0 e 1, com a inversão para indicadores em
   que menor é melhor. Piso e meta fixos, pela regra da décima terceira rodada (`prototipo/calibra.py`).
4. **Dimensão:** média simples das notas dos seus indicadores, pesos iguais.
5. **Índice:** média geométrica das seis dimensões, com piso de 0,01 em cada uma para não zerar o índice. Na
   média geométrica uma dimensão muito ruim não é escondida por outra muito boa (o PNUD usa no IDH desde 2010).
6. **Incerteza:** 300 sorteios das taxas pela distribuição gama que sai da suavização, recalculando o índice e a
   posição a cada sorteio. Publica-se a faixa de 90% da posição.
7. **Sensibilidade:** quanto a posição muda com média simples no lugar da geométrica, com outros pisos e metas e
   sem cada dimensão (`prototipo/sensibilidade.py`; tabela em "Sensibilidade do ranking").
8. **Dado faltante:** repete o último valor até 2 anos, marcado. Sem valor na dimensão, a cidade fica sem índice
   naquele ano (como o IFDM), mas com as dimensões que tiver.

## Validação antes de publicar

- **Contra o IDHM 2010:** o índice de 2015 (o primeiro ano) deve ordenar as cidades de forma parecida. Não igual:
  medem coisas diferentes e há cinco anos entre eles.
- **Contra o IFDM 2013–2023:** a série deve andar junto nas dimensões em comum (saúde, educação).
- **Esperança de vida contra as tábuas do IBGE por estado:** a média das cidades, ponderada pela população, deve
  ficar perto da do estado.

Feitas em `prototipo/validar.py`; resultado na décima quarta rodada.
- **Estabilidade:** de um ano para o outro a posição só deve dar saltos grandes com motivo identificável.

## Decisões (20 de dezembro de 2026)

1. **Nome: IBDM, Índice Brasileiro de Desenvolvimento Municipal.** Uma sigla no formato dos índices que o público
   já conhece (IDHM, IFDM), com "Brasileiro" como no nome do site. Nenhum outro índice usa a sigla ou o nome. Contra:
   fica a uma letra do IFDM da Firjan; a página sempre diz o nome inteiro na primeira vez.
   O nome mora num lugar só (`site/src/lib/nome-indice.ts`); o endereço (`/onde-se-vive-melhor`) e os arquivos
   (`indice-cidades`) não levam o nome. Descartados: "Índice Viver" (provisório, não convenceu), "Índice de
   Desenvolvimento das Cidades" (confunde com o IDSC-BR), "Boa Vida" ("boa-vida" é quem vive sem trabalhar), IQVM
   (Índice de Qualidade de Vida Municipal) e IDOB (Índice de Desenvolvimento do Orçamento Brasileiro).
2. **Posição para todas as cidades, sempre com a faixa de 90% ao lado.** Metade das cidades (86% da população) tem
   faixa de até 500 posições; nas de até 5 mil habitantes, a mediana é 620. Esconder a posição das pequenas
   esconderia justamente as cidades que mais gente procura, e o IPS e o IFDM dão posição a todas. A página deixa
   claro que a posição de cidade pequena é uma faixa, e o filtro por tamanho compara cidades parecidas.
3. **Ensino médio entra** (atraso e abandono), pelo princípio 1: o índice é da população, não da prefeitura.
4. **Série desde 2015–2017**, oito janelas de três anos até 2022–2024, como o resto do site. Todas as seis
   dimensões existem desde a primeira janela; a renda, que era a dúvida, ficou completa com o CadÚnico e a RAIS
   desde 2015. A página marca as quebras: a vacinação entra em 2021–2023, o sinal 4G em 2019–2021, e as janelas
   de 2019–2021 a 2021–2023 têm a covid.
5. **Pesos iguais** entre as seis dimensões, como o IDH e o IPS. A vida longa já pesa muito (sem ela, a cidade anda
   292 posições na mediana) e, depois da troca da projeção do IBGE, é a dimensão com mais acaso. Com peso 1,5 a
   cidade andaria 109 posições; com peso 2, 200.
6. **Na tela, de 0 a 10 (21 de dezembro).** O público entende a nota da escola melhor que a de 0 a 1, e a escala
   também separa o IBDM do IDH. Só muda o que se mostra: a conta, os pisos e metas e os arquivos de dados
   (`cidades.json`, `indice-cidades.json`) continuam de 0 a 1. O índice aparece com duas casas (9,15) e a nota de cada
   parte com uma (7,4), a mesma precisão de antes (`site/src/lib/indice-ficha.ts`, `ESCALA`).

## O que o protótipo mostrou (dezembro de 2026)

O protótipo está em `prototipo/`: `dados.py` monta a população por idade e os óbitos do SIM por cidade
(2015–2024, pela residência), `calculo.py` calcula a esperança de vida (tábua abreviada), a mortalidade
prematura por doenças crônicas, homicídios e trânsito, com suavização bayesiana pela região imediata, metas
fixas e 300 sorteios de Poisson para a faixa de incerteza, e `validar.py` compara com o IBGE e o Atlas.
Os testes ficam em `test_prototipo.py`. O que ele mostrou:

1. **O sub-registro de óbitos decide a esperança de vida.** Calculada direto do SIM, ela sai 6,6 anos acima
   da do IBGE no Maranhão e 5,7 no Piauí, e 2,5 abaixo no Rio de Janeiro (onde a projeção do IBGE é que fica
   alta). Corrigir por estado é fácil: um fator por estado que iguala a esperança de vida do estado à da
   projeção do IBGE (tabela 7362). O fator vai de 1,34 no Maranhão a 0,81 em Santa Catarina. (Na validação, a
   revisão de 2018 foi trocada pela de 2024, e o fator passou a ir de 1,00 a 1,13: ver a décima quarta rodada.)
2. **Dentro do estado, a correção por estado não basta.** As cidades com a maior esperança de vida do Brasil
   saem Melgaço, Chaves, Bagre, Muaná e Curralinho, todas no Marajó (PA). Melgaço tinha o menor IDHM do país
   em 2010. Ali o que falta é o registro do óbito, e não as mortes. A ordem das cidades dentro de cada
   estado quase não tem relação com a do Atlas 2010 (Spearman entre −0,49 no Acre e 0,32 em Mato Grosso do
   Sul). No Brasil todo a relação é 0,59 e, nas cidades de mais de 100 mil habitantes, 0,72. A % de óbitos de
   causa mal definida explica pouco disso: a diferença para o Atlas vai de +2,4 anos no quinto de cidades com
   o melhor registro a +3,6 no pior.
3. **A posição exata no ranking não se sustenta.** A faixa de 90% da posição tem largura mediana de cerca de
   1.000 posições (em 5.570). Nas cidades de mais de 100 mil habitantes, de 570. Só 28% das cidades ficam com
   a faixa inteira dentro de um mesmo quinto, e 79% ficam do mesmo lado da mediana. Mesmo com dez anos de
   dados, duas dimensões não bastam para pôr as cidades em fila. Isso reforça a decisão de mostrar faixas e
   grupos, e não a posição exata.
4. **Homicídio e trânsito parecem confiáveis** nos extremos (Peixoto de Azevedo e Mirassol d'Oeste em MT,
   Novo Progresso no PA, Varjota e Morada Nova no CE, todos com mais de 55 homicídios por 100 mil), mas
   também dependem do registro.
5. O índice do protótipo (2022–2024) tem correlação de postos de 0,45 com o IDHM 2010. É baixa, e por causa
   do item 2 isso ainda não diz nada sobre qual dos dois está certo.

**Consequência para a metodologia:** a dimensão vida longa não vai ao ar sem uma correção do sub-registro
abaixo do estado. Caminhos, do mais simples ao mais trabalhoso:

- usar os fatores de correção da pesquisa de busca ativa de óbitos (Szwarcwald e outros, 2011; usados pela
  RIPSA), por estado e porte de cidade;
- estimar a cobertura do registro por região imediata com os métodos de distribuição de óbitos
  (crescimento balanceado generalizado e gerações extintas, de Hill e Bennett), que usam justamente dois
  censos (2010 e 2022) e os óbitos entre eles;
- não mostrar a esperança de vida das cidades com registro ruim, mas a da região imediata, avisando.

A esperança de vida das cidades pequenas do Norte e do Nordeste é exatamente o ponto em que todos os índices
atuais escorregam (o IFDM não usa mortalidade adulta; o Atlas estima a esperança de vida de forma indireta,
pela sobrevivência dos filhos no Censo). Resolver isso bem já seria uma contribuição.

### Segunda rodada: correção do sub-registro dentro do estado

`prototipo/cobertura.py` estima a cobertura do registro de óbitos de cada estado e de cada região imediata
com o método do crescimento balanceado generalizado (Hill, 1987). O método compara as pessoas que "somem" de
cada idade entre os Censos de 2010 e 2022 com os óbitos registrados no mesmo período (SIM de 2010 a 2022,
pela data do óbito). O teste com uma população inventada, que registrava só 80% dos óbitos, achou 80%.

- **Nos dados reais o método é frágil.** Com as idades de 15 a 65 anos (o padrão do manual), vários estados
  saem com mais de 100% de cobertura, e a correlação com a razão oficial de óbitos informados/estimados do IDB
  2011 é −0,03. A migração entre os Censos estraga a conta. Com as idades de 40 a 70 anos, o Brasil fica em
  102% e a correlação sobe para 0,43. Ainda não serve para o nível do estado, que continua vindo do IBGE.
- **Como correção relativa dentro do estado, ajuda bastante.** Cada região é corrigida pela sua cobertura
  dividida pela do estado. A cobertura da região é puxada para a do estado quando ela tem poucos óbitos
  (peso: óbitos / (óbitos + 5.000)), e o fator fica entre 0,8 e 1,6. Com isso:
  - o primeiro lugar passa a ser São Caetano do Sul (SP), seguido de São Paulo, Nova Lima (MG) e Santo André
    (SP). O Marajó sai do topo: Muaná fica em 422º, Chaves em 545º e Melgaço em 922º;
  - a ordem das cidades dentro de cada estado passa a acompanhar a do Atlas na maioria deles (Spearman de
    −0,13 em Rondônia a 0,35 em Mato Grosso do Sul; antes, de −0,49 a 0,32);
  - a correlação da esperança de vida com a do Atlas, no Brasil todo, sobe de 0,59 para 0,64, e a do índice
    com o IDHM 2010 sobe de 0,45 para 0,57.
- **Ainda falta.** A região do Marajó tem cobertura estimada de 59%, mas o fator puxado para o estado fica em
  1,19, e o Marajó continua no terço de cima. A correção por região não enxerga diferenças entre cidades da
  mesma região.

A faixa de incerteza também mudou. Antes eu sorteava óbitos e suavizava de novo, o que suavizava duas vezes:
a posição calculada às vezes caía fora da própria faixa. Agora sorteio as taxas direto da distribuição a
posteriori da suavização (Gama). A largura mediana da faixa de posição passa a ser de cerca de 1.290 posições
nas cidades de até 5 mil habitantes, 1.110 nas de 5 a 20 mil, 810 nas de 20 a 100 mil e 400 nas de mais de 100
mil. A posição calculada fica dentro da faixa em 99,3% das cidades.

**Para decidir:** mesmo corrigida, a esperança de vida das cidades pequenas do Norte e do Nordeste ainda não é
confiável o bastante para uma nota por cidade. Opções:
1. mostrar nessas cidades a esperança de vida da região imediata, avisando;
2. trocar a esperança de vida, na nota, por indicadores que dependem menos do registro de adultos (a
   mortalidade infantil com nascidos vivos do SINASC, ou a mortalidade prematura de 30 a 69 anos);
3. usar o critério de adequação do Ministério da Saúde (taxa padronizada de mortalidade, estabilidade entre
   anos, % de causas mal definidas) para marcar as cidades com registro ruim. A tabela de fatores da pesquisa
   de busca ativa não estava acessível; só achei a razão por estado do IDB (indicador A.18, até 2011).

### Terceira rodada: nas cidades com registro ruim, a região imediata

Decisão: a cidade cujo registro de óbitos não sustenta uma esperança de vida própria mostra a da região
imediata, com aviso e o motivo. Vale para a dimensão vida longa inteira (esperança de vida e doenças crônicas);
homicídios e trânsito continuam sendo os da cidade. A conta da região usa a cobertura estimada da própria região,
sem puxá-la para a do estado (com a região inteira, há óbitos bastantes para isso).

Uma cidade tem **registro ruim** se:
- a região imediata tem cobertura estimada abaixo de 80% (`cobertura.py`); ou
- a mortalidade padronizada pela idade fica abaixo de 80% da do estado mesmo no limite superior de 95%, ou seja,
  baixa demais para ser acaso, **e** a região tem cobertura estimada abaixo de 90%.

A cobertura de uma região só é usada (nas duas regras e na correção relativa) se os dois Censos concordarem: a
razão de cobertura entre eles, que absorve também a migração, tem de ficar entre 0,9 e 1,1. Fora disso
aparecem as regiões de praia e estância que receberam muitos aposentados: litoral do RS (Capão da Canoa,
Torres), de SC (Itajaí e Balneário Camboriú, Araranguá), do PR (Paranaguá, Guaratuba) e Caldas Novas (GO).
Nelas o método vê falta de registro onde há migração. Essas cidades ficam só com a correção do estado.

A % de causas mal definidas ficou de fora da marca. Com ela, o óbito está registrado e só a causa falta, o que
não mexe na esperança de vida. Ela marcava cidades grandes como Nova Iguaçu (15%), Feira de Santana e
Piracicaba. Nas doenças crônicas, os óbitos de causa mal definida passam a ser redistribuídos na proporção das
causas conhecidas, em cada faixa de idade.

Resultado (2022–2024):
- 454 cidades marcadas (8%), com 4,3% da população: 157 no Maranhão, 75 na Bahia, 53 em Minas, 37 no Piauí.
  Em 436 o motivo é a cobertura da região; em 48, a mortalidade baixa demais (algumas têm os dois);
- o Marajó passa a ter a esperança de vida da região (70 anos) e cai para as posições 3.800 a 4.900;
- Santana de Parnaíba (SP) e Balneário Camboriú (SC), que a primeira versão da regra marcava, voltam a ter a
  esperança de vida própria (8ª e 10ª posições);
- a esperança de vida das cidades fica mais próxima da do Atlas (Spearman de 0,64 para 0,66) e o índice, do
  IDHM 2010 (de 0,57 para 0,60);
- **a revisar:** Balneário Camboriú sai com 84,7 anos, acima de qualquer estado. Pode ser real (cidade rica) ou
  efeito de aposentados que mudaram para lá e morrem registrados em outro lugar.

### Quarta rodada: saúde e educação

`prototipo/fonte_saude.py`, `prototipo/fonte_educacao.py` e `prototipo/fonte_cadunico.py` montam os dados;
`prototipo/dimensoes.py` faz as notas. O índice do protótipo passa a ser a média geométrica de cinco dimensões
(vida longa, segurança, saúde, educação e renda). A renda ainda tem só a pobreza: emprego formal e massa salarial
entram quando a RAIS (`prototipo/fonte_rais.py`) terminar de baixar, e a saúde espera a vacinação (SI-PNI).

**Saúde** (pela residência, três anos, suavizada como a mortalidade), com piso → meta provisórios:

| Indicador | Fonte | Brasil | Piso → meta |
|---|---|---|---|
| Mortalidade infantil (por mil nascidos) | SIM, com a correção do sub-registro, ÷ SINASC | 11,5 a 12,7 (2015–2024) | 25 → 5 |
| Pré-natal inadequado (menos de 7 consultas) | SINASC | de 34% (2015) a 21% (2024) | 50% → 0 |
| Nascidos de mães de 10 a 19 anos | SINASC | mediana das cidades 12,5% | 25% → 5% |
| Internações sensíveis à atenção primária ÷ internações | SIH (módulo `internacoes`) | de 19% (2015) a 16% (2024) | 35% → 10% |

Nas cidades com registro ruim, a mortalidade infantil também vem da região imediata. Gravidez na adolescência
ficou como proporção dos nascidos (e não por mulher de 10 a 19 anos), porque a população por idade ainda não
separa sexo.

**Educação** (indicadores do Inep, sem suavização), com piso → meta provisórios:

| Indicador | Anos | Piso → meta |
|---|---|---|
| Nota média padronizada do Saeb, rede pública, anos iniciais e finais | 2015 a 2025 (a cada dois anos; vale a edição mais recente da janela) | 3 → 7,5 |
| Distorção idade-série, fundamental e médio, todas as redes | 2016 a 2024 | 40% → 0 e 50% → 0 |
| Abandono, fundamental e médio, todas as redes | 2018 a 2024 | 5% → 0 e 15% → 0 |

Faltam no Inep os arquivos de distorção de 2015 e de abandono de 2015 a 2017. As planilhas de abandono de 2018
e 2019 não têm a linha com o nome técnico das colunas; o leiaute (61 colunas) é o mesmo de 2020 em diante, e a
leitura usa a posição. O abandono de 2020 e 2021 é baixo por causa da aprovação automática na pandemia, e o
Saeb de 2021 teve menos cidades. A creche (matrículas de 0 a 3 anos) ficou para depois.

**Renda e trabalho** (média dos anos da janela):

| Indicador | Fonte | Piso → meta |
|---|---|---|
| Pessoas no CadÚnico com renda de até ½ salário mínimo por pessoa ÷ população | MDS (VIS DATA, dezembro de cada ano) | 90% → 5% |
| Vínculos formais ativos em 31/12 ÷ população de 15 anos ou mais | RAIS (município do estabelecimento) | 0 → 36% (o teto do IFDM) |
| Massa salarial formal de dezembro por habitante, em R$ de dez/2024 (IPCA), em escala log | RAIS | R$ 100 → R$ 2.500 |

O piso da pobreza ficou em 90% porque, com 70%, 743 cidades (13%) tinham nota zero e o índice parava de separar
as mais pobres. Acima de 90% ficam 46 cidades, várias com "100%": há mais pessoas no cadastro do que moradores,
sinal de cadastro desatualizado (a conta é limitada a 100%). Cuidados com a série: a linha de ½ salário mínimo
sobe acima da inflação; o cadastro foi limpo em 2016, 2018 e 2020, inchou em 2021–2022 (Auxílio Brasil) e a
revisão de junho de 2023 tirou 8,6 milhões de pessoas da faixa sem mudança de renda. Por isso, na série, a
pobreza do CadÚnico serve para comparar cidades no mesmo ano, não para dizer se a pobreza de uma cidade subiu ou
caiu. Em 2023 e 2024 o dado público não separa extrema pobreza de pobreza; por isso o indicador usa a faixa de
½ salário mínimo, que existe em todos os anos.

Educação e renda entram no índice sem faixa de incerteza (são registros administrativos, não estimativas com
poucos casos), então a faixa de posição mede só a incerteza das taxas de mortalidade e de saúde.

**Resultado (2022–2024, cinco dimensões, renda só com a pobreza):**
- correlação de postos com o IDHM 2010: 0,83; com o IFDM 2023: 0,83;
- primeiros: São Caetano do Sul, Timbó (SC), Carlos Barbosa (RS), Valinhos, Jaraguá do Sul, Pomerode, Nova
  Odessa e Indaiatuba; São Paulo em 143º, Brasília em 585º, Rio de Janeiro em 904º, Fortaleza em 2.076º,
  Salvador em 3.191º;
- últimos: Humberto de Campos (MA), Mocajuba (PA), Ponta de Pedras (PA), São João Batista (MA), Santa Cruz do
  Arari (PA) e Fernando Falcão (MA);
- faixa de 90% da posição: mediana de 560 posições nas cidades de até 5 mil habitantes, 490 nas de 5 a 20 mil,
  360 nas de 20 a 100 mil e 190 nas de mais de 100 mil;
- renda anda com vida longa (correlação 0,68) e saúde (0,65), menos com segurança (0,38);
- em 4 das 5.570 cidades a posição fica fora da própria faixa (sempre do lado otimista, e só em cidades grandes:
  nos sorteios, cidades pequenas com taxas muito variáveis saltam por cima delas). O valor do índice sempre fica
  dentro da sua faixa.

**Resultado anterior (2022–2024, quatro dimensões, sem renda):**
- correlação de postos com o IDHM 2010: 0,73 (era 0,60 com duas dimensões); com o IFDM 2023: 0,74;
- primeiros: São Caetano do Sul, Nova Odessa, Timbó (SC), Indaiatuba, Valinhos, Santana de Parnaíba, São
  Bernardo do Campo e Americana; São Paulo em 35º, Rio de Janeiro em 861º, Fortaleza em 1.926º, Salvador em
  3.864º;
- últimos: Alto Alegre (RR, terra Yanomami), Santo Amaro do Maranhão, e Santa Cruz do Arari, Ponta de Pedras e
  Cachoeira do Arari, no Marajó;
- a faixa de 90% da posição fica mais estreita: mediana de 880 posições nas cidades de até 5 mil habitantes,
  730 nas de 5 a 20 mil, 510 nas de 20 a 100 mil e 270 nas de mais de 100 mil;
- vida longa e saúde andam juntas (correlação 0,73); segurança é a mais independente das outras (0,20 com
  educação). 37 cidades têm nota de saúde abaixo de 0,1, todas com os quatro indicadores muito ruins (em
  Amajari, RR, 63 óbitos infantis por mil nascidos e 76% sem pré-natal completo).

### Quinta rodada: mortes anotadas na cidade vizinha

O caso: Jandira (SP) saía no 205º lugar, à frente de Barueri (523º), quase só pela esperança de vida: 82,6 anos
contra 77,3. Em 2010 o Atlas dava o contrário (75,5 e 77,0). As duas cidades se conhecem pelos hospitais:
- Jandira quase não tem hospital: em 2022–2024, 8 mortes em hospital dentro da cidade. 62% dos moradores morrem
  em outra cidade (18% em São Paulo, 16% em Barueri, 13% em Itapevi);
- os hospitais de Barueri recebem a região: um terço das mortes neles é de moradores de outras cidades. E a
  mortalidade de Barueri, padronizada pela idade, ficava 33% acima da da região imediata de São Paulo. Desde
  2010 a esperança de vida de Barueri subiu 0,3 ano, contra 3 a 6 anos nas vizinhas.

A declaração de óbito leva o endereço que a família ou o hospital informam. Parte dos moradores das cidades sem
hospital deve estar sendo anotada como moradora da cidade do hospital: o endereço de um parente, usado para ser
atendido lá, ou o do próprio hospital quando falta o da pessoa. A cidade do hospital ganha mortes que não são
dela, e a vizinha perde. É uma hipótese que os números sustentam, não uma conferência caso a caso.

Decisão: a vida longa vem da região imediata (◆, com o motivo) também quando as mortes parecem trocadas, pela
mortalidade padronizada contra a da região imediata:
- **cidade-polo:** pelo menos 100 mortes em hospital na janela, 25% ou mais delas de moradores de outras cidades,
  e mortalidade acima de 1,2 vez a da região mesmo no limite inferior de 95%;
- **cidade sem hospital:** 50% ou mais das mortes dos moradores em outra cidade e mortalidade abaixo de 0,9 da
  da região mesmo no limite superior de 95%.

Uma cidade-polo com mortalidade alta de verdade também cai na regra. A região é o melhor que se pode dizer dela
enquanto o endereço das mortes não for confiável.

Os dados novos vêm do próprio SIM (`dados.py`): o grupo `fora` em `obitos.csv` (morte em município diferente do
de residência) e `obitos_hospital.csv` (mortes em hospital pela cidade onde ocorreram, e quantas de moradores de
fora).

Resultado (2022–2024):
- 112 cidades marcadas pela troca, 94 delas novas (1,4% da população). Com as de registro ruim, 548 cidades
  (10%) têm a vida longa da região, com 5,6% da população (antes, 454 e 4,3%);
- **10 cidades-polo:** Duque de Caxias (RJ); Barueri, Embu das Artes, Itapevi, Francisco Morato, Itapecerica
  da Serra e Pirajuí (SP); Campina Grande do Sul e Lapa (PR); Santo Amaro da Imperatriz (SC). Barueri vai de
  77,3 para 81,2 anos e do 523º para o 221º lugar; Itapevi, do 1.299º para o 863º;
- **102 cidades sem hospital**, quase todas pequenas (mediana de 7 mil habitantes) e espalhadas pelo país: 36 no
  Nordeste, 25 no Sudeste, 20 no Sul, 16 no Norte e 5 no Centro-Oeste (16 no RS, 15 em MG, 13 no MA). Entre
  elas Icatu (MA), Maraú (BA), Careiro da Várzea (AM) e Bombinhas (SC). Antes da regra, a esperança de vida
  delas tinha subido 4,0 anos desde o Atlas de 2010 (mediana), contra 3,1 no Brasil;
- **Jandira não cai na regra.** A mortalidade dela fica só 10% abaixo da da região (limite superior 0,94), o
  que pode ser real. Para pegá-la seria preciso subir o limite para 0,95, o que marca mais 83 cidades: seria
  ajustar a regra a um caso. Barueri e Jandira ficam praticamente empatadas: índice 0,802 (faixa de 0,795 a
  0,807) e 0,805 (de 0,796 a 0,813), posições 221 e 205 com faixas que se sobrepõem quase inteiras;
- o resto mal muda: os primeiros e os últimos são os mesmos, São Paulo vai do 143º para o 144º, o Rio do 904º
  para o 906º. A correlação com o IDHM 2010 (0,834) e com o IFDM 2023 (0,825) fica igual, e a da esperança de
  vida com a do Atlas sobe de 0,660 para 0,662;
- **a revisar:** cidades com presídio, hospital psiquiátrico ou asilo grandes também recebem mortes de quem
  veio de fora, e a regra pode pegá-las pelo mesmo caminho.

### Sexta rodada: moradia e infraestrutura

Por quê agora: na seção acima, água, esgoto e internet tinham ficado fora da nota por não serem anuais. Dois
motivos mudaram a decisão:
- **o que as pessoas reclamam.** Lemos os 880 comentários dos 61 posts do Instagram com comentário (25/11 a
  20/12/2026; quase todos "para onde foi o dinheiro da prefeitura de X"), sem nome de ninguém. Tirando as
  nossas respostas, sobram 774. Depois de "o dinheiro some" (9%), o que mais aparece é serviço que não chega:
  remédio, médico e hospital (9%), escola (6%), mato, praça e cidade abandonada (6%), buraco e asfalto (4%),
  ônibus e trânsito (3%), água que não chega na torneira e esgoto (2%), enchente (2%). Iluminação quase não
  aparece (2 comentários). O comentário mais curtido (113) foi "do jeito que a cidade está não foi bem assim";
- **o Índice de Progresso Social** põe moradia, saneamento e acesso à informação numa dimensão própria, e o
  Censo 2022 publicou a Pesquisa Urbanística do Entorno por cidade, coisa que o de 2010 tinha só nas cidades
  grandes.

O que o Censo mede e o que não mede: **existência** (a rua é pavimentada, tem bueiro, tem calçada), não
**conservação**. O buraco no asfalto, o mato alto e a praça abandonada, as queixas mais comuns, não estão em
fonte nacional nenhuma. Procuramos:
- **satélite e mapa colaborativo:** o HeiGIT (Universidade de Heidelberg) classificou ruas do mundo todo em
  pavimentada ou não, com fotos do Mapillary e o OpenStreetMap (ISPRS Journal, 2025; arXiv 2410.19874). Diz
  se a rua tem asfalto, não se o asfalto está bom, e cobre cerca de um terço das ruas, mais nas cidades
  fotografadas. Fica como conferência do Censo, não como fonte;
- **luz noturna** (VIIRS Black Marble, da NASA, mensal): mede toda a luz, de casa, loja, indústria e rua junto.
  Não separa iluminação pública;
- **ANEEL:** a energia de iluminação pública por cidade não está nos dados abertos;
- **Fala.BR e ouvidorias:** sem exportação aberta por cidade;
- **apps de zeladoria** (156, SAC das prefeituras): cada cidade tem o seu, nada comparável.

Por isso a dimensão fica com o que se mede igual no país inteiro (ver a seção 6). Duas decisões:
- **água pela definição do Plansab** (encanada dentro de casa, da rede, de poço ou de nascente). A primeira
  versão contava só rede ou poço profundo e jogava Canguçu (RS), onde o sítio tem poço raso encanado, para 42%;
  pelo Plansab, 99%. Buíque (PE), onde falta encanamento, segue em 49%;
- **o hospital pelo parto, não pela internação.** O Guilherme perguntou se o morador internado em outra cidade
  (e o de fora internado aqui) indica alguma coisa. Indica duas coisas diferentes:
  - para quem mora, a **distância** é o que pesa: ser internado na cidade vizinha a 15 km é a rede funcionando,
    a 150 km é falta de hospital. A parte internada "fora" não serve, porque a cirurgia do coração deve ficar
    no polo;
  - para a cidade que **recebe**, é o papel de polo regional. Não é bem-estar de quem mora lá, e é justamente o
    que bagunçou as mortes de Barueri (quinta rodada). Fica fora da nota.
  
  Entre as distâncias, a do parto é a mais limpa: toda criança nasce num hospital, o parto não espera e não
  depende de especialidade rara. A da internação (SIH, a cidade de cada hospital pelo CNES) anda junto
  (correlação de postos 0,78 entre as cidades) e fica como conferência.

  A distância é de sede municipal a sede municipal (Localidades 2022 do IBGE). A primeira versão usava o
  centro do polígono do município, que em Altamira (PA) fica a 409 km da cidade: Alta Floresta d'Oeste (RO)
  aparecia com 90% dos partos longe porque o centro do município fica perto da Bolívia.

O que a conta do parto mostra sozinha: **o parto está ficando mais longe.** Em 2015, 7,6% dos bebês nasceram a
50 km ou mais de casa (média de 13,7 km); em 2024, 10,1% (17,1 km). Para a internação, 12,1% e 14,8%. Em 384
cidades (7%), quase todos os bebês (90% ou mais) nascem longe; em 2.642 (47%), menos de 10%. 50 km em linha reta é mais ou menos uma hora de
estrada; dentro da mesma cidade a distância conta zero, o que subestima os municípios enormes da Amazônia.

Resultado (2022–2024, sem vacinação e sem RAIS, para comparar com a quinta rodada):
- a dimensão vai de 0,02 (Morro Cabeça no Tempo, PI: 32% com água encanada, quase ninguém com esgoto, 38% com
  sinal 4G e 91% dos bebês nascendo a mais de 50 km) a 0,999 (Maringá, PR); mediana 0,72. Afuá (PA), a
  cidade das palafitas no Marajó, fica em 0,10. Por estado, de 0,96 no DF e 0,93 em SP a 0,39 no AC e 0,38 em
  RR;
- anda junto com as outras dimensões sem repetir nenhuma: correlação de postos de 0,74 com renda, 0,62 com
  saúde, 0,59 com vida longa, 0,48 com segurança e 0,46 com educação;
- o índice muda pouco no geral (correlação de postos 0,991 com o anterior; metade das cidades anda menos de
  128 posições) e mais nas pontas da infraestrutura. Sobem as cidades médias do Nordeste com saneamento bom:
  Itabaiana (SE) do 4.627º para o 4.117º, Itabuna, Candeias e Juazeiro (BA), Picos (PI). Descem as rurais
  sem esgoto, sem internet ou longe da maternidade: Baião e Acará (PA), Buíque e São Bento do Una (PE), Granja
  e Pacajus (CE), Canguçu (RS). As cidades com mais de 100 mil habitantes sobem em média 183 posições;
- Jandira vai do 205º para o 157º e Barueri do 221º para o 147º: as duas têm quase tudo, e Barueri tem mais
  bueiro (80% contra 50%);
- os primeiros e os últimos quase não mudam (São Caetano do Sul segue em 1º, Humberto de Campos, MA, em
  último). A correlação com o IDHM 2010 sobe de 0,834 para 0,860, e com o IFDM 2023 de 0,825 para 0,841.

A revisar:
- a Pesquisa do Entorno só percorre os setores urbanos com ruas ordenadas: na cidade muito rural, "rua" fala
  da sede. E o Censo não diz se a água chega todo dia; para isso, as paralisações e a intermitência do SNIS
  (hoje SINISA), que é declaração do prestador e falta em muitas cidades;
- banda larga fixa por domicílio conta as empresas (Barueri tem 1,7 acesso por casa); com a meta em 0,8, isso
  só pesa até o teto;
- interpolar o Censo de 2010 para dar movimento às janelas de 2015 a 2021.

### Sétima rodada: vacinação na saúde

`fonte_vacinas.py` terminou: 2015–2022 do TabNet (pelo local de aplicação) e 2023–2024 refeitos dos microdados
da RNDS (pelo município onde a criança mora), 24 meses lidos sem guardar nada além das contagens. Conferência
com o publicado em 2023, Brasil: penta 86,5% (publicado 83,7%), pólio 87,3% (84,7%), pneumo 87,7% (86,9%),
tríplice viral D1 87,8% (86,9%). Ficamos 1 a 3 pontos acima, o que cabe nas doses registradas depois do
fechamento do número oficial, mas isso ainda não foi conferido. Em 2024: 82,7%, 82,6%, 80,3% e 76,1%.

Entra como quinto indicador da saúde (média das quatro vacinas, cada uma presa em 100%; piso 50%, meta 95%),
**só com os anos refeitos pela residência, 2023 e 2024.** A primeira versão punha também 2022 do TabNet, que é
pelo local de aplicação e sofreu com as doses que não chegaram ao sistema na troca do SI-PNI pela RNDS em
2021–2022 (Jandira tem 31% em 2021 e 46% em 2022 no próprio TabNet). Decisão do Guilherme, 20/12/2026: só a
residência. Consequência na série: as janelas até 2020–2022 ficam sem vacinação (a saúde com quatro notas);
2021–2023 tem um ano, 2022–2024 tem dois. Quando houver microdados pela residência dos anos anteriores, a
vacinação pode voltar para a série inteira.

Resultado (2022–2024, sobre a sexta rodada):
- mediana das cidades 91,6%; 713 cidades abaixo de 80% (com 2022 na janela eram 784). **Quanto maior a
  cidade, menor a cobertura:** mediana de 92,9% até 20 mil habitantes, 89,3% de 20 a 100 mil e 81,3% acima de
  100 mil. São Paulo e Barueri ficam em 79,6%, Belém em 66,5%, Jandira em 60,3%;
- quase não anda junto com as outras dimensões (correlação de postos de −0,19 a 0,03): é o primeiro indicador
  do índice em que a cidade pequena vai melhor que a grande;
- o índice quase não muda (correlação de postos 0,999; metade das cidades anda menos de 34 posições). Jandira
  cai do 157º para o 314º, Barueri do 147º para o 194º, São Paulo do 110º para o 139º; o Rio sobe do 711º para
  o 697º (90,7%);
- **a revisar:** mesmo pela residência, parte da cobertura baixa das cidades grandes pode ser dose aplicada em
  clínica particular que não chega à RNDS, ou criança com endereço de outra cidade. Jandira fica baixa nos dois
  anos (de 54% a 66%, conforme a vacina), o que pede uma conferência com a secretaria de saúde.

### Oitava rodada: o Censo 2010 na série

Até aqui as janelas antigas repetiam o Censo 2022, o que fazia a infraestrutura de 2015 parecer igual à de hoje.
Agora cada item do Censo tem também o valor de 2010, e cada ano entre os dois fica na linha reta que liga um ao
outro (2016 fica na metade do caminho). De 2022 em diante fica o de 2022, sem projetar.

Como 2010 foi casado com 2022:

| Item | Tabela de 2010 | Diferença para 2022 |
|---|---|---|
| Água | 2065, água canalizada em pelo menos um cômodo | em 2010 a canalização só foi perguntada na amostra e a tabela conta domicílios, não moradores |
| Esgoto | 3216, rede geral ou pluvial ou fossa séptica | nenhuma relevante |
| Lixo | 3217, coletado | nenhuma |
| Bueiro, iluminação e calçada | 9587, que o IBGE fez para comparar 2010 com 2022 | nenhuma: o 2022 dela bate com a 6591 em todas as cidades (diferença máxima 0) |
| Pavimento | 3365, áreas urbanas com ordenamento regular | o recorte de 2010 é um pouco diferente do de 2022 |

Medianas das cidades, 2010 → 2022: água 94% → 98%, esgoto 37% → 59%, lixo 73% → 85%, pavimento 78% → 90%,
calçada 51% → 85%, bueiro 17% → 35%, iluminação 97% → 98%. A calçada é a que menos se parece entre os dois
anos (correlação 0,59), e a iluminação já estava perto do teto (0,40).

A banda larga de 2015 a 2018, que faltava, veio do arquivo histórico de densidade da Anatel
(`Densidade_Banda_Larga_Fixa.csv`, dentro de um zip de 1 GB, lido só nessa tabela de 16 MB). Ele bate com o
Meu Município nos anos em que os dois existem; Jandira tem 17,7 acessos por 100 moradores em dezembro de 2019
nos dois.

Resultado (mediana da dimensão e do índice, por janela):

| Janela | Infraestrutura antes | Infraestrutura agora | Índice antes | Índice agora |
|---|---|---|---|---|
| 2015–2017 | 0,754 | 0,592 | 0,510 | 0,491 |
| 2017–2019 | 0,662 | 0,616 | 0,545 | 0,538 |
| 2019–2021 | 0,692 | 0,672 | 0,591 | 0,587 |
| 2022–2024 | 0,718 | 0,718 | 0,610 | 0,610 |

- a série ficou lisa: antes ela caía de 0,75 para 0,66 em 2017–2019 só porque a banda larga entrava naquele
  ano; agora sobe todo ano;
- a janela 2022–2024 não muda em nenhuma cidade (só usa 2022 em diante);
- de 2015–2017 para 2022–2024 a infraestrutura mediana sobe 0,11, e só 91 cidades caem;
- entre as de 50 mil habitantes ou mais, as que mais andaram ficam no Ceará e no Pará (Pacajus, Canaã dos
  Carajás, Beberibe, Acaraú, Dom Eliseu, de 0,17 a 0,19).

**A revisar:** o sinal 4G só existe a partir de 2021. Na janela 2019–2021 ele entra e soma 0,02 à mediana
(0,651 sem ele, 0,672 com ele): metade do salto daquela janela é a entrada do indicador, não melhora.
Para comparar no tempo, a evolução sem o 4G é a mais limpa. A vacinação tem o mesmo problema a partir de
2021–2023.

### Comparação com o IPS Brasil 2026

Baixadas as planilhas das edições 2024, 2025 e 2026 e o relatório metodológico de 2026
(`data/raw/ipsbrasil/`; conta em `prototipo/saida/compara_ips.py`). A planilha não traz o código IBGE: as
cidades foram casadas por nome e UF, e as seis com grafia diferente (Açu/Assú, Arês/Arez, a antiga Governador
Edison Lobão, hoje Ribeirãozinho do Maranhão, e outras), à mão. Comparado com a nossa janela 2022–2024.

**O que cada um mede.** O IPS tem 57 indicadores em 12 componentes e deixa a renda de fora de propósito. Temas
dele que não temos: meio ambiente (áreas verdes, emissões, focos de calor, desmatamento), direitos (programas da
prefeitura, Justiça), inclusão (mulheres e negros na Câmara, violência notificada), ensino superior, nutrição
(obesidade, subnutrição, ultraprocessados), suicídio, perdas de água, paredes e piso da casa, qualidade da
internet móvel. Temas nossos que ele não tem: renda e emprego, a esperança de vida de agora (a dele é do Censo
2010), o parto longe de casa, a rua (calçada, bueiro, pavimento) e a faixa de incerteza.

**Onde concordam.** Correlação de postos 0,785 no geral. Nos indicadores com a mesma fonte, quase iguais:
distorção idade-série 0,98, sinal 4G 0,97, gravidez na adolescência 0,93, abandono no médio 0,92, banda larga
0,90; educação inteira 0,91.

**Onde discordam, e por quê:**

1. *Morte mal registrada.* Nas 548 cidades em que o cartório registra mal os óbitos, o IPS dá a melhor nota de
   doença crônica (percentil mediano 80, contra 47 nas demais) e de saúde e bem-estar (76 contra 48): quem não
   registra a morte parece saudável. Nós pomos essas cidades no percentil 8 de vida longa. O próprio relatório
   do IPS avisa que a subnotificação "sempre pode ser considerada", mas não corrige. Por isso a nossa doença
   crônica e a dele quase não se parecem (0,06) e a vida longa e a saúde e bem-estar dele ficam em 0,20.
2. *Cidade grande.* O IPS põe as capitais bem mais alto: acima de 500 mil habitantes, percentil mediano 94 no
   IPS e 77 no nosso. Brasília fica em 18º no IPS e em 472º no nosso, Campo Grande em 41º e 1.306º, João Pessoa
   em 225º e 2.249º. O que derruba as capitais no nosso é a saúde (vacinação, pré-natal) e a educação. O IPS
   confirma a vacinação baixa: pela pólio, João Pessoa tem 58% (nós 57%), Jandira 46% (nós 60%), São Luís 54%
   (nós 73%); quanto maior a cidade, mais as duas fontes concordam (0,79 acima de 500 mil). A diferença é o
   peso: no IPS a vacina é 1 de 57 indicadores e tudo entra por média simples, que deixa uma nota alta cobrir
   uma baixa. No nosso a vacina pesa na saúde, e a média geométrica não deixa compensar.
3. *Saneamento e moradia.* Os do IPS vêm do CadÚnico, que só cobre as famílias cadastradas, não a cidade
   inteira: água pela rede tem mediana de 77% no IPS e 98% no Censo (definições diferentes também), e as duas
   medidas de água se parecem pouco (0,47 a 0,60).
4. *Quem cada um prefere.* O IPS sobe as cidades-polo do interior do Nordeste (Itabaiana-SE, Campina Grande,
   Patos, Timon); o nosso sobe as periferias de região metropolitana com renda e infraestrutura melhores
   (Alvorada-RS, Ananindeua, Caucaia, Itaboraí, Marituba).

**O pedaço do IPS que não temos é o mais frágil dele.** A dimensão Oportunidades quase não anda com as outras
duas do próprio IPS (0,13 e 0,14). Direitos individuais não anda com nada (0,15 com o IPS, 0,00 com o PIB por
habitante), e Inclusão social anda ao contrário do resto (−0,20 com o próprio IPS, −0,39 com o PIB por
habitante). Uma explicação provável, não testada: a violência notificada no Sinan sobe onde há serviço que
notifica, e a cidade que notifica mais perde ponto.

**Outros pontos do IPS:** a esperança de vida é de 2010; os pesos saem de uma análise de componentes principais
refeita a cada edição, e por isso as edições publicadas não se comparam (o site mostra uma série recalculada,
mas a planilha não); 4.078 valores vazios preenchidos com a média de anos anteriores ou do estado; na
planilha de 2026, 375 valores de emissões aparecem como data. De 2025 para 2026 a correlação é 0,968, e as
cidades pequenas mudam mais de posição (5,4 pontos de percentil abaixo de 5 mil habitantes, 1,9 acima de 100
mil).

**Contra os índices antigos:** o nosso anda mais perto do IDHM 2010 (0,86, contra 0,76 do IPS) e do IFDM 2023
(0,84, contra 0,73), em boa parte porque os dois também medem renda.

**Quem é melhor?** Não existe uma régua de verdade para comparar, então a resposta depende do que se quer medir.
No que os dois medem, o nosso usa dados mais novos e da cidade inteira e corrige o registro de óbitos, que no
IPS distorce a saúde de centenas de cidades. O IPS cobre mais temas, mas os temas a mais são justamente os mais
fracos dele.

**O que vale trazer do IPS** (em ordem de custo-benefício):

1. ~~*Casa*: paredes e adensamento pelo Censo 2022 (a cidade inteira, não o CadÚnico)~~: feito na nona rodada.
2. ~~*Ensino superior*: adultos de 25 anos ou mais com superior completo, pelo Censo 2010 e 2022~~: feito na
   nona rodada. A RAIS que está baixando não guarda escolaridade, e o Censo cobre a cidade inteira.
3. ~~*Falta d'água e perdas* (Sinisa)~~: medidos e deixados fora da nota (ver "Falta d'água e perdas").
4. ~~*Arborização da rua*~~: feita na décima primeira rodada.
5. ~~*Suicídio*~~: feito na décima primeira rodada.
6. ~~*Meio ambiente* (focos de calor e desmatamento do Inpe e do MapBiomas)~~: fica como contexto, fora da nota,
   num cartão da página da cidade (ver "Meio ambiente, como contexto"). Emissões de CO2 e vulnerabilidade climática
   do IPS ficam de fora.
7. ~~*Cultura e lazer*~~: feito na décima quinta rodada, com outra régua (o que existe a até 30 km, e não a
   contagem de 0 a 11 do IPS). Praças, parques e verde urbano do IPS ficam de fora.

Ficam de fora, pelos problemas acima: violência notificada no Sinan, programas declarados na Munic, dados da
Justiça por comarca e obesidade do Sisvan (que só pesa quem é atendido pelo SUS).

### Nona rodada: a casa e o superior completo

As duas primeiras ideias tiradas do IPS. Vêm do Censo, da cidade inteira (no IPS, a casa vem do CadÚnico, só
das famílias cadastradas), e ligam 2010 a 2022 ano a ano, como os outros itens do Censo.

**Casa** (nova nota da moradia e infraestrutura, média de duas):

- *parede boa*: alvenaria, com ou sem reboco, taipa rebocada ou madeira de obra, contra taipa sem reboco,
  madeira aproveitada, palha e sem parede. Em 2022 o IBGE juntou "alvenaria com revestimento" e "taipa com
  revestimento" numa categoria só; por isso a taipa rebocada de 2010 também conta como boa;
- *"outro material" fica fora da conta*, nos dois anos. Em 2022 essa categoria salta em cidades sem sinal de
  barraco: em Barão de Antonina (SP), 35% dos domicílios, quando em 2010 99% tinham parede boa; em Gouvelândia
  (GO) e Pilõezinhos (PB), mais de 20%. Parece casa pré-moldada. Com ela dentro, 77 cidades pioravam mais de 5
  pontos de 2010 para 2022; sem ela, 22, e a correlação entre os dois anos sobe de 0,72 para 0,81;
- *aperto*: domicílios com mais de 3 moradores por dormitório, o corte do déficit habitacional da Fundação João
  Pinheiro;
- mediana das cidades: parede boa 99,2% em 2010 e 99,7% em 2022; aperto 3,5% e 1,5%. Os piores ficam no
  Maranhão (taipa sem reboco: Marajá do Sena 65%, Serrano do Maranhão 72%) e em terra indígena de Roraima e
  do Amazonas (Uiramutã: 41% de parede boa e 57% das casas com aperto).

**Superior completo** (nova nota da educação): adultos de 25 anos ou mais. Mediana 4,8% em 2010 e 9,9% em 2022;
vai de 1,9% (Coqueiro Seco-AL) a 48% (São Caetano do Sul). A meta de 40% fica perto das cidades mais
escolarizadas de hoje (Florianópolis e Vitória 42%) e da média da OCDE de 25 a 64 anos. Em 2010 o total exclui
quem tem instrução "não determinada", que em 2022 não existe.

Efeito (janela 2022–2024):

- o índice quase não muda: correlação de postos 1,000, metade das cidades anda menos de 26 posições;
- a educação cai de 0,689 para 0,620 na mediana, porque quase toda cidade está longe da meta de superior;
  a moradia sobe de 0,718 para 0,744, porque quase toda casa tem parede boa;
- as cidades de 100 mil habitantes ou mais sobem 13 posições em média: São Paulo do 139º para o 96º, Brasília
  do 472º para o 303º, Niterói do 1.085º para o 694º, Porto Alegre do 992º para o 653º;
- as maiores subidas são de cidades com infraestrutura muito ruim e casa boa: Mirante (BA) sobe do 4.637º para
  o 4.127º porque a moradia dobra, de 0,12 para 0,24 (parede boa em 100% das casas, aperto 1,3%), e na média
  geométrica a dimensão mais fraca é a que mais pesa;
- as maiores quedas são de cidades pequenas com escola muito boa e pouca gente formada: Álvaro de Carvalho
  (SP) cai do 647º para o 873º (superior 4,4%);
- contra o IDHM 2010 e o IFDM 2023, a correlação quase não muda (0,861 e 0,843).

**A revisar:** o superior completo anda junto com a renda (0,69) e mede em parte a mesma coisa. Fica por ora
porque o IDHM e o IPS também medem a escolaridade dos adultos, e porque ele mede quem ficou na cidade depois
de estudar.

### Décima rodada: a RAIS de 2015 a 2025, medida no arranjo populacional

`fonte_rais.py` terminou: 11 anos, todos os municípios. O total de vínculos ativos em 31/12 bate com a
divulgação oficial do MTE em todos os anos (2023 com a revisão do próprio MTE), menos 2019, que fica 1,8%
abaixo (46,7 milhões contra 47,6). O Leia-me do MTE diz que os microdados de 2019 foram refeitos pela nota
técnica da RAIS 2020; os seis arquivos regionais foram lidos, então a diferença é a revisão, não arquivo
faltando.

Com a RAIS, a renda ganha emprego formal (vínculos sobre a população de 15 anos ou mais) e massa salarial por
habitante. Mediana das cidades: 18,3% de emprego formal e R$ 378 de massa salarial por mês por habitante.

**O problema:** a RAIS conta o emprego onde fica a empresa, não onde a pessoa mora. Barueri tem 147 vínculos
para cada 100 adultos e R$ 5.924 por habitante; 699 cidades passam do teto de 36%. Medido na cidade, o índice
sobe os polos de emprego e derruba as cidades-dormitório: Barueri vai do 182º para o 42º, São Paulo do 96º para o
19º, Brasília do 303º para o 112º, e Jandira cai do 330º para o 482º. É o mesmo viés do IFDM, que usa a RAIS
assim (e por isso a correlação com ele sobe de 0,84 para 0,88).

**Teste:** emprego e massa salarial medidos na região imediata (o mercado de trabalho), com a taxa da região
para cada cidade. Jandira fica no 247º, Barueri no 66º, Osasco no 171º, São Paulo no 26º. Mas a região imediata
é larga, e a cidade pequena longe do polo ganha um emprego que não alcança.

| | sem RAIS | RAIS na cidade | RAIS na região imediata |
|---|---|---|---|
| correlação com o IDHM 2010 | 0,861 | 0,871 | 0,843 |
| correlação com o IFDM 2023 | 0,843 | 0,878 | 0,829 |
| metade das cidades anda menos de | | 158 posições | 139 posições |

Opções: (1) RAIS na cidade, como o IFDM; (2) RAIS no arranjo populacional do IBGE, que junta só as cidades
ligadas por gente que vai trabalhar ou estudar na outra todo dia (as de fora ficam com o próprio número); (3)
redistribuir os empregos para a cidade onde o trabalhador mora, com os fluxos casa–trabalho do Censo; (4) deixar
a RAIS de fora e medir a renda só pelo CadÚnico e pelo IR.

**Decisão (20/12/2026): arranjo populacional.** A tabela é a da 2ª edição do IBGE (2016, com o deslocamento do
Censo 2010): 294 arranjos com 953 cidades; o de São Paulo junta 37. Em cada arranjo somam-se os empregos, a
massa salarial e os moradores, e todas as cidades ficam com a taxa do arranjo; as outras 4.617 ficam com o
próprio número (`arranjos()` em `dimensoes.py`).

| | sem RAIS | RAIS na cidade | na região imediata | no arranjo |
|---|---|---|---|---|
| correlação com o IDHM 2010 | 0,861 | 0,871 | 0,843 | 0,869 |
| correlação com o IFDM 2023 | 0,843 | 0,878 | 0,829 | 0,866 |
| Jandira | 330º | 482º | 247º | 217º |
| Barueri | 182º | 42º | 66º | 60º |
| São Paulo | 96º | 19º | 26º | 24º |
| Fortaleza | 1.831º | 1.131º | 1.531º | 1.249º |
| Ananindeua | 2.406º | 2.431º | 2.291º | 1.983º |

Jandira e Barueri ficam com a mesma taxa de emprego (46,9%, a do arranjo de São Paulo); o que ainda separa as
duas são as outras dimensões. As cidades acima de 100 mil habitantes sobem 197 posições em média.

**A revisar:** fora dos arranjos, as maiores mudanças são de cidade pequena. Cidades rurais do Sul caem cerca de
800 posições (Chapadão do Lageado-SC do 310º para o 1.166º, com 11,9% de emprego formal), porque o agricultor
familiar não tem carteira. Cidades pobres do Nordeste sobem até 1.800 (Monte das Gameleiras-RN, do 5.442º para o
3.615º, com 18,9%), porque a prefeitura é quase todo o emprego formal.

Conferência com a RAIS 2025 (vínculos com natureza jurídica de administração pública, 1xxx): no país, 22% do
emprego com carteira é público; nas cidades de até 5 mil habitantes a mediana é 52%, e nas do Nordeste até 20
mil, 77%. Em Monte das Gameleiras, 85% dos 18,9% são da prefeitura e de outros órgãos públicos (sobra 2,9% de
emprego privado); em Japi, 92%. Em Barueri, 4%. Ou seja, na cidade pequena pobre a nota de emprego mede o tamanho
da folha da prefeitura, e na cidade rural do Sul ela não vê o agricultor.

**Adotado (20/12/2026): emprego e massa salarial numa nota só ("trabalho formal"), e a renda é a média dela com
a pobreza**, em vez da média de três notas. O trabalho formal passa a pesar metade da renda, não dois terços. Correlação com o IDHM fica igual (0,869) e com o IFDM
cai pouco (0,866 → 0,862); as cidades que andam mais de 500 posições caem de 446 para 132, e mais de 1.000, de
16 para 5. Monte das Gameleiras fica no 3.917º (em vez de 3.615º) e Chapadão do Lageado no 938º (em vez de
1.166º). Jandira fica no 236º, Barueri no 74º e São Paulo no 32º.

### Décima primeira rodada: creche, suicídio e arborização

**Creche** (`fonte_creche.py`, educação): matrículas em creche da Sinopse do Censo Escolar, todas as redes, de
2015 a 2025, sobre as crianças de 0 a 3 anos (os menores de 1 ano mais 3/4 da faixa de 1 a 4). Os totais do
Brasil batem com os publicados (3.049.072 em 2015; 4.187.691 em 2024). Meta de 50%, a do Plano Nacional de
Educação; piso de 5%. Mediana das cidades: 40,7%. A matrícula conta na cidade da escola, e a taxa vai até 100%.

**Arborização** (moradia e infraestrutura, dentro da nota de rua): moradores com pelo menos uma árvore na face
da quadra, Censo 2022, tabela 6591, sem o "não declarado". Fica só com 2022: a de 2010 (tabela 3365) tem o mesmo
total no país (67% e 66%), mas cidade a cidade não bate (correlação de postos 0,67; Brasília de 35% para 84%,
Belém de 21% para 45%), e o IBGE a deixou fora da tabela 9587, que fez para comparar os dois Censos. Mediana
72%; piso 15% (o 2º percentil), meta 100%.

**Suicídio** (saúde, sexta nota): lesões autoprovocadas X60–X84 e Y87.0, como nos boletins do Ministério da
Saúde, pela residência, suavizadas como os homicídios. O total confere com o publicado (16.451 em 2022). Piso de
20 por 100 mil (perto do 98º percentil, 24), meta zero, como homicídio e trânsito. Entra na saúde, não na
segurança, porque é resultado de saúde mental, como no IPS.

**Mortes de intenção indeterminada.** Ao medir o suicídio, a capital paulista saiu com 1,8 por 100 mil, um terço
do país. O motivo: em São Paulo, quase metade das mortes violentas (45% no estado em 2023) fica como "evento de
intenção indeterminada" (Y10–Y34), sem dizer se foi agressão, suicídio ou acidente. A capital teve 2.337 delas
em 2023, contra 282 homicídios e 222 suicídios. Minas (31%), Ceará (23%) e Rio (22%) vêm depois. Isso esconde
suicídios e também homicídios, que já estavam na segurança.

Correção, como no GBD e na mesma lógica das causas mal definidas: em cada janela, as indeterminadas de cada
cidade são repartidas entre homicídio, trânsito, suicídio e outros acidentes (W00–X59, V90–V99), na proporção
que esses têm no estado, na mesma faixa de idade (`redistribuir_indeterminadas()` em `calculo.py`). São 48.304
mortes em 2022–2024. A proporção é a do estado e não a da cidade porque a da cidade pequena é instável.

| | antes (trabalho formal) | creche, árvore e suicídio, sem repartir | repartindo as indeterminadas |
|---|---|---|---|
| correlação com o IDHM 2010 | 0,869 | 0,869 | 0,870 |
| correlação com o IFDM 2023 | 0,862 | 0,862 | 0,862 |
| São Paulo | 32º | 19º | 39º (homicídio 2,6 → 6,2; suicídio 1,8 → 5,1) |
| Belo Horizonte | 100º | 67º | 162º (homicídio 11,5 → 16,2) |
| Rio de Janeiro | 393º | 281º | 346º |
| Fortaleza | 1.419º | 1.319º | 1.546º (homicídio 35,3 → 40,3) |
| Jandira | 236º | 128º | 138º |
| Barueri | 74º | 63º | 61º |
| Porto Alegre | 463º | 439º | 394º |

Repartindo, os estados que mais registram mal descem (Espírito Santo, em média 55 posições; Ceará, 47; Minas e
Rio, cerca de 30) e os que registram bem sobem (Paraíba, Rio Grande do Sul e Santa Catarina, cerca de 30).
Metade das cidades anda menos de 60 posições. O código está repartindo (`INDETERMINADAS = True`).

**A revisar:** em São Paulo, a maior parte das indeterminadas vai para "outros acidentes", porque no estado os
acidentes (quedas de idosos, sobretudo) são a maior parte das mortes violentas de causa conhecida. O Atlas da
Violência estima os homicídios ocultos com um modelo que usa mais informações do atestado (como o meio da
morte); aqui a repartição é só pela idade e pelo estado.

### Décima segunda rodada: o tempo até o trabalho

O índice media as mortes no trânsito (segurança), mas nada do transporte do dia a dia. Entra na moradia e
infraestrutura uma oitava nota, **trajeto longo**: a parte dos trabalhadores que levam mais de uma hora de casa até
o trabalho, entre os que trabalham fora de casa, pela cidade onde moram (Censo 2022, tabela 10330; Censo 2010,
tabela 3422). É contado na residência, ao contrário da RAIS, e pega a cidade-dormitório: Jandira 26,6%, Barueri
20,0%, São Paulo 29,1%; a mediana das cidades é 3,1%.

2010 e 2022 se ligam ano a ano, como os outros itens do Censo. A faixa "mais de uma hora" existe nos dois, e o
total do país quase não muda (11,4% e 11,0%). Em 2010 o universo é quem volta para casa todo dia; em 2022, quem
volta 3 dias ou mais na semana. Nas cidades com 20 mil trabalhadores ou mais, a ordem das cidades bate
(correlação de postos 0,89; 0,97 acima de 50 mil). Nas pequenas a correlação cai (0,54 com todas), porque quase
todas ficam entre 1% e 5% e qualquer ruído da amostra reordena; a diferença mediana é de 1,6 ponto.

Piso de 40%, perto do pior das periferias (Francisco Morato 47,9%, Japeri 44,9%), e meta zero. Com o 98º
percentil (18%), como nos outros itens, São Paulo, Rio e quase toda a periferia metropolitana ficariam juntos no
zero, e a nota não separaria uns dos outros.

Efeito: metade das cidades anda menos de 18 posições; as acima de 500 mil habitantes descem 60 em média. São
Paulo vai do 39º para o 69º, Jandira do 138º para o 203º, Barueri do 61º para o 83º, Francisco Morato do 747º
para o 997º. Correlação com o IDHM 0,868 (era 0,870) e com o IFDM 0,863 (era 0,862).

Fica como contexto, fora da nota, o ponto de ônibus na quadra (Pesquisa do Entorno, tabela 6591): a cidade
pequena não tem ônibus porque não precisa, e a nota a castigaria por isso.

### Comparação de novo, depois da décima segunda rodada

`prototipo/saida/compara_outros.py` refaz a comparação da oitava rodada, agora com casa, superior, RAIS, creche,
suicídio, arborização, trajeto e as mortes de intenção indeterminada repartidas. Correlação de postos com o
índice de cada um, janela 2022–2024:

| | antes (oitava rodada) | agora |
|---|---|---|
| IPS Brasil 2026 | 0,785 | 0,795 |
| IDHM 2010 | 0,859 | 0,868 |
| IFDM 2023 | 0,841 | 0,863 |

Entre eles, IPS x IDHM dá 0,758, IPS x IFDM 0,732 e IDHM x IFDM 0,854: o nosso anda mais perto de cada um dos
dois oficiais do que eles andam um do outro. A educação passou a andar mais com o "acesso à educação superior" do
IPS (0,42 → 0,54), por causa do superior completo; a infraestrutura, mais com a "moradia" (0,56 → 0,59), por causa
da casa.

As cidades grandes subiram e ficaram mais perto dos outros índices: as de 500 mil habitantes ou mais estão, na
mediana, no percentil 84 (eram 77; IPS 94, IDHM 96, IFDM 86). A mediana das capitais foi do 1.864º para o
1.479º (IPS 492º, IFDM 1.035º). Curitiba é a 13ª, Florianópolis a 32ª, São Paulo a 68ª.

Onde ainda discordamos, e por quê:
- **Capitais**: o que mais as puxa para baixo é a saúde (percentil mediano 38), por duas notas: vacinação dos
  bebês (77% nas capitais, 92% no país) e pré-natal incompleto (27% contra 18%). A vacinação baixa nas cidades
  grandes também aparece no IPS (pólio), mas segue a conferência pendente da sétima rodada (clínica particular que
  não chega à RNDS, criança com endereço de outra cidade).
- **Centro-Oeste**: percentil mediano 45, contra 51 no IPS, 62 no IDHM e 59 no IFDM. Vem de coisas medidas: o
  trânsito mata 33 por 100 mil (23 no país), o esgoto chega a 41% (59%), um quarto dos bebês nasce a 50 km ou mais
  de casa (11%) e a esperança de vida do IBGE para os estados de lá é menor. O IDHM e o IFDM pesam mais renda e
  escola, onde o Centro-Oeste vai bem (percentis 63 e 59 no nosso também).
- **Registro de óbito ruim** (548 cidades): percentil 14, perto do IFDM (15); IPS e IDHM ficam em 20 e 21.
- **Indicadores parecidos com os do IPS**: suicídio 0,64 (o IPS usa a taxa sem suavizar nem repartir as
  indeterminadas), homicídio 0,79, paredes 0,42 (o IPS usa o CadÚnico), arborização 0,17 (o IPS mede área verde
  por satélite, outra coisa).

### Falta d'água e perdas (Sinisa): ficam fora da nota

O Sinisa (Ministério das Cidades, sucessor do SNIS) publica por município, em 2023 e 2024
(`data/raw/sinisa/`), três indicadores ligados à falta d'água. Quem informa é a empresa ou o serviço de água.

| | cidades com o dado (2024) | população | 2023 x 2024 (postos) |
|---|---|---|---|
| perdas na distribuição (IAG2013), % | 5.110 (92%) | 97% | 0,72 |
| economias atingidas por intermitências (IAG3007), % | 3.539 (64%) | 80% | 0,58 |
| reclamações de falta d'água e vazamentos por economia (IAG3008) | 5.116 (92%) | 97% | — |

Nenhum entra:
- **intermitências**, que seria a falta d'água propriamente: falta em 36% das cidades, e o vazio não separa a
  cidade sem interrupção da que não informou (Belém sai como "não calculado, divisão por zero"); muda muito de um
  ano para o outro (0,58); passa de 100% em um décimo das cidades, porque a mesma casa conta a cada interrupção;
- **reclamações**: dependem de como cada empresa registra o atendimento; o 90º percentil foi de 22 em 2023 para
  145 em 2024. Belém tem 1,2; Salvador, 32;
- **perdas**: bem informadas e estáveis, mas medem a eficiência da empresa (a água que vaza antes de chegar), não se
  a água chega em casa. Cabem melhor no índice de gestão, na parte de serviços.

E o Sinisa só começa em 2023; antes disso, a série do SNIS tem outras definições. A água canalizada dentro de
casa (Censo) continua sendo a nota de água.

### Décima terceira rodada: pisos e metas por uma regra só

Até aqui cada piso e cada meta foi escolhido à mão, alguns pelo "pior que se vê", outros por uma meta de lei,
outros a olho. Agora todos saem de uma regra só (`prototipo/calibra.py`, sobre todas as cidades em todas as janelas
de 2015–2024):

- **nota 0** é o pior entre o que 1% das cidades e o que 1% dos brasileiros vivem (o 1º percentil do lado ruim,
  contando as cidades e contando as pessoas, e fica o mais baixo dos dois);
- **nota 1** é a meta que uma lei ou um plano nacional fixa para cada cidade, quando há (água 99% e esgoto 90% do
  Marco do Saneamento, vacinas 95% do Programa Nacional de Imunizações, creche 50% do Plano Nacional de
  Educação); senão, o melhor entre o que 1% das cidades e 1% dos brasileiros já alcançam;
- proporções arredondadas ao ponto percentual; o resto, com dois algarismos.

Metas nacionais de média (homicídios abaixo de 16 por 100 mil no Plano Nacional de Segurança Pública, a metade
das mortes no trânsito do Pnatrans, os Objetivos de Desenvolvimento Sustentável) não servem de nota 1: são para a
média do país, e metade das cidades já estaria nelas.

Por que contar as pessoas além das cidades: o tempo até o trabalho é coisa de região metropolitana. Só pelas
cidades, o piso seria 18%, e São Paulo, Rio e as periferias, um quinto da população, ficariam todos no zero. Com as
pessoas, o piso vai a 38%, quase os 40% escolhidos à mão na décima segunda rodada. O mesmo acontece no superior
completo (meta 37%, contra 40% à mão). E por que 1% e não 2%: com 2%, 80 cidades ficavam com a vida longa perto de
zero, 73 delas com a estimativa da região (registro ruim), e a média geométrica as derrubava por um número que nem
é delas. Com 1%, são 30.

| Indicador | à mão (até a 12ª rodada) | regra (piso → meta) |
|---|---|---|
| Esperança de vida (anos) | 65 → 80 | 68 → 83 |
| Doenças crônicas, 30 a 69 anos (por 100 mil) | 500 → 150 | 550 → 200 |
| Homicídios (por 100 mil) | 60 → 0 | 86 → 4,7 |
| Mortes no trânsito (por 100 mil) | 40 → 0 | 47 → 7,1 |
| Suicídios (por 100 mil) | 20 → 0 | 25 → 2,6 |
| Mortes antes de 1 ano (por mil nascidos) | 25 → 5 | 31 → 5,7 |
| Pré-natal com menos de 7 consultas | 50% → 0% | 67% → 7% |
| Mães de 10 a 19 anos | 25% → 5% | 31% → 6% |
| Internações evitáveis | 35% → 10% | 47% → 7% |
| Vacinas dos bebês (%)\* | 50 → 95 | 46 → 95 |
| Saeb, anos iniciais | 3 → 7,5 | 4,2 → 7,8 |
| Saeb, anos finais | 3 → 7,5 | 3,8 → 6,5 |
| Atraso escolar, fundamental (%) | 40 → 0 | 40 → 2,3 |
| Atraso escolar, médio (%) | 50 → 0 | 61 → 4,7 |
| Abandono, fundamental (%) | 5 → 0 | 6,8 → 0 |
| Abandono, médio (%) | 15 → 0 | 19 → 0 |
| Pobreza (CadÚnico) | 90% → 5% | 90% → 7% |
| Emprego formal | 0% → 36% | 4% → 52% |
| Massa salarial (R$ por habitante por mês) | 100 → 2500 | 74 → 2300 |
| Água\* | 40% → 99% | 33% → 99% |
| Esgoto\* | 0% → 90% | 1% → 90% |
| Lixo | 35% → 99% | 27% → 100% |
| Rua pavimentada | 40% → 100% | 29% → 100% |
| Calçada | 30% → 100% | 17% → 99% |
| Bueiro | 0% → 90% | 0% → 95% |
| Iluminação | 85% → 100% | 79% → 100% |
| Arborização | 15% → 100% | 11% → 99% |
| Trajeto de mais de 1 hora | 40% → 0% | 38% → 0% |
| Banda larga (acessos por domicílio) | 0 → 0,8 | 0,01 → 1,08 |
| Sinal 4G | 40% → 100% | 5% → 100% |
| Parto a 50 km ou mais | 75% → 5% | 99% → 0% |
| Parede boa | 90% → 100% | 82% → 100% |
| Mais de 3 por dormitório | 12% → 0% | 20% → 0% |
| Superior completo | 4% → 40% | 3% → 37% |
| Creche\* | 5% → 50% | 0% → 50% |

\* meta da lei ou do plano nacional. Esperança de vida, doenças crônicas e mortalidade infantil mudaram de novo na
décima quarta rodada (70 → 80, 480 → 240 e 27 → 6,9), com a troca da projeção do IBGE.

As mortes violentas ganham meta acima de zero (4,7 homicídios, 7,1 no trânsito, 2,6 suicídios por 100 mil: o que
as melhores cidades já têm) e piso mais baixo; a segurança sobe na mediana (0,53 → 0,69) e passa a pesar um pouco
menos no índice. O 4G tem piso de 5% porque a série começa em 2015, quando o sinal mal chegava ao interior: a nota
mostra o avanço.

Efeito, janela 2022–2024:
- a ordem quase não muda: correlação de postos de 0,996 com a anterior, e a cidade anda 76 posições na mediana;
- fica um pouco mais perto dos índices oficiais: IDHM 0,868 → 0,880, IFDM 0,863 → 0,872; IPS 0,795 → 0,785;
- a faixa de 90% da posição estreita (cidades de até 5 mil: 531 → 445 posições; de 5 a 20 mil: 454 → 374; de 20
  a 100 mil: 345 → 287; de mais de 100 mil: 175 → 150), porque as taxas de morte, que são o que mais varia por
  acaso, ganharam escalas mais largas;
- Curitiba vai à 5ª, Belo Horizonte de 207ª a 96ª, São Paulo fica na 67ª, Jandira na 152ª, Barueri na 79ª.

Contra as listas do IPS Brasil 2026 publicadas pelo G1: das 20 primeiras do IPS, 18 estão entre as 500 primeiras do
nosso (Curitiba é a 5ª aqui e a 5ª lá; Jundiaí, 12ª aqui); a líder Gavião Peixoto, com 4,8 mil habitantes, é a 270ª,
pela vida longa (0,69). Das 20 últimas, 17 estão entre as 500 últimas. As últimas do IPS são do Pará e de Roraima,
puxadas também pelo meio ambiente (desmatamento, queimadas, emissões), que aqui fica fora da nota; as nossas são do
Maranhão e do Piauí (72 das 100 últimas), pela vida longa e pela renda. A ordem das capitais bate em 0,86
(correlação de postos); Florianópolis e Vitória sobem aqui (2ª e 4ª entre as capitais, contra 8ª e 15ª), e Campo
Grande e João Pessoa descem. Os três primeiros estados são os mesmos: Distrito Federal, São Paulo e Santa Catarina.

Os pisos e as metas ficam fixos e escritos em `calculo.py` e `dimensoes.py`, para a nota de um ano poder ser
comparada com a de outro. A conta só se refaz de propósito, quando entra um indicador ou muda a série.

### Sensibilidade do ranking

`prototipo/sensibilidade.py` refaz o índice de 2022–2024 com outras escolhas razoáveis e compara a posição de cada
cidade com a oficial. Números de depois da validação (com a revisão de 2024 do IBGE, décima quarta rodada):

| Versão | correlação de postos | posições que a cidade anda (mediana) |
|---|---|---|
| pisos e metas à mão (antes da décima terceira rodada) | 0,988 | 126 |
| regra de 2% em vez de 1% | 1,000 | 20 |
| média aritmética em vez de geométrica | 0,993 | 93 |
| piso de 0,05 em vez de 0,01 na média geométrica | 1,000 | 1 |
| sem a saúde | 0,997 | 69 |
| sem a infraestrutura | 0,994 | 101 |
| sem a educação | 0,989 | 138 |
| sem a segurança | 0,983 | 177 |
| sem a vida longa | 0,955 | 292 |
| sem a renda | 0,943 | 317 |

A calibração e o tipo de média mexem menos que o acaso: juntas, a posição de uma cidade varia 205 posições na
mediana, contra 476 da faixa de 90% que vem dos dados (cidades de mais de 100 mil: 154 contra 194). O que mais mexe
é quais dimensões entram; renda e vida longa são as que mais pesam na ordem. A saúde é a que menos muda a ordem
quando sai: as seis notas, na média, se compensam. Das 100 primeiras, 43 ficam entre as 100 primeiras em todas as
versões, e 81 entre as 200; das 100 últimas, 47 ficam entre as 200 últimas.

### Décima quarta rodada: validação

`prototipo/validar.py` faz as quatro conferências de "Validação antes de publicar". A primeira achou um erro, e a
correção mudou bastante a ordem.

**1. Esperança de vida contra o IBGE: a projeção usada estava velha.** A calibração por estado usava a revisão de
2018 das Projeções da População (SIDRA 7362). Ela não tem a covid (põe o Brasil em 77,0 anos em 2021; a revisão de
2024 dá 72,8) e erra os estados: em 2022–2024, 3,2 anos acima em Santa Catarina, Espírito Santo e São Paulo, 4,1
abaixo no Piauí e 2,8 no Maranhão. E não fechava com os dados: para chegar nela, a calibração tinha de tirar 19% dos
óbitos registrados em Santa Catarina, e nenhum registro conta morte que não houve. Agora a calibração usa a revisão
de 2024 (`data/raw/ibge/projecao-2024/`, a que o IBGE fez com o Censo 2022 e que as tábuas anuais seguem): o fator
fica entre 1,00 (Bahia) e 1,13 (Maranhão), sempre acrescentando óbitos, como deve ser. Depois da troca, a média das
cidades fica a menos de 0,3 ano da do IBGE em todos os estados e janelas, menos no Amapá (0,9 abaixo; a conferir).

A revisão de 2024 quase fecha a distância entre Nordeste e Sul: o Piauí passa de 72,3 a 76,4 anos, São Paulo de
79,7 a 76,6. Com a esperança de vida mais parecida entre os estados, a regra da décima terceira rodada muda três
pisos e metas: esperança de vida 70 → 80 anos (era 68 → 83), doenças crônicas 480 → 240 (era 550 → 200),
mortalidade infantil 27 → 6,9 (era 31 → 5,7).

Efeito, janela 2022–2024:
- correlação de postos de 0,977 com a versão anterior; a cidade anda 196 posições na mediana;
- as capitais do Nordeste sobem: Teresina 1.947ª → 565ª, Fortaleza 1.494ª → 583ª, São Luís 1.922ª → 770ª; Brasília
  vai à 61ª, Belo Horizonte à 55ª, Curitiba à 3ª; São Paulo cai à 98ª. A mediana das capitais vai de 1.448ª a 592ª
  (no IPS, 492ª);
- entre as 100 últimas, o Piauí passa de 28 cidades a 6; ficam o Maranhão (38), o Pará (16), o Amazonas (9) e o
  Amapá (8);
- a vida longa passa a andar menos junto com as outras dimensões (correlação média entre as dimensões 0,51 → 0,38):
  antes, a projeção velha repetia o gradiente de renda entre os estados;
- correlação com os outros índices: IPS 0,785 → 0,769, IDHM 0,880 → 0,852, IFDM 0,872 → 0,848. O IPS usa uma
  esperança de vida com a distância antiga (Maranhão 70,7, Piauí 71,7, Santa Catarina 77,0); a nossa agora anda
  pouco com a dele (0,29 entre cidades);
- a faixa de 90% da posição alarga (cidades de até 5 mil: 445 → 619 posições; de mais de 100 mil: 150 → 193): com
  menos distância entre estados, o que sobra da vida longa é mais a diferença entre cidades, que tem mais acaso.

É o dado que mais decide a ordem, e vem de um modelo do IBGE. Se o IBGE revisar de novo, a ordem anda junto.

**2. Contra o IDHM 2010.** O índice de 2015–2017 ordena as cidades parecido com o IDHM 2010, sem ser igual:
correlação de postos de 0,879 (0,83 nas cidades de até 5 mil; 0,90 nas de 20 a 100 mil). A esperança de vida, sozinha,
anda pouco com a do Atlas (0,27; 0,46 nas de 100 mil ou mais), mas a do Atlas não vem de óbitos: foi estimada de
forma indireta, pelas perguntas do Censo 2010 sobre filhos nascidos e sobreviventes.

**3. Contra o IFDM 2013–2023** (série histórica da Firjan, nova metodologia, `data/raw/firjan/`). Em cada janela, a
nota de cada dimensão contra a média do IFDM da mesma área nos mesmos três anos:

| | índice x IFDM | saúde | educação | renda x emprego e renda |
|---|---|---|---|---|
| nível, 2015–2017 | 0,91 | 0,85 | 0,95 | 0,93 |
| nível, 2021–2023 | 0,86 | 0,73 | 0,92 | 0,93 |
| mudança de 2015–2017 a 2021–2023 | 0,41 | 0,60 | 0,67 | 0,45 |

A série anda junto onde os dois medem a mesma coisa: quem melhorou a saúde e a educação no IFDM também melhorou
aqui (0,60 e 0,67; 0,71 e 0,68 nas cidades de 100 mil ou mais), e os dois sobem na mediana. A saúde se afasta um
pouco no nível com o tempo porque a vacinação entra em 2021–2023.

**4. Estabilidade.** De uma janela para a seguinte, a cidade anda de 97 a 128 posições na mediana (65 nas de 100 mil
ou mais), e o 95º percentil fica entre 388 e 482. Saltos de mais de 1.000 posições são 93 em sete viradas de janela
(0,2%), 77% deles em cidades com menos de 20 mil habitantes, e 84% vêm da vida longa. Todos têm motivo:
- 33 estão na última virada (2021–2023 → 2022–2024), em grupos: planalto catarinense (Curitibanos, Santa Cecília),
  sul de São Paulo (Itapeva, Itararé, Apiaí) e Campos Gerais (Telêmaco Borba, Tibagi). É a covid de 2021 saindo da
  janela: essas cidades tiveram 52% mais mortes em 2021 do que num ano normal, contra 27% no Brasil. As janelas de
  2019–2021 a 2021–2023 mostram a covid, e isso precisa estar escrito na página;
- 15% dos saltos são a vida longa trocando entre a da cidade e a da região (a regra do registro ruim);
- os que caem muito, quase sempre, são homicídios que dispararam (Barra do Bugres e Nobres, em Mato Grosso).

### Décima quinta rodada: cultura e lazer

O IPS tem "acesso à cultura, lazer e esporte" e "praças e parques"; o nosso índice não tinha nada de lazer. Entra
uma nona nota na moradia e infraestrutura, a **cultura por perto**: quantos de cinco tipos de equipamento cultural
(biblioteca pública, museu, teatro ou sala de espetáculo, centro cultural e cinema) existem na cidade ou em outra
cuja sede fica a até 30 km da sede dela, em linha reta (`fonte_cultura.py`).

**Fontes.**

- *Munic do IBGE*, que pergunta à prefeitura se o município tem cada equipamento, de quem for (prefeitura,
  estado ou particular). Só perguntou sobre cultura em 2014 (suplemento de cultura), 2018 e 2021; as de 2023,
  2024 e 2025 não. Cada ano usa a última edição publicada até ele: 2015 a 2017 a de 2014, 2018 a 2020 a de 2018,
  2021 em diante a de 2021. Quando sair uma Munic com cultura de novo, ela entra nos anos seguintes.
- *Cinema pela Ancine*, e não pela Munic: o cadastro de salas de exibição guarda a data em que cada sala abriu e,
  se fechou, a data em que fechou, então dá o ano a ano (403 cidades com cinema em 2015, 495 em 2024). As duas
  não batem em tudo: em 2021, 104 cidades dizem à Munic que têm cinema sem sala registrada na Ancine (devem ser
  salas municipais ou cineclubes, que não precisam de registro), e 75 têm sala na Ancine e disseram "não".
  Salas itinerantes ficam fora.
- Cidade vizinha que não respondeu à Munic conta como sem o equipamento. Se a própria cidade não respondeu, o
  tipo sem resposta conta quando uma vizinha o tem; se nenhuma tem, a cidade fica sem a nota naquele ano (23
  cidades com a Munic de 2021; São José, SC, que não respondeu, fica com os 5 pelas vizinhas).

**Por que essa régua.** Testamos e deixamos de fora:

- *equipamentos por morador* (quantas bibliotecas, ginásios… por 10 mil habitantes, Munic 2021): a cidade
  pequena sai na frente só por ser pequena (correlação de −0,63 a −0,65 com a população), e cada prefeitura
  conta de um jeito (Brasília declara 3.518 instalações esportivas, São Paulo 49);
- *a contagem de 0 a 11 do IPS* (quantos tipos a cidade tem, Munic 2021): anda com o tamanho da cidade (0,54 com a
  população; mediana 2 nas cidades com menos de 5 mil habitantes, 8 nas com mais de 100 mil). Quem mora numa
  cidade pequena ao lado de uma grande tem o cinema da vizinha;
- *clube e ginásio*: o clube muda demais de uma edição para outra (68% de respostas iguais entre 2018 e 2021) e o
  ginásio existe em quase toda cidade. Os cinco que ficaram batem entre 2018 e 2021 em 83% (centro cultural) a 96%
  (cinema) das cidades;
- *praças e parques* (os do MapBiomas, que o IPS usa): são os polígonos que voluntários desenharam no
  OpenStreetMap, numa extração de novembro de 2023. Dão zero em 22% das cidades com menos de 5 mil habitantes e em
  24% das do Norte, e São Paulo nem aparece; é falta de mapa, não de praça. Uma extração mais nova não resolve;
- *verde urbano por satélite* (MapBiomas 10 m, na conta do IPS): 248 cidades passam de 100% (Nova Maringá, MT,
  2.152%), lideram cidades pequenas da fronteira agrícola e Curitiba fica com 1,5%. Mede quanto do perímetro
  urbano ainda é mato ou pasto, não praça: quase não anda com a árvore na quadra (0,17). Calcular o nosso a partir
  do mapa do MapBiomas pede o Google Earth Engine e continuaria contando terreno baldio como verde;
- o Censo 2022 não perguntou sobre praça no entorno das casas. O verde perto de casa fica com a árvore na quadra,
  que já está na nota de rua.

A régua: 30 km em linha reta é mais ou menos meia hora de estrada. "Existe ou não" quase não depende do tamanho da
cidade. Em 2024, a cidade típica alcança 4 dos 5 tipos; 1.904 cidades alcançam os 5 e 67, nenhum. Na mediana, a
do Norte alcança 3, a do Sudeste 5. Piso e meta pela regra da décima terceira rodada: 0,33 → 5.

**Por que dentro da moradia, e não como sétima dimensão.** A medida diz se existe, não a qualidade, se abre todo
dia ou se é perto de cada casa, e a edição mais nova é de 2021: é fraca para pesar um sétimo do índice. Como
sétima dimensão, a cidade mudava 253 posições na mediana, e quem não tem nenhum dos cinco despencava (Buriti
Alegre, GO, do 1.515º para o 4.580º lugar). Como nona nota da moradia:

- a cidade muda 30 posições na mediana (90% mudam até 87; a que mais muda, 193);
- o Nordeste sobe um pouco (mediana de 18 posições), o Centro-Oeste desce (39) e o Norte também (16);
- quem mais cai tem um tipo só, ou nenhum: São Roque de Minas (MG, 1.099º → 1.290º), Itamarandiba (MG), São
  Gabriel do Oeste (MS) e Buriti Alegre (GO, 1.518º → 1.704º, nenhum dos cinco); quem mais sobe: Icatu (MA,
  4.495º → 4.302º) e Nazária (PI), perto de São Luís e de Teresina;
- Jandira 188º → 183º, São Paulo 98º → 91º; o primeiro e o último não mudam (São Caetano do Sul e Peritoró);
- a validação da décima quarta rodada não muda: IDHM 0,878, a mesma estabilidade, e nenhum salto de mais de
  1.000 posições vem da moradia, nem nas viradas de edição da Munic.

Na página da cidade, um cartão novo ("Tem biblioteca, teatro e cinema por perto?") diz quais dos cinco a cidade
tem, quais estão numa vizinha e quais faltam.

### Meio ambiente, como contexto

Desmatamento e fogo aparecem na página da cidade num cartão próprio, "A cidade desmata e queima?", no grupo "A rua,
a casa e o que tem perto", e não entram na nota.

**De onde vem.** `fonte_ambiente.py` grava `saida/ambiente.csv`, uma linha por cidade e ano, de 2015 a 2025:

- desmatamento: MapBiomas, Coleção 11, planilha de desmatamento por município (perda de vegetação nativa), em
  hectares, com a vegetação primária (de pé desde 1985) separada da secundária (a que tinha crescido de novo);
- área queimada: MapBiomas Fogo, Coleção 11, por município, em qualquer cobertura;
- focos de calor: Inpe, satélite de referência, o número que o IPS usa. O Inpe dá o nome da cidade, e não o
  código; onze nomes antigos ou com outra grafia (Santo Antônio do Leverger, Fortaleza do Tabocão, Augusto
  Severo…) foram ligados à mão, e todos os focos casam com uma cidade;
- área do município: IBGE, Censo 2022 (tabela 4714).

Os dados do MapBiomas são abertos, com a fonte citada; os do Inpe e do IBGE, públicos.

**O que o cartão mostra.** Nos três anos do índice (2022–2024), os hectares de vegetação primária desmatada por ano,
a parte da área da cidade que isso é e a comparação com 2019–2021; e a área queimada por ano, também como parte da
área. "Parecidas" é a cidade do meio da faixa de população, como nos outros cartões. "Brasil" é o país inteiro
(tudo o que foi desmatado ou queimado, dividido pela área do Brasil), e não a média pesada pelos moradores, que daria
peso quase nenhum à Amazônia.

**Escolhas.**

- *Só a vegetação primária*, como no Prodes do Inpe. A secundária, cortada de novo depois de crescer, é 18% do total
  no Norte, 28% no Nordeste e no Centro-Oeste, 54% no Sul e 56% no Sudeste, muitas vezes rodízio de pasto ou roça.
  Contando as duas, a cidade do meio do Sudeste "desmataria" 0,16% da área por ano, e não 0,04%.
- *Por área da cidade, e não por morador*: por morador, a cidade amazônica com muito território e pouca gente fica
  sempre na frente. Por área, a cidade enorme pode perder muitos hectares e ainda ser uma parte pequena dela
  (Altamira, 42 mil hectares por ano, 0,26% da área), e por isso o cartão dá os dois números.
- *Os três anos do índice*. A Coleção 11 já tem 2025, mas nela o desmatamento primário de 2025 sobe 10% sobre 2024,
  enquanto o relatório de alertas do próprio MapBiomas (RAD) fala em queda de 26%. A diferença pede esperar a
  coleção seguinte.
- *Área queimada, e não focos*: a área diz quanto da cidade queimou; um fogo grande que dura dias vira muitos focos.
  As duas andam juntas (correlação de postos de 0,85 entre as cidades, de 2023 a 2025), e os focos ficam no arquivo
  para comparar com o IPS.

**Os números de 2022 a 2024.** O Brasil perdeu, por ano, 29,7 mil km² de vegetação primária (41,5 mil contando a
secundária) e queimou 211 mil km², 2,5% do território. A cidade do meio desmata 0,11% da área por ano e queima
0,20%; 7% das cidades não tiveram queimada. A do meio do Norte desmata 0,32% da área por ano, a do Nordeste 0,29%
(Caatinga e o cerrado do Matopiba), a do Centro-Oeste 0,15%, a do Sul 0,06% e a do Sudeste 0,04%. Em hectares,
quem mais desmata é São Félix do Xingu (46 mil por ano), Altamira (42 mil), São Desidério (38 mil), Apuí, Lábrea e
Porto Velho; as 100 que mais desmatam somam 42% do país. Em parte da área, Sebastião Leal (PI) perde 4,8% por ano.
No fogo, as 100 que mais queimam somam 60% do país, e Normandia, Boa Vista e Pacaraima, no lavrado de Roraima,
queimam de 36% a 50% da área por ano. Os números de uma janela batem com os da anterior (correlação de postos de
0,96 no desmatamento e 0,91 no fogo, 2019–2021 contra 2022–2024). Mais desmatamento anda com nota mais baixa no
índice (correlação de postos de −0,45), e mais fogo também, mais fraco (−0,23).

**Por que fica fora da nota.** Desmatamento e fogo dizem mais do território do que da vida de quem mora na cidade:
o fogo do lavrado de Roraima é parte do campo nativo, e o desmatamento numa fazenda longe da sede não muda a rua, a
escola ou o posto de quem mora ali. Uma nota teria de escolher entre área e morador, e cada escolha põe um grupo
diferente de cidades na frente. Como contexto, o número aparece sem nota.

### Analfabetismo: fica fora da nota

Testado em 30 de dezembro de 2026. A educação já mede a escolaridade dos adultos pelo superior completo; a pergunta era
se o analfabetismo diz algo a mais. A taxa geral carrega quem deixou de estudar há décadas, então a medida do teste,
escolhida antes de ver o resultado, foi a parte de analfabetos entre as pessoas de **25 a 44 anos** (Censos 2010 e 2022,
`uv run analfabetismo`), ligada ano a ano como os outros itens do Censo. Pela regra dos pisos e metas, 24% vale zero e
1% vale a nota cheia. As outras faixas de idade entraram só para comparar.

Na janela 2022–2024, como nona nota da educação:

| Pessoas de | correlação de postos com o índice de hoje | posições que a cidade anda (mediana) | previsto pela renda e pelo superior (R² dos postos) |
|---|---|---|---|
| 15 a 24 anos | 0,9998 | 18 | 61% |
| **25 a 44 anos** | 0,9997 | 20 | **80%** |
| 15 a 44 anos | 0,9997 | 20 | 80% |
| 15 anos ou mais | 0,9996 | 22 | 80% |

"Renda" aqui são os três indicadores da dimensão: pobreza, emprego formal e massa salarial.

Por que não entra:

- **repete a renda**, o motivo principal: a renda sozinha já prevê 79% da ordem das cidades no analfabetismo de 25 a 44
  anos (o próprio superior, marcado "a revisar" na nona rodada por esse motivo, é previsto em 53%), e a correlação com a
  pobreza é 0,88. Seria uma segunda nota de renda dentro da educação. Medindo pelos valores em vez dos postos, renda e
  superior preveem 76%; só nas cidades de 20 mil habitantes ou mais, 83%;
- **mede o passado**: a ordem das cidades em 2010 e em 2022 é quase a mesma (0,96). O Ceará seria o estado que mais
  desce, 73 posições na cidade do meio: 9,8% de analfabetos de 25 a 44 anos (3,1% na cidade do meio do Brasil), embora a
  nota do Saeb nos anos iniciais lá seja maior (6,55 contra 6,02);
- **só muda com o Censo**: com o superior, seriam duas das nove notas da educação paradas em 2022;
- **não aproxima o índice dos outros**: contra o IDHM 2010, de 0,851 para 0,852; contra o IFDM 2023, de 0,846 para 0,843.

Mudar pouco a ordem não é motivo, sozinho: a educação é uma de seis dimensões e tem oito notas, então qualquer nota mexe
pouco (sem o superior, a cidade anda 16 posições; sem a creche, 39). No lugar do superior, o analfabetismo de 25 a 44 anos
moveria 25 posições; numa nota só com ele, 13.

A faixa de 15 a 24 anos é a que menos repete e fala de quem acabou de sair da escola, mas a cidade do meio tem só 28
analfabetos nessa idade, e uns 7% da diferença entre as cidades pode ser acaso. É a que vale testar de novo com o próximo
Censo.

## Próximos passos

1. ~~População por idade e sexo por cidade~~ e ~~protótipo de vida longa e segurança~~: feitos (acima).
2. ~~Correção do sub-registro abaixo do estado com dois Censos~~: feita como correção relativa (acima).
   ~~O que mostrar nas cidades com registro ruim~~: a região imediata, com aviso (acima).
3. Saúde e educação: feitas (acima). Mortes anotadas na cidade vizinha: regra feita (acima). Moradia e
   infraestrutura e vacinação: feitas (acima). Censo 2010 na série, casa e superior completo: feitos (acima).
   RAIS de 2015 a 2025: feita, no arranjo populacional (décima rodada). Creche, suicídio e arborização: feitos
   (décima primeira rodada). Tempo até o trabalho: feito (décima segunda rodada). Falta d'água: medida e deixada
   fora (Sinisa). Pisos e metas por uma regra só e sensibilidade: feitos (décima terceira rodada). Validação:
   feita, com a troca da projeção do IBGE (décima quarta rodada). Cultura por perto: feita (décima quinta
   rodada).
4. ~~Validação~~ (décima quarta rodada) e ~~decisões~~ (20 de dezembro). Página no site: rascunho em
   `/onde-se-vive-melhor`. Na página de cada cidade (mock MWDenJVv1a2XTxtvX8MGeJ, 20 de dezembro), o índice não
   fica no topo: tem um grupo próprio no fim de "A cidade", "O índice do Orçamento Brasileiro" (`components/gasto/IndiceCidade.astro`,
   com a mesma ficha de `lib/indice-ficha.ts`), que explica o que é o índice e compara as seis notas com as cidades
   parecidas e com o Brasil. Os indicadores viram 16 cartões novos, no desenho dos cartões de hoje, espalhados pelos
   grupos (`lib/cartoes-indicadores.ts`, `components/gasto/IndicadorCartao.astro`): "parecidas" é a cidade do meio
   da mesma faixa de população, e "Brasil", a média das cidades pesada pelos moradores
   (`lib/indice-parecidas.ts`). Mortalidade infantil, homicídios, água e esgoto e o Saeb já tinham cartão; o
   suicídio fica só dentro do índice. Um cartão a mais, de contexto, mostra o desmatamento e o fogo, fora da nota.
   A série desde 2015–2017 e os avisos das quebras (vacinação, 4G, covid) estão na página do índice e no gráfico da
   página de cada cidade, com esta metodologia ao lado.
