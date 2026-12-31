# O protótipo já acha falhas sozinho? Primeiro teste (16/12/2026)

**Pergunta:** com as regras escritas em Lean, dá para achar falhas, brechas e otimizações sem
saber de antemão onde elas estão?

**Resposta curta:** para três tipos de problema, sim. O [caçador](Analises/Cacador.lean) varreu 47
regras do protótipo em 2 segundos. Ele achou sozinho todos os degraus que já tínhamos visto
lendo a lei e também alguns que ninguém tinha listado. Os achados novos viraram 12 teoremas em
[Achados.lean](Analises/Achados.lean).

Para rodar:

```bash
lake env lean Analises/Cacador.lean
```

> **31/12/2026:** a procura continua em
> [pontos-a-conferir-nas-leis](https://github.com/orcamento-brasileiro/pontos-a-conferir-nas-leis), com
> 119 regras e uma lista que se atualiza. Este texto conta o primeiro teste. O caçador daqui não vê
> degrau menor que 0,1% do valor.

## Como o caçador funciona

Ele usa as próprias definições do protótipo, não uma cópia das regras. Por isso, se uma regra
estiver escrita errado, o caçador herda o erro. Ele faz três buscas:

1. **Degrau.** Anda de R$ 0,01 até alguns milhões, em passos de 0,1%. Onde o imposto sobe mais do
   que o valor, aperta a busca até o centavo exato. Depois mede a **armadilha**: até onde é preciso
   subir para voltar a ter o mesmo dinheiro de quem ficou parado no ponto.
2. **Fatiamento.** Para o mesmo valor, compara pagar tudo de uma vez com dividir em 2 a 12 pedaços
   (doar um pedaço por ano, pagar dividendo um pedaço por mês).
3. **Formato.** Para o mesmo gasto de quem contrata, compara o salário de CLT com uma empresa no
   Simples. Testa todos os pró-labores, de 0 a 100% do faturamento, e mostra qual deixa mais
   dinheiro no bolso.

## O que ele achou

### Degraus: receber mais e ficar com menos

O caçador achou 40 degraus em 47 regras (32 pontos diferentes: algumas regras são variações de
outras, como a herança do RJ com e sem isenção). Os mais fortes:

| Regra | Ponto | R$ 0,01 a mais custa | Armadilha até |
|---|---|---|---|
| RJ, herança e doação | R$ 1.984.160 | R$ 19.841,60 | R$ 2.005.726,96 |
| RJ, herança e doação | R$ 1.488.120 | R$ 14.881,20 | R$ 1.504.121,30 |
| RS, herança | R$ 1.416.320 | R$ 14.163,20 | R$ 1.431.387,24 |
| SC, imóvel de moradia herdado | R$ 200.000 | R$ 9.600 | R$ 210.322,59 |
| SP, casa da família herdada | R$ 192.100 | R$ 7.684 | R$ 200.104,17 |
| BA, IPVA do carro elétrico | R$ 300.000 | R$ 7.500 | R$ 307.692,31 |
| Retenção sobre dividendos do mês (União) | R$ 50.000 | R$ 5.000 | R$ 55.555,56 |
| MG, doação | R$ 57.899 | R$ 2.894,95 | R$ 60.946,32 |

Como ler a primeira linha: no RJ, quem herda qualquer valor entre R$ 1.984.160,01 e R$ 2.005.726,96
fica com menos dinheiro do que quem herda R$ 1.984.160. Quem herda R$ 2 milhões fica com
R$ 5.268,80 a menos do que quem herda R$ 1.984.160 (teorema `rj_herdar_mais_deixa_menos`).

**Conferência com o que já sabíamos.** Todos os degraus que já estavam escritos como teorema
voltaram na varredura: MG, SP, RJ, BA, RS, SC, GO, PE, dividendos e a previdência de SP. Nenhum ficou
de fora. A medida da armadilha é nova para todos eles.

**Degraus novos**, que não estavam em nenhum teorema:

- **RJ:** mais quatro degraus na tabela da herança e da doação, além do de R$ 1.984.160. Ficam em
  R$ 347.228, R$ 496.040, R$ 992.080 e R$ 1.488.120, e vão de R$ 1.736 a R$ 14.881.
- **RS:** quatro degraus na herança, em R$ 56.652,80, R$ 283.264, R$ 849.792 e R$ 1.416.320. A
  doação tem um, em R$ 283.264. O imóvel urbano herdado tem outro, em R$ 124.041,30.
- **BA:** dois degraus na herança, em R$ 100 mil e R$ 200 mil, além do de R$ 300 mil que já se
  conhecia. A doação tem dois, em R$ 200 mil e R$ 300 mil.
- **SP:** na leitura "sobre a totalidade" da previdência, os três degraus aparecem com o valor
  exato: R$ 1.621, R$ 4.174,58 e R$ 8.475,55.

**Onde não há degrau:** o IR do mês e o IR anual com a redução de 2026, o INSS, a previdência da
União, o Simples dentro de um mesmo anexo, o IPTU de São Paulo e a herança em PR, PE e CE. Esses
três estados cobram por faixas ou com alíquota única.

### Degrau ao contrário: gastar R$ 1 a mais e pagar muito menos imposto

No Simples, para empresas de serviço, a folha de salários decide o anexo, pela regra chamada
"fator r". Com R$ 1 milhão de receita, subir a folha de R$ 279.999 para R$ 280.000 derruba o
imposto em R$ 63.540. Com R$ 3 milhões de receita, derruba R$ 123.540. A regra empurra todo mundo
para exatamente 28% de folha.

### Fatiamento: doar em pedaços

O caçador calcula a economia. Se a economia é uma brecha, depende de quanto tempo cada estado soma
as doações. Isso está na lei de cada um, e conferimos onde deu:

| Estado | Doar R$ 1 milhão de uma vez | Em pedaços | Por quanto tempo a lei soma | Leitura |
|---|---|---|---|---|
| SP | R$ 40.000 | zero, em 11 anos | ano civil (Lei 10.705, art. 9º, § 3º) | brecha: um pedaço por ano abaixo da isenção |
| MG | R$ 50.000 | zero, mas levaria uns 50 anos | 3 anos civis | a soma de 3 anos fecha a brecha na prática |
| BA | R$ 40.000 | R$ 30.000, em 5 anos | mesmo exercício | economia pequena |
| RS | R$ 40.000 | R$ 30.000, em 4 vezes | não conferido (site só abre no navegador) | — |
| PE | R$ 45.400 | R$ 800, em 12 anos | sem prazo nenhum | brecha |
| CE | R$ 71.500 | R$ 34.000, em 12 anos | 12 meses, desde 1º/1/2027 (Lei 20.075/2026); antes, não achamos regra | um pedaço a cada 13 meses |
| SC | R$ 65.600 | R$ 33.200, em 12 anos | 12 meses | um pedaço a cada 13 meses |
| GO | R$ 63.500 | R$ 34.000, em 12 vezes | 2 anos, e só para a isenção | brecha provável |
| RJ | R$ 60.000 | R$ 40.000, em 3 vezes | não achamos regra para a tabela | brecha provável |
| PR | R$ 40.000 | R$ 40.000 | — | 4% em tudo: fatiar não muda nada |

A LC 227/2026 (art. 155) manda os estados somarem as doações "no prazo definido na legislação"
estadual. Onde a lei do estado não diz prazo, ninguém sabe qual vale. Essa é a falha que a tabela
mostra.

**Dividendos.** A retenção de 10% vale para mais de R$ 50 mil por mês, por empresa e por pessoa.
R$ 600 mil num mês retêm R$ 60 mil; em 12 meses de R$ 50 mil, nada. A retenção é uma antecipação:
quem passa de R$ 600 mil de renda no ano acerta na declaração. Por isso o fatiamento adia o
imposto, mas não necessariamente o elimina (o módulo de dividendos já mostra isso).

### Formato: o mesmo trabalho como CLT ou como empresa

A empresa contratante gasta R$ 120 mil por ano (R$ 10 mil por mês) com um profissional de serviço:

| Formato | Fica com o profissional no ano |
|---|---|
| CLT (com FGTS, 13º e férias) | R$ 79.731,51 |
| Empresa no Simples, pró-labore de um salário mínimo | R$ 99.260,28 |
| Empresa no Simples, pró-labore de 28% (R$ 2.800) | **R$ 109.104** |

A diferença é de R$ 29.372,49 por ano, 37% a mais, pelo mesmo trabalho e o mesmo gasto de quem
contrata. Com R$ 40 mil por mês, a diferença passa de R$ 98 mil por ano.

O otimizador testou 101 pró-labores e achou sozinho que o melhor é **exatamente 28%**, o limite
do fator r. Com 27%, o profissional fica com R$ 97.836; com 28%, com R$ 109.104. Ninguém disse ao
otimizador que o fator r existe.

**Nossa leitura:** isso mede, em reais, o incentivo à "pejotização" que a lei cria. Não é
recomendação. Trocar um emprego por uma empresa sem mudar o trabalho pode ser vínculo de emprego
disfarçado, e a Justiça do Trabalho julga cada caso. A conta também é simplificada: o 13º e as
férias usam a tabela do mês, e ficam de fora o ISS fixo, o contador e o mínimo anual acima de
R$ 600 mil.

## O que o teste mostra e o que ainda não dá

**Dá:**

- Achar degraus em qualquer regra de uma variável, com o centavo exato e o tamanho da armadilha.
- Medir quanto se ganha fatiando e cruzar isso com a regra de soma de cada estado.
- Achar a melhor escolha entre formatos e mostrar onde ela "gruda" (o fator r).
- Transformar cada achado num teorema conferido pelo Lean.

**Ainda não dá:**

1. **Degraus em características.** Cilindrada, potência e idade do carro, ou número de imóveis
   alugados, não entram numa varredura de valor. Esses degraus foram achados lendo a lei; uma
   varredura por número inteiro resolveria.
2. **Dois impostos ao mesmo tempo.** Por exemplo, a empresa no lucro presumido com ISS, ou a soma
   de IR, ICMS e IBS numa mesma venda. Falta juntar as regras numa conta única por situação.
3. **Conflito com a Constituição.** O Lean só confere o que a regra escrita diz. Para dizer que uma
   regra estadual contraria a Constituição, alguém precisa escrever a regra da Constituição como
   teorema. Fizemos isso caso a caso (20 anos do IPVA, progressividade, EC 103); dá
   para tornar sistemático.
4. **Propostas de melhora.** A primeira está feita: a herança do RJ por faixas (seção abaixo),
   provada sem degrau nem armadilha. O que ainda não dá é dizer quanto ela arrecadaria a mais ou a
   menos: falta saber quantas heranças há em cada faixa de valor.
5. **O caçador só vê o que está no seu registro de regras.** Os 17 estados juntados depois deste
   teste ainda não estão na varredura; o lucro presumido completo, o ICMS por produto e o IBS de
   cada operação entram quando forem formalizados.

## Proposta: herança do RJ por faixas

**Pergunta:** dá para cobrar a herança e a doação do RJ sem os degraus de hoje e sem o Estado
perder muito nas heranças grandes?

**Resposta curta:** sim. Escrevemos duas versões da mesma tabela, cobradas "por faixas", como o
imposto de renda: cada alíquota vale só sobre o pedaço do valor que está dentro da sua faixa. O
Lean prova, para **qualquer** valor e não só para exemplos, que nas duas não há degrau e que
receber mais deixa sempre mais dinheiro. O arquivo é
[Analises/Propostas/ItdRJ.lean](Analises/Propostas/ItdRJ.lean).

### O que a lei diz hoje

A Lei estadual 7.174/2015, art. 26 (redação da Lei 7.786/2017), cobra de 4% a 8% conforme o
tamanho da herança, e a alíquota vale sobre o valor **inteiro**, "considerando-se a totalidade dos
bens e direitos transmitidos". Com a UFIR-RJ de 2026 (R$ 4,9604):

| Herança | Alíquota sobre tudo |
|---|---|
| até R$ 347.228 | 4% |
| até R$ 496.040 | 4,5% |
| até R$ 992.080 | 5% |
| até R$ 1.488.120 | 6% |
| até R$ 1.984.160 | 7% |
| acima | 8% |

Por isso, em cada limite, R$ 1 a mais custa milhares de reais. Quem herda R$ 2 milhões paga
R$ 160.000 e fica com R$ 1.840.000; quem herda R$ 1.984.160 paga R$ 138.891,20 e fica com
R$ 1.845.268,80. Herdar mais deixa R$ 5.268,80 a menos.

### As duas versões

**(a) As mesmas alíquotas, cada uma no seu pedaço.** Quem herda R$ 2 milhões paga 4% sobre os
primeiros R$ 347.228, 4,5% sobre o pedaço até R$ 496.040, e assim por diante, e 8% só sobre os
R$ 15.840 que passam de R$ 1.984.160. Paga **R$ 111.140,06**. A mesma conta, de um jeito mais
curto: 8% de R$ 2 milhões (R$ 160.000) menos uma parcela fixa de R$ 48.859,94.

**(b) 4% até R$ 496.040 e 8% no que passar.** Quem herda R$ 2 milhões paga 4% sobre os primeiros
R$ 496.040 (R$ 19.841,60) e 8% sobre o resto (R$ 120.316,80): **R$ 140.158,40**. Jeito curto: 8% de
R$ 2 milhões menos R$ 19.841,60.

| Herança | Hoje | (a) | (b) |
|---|---|---|---|
| R$ 100 mil | R$ 4.000,00 | R$ 4.000,00 | R$ 4.000,00 |
| R$ 347.228 | R$ 13.889,12 | R$ 13.889,12 | R$ 13.889,12 |
| R$ 500 mil | R$ 25.000,00 | R$ 20.783,66 | R$ 20.158,40 |
| R$ 1 milhão | R$ 60.000,00 | R$ 45.862,86 | R$ 60.158,40 |
| R$ 1.984.160 | R$ 138.891,20 | R$ 109.872,86 | R$ 138.891,20 |
| R$ 2 milhões | R$ 160.000,00 | R$ 111.140,06 | R$ 140.158,40 |
| R$ 5 milhões | R$ 400.000,00 | R$ 351.140,06 | R$ 380.158,40 |
| R$ 10 milhões | R$ 800.000,00 | R$ 751.140,06 | R$ 780.158,40 |

Cada linha é conferida pelo Lean (teorema `tabela`). Nas duas versões, quem herda R$ 2 milhões
fica com R$ 14.572,80 a mais do que quem herda R$ 1.984.160 (`armadilha_some`); hoje fica com
R$ 5.268,80 a menos.

**Como escolhemos (b).** Queríamos que o Estado não perdesse muito nas heranças grandes. O
critério: (b) cobra **exatamente o mesmo que hoje no fim da tabela**, em R$ 1.984.160. Muitas
tabelas sem degrau fazem isso; (b) é, entre todas as que cobram de 4 a 8 centavos por real a mais
(as alíquotas de hoje), a que cobra **menos** de quem herda até R$ 1.984.160 e **mais** de quem
herda acima (teorema `b_e_a_mais_barata`, provado para qualquer regra desse tipo, não só para as
que testamos). Acima do fim da tabela, (b) cobra sempre R$ 19.841,60 a menos que hoje
(`b_acima_do_fim`): é o tamanho do degrau que ela tira. Numa herança de R$ 10 milhões, isso é 2,5%
do imposto.

**O preço de (b).** Ela cobra mais que hoje de quem herda entre R$ 661.386,67 e R$ 1.488.120, no
máximo R$ 9.920,80 a mais (em R$ 992.080 e em R$ 1.488.120; teorema `b_onde_cobra_mais`). Quem
herda R$ 1 milhão paga R$ 158,40 a mais. Isso não é defeito de (b): o Lean prova que **qualquer**
regra sem degrau que cobre o mesmo que hoje em R$ 1.984.160 cobra, em R$ 1.488.120, pelo menos
R$ 9.920,80 a mais que hoje (`degrau_cobra_seu_preco`). Hoje a lei salta de 6% de tudo para 7% de
tudo nesse trecho, e nenhuma regra sem degrau acompanha esse salto.

(a) não tem esse preço: nunca cobra mais que hoje e cobra menos em todo valor acima de R$ 347.228
(`a_nunca_cobra_mais`). Em troca, o Estado arrecada menos em toda herança acima desse valor.

### O que o Lean provou, para todo valor

- **As duas formas são a mesma conta:** faixa a faixa e "alíquota × valor − parcela a deduzir"
  dão o mesmo resultado em qualquer valor (`a_duas_formas`, `b_duas_formas`). A versão (a) é a
  mesma que já estava no protótipo como `Estados.RJ.itdPorFaixas` (`faixasA_eh_a_do_rj`).
- **Sem degrau:** de um valor para outro maior, o imposto nunca cai e nunca sobe mais que 8% do
  que entrou a mais (`a_sem_degrau`, `b_sem_degrau`). A prova vale para qualquer tabela por faixas
  com alíquotas entre 0 e 8%, com qualquer número de faixas (`faixas_sem_degrau`).
- **Receber mais deixa mais:** quem recebe mais fica com pelo menos 92 centavos de cada real a
  mais (`a_herdar_mais_deixa_mais`, `b_herdar_mais_deixa_mais`).

**A isenção também tem degrau, e o mesmo conserto.** Hoje a herança de até 13 mil UFIR
(R$ 64.485,20) não paga nada (art. 8º, VII) e, acima disso, paga 4% de tudo: quem herda
R$ 64.486,20 paga R$ 2.579,45. Com a isenção como uma faixa de 0%, paga 4 centavos. Na versão (b)
com isenção, a faixa de 4% vai até 87 mil UFIR (R$ 431.554,80), para continuar cobrando o mesmo
que hoje no fim da tabela (`heranca_sem_degrau`, `heranca_exemplos`).

### A Constituição e a LC 227

Textos lidos no Planalto em 15/12/2026.

**A lei diz:**

- Constituição, art. 155, § 1º, VI (incluído pela EC 132/2023): o imposto "será progressivo em
  razão do valor do quinhão, do legado ou da doação". O inciso IV manda o Senado fixar a alíquota
  máxima (8%, Resolução 9/1992).
- LC 227/2026, art. 156: as alíquotas "serão progressivas em razão do valor do quinhão, do legado
  ou da doação" (I) e respeitam o máximo do Senado (II). O § 2º manda enquadrar a base de cálculo
  na faixa inicial e o que a exceder nas faixas seguintes, uma de cada vez: é a cobrança por
  faixas.
- LC 227, art. 155: doações seguidas do mesmo doador para a mesma pessoa somam; o imposto é
  recalculado sobre o total e desconta o que já foi pago.
- Não achamos na LC 227 a data em que essa parte passa a valer, nem prazo para os estados mudarem
  suas leis. O fim do texto no Planalto não carregou para nós; falta conferir.

**Nossa leitura:**

- As duas versões cumprem o § 2º do art. 156: cada alíquota só vale sobre o pedaço que excede a
  faixa anterior. A lei do RJ de hoje, que aplica a alíquota sobre tudo, não cumpre.
- As duas são progressivas: a alíquota do pedaço seguinte nunca é menor que a do anterior, e a
  parte da herança que vai para o imposto cresce com o valor. Em (b), R$ 4 de cada R$ 100 numa
  herança de R$ 100 mil, R$ 6,02 numa de R$ 1 milhão e R$ 7,80 numa de R$ 10 milhões.
- As duas respeitam o máximo de 8% do Senado, em qualquer valor.
- A tabela vale para o **quinhão**, a parte de cada herdeiro, e não para o monte inteiro, como a
  lei do RJ faz hoje. Uma herança de R$ 4 milhões paga hoje R$ 320 mil com um herdeiro ou com
  quatro. Em (a), pagaria R$ 271.140,06 com um herdeiro e R$ 183.451,44 com quatro (R$ 1 milhão
  cada); em (b), R$ 300.158,40 com um e R$ 240.633,60 com quatro (`por_quinhao`). Isso vale para
  qualquer tabela por faixas, e também é preciso mudar a lei para ela olhar o quinhão.

### Quanto o Estado arrecadaria: não sabemos

Não temos a distribuição das heranças e doações do RJ por tamanho, nem por quinhão. Sem isso não
dá para dizer quanto (a) ou (b) arrecadaria a mais ou a menos, e não vamos inventar um número. A
busca achou os relatórios anuais de arrecadação do ITD que a Sefaz-RJ publica
(portal.fazenda.rj.gov.br, "Dados sobre a arrecadação"), mas eles trazem o total e os meses, não
as faixas de valor. O dado que falta (quantas declarações e quanto imposto em cada faixa, por
quinhão) só a Sefaz-RJ tem; daria para pedir por LAI.

O que dá para dizer sem esse dado: até R$ 347.228 as três regras cobram igual. Acima de
R$ 1.984.160, (b) cobra R$ 19.841,60 a menos por herança que hoje (por quinhão, se a lei passar a
olhar o quinhão, a conta muda). No meio, (b) cobra mais que hoje entre R$ 661.386,67 e
R$ 1.488.120, e menos entre R$ 347.228 e R$ 661.386,67 e entre R$ 1.488.120 e R$ 1.984.160. (a)
cobra menos em tudo acima de R$ 347.228.

---

# Estudo 2: quanto custa crescer R$ 1 (16/12/2026)

Regras e provas em [Crescer.lean](Analises/Crescer.lean). A pergunta: para um pequeno negócio,
quanto do próximo real de venda vai para imposto, e em que ponto crescer faz o dono ficar com
menos.

**A lei diz** (LC 123/2006 e LC 238/2026, de 21/10/2026, no Planalto):

- é MEI quem fatura até **R$ 81 mil por ano**; a LC 238 sobe o limite para R$ 110 mil em 2027 e
  R$ 140 mil a partir de 2028;
- o MEI paga um valor fixo por mês: o INSS (5% do salário mínimo), mais R$ 1 de ICMS ou R$ 5 de
  ISS;
- quem passa do limite vira microempresa e paga a guia do Simples sobre todo o faturamento, mais
  o INSS do pró-labore do dono.

**Nossa leitura** (modelo simples: o negócio fatura o mesmo todo ano, e a atividade pode ser MEI):

| Degrau | R$ 0,01 a mais custa | Até onde vai a armadilha |
|---|---|---|
| Loja deixa de ser MEI (2026) | R$ 4.395 por ano | R$ 97.900, com margem de 30% |
| Serviço deixa de ser MEI (2026) | R$ 6.322 por ano | — |
| Loja deixa de ser MEI (2028, limite de R$ 140 mil) | R$ 6.755 por ano | — |
| Loja passa de R$ 3,6 milhões (o ICMS sai do Simples) | R$ 72.900 por ano | até a saída do Simples |
| Serviço fica abaixo de 28% de folha (fator r) | R$ 63.540 (receita de R$ 1 milhão) | — |

**Em dinheiro:**

- **Saída do MEI.** Uma loja que fatura R$ 81 mil e tem 30% de margem fica com R$ 23.315 no ano.
  Se faturar R$ 97.900, fica com R$ 23.314. Precisa vender quase R$ 17 mil a mais só para empatar.
- **O limite novo deixa o degrau maior.** Ele vai de R$ 4.395 em 2026 para R$ 6.755 em 2028.
  Mais gente cabe no MEI, mas quem passa paga mais pelo salto.
- **O degrau do ICMS.** Em R$ 3,6 milhões o ICMS sai da guia do Simples e passa a ser pago à
  parte. Numa loja com 30% de margem (supondo ICMS de 18% sobre o que a loja acrescenta ao preço),
  um real a mais custa R$ 72.900. Dali em diante, de cada R$ 1.000 vendidos, R$ 244 vão para
  imposto, e a loja fica com só R$ 56. Entre R$ 3,6 e 4,8 milhões, sair do Simples e ir para o
  lucro presumido sairia mais barato em todos os pontos testados (teorema
  `simples_pior_entre_3_6_e_4_8`). A empresa pode sair do Simples por opção, a partir de janeiro.
- **O imposto do próximo real nem sempre sobe com o tamanho.** Num serviço com pró-labore de 28%,
  os próximos R$ 1.000 pagam R$ 249 quando a empresa fatura R$ 300 mil por ano, e R$ 212 quando
  fatura R$ 600 mil. Em R$ 300 mil, o pró-labore do dono (R$ 7 mil por mês) cai na faixa em que o
  desconto novo do IR vai acabando.

**Propostas que o estudo sugere** (para testar depois, como a herança do RJ): uma saída suave do
MEI, em que o Simples cobre só o que passar do limite, e uma transição suave no sublimite de R$ 3,6
milhões.

**Limites:** o ICMS de verdade varia por produto e por estado (há substituição tributária e
redução de base); a folha e a margem são suposições; o IBS e a CBS mudam essa conta a partir de
2027.

---

# Estudo 1: quanto imposto cada família paga, por faixa de renda (16/12/2026)

Regras, dados e provas em [Familias.lean](Analises/Familias.lean).

**Os dados:** a Pesquisa de Orçamentos Familiares do IBGE (2017-2018). Ela diz quanto as famílias
de cada faixa de renda gastam com 132 tipos de coisas: arroz, carne, luz, remédio, escola,
gasolina e outros.

**A regra:** cada tipo de gasto foi ligado à regra da reforma que já está em Lean. A cesta básica
e as frutas pagam zero; saúde, educação e remédios pagam 40% da alíquota; restaurante, 60%; o
resto, a alíquota cheia. Para hoje, usamos uma estimativa grosseira da carga de cada tipo de gasto
(ICMS, PIS/Cofins, IPI e ISS mais comuns).

**O que os dados mostram** (em % da renda da família):

| Renda da família por mês (2018) | Gasta com consumo | Imposto no consumo hoje | Na reforma, mesmo total | Impostos diretos (IR, INSS, IPTU, IPVA) |
|---|---|---|---|---|
| até R$ 1.908 | 110,7% | 16,9% | 15,8% (11,8% com cashback) | 2,9% |
| R$ 1.908 a 2.862 | 88,3% | 13,6% | 12,9% | 3,6% |
| R$ 2.862 a 5.724 | 79,4% | 12,7% | 12,4% | 4,9% |
| R$ 5.724 a 9.540 | 72,5% | 11,8% | 11,8% | 6,7% |
| R$ 9.540 a 14.310 | 64,1% | 10,2% | 10,5% | 8,6% |
| R$ 14.310 a 23.850 | 59,9% | 9,4% | 9,8% | 9,3% |
| mais de R$ 23.850 | 43,7% | 6,7% | 7,2% | 9,5% |

**Em dinheiro:**

- **De cada R$ 100 que a família mais pobre recebe, cerca de R$ 17 voltam ao governo como imposto
  escondido no preço.** Na família mais rica, R$ 7. O motivo não é a alíquota: as duas pagam
  quase o mesmo imposto por real gasto (15% a 16%). A família pobre gasta tudo o que ganha (até
  mais, contando o "aluguel" de quem mora em casa própria); a rica gasta menos da metade.
- **Somando tudo**, a família mais pobre entrega cerca de R$ 20 de cada R$ 100, e a mais rica
  R$ 16. O IR e o INSS, que pesam mais em cima, não compensam o imposto no consumo, que pesa mais
  embaixo.
- **A reforma, arrecadando o mesmo total** (é o que a Constituição manda, ADCT art. 130), tira
  cerca de 1 ponto da faixa mais pobre e põe meio ponto na mais rica. Por real gasto, a carga
  passa a subir com a renda: 14,3% embaixo e 16,5% em cima. Quem mais faz isso é a cesta básica
  zerada.
- **O cashback é a peça que mais mexe.** Se a família mais pobre tiver direito (CadÚnico, até
  meio salário mínimo por pessoa) e pedir nota no CPF, o imposto dela cai de 15,8% para 11,8% da
  renda. Isso é 4 pontos, mais do que toda a troca de alíquotas.

**Nossa leitura e limites:**

- A conta de hoje é uma estimativa por tipo de gasto, não produto por produto. O nível (16,9%) é
  incerto; o que os dados sustentam bem é que o imposto pesa mais na renda de quem ganha menos e
  quase igual sobre cada real gasto.
- A alíquota cheia que empata com a nossa conta de hoje sai 35,1%, acima dos 28% estimados pelo
  governo. Isso porque supomos que tudo é comprado com nota e no regime normal. Por isso
  comparamos a **divisão** entre as faixas, com o mesmo total, e não o nível.
- Ficam de fora o Imposto Seletivo (cigarro, bebida, refrigerante, carro), as compras sem nota e
  as do Simples. Elas mudam o nível, mais nas faixas de baixo.
- Os impostos diretos são os de 2018. A isenção do IR até R$ 5 mil (Lei 15.270/2025) baixa a
  coluna das faixas do meio a partir de 2026.

---

# Estudo 3: a mesma renda, de fontes diferentes (16/12/2026)

**Pergunta:** duas pessoas recebem o mesmo dinheiro no ano. Uma trabalha com carteira, outra é
dona de empresa, outra vive de aluguel, aposentadoria, dividendos ou aplicação. De cada R$ 100,
quanto vai em imposto? Arquivo: [Analises/MesmaRenda.lean](Analises/MesmaRenda.lean).

"Renda" é o que sai do bolso de quem paga, antes de qualquer imposto. No emprego, é o custo do
patrão (com o INSS dele e o FGTS, que conta como dinheiro do trabalhador). Na empresa, o que ela
fatura, com o serviço feito só pelo dono. Nos dividendos de empresa grande, o lucro antes do
imposto da empresa.

| De cada R$ 100 | R$ 3 mil/mês | R$ 5 mil | R$ 10 mil | R$ 30 mil | R$ 100 mil | R$ 500 mil |
|---|---|---|---|---|---|---|
| Emprego com carteira | 22,9 | 23,7 | 33,6 | 37,4 | 37,9 | 38,0 |
| MEI de serviço | 2,9 | 1,7 | – | – | – | – |
| Empresa no Simples | 11,9 | 9,6 | 9,1 | 15,5 | 19,3 | – |
| Empresa no lucro presumido | 33,1 | 26,4 | 21,4 | 18,0 | 23,3 | 27,6 |
| Aluguel | 0 | 0 | 14,4 | 23,1 | 26,2 | 27,2 |
| Aposentadoria, antes dos 65 | 0 | 0 | 14,4 | 23,1 | 26,2 | 27,2 |
| Aposentadoria, 65 anos ou mais | 0 | 0 | 9,1 | 21,4 | 25,7 | 27,1 |
| Dividendos de empresa no lucro real | 34 | 34 | 34 | 34 | 34 | 34 |
| Juro de CDB (mais de 2 anos) | 15 | 15 | 15 | 15 | 15 | 15 |
| Juro de LCI ou LCA | 0 | 0 | 0 | 0 | 0 | 0 |

**Os dados mostram (provado no Lean):**
- Com R$ 10 mil por mês, quem tem carteira deixa R$ 40.268 por ano em imposto e INSS. A dona de
  uma empresa de serviço no Simples, com o mesmo dinheiro, deixa R$ 10.896: um quarto.
- Em todas as rendas de R$ 3 mil a R$ 402 mil por mês, de R$ 1 mil em R$ 1 mil, quem trabalha com
  carteira paga mais que a dona de empresa no Simples e mais que quem vive de aluguel.
- O lucro presumido só pesa mais que a carteira até R$ 6 mil por mês.
- Quem vive de LCI ou LCA não paga nada, nem com R$ 500 mil por mês. A lei de 2025 que criou a
  tributação mínima dos ricos deixou essas letras de fora de propósito (Lei 9.250, art. 16-A,
  § 1º, V e VI). O mesmo dinheiro num CDB paga 15%.

**A lei diz** quem paga cada imposto. **O que não medimos:** quem de fato perde o dinheiro. O
patrão recolhe o INSS dele, mas pode pagar salário menor por causa disso; aqui ele conta no
trabalhador. E o INSS não é só imposto: compra aposentadoria. Quem tem carteira e paga mais INSS
recebe uma aposentadoria maior que a dona de empresa que recolhe sobre um salário mínimo.

**Ficou de fora:** Sistema S e salário-educação na folha (5,8% a mais na carteira); IBS e CBS no
aluguel de quem tem mais de três imóveis e passa de R$ 240 mil; 13º da aposentadoria; o imposto
que a pessoa paga depois, quando compra (é o estudo 1).

O estudo 4, abaixo, mede o mesmo nas famílias de verdade.

---

# Estudo 4: o sistema de impostos pesa mais em algum grupo? (16/12/2026)

**Pergunta:** de cada R$ 100 que uma família ganha, quanto vai em imposto, conforme a cor ou raça,
o sexo, a região, o campo ou a cidade e de onde vem a renda? Arquivos:
[Analises/Grupos.lean](Analises/Grupos.lean), dados em
[Analises/GruposDados.lean](Analises/GruposDados.lean), gerados por [pof_grupos.py](pof_grupos.py)
a partir dos microdados da POF 2017-2018 do IBGE.

**Como:** o script segue as contas dos programas do próprio IBGE, família por família. O grupo é
o da pessoa de referência da família. Os impostos são os do estudo 1: no consumo, a nossa
estimativa de hoje por tipo de gasto; diretos, o que o IBGE mediu (imposto de renda, IPTU, IPVA,
INSS). **Conferência:** separadas por faixa de renda, as famílias dos microdados dão exatamente as
tabelas publicadas do IBGE (número de famílias, impostos diretos, os 132 gastos; a renda a menos
de R$ 0,01). Provado em `confere_com_sidra`.

| De cada R$ 100 de renda | renda média | consumo | diretos | total |
|---|---|---|---|---|
| Brasil | R$ 5.426 | 11,0 | 6,9 | 17,9 |
| Branca | R$ 7.158 | 10,5 | 7,5 | 18,0 |
| Preta ou parda | R$ 3.972 | 11,6 | 6,1 | 17,8 |
| Chefiada por homem | R$ 5.989 | 10,9 | 7,4 | 18,3 |
| Chefiada por mulher | R$ 4.644 | 11,0 | 6,2 | 17,2 |
| Cidade | R$ 5.806 | 10,8 | 7,2 | 18,1 |
| Campo | R$ 3.050 | 12,3 | 3,7 | 16,0 |
| Vive de salário com carteira | R$ 5.511 | 11,6 | 9,6 | 21,2 |
| Servidor público | R$ 9.675 | 9,8 | 14,7 | 24,6 |
| Conta própria | R$ 4.552 | 12,5 | 4,5 | 17,1 |
| Empregador | R$ 15.280 | 9,3 | 6,1 | 15,4 |
| Aposentadoria | R$ 4.902 | 9,8 | 2,8 | 12,6 |
| Aluguel (amostra pequena) | R$ 11.308 | 10,2 | 3,0 | 13,2 |
| Programas sociais | R$ 1.363 | 14,7 | 1,0 | 15,8 |

**Os dados mostram (provado no Lean):**
- **Quase todo mundo entrega a mesma parte da renda**, perto de R$ 18 de cada R$ 100. Por isso o
  imposto não diminui a distância entre os grupos: antes dele, a família branca tem 1,802 vez a
  renda da família preta ou parda; depois, 1,797.
- **O que muda é o tipo de imposto.** Quem ganha menos paga mais no consumo, que vem embutido no
  preço; quem ganha mais paga mais imposto direto. A família preta ou parda paga 11,6% da renda no
  consumo e a branca 10,5%; no campo, 12,3%, contra 10,8% na cidade.
- **Na mesma faixa de renda, a família preta ou parda entrega um pouco menos** que a branca em seis
  das sete faixas. A diferença entre os grupos vem da renda, não de uma regra que olhe a cor.
- **A fonte da renda pesa mais que o grupo.** Na mesma faixa de renda, a família que vive de
  salário com carteira entrega mais que a de conta própria e a de aposentado, em todas as sete
  faixas. Nas famílias com mais de R$ 23.850 por mês: carteira 21,2%, conta própria 13,3%,
  empregador 11,3%, aposentadoria 9,7%. É o que o estudo 3 mostra pela lei.
- **A família mais pobre entrega mais que a mais rica**: 19,9% contra 16,2%.
- **A reforma mexe pouco entre os grupos**: a família preta ou parda passa de 11,6% para 11,4% da
  renda no consumo, a branca de 10,5% para 10,6%.

**A lei diz:** nenhuma regra de imposto olha cor, sexo ou região. **Nossa leitura:** o sistema não
tira mais de quem tem mais. Ele cobra de todos quase a mesma parte, e cobra mais de quem vive de
salário com carteira do que de quem vive de empresa, aposentadoria ou aluguel.

**Ressalvas:** dados de 2018; a carga no consumo é estimativa (supõe nota fiscal em tudo, o que
pesa a mais nas famílias pobres); não entram o imposto que fica na empresa (IRPJ, INSS do patrão)
nem o que a família recebe em serviços públicos. Grupos com menos de 500 famílias entrevistadas
(amarela, indígena, sem declaração, aluguel, sem renda) têm número incerto. Os microdados não vão
para o git (1,2 GB); o resumo por grupo fica em `pof-grupos.json`.

# Estudo 5: o topo, com as declarações de imposto de renda (16/12/2026)

[Analises/Topo.lean](Analises/Topo.lean), dados em [Analises/TopoDados.lean](Analises/TopoDados.lean),
gerados por [receita_faixas.py](receita_faixas.py) a partir da Tabela 8 dos **Grandes Números do
IRPF 2025** (ano-calendário 2024), da Receita Federal:
https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025

**A pergunta:** a pesquisa do IBGE junta todo mundo acima de R$ 23.850 por mês numa faixa só. E
quem ganha R$ 100 mil ou R$ 1 milhão por mês? A Receita mostra, por faixa de renda total
(tributável + isenta + tributação exclusiva), quanto as 41,7 milhões de declarações receberam e
quanto imposto devem.

**As contas.** Imposto da pessoa = o imposto devido na declaração + uma estimativa nossa do imposto
retido na fonte sobre o 13º, as aplicações, o ganho de capital e a PLR (a tabela não traz esse
valor; usamos 15% nas aplicações, a menor alíquota). A faixa é em salários mínimos de 2024
(R$ 1.412); o Lean confere que a renda média de cada faixa cai dentro dela.

| Renda total por mês | Declarantes | Renda média | Imposto de renda | + INSS | Parte isenta | Dividendos |
|---|---:|---:|---:|---:|---:|---:|
| R$ 4.236 a R$ 7.060 | 10,9 mi | R$ 5.462 | 3,2% | 5,4% | 15,7% | 4,2% |
| R$ 14.120 a R$ 21.180 | 3,0 mi | R$ 17.129 | 11,0% | 15,2% | 26,7% | 10,4% |
| R$ 21.180 a R$ 28.240 | 1,4 mi | R$ 24.343 | **11,4%** | 15,4% | 31,8% | 14,0% |
| R$ 42.360 a R$ 56.480 | 529 mil | R$ 48.518 | 10,6% | 13,6% | 43,0% | 21,6% |
| R$ 112.960 a R$ 225.920 | 184 mil | R$ 153.247 | 6,8% | 7,4% | 65,3% | 36,4% |
| R$ 338.880 a R$ 451.840 | 21 mil | R$ 389.061 | 5,3% | 5,4% | 73,4% | 43,2% |
| **acima de R$ 451.840** | **44.776** | **R$ 1,685 milhão** | **4,5%** | 4,5% | 77,5% | 39,0% |

**Os dados mostram (provado no Lean):**
- **O imposto de renda sobe até quem ganha uns R$ 25 mil por mês e depois cai.** Quem ganha de
  R$ 21 mil a R$ 28 mil entrega 11,4% da renda; quem ganha mais de R$ 452 mil, 4,5% (2,1% só pela
  declaração). Em dinheiro: de cada R$ 100 que recebe, quem ganha R$ 25 mil por mês de salário
  paga uns R$ 11 de imposto de renda; quem recebe R$ 1,7 milhão por mês paga R$ 4,50.
- **O motivo é a renda isenta.** No topo, R$ 77,50 de cada R$ 100 não pagam imposto de renda na
  pessoa, e R$ 39 são dividendos ou retiradas de sócio. No meio, só R$ 31,80 são isentos.
- **A empresa pagou antes, mas não o bastante para virar o jogo.** O dividendo vem de um lucro que
  já pagou imposto na empresa. Quanto, a Receita não publica por faixa. Se a empresa pagou 15% do
  lucro, o topo entrega 10,7% e o meio 17,4%. Mesmo se todas tivessem pago os 34% do lucro real (o
  máximo), o topo entregaria 20,5%, ainda abaixo do meio (21,1%).
- **Junto com o consumo**, o topo entrega no máximo 11,2% da renda sem contar a empresa, ou 17,4%
  se a empresa pagou 15%. A família mais pobre da pesquisa do IBGE entrega 19,9%. Só no cenário
  de 34% em todas as empresas o topo passaria (27,2%).
- **O mínimo de 2026** (10% para quem passa de R$ 1,2 milhão no ano) mira exatamente esse grupo.
  Sem o redutor, ele levaria o topo de 4,5% para no máximo 7,6% da renda; com o redutor, que
  desconta o imposto já pago pela empresa, fica entre os dois.

**A lei diz:** dividendos foram isentos na pessoa até 2025 (Lei 9.249, art. 10); desde 2026 há o
mínimo de até 10% para rendas acima de R$ 600 mil no ano (Lei 9.250, art. 16-A). **A Receita diz**
quanto cada faixa declarou em 2024. **Nossa leitura:** o imposto de renda é progressivo até uns
R$ 25 mil por mês e regressivo depois. Respondendo à pergunta "o pobre ou o rico é mais
privilegiado": o muito rico, que vive de dividendos, entrega uma parte menor da renda que a classe
média assalariada e, a não ser que as empresas dele paguem o máximo, menor que o mais pobre.

**Ressalvas:** a tabela é por declarante, não por família (a do IBGE é por família); quem não
declara (a maioria dos pobres) não aparece na Receita, por isso o mais pobre vem da pesquisa do
IBGE, de 2018. O imposto retido na fonte e o imposto da empresa são estimativas. A faixa "até meio
salário" tem gente com renda quase zero e não diz nada sobre pobreza. Em 3 linhas a Receita
esconde o número de declarantes por sigilo; os valores dessas linhas entram. A planilha da Receita
não vai para o git (19 MB); `receita_faixas.py` a lê e gera os dados.
