# Índice de gestão municipal: metodologia (rascunho v0)

Dezembro de 2026. Rascunho para discussão: os pisos e metas são propostas a calibrar, e as decisões em aberto estão
no fim. A primeira versão no site (v0, com três das cinco dimensões) está descrita em "No site (v0)", logo antes das
decisões em aberto. É o par do índice de desenvolvimento (`docs/indice-desenvolvimento/`, em outra
worktree), que mede o resultado para quem mora. Este mede **o que a prefeitura faz com o dinheiro e com as
obrigações que tem**.

## Resposta curta

- **O que é:** um índice anual da gestão de cada prefeitura, de 2015 em diante, com a média de cada mandato (2017–2020,
  2021–2024, 2025–2028). Cinco dimensões: **contas em dia**, **obrigações cumpridas**, **transparência**,
  **planejamento** e **serviços da prefeitura**.
- **O que não é:** não mede se a cidade é rica, nem o que é do estado (polícia, ensino médio, hospital estadual), nem
  repete indicador do índice de desenvolvimento. Assim dá para perguntar "gestão melhor vem com vida melhor?" sem que a
  resposta já esteja na conta.
- **Por que mais um índice:** os que existem medem outra coisa ou não dá para refazer (tabela abaixo):
  - o IFGF (Firjan) dá um quarto da nota à "autonomia", que mede o tamanho da economia local, não a gestão: a nota de
    autonomia dele anda com a renda dos moradores com correlação de postos de 0,80, e zera em um terço das cidades de
    até 5 mil habitantes. E as prefeituras que não entregam dado somem do ranking (440 em 2024);
  - o IEGM (tribunais de contas) é um questionário que a própria prefeitura responde, e não cobre todos os estados;
  - o IGM-CFA mistura gestão com resultado (saúde, educação, segurança), dá nota relativa ao grupo de porte, que não
    se compara no tempo, e a base só sai com login;
  - nenhum separa o que é da prefeitura do que é do estado.
- **O que o protótipo mostrou:** a dimensão de contas (2015–2025, cerca de 5.500 prefeituras por ano) bate com o IFGF
  onde os dois medem a mesma coisa (correlação de postos de 0,75 a 0,95 por indicador), mas anda bem menos com o
  desenvolvimento (0,47 contra 0,65 do IFGF), porque deixa a autonomia de fora. E ordena as prefeituras na mesma
  direção da CAPAG.
- **O que dá para fazer já:** contas em dia (protótipo pronto), transparência (o índice que já existe) e boa parte das
  obrigações: entrega no prazo e qualidade das contas para todas as prefeituras de 2019 a 2025 (pelo arquivo do
  Ranking Siconfi do Tesouro), mínimos de saúde e educação de 2024 e 2025 (de 3.700 a 3.900 prefeituras por ano),
  limite de pessoal de 2025 (3.202), previdência dos regimes próprios (2.106).
- **O que falta de dado:** orçamento previsto contra executado (RREO do 6º bimestre de cada ano), o mínimo de saúde e
  educação das cidades pequenas que faltam (SIOPE e SIOPS direto), FUNDEB na remuneração dos professores, o limite de
  pessoal dos outros anos (RGF), a CAPAG dos anos anteriores, a gestão do Cadastro Único (IGD-M) e os indicadores da
  atenção primária. Tudo público; é questão de baixar, e o CAUC precisa começar a ser guardado (o Tesouro não publica
  histórico).
- **Folha e compras dos portais:** é onde o índice teria o que nenhum outro tem. As compras vêm melhor do PNCP que de
  robôs (quase todas as cidades de mais de 20 mil habitantes já publicam; as menores são obrigadas a partir de abril de
  2027). Comissionados e salário acima do teto só saem do portal: o robô já lê o portal de 69% das prefeituras que
  declaram a lista inteira de servidores, e a RAIS não separa os comissionados (seção "Folha e compras dos portais").
  A contagem por vínculo já rodou em todas as prefeituras de quatro empresas de portal: 956 de 973, com 1,04
  milhão de servidores. Em 86, mais de 30% dos ativos estão em cargo de comissão, 79 delas em Goiás.

## Os índices que existem

Levantamento de 20/12/2026, nas páginas e arquivos oficiais de cada um (links no fim da seção).

| | IFGF | IEGM | IGM-CFA | CAPAG | Ranking Siconfi | CLP (municípios) |
|---|---|---|---|---|---|---|
| Quem faz | Firjan | tribunais de contas (TCE-SP criou; IRB e Rede Indicon no país) | Conselho Federal de Administração | Tesouro Nacional | Tesouro Nacional | Centro de Liderança Pública |
| Desde, periodicidade | 2012, anual | 2015, anual | 2017 (a confirmar), anual | 2017, várias posições por ano | 2019, anual (e diário) | anual |
| Edição mais recente | 2025 (dados de 2024) | 2026 (exercício 2025) | 2026 | set/2026 | exercício 2025 | 2026 |
| Cobertura | 5.129 em 2024; quem não entrega fica fora | 3.234 de 21 estados no portal nacional, mais SP à parte | todos | 5.568 (com "n.d.") | 5.568 | só acima de 80 mil habitantes (423) |
| O que mede | 4 indicadores fiscais | 7 dimensões (educação, saúde, planejamento, fiscal, ambiente, cidade, TI) | finanças, gestão e desempenho (~30 variáveis) | 3 indicadores fiscais | consistência do que foi entregue ao Siconfi (~200 verificações) | 10 indicadores de gestão entre 65 |
| Fonte | Siconfi | questionário respondido pela prefeitura, mais Censo Escolar e DataSUS | Siconfi, MUNIC, DataSUS, IFGF, ISP, PNTP, CAUC | Siconfi | Siconfi | Siconfi, RAIS, PNTP, REDESIM |
| Normalização | metas fixas, por partes | pontos por quesito | distância ao 9º decil, em 8 grupos de porte e PIB | faixas fixas | % de acertos | mínimo-máximo relativo |
| Agregação | média simples (25% cada) | ponderada (20/20/20/20/10/5/5) e rebaixamentos | médias simples | tabela de combinação | % de acertos, faixas A–E | pesos por julgamento |
| Dá para refazer? | sim: fórmulas e planilha abertas | em parte: respostas abertas por tribunal, sem SP | não: base só com login, fórmula em imagem | sim: planilha com as fórmulas | sim: CSV aberto | só depois de um formulário |

### IFGF (Firjan)

Quatro indicadores, pelo estágio liquidado, peso de 25% cada (Anexo Metodológico do IFGF 2025):
- **Autonomia** = (receitas da economia local − custo da Câmara e da administração) ÷ receita corrente líquida. As
  receitas locais são os impostos, a receita patrimonial, agropecuária, industrial e de serviços, e as cotas de ICMS,
  IPVA, ITR e IPI-Exportação. Nota 1 a partir de 25%, 0 se negativo;
- **Gastos com Pessoal** = pessoal do Executivo e do Legislativo ÷ RCL. Nota 1 abaixo de 45%, 0 acima de 60%;
- **Liquidez** = (caixa − restos a pagar inscritos no ano) ÷ RCL. Nota 0 se negativo, e entre 0 e 25% a nota é
  0,4 + 0,6 × indicador ÷ 25%: um salto de 0 para 0,4 no zero;
- **Investimentos** = (investimentos + inversões) ÷ receita total. Nota 1 a partir de 12%.

Faixas: excelência acima de 0,8, boa de 0,6 a 0,8, dificuldade de 0,4 a 0,6, crítica abaixo de 0,4. A série 2013–2024
foi recalculada com a metodologia atual (até 2018 eram cinco indicadores, com receita própria e custo da dívida), e
a planilha da série é aberta.

O que tem de bom, e que este índice copia: metas fixas, poucos indicadores, todos do Siconfi, fórmulas publicadas, a
série recalculada quando o método muda.

O que tem de fraco:
1. **A autonomia mede a economia da cidade, não a gestão.** No protótipo, a nota de autonomia do IFGF anda com a renda
   dos moradores com correlação de postos de 0,80, e com o índice de desenvolvimento com 0,69. Zera em 34% das cidades
   de até 5 mil habitantes e em nenhuma acima de 500 mil. Um quarto da nota é, na prática, "ser rico".
2. **Quem não entrega some.** 440 prefeituras ficaram fora em 2024 por dado indisponível ou inconsistente. No
   protótipo, as que o IFGF deixa de fora mas que têm DCA têm contas piores que as que ele avalia (mediana 0,74 contra
   0,83 em 2024): a exclusão melhora a foto do país.
3. **Cortes que criam saltos.** A liquidez pula de 0 para 0,4; a autonomia e o investimento têm tetos baixos (25% e
   12%), e muitas cidades ficam no 0 ou no 1.
4. **Um ano só.** O investimento oscila com o ciclo eleitoral, e uma foto anual mede mais o calendário que a gestão.
5. **Não olha a lei.** Mínimos de saúde e educação, limite de pessoal, prazo de entrega: nada disso entra.

### IEGM (tribunais de contas)

Sete dimensões com pesos fixos (educação, saúde, planejamento e fiscal 20% cada; ambiente 10%; cidade e TI 5% cada),
cada uma a soma de pontos de um questionário. Faixas: A (90% ou mais e pelo menos cinco dimensões A), B+ (75% a 90%),
B (60% a 75%), C+ (50% a 60%), C (abaixo de 50%). Tem uma ideia boa, os **rebaixamentos pela lei**: descumprir o limite
de pessoal desce a dimensão fiscal um grau; descumprir os 25% ou o FUNDEB desce a educação; descumprir os 15% desce a
saúde. Este índice copia a ideia com o sinal de menos.

O que tem de fraco:
1. **É autodeclarado.** O manual diz que as respostas "são declaratórias" e ficam sujeitas a validação por amostra ou
   visita. Mede se a prefeitura diz ter plano, conselho, protocolo, não se eles funcionam.
2. **Não cobre o país.** No exercício 2025, 21 estados e 3.234 prefeituras no portal nacional; São Paulo publica à
   parte. A adesão muda de ano para ano.
3. **A série quebra.** O próprio portal avisa que o método mudou no exercício 2022.
4. Média do Brasil de 0,41 (faixa C): quase todas as prefeituras se amontoam nas faixas de baixo, e o índice separa
   pouco.

### IGM-CFA (Conselho Federal de Administração)

Três dimensões (finanças, gestão, desempenho), nota de 0 a 10, com as cidades divididas em oito grupos de população e
PIB por habitante; a meta de cada variável é o 9º decil.

O que tem de fraco:
1. **Mistura gestão com resultado.** A dimensão de desempenho tem mortalidade infantil, homicídios, mortes no trânsito,
   Ideb, água e esgoto: coisas que dependem do estado, da renda e da história da cidade.
2. **Nota relativa.** Com a meta no 9º decil do grupo, a cidade sobe quando as outras pioram, e a série não se compara.
3. **Dado faltante vale zero**, e ainda derruba a variável de "disponibilidade das informações": falta de dado conta
   duas vezes.
4. **É índice de índices.** Usa o IFGF, o ISP, o PNTP e o CAUC dentro dele, com as fraquezas de cada um.
5. A base completa só sai com login, e a fórmula da nota está numa imagem.

### CAPAG (Tesouro)

Três indicadores com faixas fixas (Portaria MF 1.583/2023, que revogou a 5.623/2022): endividamento (dívida consolidada
÷ RCL; A abaixo de 60%, C a partir de 100%), poupança corrente (despesa corrente ÷ receita corrente ajustada, média dos
três últimos anos com pesos 0,5, 0,3 e 0,2; A abaixo de 85%, C a partir de 95%) e liquidez relativa (caixa livre por
fonte, menos as obrigações, ÷ RCL; A a partir de 5%, C em 0 ou menos). A nota final combina os três, e ganha o "+" com
a contabilidade de boa qualidade no Ranking Siconfi.

É a melhor régua fiscal que existe: regra pública, dado por fonte de recurso, sem o dinheiro do fundo de previdência.
Mas foi feita para outra pergunta (a União pode ser fiadora de um empréstimo?), não olha pessoal nem investimento, e a
troca do indicador de liquidez em 2024 quebrou a série. Este índice usa a poupança corrente dela e a usa para validar.

### Ranking da qualidade da informação no Siconfi (Tesouro)

Cerca de 200 verificações em quatro grupos: entrega e prazo, contas contábeis, contas fiscais e o cruzamento entre as
duas. Nota = percentual de acertos; faixas de A (95% ou mais) a E (abaixo de 65%). Arquivo aberto por município, de 2019
a 2025. Mede a qualidade do dado, não a gestão, e as verificações mudam a cada ano. Mas tem uma coisa que nenhuma outra
fonte tem: **a entrega no prazo de cada relatório, já conferida** (o extrato de entregas da API do Siconfi só guarda o
último status, e uma retificação apaga a data da entrega original). Este índice usa as duas coisas na dimensão de
obrigações.

### Ranking de Competitividade dos Municípios (CLP)

Os pilares de sustentabilidade fiscal (dependência de transferências, investimento, pessoal, dívida) e de funcionamento
da máquina (custo da administração e da Câmara, qualidade da informação no Siconfi, tempo para abrir empresa,
servidores com nível superior, transparência do PNTP). Só cobre cidades acima de 80 mil habitantes, normaliza pelo
mínimo e máximo do ano, dá zero a dado faltante e pesa por julgamento. Pelo critério do plano de melhorias do site
(índice que só cobre cidades grandes fica de fora), serve só de referência.

### Outros

- **ISP-RPPS** (Ministério da Previdência): a situação do fundo de previdência dos servidores, só nas 2,1 mil cidades que
  têm regime próprio. Limites relativos por grupo de porte e maturidade. Entra como indicador de obrigação.
- **PNTP** (Atricon e tribunais de contas): transparência declarada pelo portal, com validação do tribunal. O índice de
  transparência verificada já mostrou que declarar e entregar divergem nas duas direções.
- **Escala Brasil Transparente** (CGU): pedidos pela LAI a amostras de cidades (519 a 2.355 em 2015–2017; 789 em
  2025/2026). Amostra, não censo.
- **REM-F** (Folha de S.Paulo, 2016 e 2024): eficiência, o resultado em saúde, educação e saneamento contra a receita
  por habitante. Recebeu a crítica de ignorar a dependência de transferências e o que cabe a cada esfera.
- **CAUC** (Tesouro): a lista das pendências de cada ente para receber transferências voluntárias (tributos, FGTS,
  entrega das contas, SIOPE, SIOPS, mínimos, FUNDEB 70%, regularidade previdenciária). CSV aberto de todos os
  municípios, atualizado em dias úteis, **sem histórico**: só guardando cópias.
- Estudos acadêmicos de eficiência (análise envoltória de dados, fronteira estocástica), como Faria, Jannuzzi e Silva
  (2008, Revista de Administração Pública), para municípios do Rio de Janeiro: bons para pesquisa, opacos para um índice
  público.

### O que se repete nos índices atuais

1. **Dado faltante excluído ou zerado.** O IFGF exclui; o IGM-CFA e o CLP dão zero. Nos dois casos "não entregou" se
   mistura com outra coisa. Aqui, não entregar é um indicador próprio.
2. **Autodeclaração** (IEGM, PNTP, MUNIC).
3. **Nota relativa** (IGM-CFA, CLP, ISP): a escala muda a cada ano.
4. **Método que muda sem refazer a série** (IEGM em 2022, CAPAG em 2024, as verificações do Ranking Siconfi todo ano).
   A exceção é o IFGF.
5. **Gestão misturada com contexto:** autonomia, dependência de transferências e resultado de saúde ou educação medem
   porte, renda e o que é do estado mais do que decisão do prefeito.

Fontes: [IFGF 2025](https://portal.firjan.com.br/data/files/E6/06/90/DD/9226991031B91689D8284EA8/IFGF_2025.pdf),
[anexo metodológico](https://portal.firjan.com.br/data/files/8B/B6/AF/0C/E595991031B91689D8284EA8/Anexo%20Metodologico.pdf),
[série 2013–2024](https://portal.firjan.com.br/data/files/86/20/2F/AC/1345991031B91689D8284EA8/Evolucao_por_Indicador_2013_a_2024_IFGF_2025.xlsx);
[manual do IEGM 2026](https://iegm.irbcontas.org.br/manual/IEGM%202026%20-%20EXERCICIO%202025.pdf) e
[portal IEGM Brasil](https://iegm.irbcontas.org.br/);
[metodologia do IGM-CFA](https://igm.cfa.org.br/conceitos/metodologia);
[CAPAG no Tesouro Transparente](https://www.tesourotransparente.gov.br/temas/estados-e-municipios/capacidade-de-pagamento-capag)
e [planilhas](https://www.tesourotransparente.gov.br/ckan/dataset/capag-municipios);
[Ranking Siconfi, metodologia](https://ranking-municipios.tesouro.gov.br/metodologia) e
[arquivo dos municípios](https://ranking-municipios.tesouro.gov.br/static/data/down_loads/municipios_bspn.zip);
[relatório técnico do CLP 2026](https://clp.org.br/wp-content/uploads/2026/08/MUNICIPIOS-Relatorio-Tecnico-do-Ranking-de-Competitividade-dos-Municipios.pdf);
[ISP-RPPS](https://www.gov.br/previdencia/pt-br/assuntos/rpps/indice-de-situacao-previdenciaria);
[CAUC, dados abertos](https://www.tesourotransparente.gov.br/ckan/dataset/72b5f371-0c35-4613-8076-c99c821a6410).

## Princípios

1. **Responsabilidade antes de resultado.** Entra o que a prefeitura decide e executa: como gasta, se cumpre a lei, se
   presta contas, se planeja. Resultado para a população fica no índice de desenvolvimento.
2. **Nem riqueza nem porte.** Os indicadores são proporções da própria receita da prefeitura, não reais por habitante.
   O tamanho da base econômica (impostos próprios, royalties, ICMS) fica como contexto, fora da nota: é herança da
   cidade, não mérito do prefeito.
3. **A régua é a lei, quando há lei.** Onde existe regra (25% em educação, 15% em saúde, 54% de pessoal, prazo de
   entrega das contas), a meta é a regra. Resíduo estatístico ("acima do esperado") só na dimensão de serviços,
   comparado dentro da faixa de porte, porque fora dela vira artefato: no teste de 20/11/2026, o resíduo do Ideb
   ("entrega menos do que renda e gasto fariam esperar") caía com o porte, e um ranking nacional por resíduo listava as
   capitais, não a má gestão.
4. **Metas, não máximos.** Cada indicador tem piso (nota 0) e meta (nota 1) fixos e escritos aqui. Passar da meta não
   dá ponto: caixa parado, pessoal cortado abaixo do necessário ou investimento sem fim não são gestão melhor. E uma
   prefeitura sobe quando melhora, não quando as outras pioram.
5. **Só registro oficial obrigatório, nunca questionário.** Siconfi (DCA, RREO, RGF), SIOPE, SIOPS, Censo Escolar,
   SISAB, CadÚnico, e o que nós mesmos medimos (transparência). Nada que a prefeitura responda só para o índice.
6. **Não entregar é resultado.** Quem não entrega as contas, ou entrega contas que não fecham, não some: perde o item de
   entrega e recebe marca. Nos índices atuais é o contrário: a prefeitura sem dado sai do ranking, e as piores somem.
7. **Separado do índice de desenvolvimento.** Nenhum indicador entra em nível nos dois. Resultado só entra aqui como
   "acima ou abaixo do esperado para o contexto", na dimensão de serviços, e o cruzamento gestão × desenvolvimento usa
   o índice sem essa dimensão.
8. **A gestão tem dono.** Nota por exercício e média por mandato. O investimento sobe no ano da eleição (mediana de
   8,6% da receita em 2020 contra 6,1% em 2019; 10,7% em 2024 contra 9,5% em 2023) e cai no primeiro ano do mandato
   seguinte (4,5% em 2017): por isso o investimento entra com três anos somados.
9. **As três vozes e as marcas.** Como no índice de transparência: o fato com a data ("aplicou 22,4% em educação em
   2024"), o que a lei diz citado sem interpretação, e nada de "ilegal" na nossa voz. Descumprir uma regra legal põe o
   sinal de menos na letra, como a barreira no índice de transparência.
10. **Refazível.** Um comando, dados intermediários publicados, versão da metodologia no arquivo de saída.

## Quem responde pelo quê

O índice de desenvolvimento mede o que a criança da cidade recebe, de qualquer rede. Este só mede o que é da
prefeitura. A divisão vem da Constituição e das leis de cada área:

| Área | Prefeitura | Estado | Como fica no índice |
|---|---|---|---|
| Creche e pré-escola | sim (CF, art. 211, § 2º) | não | entra |
| Ensino fundamental | anos iniciais quase todos municipais; anos finais divididos, conforme o estado | parte dos anos finais | só a rede municipal (Ideb e indicadores do Inep por rede) |
| Ensino médio | não | sim (CF, art. 211, § 3º) | fora |
| Atenção primária (posto, saúde da família) e vacinação | sim | apoio | entra |
| Hospital, média e alta complexidade | só onde a prefeitura tem gestão plena | sim | fora da nota; mostrado como contexto |
| Polícia, presídio | não (a guarda municipal é opcional) | sim (CF, art. 144) | fora |
| Coleta de lixo, rua, iluminação, drenagem | sim | não | serviço; no índice de desenvolvimento pelo resultado, aqui pelo gasto e pelas obras |
| Água e esgoto | a titularidade é municipal (Lei 14.026/2020), mas quem presta é muitas vezes a companhia estadual | conforme o contrato | fora da nota até haver dado do prestador (SINISA); contexto |
| Cadastro Único, CRAS | sim (gestão descentralizada) | apoio | entra (IGD-M, quando baixado) |
| Contas, orçamento, pessoal, dívida | sim (a DCA é consolidada: Prefeitura, Câmara, autarquias e fundo de previdência) | não | entra; a Câmara é separada onde o dado permite |

A Câmara é outro poder, com teto de gasto na Constituição (art. 29-A: de 3,5% a 7% da receita de impostos e
transferências, conforme a população). Na DCA ela vem somada à Prefeitura; no limite de pessoal da LRF e no índice de
transparência vem separada. Ver a decisão 2.

## Dimensões e indicadores (v0)

"Temos" = o pipeline já baixa a fonte (o módulo entre parênteses). Pisos e metas são propostas; "lei" quer dizer que a
meta é a da norma citada.

### 1. Contas em dia (protótipo pronto)

A DCA é a prestação de contas anual que toda prefeitura entrega ao Tesouro até 30 de abril. "Receita corrente" aqui é
a receita corrente realizada menos as deduções do FUNDEB. Fica 4% acima da receita corrente líquida da LRF, na
mediana de 2025: a RCL ainda tira a contribuição dos servidores ao regime próprio e, para os limites, as transferências
das emendas parlamentares obrigatórias.

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Poupança corrente | despesas correntes (pessoal, juros, custeio) ÷ receita corrente, três anos somados | DCA I-C e I-D | sim (`cidades`, `finbra`, `semente`) | 105% → 85% |
| Pessoal | pessoal sem as intraorçamentárias ÷ receita corrente, no ano | DCA I-D e I-E | sim | 65% → 45% |
| Investimento | investimentos e inversões ÷ receita total, três anos somados | DCA I-D e I-C | sim | 2% → 12% |
| Caixa livre | (caixa − restos a pagar inscritos no ano) ÷ receita corrente, em 31/12 | DCA I-AB e I-D | sim | 0 → 10% |
| Dívida | empréstimos e financiamentos ÷ receita corrente, em 31/12 | DCA I-AB | sim | 120% (limite do Senado) → 30% |

A dimensão é a média simples das notas (pelo menos três das cinco).

Contexto, fora da nota: impostos próprios ÷ receita (a "autonomia"), receita por habitante, déficit do regime próprio
de previdência (`previdencia`), a nota CAPAG do Tesouro (`capag`).

Por que estes e não os do IFGF ou da CAPAG:
- **poupança corrente** é o indicador da CAPAG (despesa corrente ÷ receita corrente) e pega o que o de pessoal não pega:
  a prefeitura que terceiriza a saúde para uma organização social tira o gasto de "pessoal" e põe em "custeio";
- **pessoal** fica, mesmo assim, porque é o gasto mais difícil de cortar e o que tem limite em lei. Aqui é a nossa
  conta, igual para todos, a partir da DCA; a conta da LRF, que cada tribunal de contas calcula com as suas exclusões,
  vai para "obrigações cumpridas";
- **caixa livre** é a liquidez do IFGF, sem o salto de 0 para 0,4 que ele dá no zero e com a meta em 10% da receita
  (no IFGF, 25%: guardar um quarto da receita parado não é meta de gestão). É mais fraca que a liquidez da CAPAG, que
  separa o dinheiro por fonte e tira o do fundo de previdência; quando a CAPAG dos anos anteriores estiver baixada
  (há planilhas de 2018 a 2026), troca-se (decisão 7);
- **dívida** quase não separa ninguém (só 54 prefeituras com nota abaixo de 1 em 2024), mas pega as poucas cidades
  muito endividadas (o Rio, por exemplo).

### 2. Obrigações cumpridas

Cumprir uma regra é sim ou não. A nota usa uma régua curta, com o piso um pouco abaixo da regra, para separar quem
faltou por 0,1 ponto de quem aplicou 18%; e quem descumpre leva o sinal de menos na letra.

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Mínimo em educação | % da receita de impostos aplicada em manutenção e desenvolvimento do ensino, como a prefeitura declarou | RREO Anexo 14 (repete o SIOPE) | sim, 2024 e 2025 (`minimos`; 3.897 prefeituras em 2024, 62% das de até 5 mil habitantes; 2023 só tem 412) | 20% → 25% (lei: CF, art. 212) |
| Mínimo em saúde | % aplicado em ações e serviços públicos de saúde | RREO Anexo 14 (repete o SIOPS) | sim, 2024 e 2025 (3.864 em 2024) | 12% → 15% (lei: LC 141/2012, art. 7º) |
| FUNDEB na remuneração | % do FUNDEB pago aos profissionais da educação | SIOPE; RREO Anexo 8 (a conferir); item 5.5 do CAUC | não (os arquivos do SIOPE no FNDE vão só até 2019) | 60% → 70% (lei: Lei 14.113/2020, art. 26) |
| Limite de pessoal do Executivo | despesa com pessoal ÷ receita corrente líquida, a conta da LRF | RGF Anexo 1 | parcial (`pessoal`: só 2025, 3.202 com conta válida) | 54% → 48,6% (lei: LRF, arts. 20 e 59) |
| Contas entregues no prazo | média das verificações de prazo do Tesouro: todos os RREOs, a DCA e os RGFs do Executivo homologados no prazo | Ranking da qualidade da informação no Siconfi (verificações D1_00006 a D1_00008) | sim, 2019–2025, todas as prefeituras (arquivo do Tesouro; ainda fora do pipeline) | 0 → 1 (lei: LRF, arts. 51, 52 e 55) |
| Qualidade das contas | percentual de acertos nas verificações de consistência do Tesouro, mais as conferências do protótipo | Ranking Siconfi; DCA | sim, 2019–2025 | 65% (faixa E) → 95% (faixa A); marca `contas-inconsistentes` |
| Previdência dos servidores | classificação do Índice de Situação Previdenciária, só onde há regime próprio | Ministério da Previdência | sim (`previdencia`, ISP 2025, 2.106 prefeituras; o ISP 2026 saiu em 17/12/2026) | D → A |
| Pendências no CAUC | itens do cadastro do Tesouro que impedem transferências voluntárias (inclui regularidade previdenciária, FUNDEB 70%, mínimos) | Tesouro, CSV de todos os municípios em dias úteis | não: o Tesouro não guarda histórico; é preciso começar a guardar cópias | (a definir) |

A entrega no prazo não sai da API do Siconfi: o extrato de entregas só guarda o último status e a última data, e uma
retificação apaga a data da entrega original (o RREO do 6º bimestre de 2025 de Florianópolis aparece como retificado
em 03/03/2026). O Ranking do Tesouro já fez essa conta, relatório por relatório.

Cuidado com o mínimo em educação de 2020 e 2021: a EC 119/2022 livrou de punição quem não aplicou por causa da
pandemia, com prazo até 2023 para completar. Esses anos entram marcados.

### 3. Transparência

O índice de transparência verificada que já existe (`docs/indice-transparencia-verificada.md`, página
`/transparencia-verificada`): o robô tenta tirar a folha do portal e mede se entrega, se está em dia, o formato e se vem
completa. Aqui entra a nota da **Prefeitura** (0 a 100), com o sinal de barreira; a da Câmara fica ao lado.

| Indicador | Fonte | Temos? | Piso → meta |
|---|---|---|---|
| Nota de transparência da Prefeitura | `folha_municipal notas` (`notas.csv`) | sim, desde dez/2026, 4.784 prefeituras com folha | 0 → 100 (a nota já é de 0 a 100) |

Limites: só existe a partir de dezembro de 2026 (não há série para trás) e só mede um tema (a folha dos políticos).
Quando houver os temas de licitações e contratos, entram sozinhos.

### 4. Planejamento

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Previsão da receita | \|receita realizada ÷ prevista na lei do orçamento − 1\| | RREO Anexo 1, 6º bimestre | não (o cache só tem o bimestre do ano em andamento) | 20% → 3% |
| Orçamento refeito | dotação atualizada ÷ dotação inicial − 1 (créditos abertos durante o ano) | RREO Anexo 1 | não | 40% → 10% |
| Investimento que saiu do papel | investimento empenhado ÷ dotação inicial de investimento | RREO Anexo 1 | não | 30% → 80% |
| Despesa empurrada | restos a pagar não processados inscritos ÷ despesa | DCA I-D | sim | 10% → 2% |
| Obras paradas | valor das obras paradas com dinheiro federal em que a prefeitura é a executora ÷ receita | Painel de Obras Paralisadas do TCU | sim (`obras_paradas`, 1.908 cidades com alguma) | a calibrar |

As obras paradas pedem um cuidado: a lista do TCU junta obras da prefeitura (creches do FNDE, postos do SISMOB, Funasa,
contratos da Caixa) com obras de universidades, institutos federais e do DNIT na cidade. Só as da prefeitura contam.

### 5. Serviços da prefeitura (experimental)

O que a prefeitura faz nas redes que só ela tem. Para não repetir o índice de desenvolvimento, nada entra em nível:
entra o que a prefeitura controla na rede (professor, horas de aula, equipes, cadastro) e, no aprendizado, a nota acima
ou abaixo do esperado para o nível socioeconômico dos alunos, **dentro da faixa de porte**.

| Indicador | Definição | Fonte | Temos? | Piso → meta |
|---|---|---|---|---|
| Aprendizado acima do esperado | Ideb dos anos iniciais da rede municipal menos o esperado pelo nível socioeconômico (Inse), comparado na faixa de porte | Inep | sim (`ideb`; Inse 2019 e 2023 em `data/raw/inep/inse`) | a calibrar |
| Professor formado na matéria | docentes da rede municipal com formação adequada (grupo 1 do indicador AFD) | Inep | parcial (2017 e 2023 baixados) | 40% → 90% |
| Horas de aula por dia | média de horas-aula diárias na rede municipal (HAD) | Inep | parcial (2017 e 2023) | 4 → 7 |
| Cobertura da atenção primária | capacidade das equipes ÷ população (nota técnica 2/2025 do Ministério da Saúde) | Relatórios da APS | sim, dez/2025 (`unidades_saude`) | 50% → 100% |
| Desempenho da atenção primária | os 7 indicadores do Previne Brasil e o indicador sintético (painel do SISAB, quadrimestres de 2022 a 2025, descontinuado em 2024) e o componente de qualidade do cofinanciamento novo (Relatórios da APS, desde o 3º quadrimestre de 2025) | Ministério da Saúde | não (o painel abre sem senha; falta ver se exporta) | (as metas do próprio programa) |
| Gestão do Cadastro Único | IGD-M = (0,5 × atualização cadastral + 0,25 × acompanhamento da escola + 0,25 × acompanhamento da saúde), vezes três fatores de 0 ou 1 (Portaria MDS 1.041/2024) | MDS | não (o VIS DATA é uma aplicação; falta achar o arquivo em lote) | 0,6 → 1 (0,6 é o mínimo para receber o repasse em 2025) |

O que **não** entra aqui: gasto por aluno ou por habitante. As análises de 02/12/2026 (`docs/estudo-gasto-ideb`) não
acharam Ideb maior onde o gasto por aluno subiu mais; gastar mais não é, por si, gestão melhor. Fica ao lado, como
contexto.

## Cálculo

1. **Normalização:** nota = (valor − piso) ÷ (meta − piso), presa entre 0 e 1, com a inversão onde menor é melhor.
2. **Dimensão:** média simples das notas que a prefeitura tem, com um mínimo de notas por dimensão.
3. **Índice:** média geométrica das dimensões, com piso de 0,01 em cada uma, como no índice de desenvolvimento: contas
   muito boas não escondem obrigação descumprida.
4. **Letra:** A de 0,90 a 1, B de 0,75 a 0,89, C de 0,50 a 0,74, D abaixo, como no índice de transparência. Descumprir
   uma regra legal (mínimo de educação ou de saúde, limite de pessoal da LRF, não entregar a DCA) põe o sinal de menos.
5. **Janela:** nota anual; investimento e poupança com três anos somados; média do mandato ao lado.
6. **Dado faltante:** sem DCA no ano, a prefeitura fica sem a dimensão de contas e com a marca `contas-nao-entregues`;
   sem nota de transparência, o índice sai com as outras dimensões, marcado.
7. **Incerteza:** os dados fiscais são registros, não amostras: o erro é de declaração, e por isso as marcas de
   consistência. A dimensão de serviços, que usa resíduo, sai com faixa.
8. **Sensibilidade:** quanto a posição muda com média simples no lugar da geométrica e com outros pesos.

## Validação antes de publicar

Na dimensão de contas, todas já rodaram no protótipo (resultados na seção seguinte); repetir a cada dimensão nova.

- **Contra a CAPAG** (Tesouro): a dimensão de contas deve ordenar as prefeituras na mesma direção das notas A a D.
  Feito para 2025: mediana de 0,94 nas A+ a 0,47 nas D.
- **Contra o IFGF** (Firjan): nas dimensões em comum (pessoal, investimento, liquidez), a correlação deve ser alta;
  no geral, menor, porque não usamos autonomia. Feito para 2015–2024: de 0,75 a 0,95 nas dimensões em comum, de 0,75 a
  0,79 no geral.
- **Contra o RGF**: a nossa conta de pessoal, contra a da LRF. Feito só para 2025 (0,81); falta o RGF dos outros anos.
- **Estabilidade:** de um ano para o outro a posição deve mudar pouco; os saltos grandes precisam de motivo (eleição,
  pandemia, erro de declaração). Feito: de 0,65 a 0,86.
- **Contra o índice de desenvolvimento:** a correlação deve ser moderada. Se for muito alta, o índice de gestão está
  medindo riqueza; se for zero, vale a pergunta. Feito: 0,47 (o IFGF dá 0,65).

## O que o protótipo mostrou (dezembro de 2026)

O protótipo está em `prototipo/`. A dimensão de contas está inteira; a de obrigações, só para medir a cobertura:
- `fonte_fiscal.py` lê os anexos I-C, I-D, I-E e I-AB da DCA (os caches do mapa, com as funções `receitas.receita`,
  `contas.natureza` e `contas.balanco` do pipeline) e grava `saida/fiscal.csv`, uma linha por prefeitura e ano, de
  2013 a 2025 (71.623 linhas);
- `fiscal.py` calcula os indicadores, as notas e a dimensão e grava `saida/notas_fiscal.csv`;
- `obrigacoes.py` junta mínimos, limite de pessoal, previdência e, com o arquivo do Ranking Siconfi, prazo e qualidade
  das contas (`saida/obrigacoes.csv`, 2024 e 2025);
- `compara_ifgf.py` compara a dimensão de contas com a série do IFGF e com o índice de desenvolvimento
  (`saida/log_ifgf.txt`).

Os anexos I-D e I-AB não ficam no checkout: `uv run semente aplicar dca-id dca-iab` os baixa do release
`dados-siconfi`, ou `--siconfi <pasta>` aponta outra pasta. A planilha do IFGF e o arquivo do Ranking Siconfi são
baixados à mão dos links da seção "Os índices que existem".

Como rodar:

```bash
uv run --project pipeline python docs/indice-gestao/prototipo/fonte_fiscal.py
```

```bash
uv run --project pipeline python docs/indice-gestao/prototipo/fiscal.py
```

```bash
uv run --project pipeline python docs/indice-gestao/prototipo/obrigacoes.py municipios_bspn_base.csv
```

```bash
pipeline/.venv/bin/python -I docs/indice-gestao/prototipo/compara_ifgf.py Evolucao_por_Indicador_2013_a_2024_IFGF_2025.xlsx
```

A contagem da folha (seção "Folha e compras dos portais"), em todas as prefeituras de uma empresa (`--limite 15
--sortear` para uma amostra; a Núcleo Gov leva umas duas horas), a conferência de CPF e o resumo:

```bash
uv run --project pipeline folha-municipal quadro --robo portaltp --orgao prefeitura
```

```bash
uv run --project pipeline folha-municipal publicar-servidores
```

```bash
uv run --project pipeline python docs/indice-gestao/prototipo/quadro_resumo.py
```

O que ele mostrou:

1. **A DCA conta pessoal duas vezes nas cidades com regime próprio de previdência.** O Anexo I-D soma as despesas
   intraorçamentárias: a contribuição patronal e o aporte que a prefeitura paga ao próprio fundo, que depois paga as
   aposentadorias (também em pessoal). Em São Paulo são R$ 11,6 bi dos R$ 39,5 bi de "pessoal" de 2024; no Rio, R$ 6,7 bi
   de R$ 23,7 bi. A diferença entre o total do I-D e a despesa sem intraorçamentárias do I-E tira isso. Com a correção, a
   poupança corrente passa a andar com a da CAPAG com correlação de 0,96 (era 0,87), e o pessoal com a conta da LRF
   (RGF 2025) com 0,81. O mapa e a página da cidade mostram o pessoal da DCA com as intraorçamentárias
   (`site/src/lib/contas.ts` avisa que o total "passa do total por área"): a parte do pessoal sai inflada nas cidades
   com regime próprio. Fica como item à parte, fora deste índice.
2. **Cobertura:** de 5.375 a 5.544 prefeituras com nota por ano; de 18 a 95 por ano com contas que não fecham (receita
   corrente de R$ 132, pessoal de 8 vezes a receita), marcadas. Faltam no Siconfi de 18 (2024) a 59 (2025) prefeituras.
3. **Bate com a CAPAG.** Mediana da dimensão em 2025 por nota CAPAG: A+ 0,94, A 0,94, B+ 0,88, B 0,85, C 0,72, D 0,47.
   Não é igual por desenho: a CAPAG não olha pessoal nem investimento.
4. **Não premia a cidade grande nem a rica.** Mediana em 2024: 0,88 nas cidades de até 5 mil habitantes, 0,81 de 5 a 20
   mil, 0,77 de 20 a 100 mil, 0,81 de 100 a 500 mil, 0,82 acima de 500 mil. A "autonomia" (impostos próprios ÷ receita)
   vai de 3,5% nas pequenas a 30% nas grandes.
5. **Anda pouco com o índice de desenvolvimento, e a autonomia anda muito.** Correlação de postos com o protótipo do
   índice de desenvolvimento (janela 2022–2024; notas de gestão na média dos mesmos anos):

   | | × índice de desenvolvimento | × renda (dimensão dele) |
   |---|---|---|
   | nossa dimensão de contas | 0,47 | 0,45 |
   | IFGF geral | 0,65 | 0,69 |
   | IFGF autonomia | 0,69 | 0,80 |
   | IFGF pessoal | 0,43 | 0,40 |
   | IFGF liquidez | 0,29 | 0,27 |
   | IFGF investimentos | 0,09 | 0,09 |
   | impostos próprios ÷ receita (nossa conta) | 0,57 | 0,65 |

   É o argumento para deixar a autonomia fora da nota: ela repete o desenvolvimento.
6. **Contas e transparência são coisas diferentes.** A nota de transparência da Prefeitura e a dimensão de contas de 2025
   têm correlação de postos de 0,14 (4.719 prefeituras com as duas).
7. **Estável, mas não parada.** A posição de um ano tem correlação de 0,75 a 0,86 com a do ano anterior (0,65 em
   2015–2016); a média do mandato 2017–2020 tem 0,69 com a de 2021–2024. Os indicadores entre si: de 0,26 a 0,41 (não
   repetem uns aos outros).
8. **O ciclo eleitoral aparece.** O investimento sobe no ano da eleição e cai no seguinte (mediana anual de 6,1% em
   2019, 8,6% em 2020, 6,9% em 2021; 9,5% em 2023, 10,7% em 2024, 7,6% em 2025). A despesa empurrada para o ano seguinte
   (restos a pagar não processados) cai no último ano do mandato: 0,7% da despesa em 2016, 1,2% em 2020 e 1,3% em
   2024, contra 1,8% a 2,1% nos anos seguintes. A LRF (art. 42) proíbe, nos dois últimos quadrimestres do mandato,
   deixar despesa sem dinheiro para pagá-la.
9. **As contas melhoraram muito desde 2015.** Mediana da dimensão: 0,66 em 2015, 0,62 em 2017, 0,73 em 2020, 0,84 em
   2022, 0,82 em 2025. A parte das prefeituras com caixa menor que os restos a pagar caiu de 31% (2015) para 5% (2025).
   Parte disso é o dinheiro extra da União na pandemia e a receita alta de 2021–2022, não gestão: por isso a nota da
   cidade se lê junto com a do Brasil no mesmo ano.
10. **Exemplos (2024, cidades de mais de 100 mil habitantes, 315 com nota).** Embaixo: Itaguaí (RJ) 0,25, Castanhal (PA)
    0,28, Taubaté (SP) 0,30, Bagé (RS) 0,30, Campo Grande (MS) 0,34 (poupança acima de 105%, pessoal de 58% a 79% da
    receita, caixa menor que os restos a pagar em três delas). Em cima, com nota 1: Niterói, Maricá (RJ), Santana de
    Parnaíba (SP), Camboriú (SC), Cariacica (ES), Sinop (MT), Barcarena (PA). Capitais: Salvador e Curitiba 0,95,
    Manaus 0,94, São Paulo 0,92, Belém 0,89, Belo Horizonte 0,87, Recife 0,82, Porto Alegre 0,80, Rio 0,76, Fortaleza
    0,67, Florianópolis 0,66, Goiânia 0,65.
11. **Contra o IFGF, 2015–2024** (`compara_ifgf.py`). Correlação de postos por ano:

    | | 2015 | 2018 | 2020 | 2022 | 2024 |
    |---|---|---|---|---|---|
    | IFGF geral × nossa dimensão | 0,75 | 0,76 | 0,79 | 0,79 | 0,76 |
    | IFGF sem autonomia × nossa dimensão | 0,80 | 0,82 | 0,82 | 0,85 | 0,81 |
    | pessoal | 0,79 | 0,75 | 0,79 | 0,80 | 0,75 |
    | liquidez × caixa livre | 0,94 | 0,95 | 0,89 | 0,83 | 0,90 |
    | investimento (o nosso no mesmo ano) | 0,81 | 0,86 | 0,89 | 0,85 | 0,89 |
    | autonomia × impostos próprios ÷ receita | 0,76 | 0,76 | 0,78 | 0,76 | 0,75 |

    - Onde os dois medem a mesma coisa, concordam: a nossa leitura da DCA reproduz o IFGF.
    - **Quem o IFGF deixa de fora tem contas piores.** Prefeituras com DCA e nota no protótipo, mas sem IFGF: de 93
      (2015) a 414 (2024) por ano. A mediana da nossa dimensão nelas é sempre menor: 0,74 contra 0,83 em 2024, 0,61
      contra 0,74 em 2020.
    - **A cidade pequena perde no IFGF pela autonomia.** Mediana do IFGF 2024: 0,69 até 5 mil habitantes, 0,66 de 5 a
      20 mil, 0,66 de 20 a 100 mil, 0,73 de 100 a 500 mil, 0,79 acima de 500 mil. A autonomia zera em 406 das 1.195
      cidades de até 5 mil habitantes e em nenhuma das 42 acima de 500 mil. Na nossa dimensão, a pequena vai melhor
      (0,88) que a grande (0,82).

**Obrigações, com o que já existe** (`obrigacoes.py`, rascunho para medir a cobertura, 2024 e 2025):
- abaixo do mínimo em educação: 238 prefeituras em 2024 e 184 em 2025; em saúde, 119 e 79; acima do limite de pessoal
  da LRF em 2025: 418 de 3.202 com o dado (13%); sem DCA no Siconfi: 17 e 58. Em 2025, 661 prefeituras descumprem pelo
  menos uma dessas regras e 68 mais de uma. São números declarados pela própria prefeitura, sem conferir com o
  tribunal de contas;
- **o buraco é de cobertura:** o mínimo de educação e saúde existe para 62% das cidades de até 5 mil habitantes e 77%
  das de 20 a 100 mil. Falta conferir se é entrega que não houve, RREO simplificado sem o Anexo 14 na API ou consulta
  que o `minimos` ainda não refez. O SIOPE e o SIOPS, que são a fonte original, cobririam todas;
- **entrega no prazo** (Ranking Siconfi, todas as 5.568 prefeituras): em 2025, só 1.252 entregaram no prazo todos os
  RREOs, a DCA e os RGFs do Executivo, e 369 não entregaram nada no prazo; a média é 0,66 (0,61 em 2024). A DCA de 2024
  chegou atrasada em 1.278 prefeituras. As cidades pequenas atrasam mais (média de 0,64 até 20 mil habitantes, 0,80
  acima de 100 mil). Prazo e contas não têm nada a ver um com o outro (correlação de postos de 0,04);
- a dimensão de obrigações, com as sete notas que existem, tem mediana de 0,81 em 2025 (10% das prefeituras abaixo de
  0,55) e anda pouco com a de contas (correlação de postos de 0,18).

**A revisar:**
- Maricá e Niterói ficam em cima com royalties de petróleo (63% e 37% da receita de 2024): pessoal baixo e caixa
  alto porque a receita é enorme. As notas são proporções da receita, então a riqueza entra pela porta dos fundos.
  Opção: tirar os royalties do denominador, ou marcar as cidades em que eles passam de 20% da receita.
- Caixa livre usa o caixa consolidado, que inclui o dinheiro do fundo de previdência e o vinculado (saúde, educação).
  A liquidez da CAPAG separa por fonte; o protótipo anda com ela só com correlação de 0,37.
- O pessoal sem intraorçamentárias tira também o aporte para cobrir o déficit do fundo de previdência, que é custo de
  pessoal de verdade (aposentadoria). Conferir com o RGF de mais anos quando ele estiver baixado para todos.
- Os pisos e metas foram escolhidos olhando a distribuição de 2015–2025 e as regras da LRF e da CAPAG; precisam de uma
  rodada de sensibilidade.

## Folha e compras dos portais: o que dá para trazer (cobertura em 20/12/2026)

A pergunta: se os robôs das prefeituras passarem a ler a folha inteira e as licitações, quantas prefeituras entram?
`prototipo/cobertura.py` cruza, para as 5.511 prefeituras com DCA de 2025, três coisas: o robô da folha municipal,
o que cada prefeitura declarou ao PNTP 2026 (e o tribunal de contas validou), e os contratos que ela publicou no
PNCP. Saída em `saida/cobertura.csv` e `saida/log_cobertura.txt`. Nas linhas do PNTP, a prefeitura sem resposta
conta como "não publica" (são 299 das 5.511).

### Folha

| % das prefeituras | até 5 mil | 5–20 mil | 20–100 mil | 100–500 mil | 500 mil+ | todas |
|---|---|---|---|---|---|---|
| o robô já lê o portal (hoje só os eleitos) | 86 | 85 | 86 | 98 | 98 | 86 |
| PNTP: publica a lista dos servidores, com cargo e lotação (critério 6.1) | 77 | 75 | 78 | 87 | 89 | 77 |
| as duas coisas | 68 | 66 | 70 | 86 | 89 | 69 (3.781) |
| PNTP: publica as diárias (7.1) | 70 | 68 | 69 | 73 | 80 | 69 |

- **A folha inteira só está guardada, em contagem, na Paraíba** (o Sagres do tribunal de contas: 213 municípios,
  211 mil vínculos) e numa parte das prefeituras da IPM e da Elotech. Nas outras, o robô procura só os cargos dos
  eleitos. Ler todos os servidores é a ampliação.
- **O vínculo** (efetivo, comissionado, temporário) é o que importa para contar os comissionados. Nos robôs já
  revisados, 905 prefeituras mostram o vínculo e 172 não mostram; nas outras 3.664 ainda não sabemos, inclusive em
  cinco das seis maiores empresas de portal (Fiorilli, 384 prefeituras; Betha, 359; Núcleo Gov, 227; IPM, 186; Portal
  TP, 160). A Cidade360, com 195, mostra.
  Onde não há a coluna, o nome do cargo ajuda (secretário, diretor, assessor, chefe), mas erra.
- **A RAIS não resolve.** Ela tem o tipo de vínculo de cada servidor, mas cada prefeitura preenche de um jeito. No
  Acre de 2017, 11 das 22 prefeituras declararam menos de 0,5% de "não efetivos" (o código em que entram os
  comissionados) e 9 declararam mais de 85% dos servidores como CLT. Prefeitura sem nenhum cargo de confiança não é
  plausível: a RAIS conta quantos servidores há, não quantos são comissionados.

Ou seja: comissionados e salário acima do teto só saem do portal da prefeitura (ou do tribunal de contas, onde ele
publica a folha, como na Paraíba). É a parte que nenhum índice tem.

**Teste do vínculo nas cinco maiores empresas (20/12/2026, `prototipo/vinculo_portais.py`).** Doze prefeituras de cada,
sorteadas entre as que o robô já coleta. O teste abre a folha inteira do último mês com o mesmo cliente do robô e só
conta quantos registros caem em cada valor do vínculo; nenhuma pessoa é gravada. Na IPM foi usada a API aberta de
pessoal (o cadastro do dia, sem captcha), porque o relatório mensal pede Turnstile; na Fiorilli, só o cabeçalho da
tabela.

| Empresa (prefeituras com robô) | lidas | mostram o vínculo | campo | comissionados, % dos ativos: mediana (mín.–máx.) | temporários, % dos ativos |
|---|---|---|---|---|---|
| Betha (359) | 12 | 11 | "Vínculo empregatício", e é filtro da consulta | 8 (0–15) | 22 (0–44) |
| Fiorilli (384) | 9 (3 fora do ar) | 5 | VINCULO ou TIPOCONTRATO | (só o cabeçalho) | |
| Núcleo Gov (227) | 12 | 12 | tipo_admissao, vinculo | 25 (0–89) | 0 (0–43) |
| Portal TP (160) | 12 | 12 | regime | 9 (2–36) | 40 (2–59) |
| IPM (186) | 12 | 12 | regime (cadastro de hoje) | 6 (0–18) | 25 (0–60) |

"Ativos" = todos os registros menos aposentados, pensionistas, estagiários e agentes políticos (eleitos e secretários).

- **Quase todos mostram.** 52 das 57 prefeituras lidas têm o vínculo na folha, e com os valores que importam
  ("Comissionado", "Cargo em comissão", "Servidor público não efetivo", "Contrato prazo determinado", "Concursado").
  Pela amostra, as cinco empresas somam umas 1.100 prefeituras com o vínculo à vista; com as 905 já conhecidas, passa
  de 2 mil. Na Fiorilli, os 4 sem a coluna são todos de São Paulo.
- **Os valores precisam de uma tabela de tradução.** Cada prefeitura escreve do seu jeito ("C.CONFIANÇA",
  "21-Cargo Comissionado", "COMISSIONAD"), e algumas usam os códigos da RAIS ("Servidor regido pelo regime jurídico
  único...", que não separa comissionado). A classificação automática do teste deixa menos de 3% dos ativos sem grupo
  em 35 de 47 prefeituras, mas 37%, 85% e 100% em três delas. São poucos valores por portal (5 a 15), então uma tabela
  revisada à mão resolve.
- **Há quem separe o concursado que ocupa cargo de confiança** ("Efetivo em cargo comissionado" na Betha,
  "EFETIVO/COMISSIONADO" em Palmas, "Efetivo/Comissão" em Telêmaco Borba). É o que o STF olha no Tema 1.010: a
  proporção entre cargos de confiança ocupados por gente de fora e os efetivos.
- **A conferência com o gasto já pega folha incompleta.** Dividindo o gasto com pessoal de 2025 (DCA, sem as
  intraorçamentárias, por 13 folhas) pelos registros do mês, 44 das 48 prefeituras com as duas coisas dão de R$ 3,3 mil
  a R$ 7,9 mil por registro (mediana de R$ 4,9 mil). Quatro saem do padrão: três da Núcleo Gov (Itaberaí, R$ 24 mil;
  São Luís de Montes Belos, R$ 22 mil; Americano do Brasil, R$ 12 mil), cujo portal mostra só parte da folha, e
  Jaguariaíva (Betha), cujo último mês tem um registro só. Por isso os 89% de comissionados de Itaberaí não valem: é
  uma parte da folha. É o indicador "folha do portal ÷ pessoal declarado" funcionando. (Corrigido na contagem abaixo:
  na Núcleo Gov, quem pedia só uma parte era o robô; com todos os órgãos, Itaberaí tem 1.915 registros e 34% de
  comissionados.)
- **Limites:** doze por empresa é amostra, não censo. Na IPM o cadastro aberto dá o vínculo, mas não a folha do mês;
  o teto, na IPM, depende do relatório mensal, que pede captcha.

**A contagem nos robôs (20/12/2026, `uv run folha-municipal quadro`).** O teste virou comando do pipeline
(`pipeline/src/orcamento_pipeline/folha_municipal/quadro.py`, com testes). Para cada prefeitura ou Câmara que o robô
já coleta, ele abre a folha inteira do último mês completo, conta na memória e grava só números em
`pipeline/referencia/folha-municipal/quadro/<robô>.csv`, uma linha por órgão:

- quantos estão em cada vínculo: efetivo, efetivo em cargo de confiança, comissionado, temporário, CLT, agente
  político, conselho tutelar, estagiário, aposentado ou pensionista, cedido, prestador, e "indistinto" (o código da
  RAIS que junta efetivo e comissionado);
- a soma do bruto e do líquido do mês, para conferir com o gasto com pessoal declarado ao Tesouro;
- o subsídio do prefeito no mês e quantos ganham mais que ele;
- quantos dos que estão na folha entraram em cada um dos últimos 36 meses, e por vínculo nos últimos 12;
- quantos estão em cada área, pela lotação (educação, saúde, assistência, obras e cidade, administração, outras);
- os valores do vínculo que o portal usa, com a contagem, para revisar a tradução.

O CPF nunca é guardado. Além do quadro, a contagem guarda a folha de cada servidor, com nome, cargo, vínculo,
lotação, admissão e valores, em `data/folha-municipal/servidores-mensal/` (fora do git; pode ir ao bucket público,
decisão de 20/12/2026, depois da conferência de CPF), para outras análises: salário do mesmo cargo entre cidades,
quem entra e sai mês a mês, o teto com as verbas separadas, cruzamentos com eleitos e fornecedores. No censo de
20/12/2026, foram 971 arquivos e 38 MB para 1,04 milhão de registros. A conferência
(`folha-municipal publicar-servidores`, que roda `.github/scripts/sem-cpf.py --digito`) não achou nenhum número com
dígito de CPF válido. Os 2.096 textos com 11 dígitos seguidos são códigos: a despesa na lotação em Anchieta-ES, o
processo SEI no cargo em Terra Roxa-PR, a fonte de recurso em Tangará da Serra-MT. Na Betha, a matrícula só existe no
filtro, então lá não há chave para seguir a pessoa de um mês para outro.

A tradução dos valores para os grupos é feita por regras e por uma tabela revisada à mão
(`pipeline/referencia/folha-municipal/vinculos.csv`, por município ou para todos, com o motivo). A primeira linha da
tabela: em Apiúna-SC, os 167 do regime "ESPECIAL" entraram por processo seletivo, ou seja, são temporários.

Primeiro numa amostra de 15 prefeituras por empresa (tabela no histórico do arquivo) e, no mesmo dia, em todas.

**O censo (20/12/2026).** Rodou em todas as prefeituras que as quatro empresas coletam: 956 de 973 contadas, com
1.040.602 registros de um mês (novembro de 2026 em 588 prefeituras, outubro em 81; na IPM, o cadastro do dia). Ficaram
de fora 7 da Betha cujo link não é de portal Betha, 3 da Betha cuja consulta não tem vínculo, 4 da Núcleo Gov no
portal novo (Supabase), que a contagem ainda não lê, e 3 em que a API da Núcleo Gov não tem folha.

| Empresa | Contadas | Comissionados, % dos ativos | Temporários | Efetivos | Bruto do mês × 13 ÷ pessoal da DCA | Na folha há menos de 12 meses | Acima do prefeito |
|---|---|---|---|---|---|---|---|
| Betha | 358 de 368 | 9 (0–46) | 23 (0–75) | 60 (0–96) | 0,94 | 25% | 1.380 |
| IPM | 218 de 218 | 7 (0–38) | 19 (0–71) | 65 (0–98) | o cadastro não tem o salário | 23% | – |
| Núcleo Gov | 220 de 227 | 27 (0–75) | 8 (0–64) | 56 (0–90) | 0,91 | 16% | 326 |
| Portal TP | 160 de 160 | 10 (0–43) | 43 (0–79) | 42 (0–88) | 0,97 | 30% | 717 |

Mediana e, entre parênteses, o menor e o maior valor. "Ativos" exclui aposentados, estagiários, agentes políticos e
conselho tutelar. Comissionados inclui o efetivo em cargo de confiança. Duas leituras pedem cuidado: CLT não quer dizer
temporário (Natividade da Serra-SP contrata o concursado pela CLT), e onde o portal usa o código da RAIS que junta
efetivo e comissionado (Aurilândia-GO), não há como separar.

O que o censo mostrou:

- **Comissionados.** Fora de Goiás, a mediana fica entre 7% e 10% dos ativos. Goiás concentra o resto: das 86
  prefeituras com mais de 30% dos ativos em cargo de comissão (com 200 ativos ou mais e folha completa), 79 são
  goianas, e as 17 acima de 50% são todas de Goiás (Hidrolina, 75%; Aragarças, 71%; Porteirão, 66%). Em Aragarças,
  são 534 comissionados, com salário mediano de R$ 2.013, para 150 concursados.
- **Temporários.** Em 91 prefeituras, mais da metade dos ativos é temporária: 37 em Minas, 20 no Espírito Santo, 12
  em Santa Catarina e 9 no Tocantins. O máximo é São Domingos do Norte-ES, com 79%.
- **A folha do portal bate com o gasto declarado.** Em 642 das 721 prefeituras com salário na folha, o bruto do mês ×
  13 fica entre 0,7 e 1,2 vez a despesa com pessoal da DCA de 2025. Os desvios são achados por si:
  - 9 prefeituras publicam uma folha bem menor que o gasto. Em Petrolina-PE (0,12), o portal entrega, mês após mês,
    a mesma lista de uns 1.500 servidores, numa cidade de 400 mil habitantes.
  - 9 da Betha publicam o nome com o valor zerado, também no mês anterior: Sarzedo-MG (1.908 servidores),
    Andradas-MG (1.295), Porto União-SC (1.095) e mais seis.
  - A conta também acha erro na DCA: Epitaciolândia-AC declarou R$ 1,9 milhão de pessoal em 2025, contra R$ 41
    milhões em 2024.

  Folha parcial e folha sem valor são falhas de transparência e entram na dimensão 3.
- **"Servidor público não efetivo".** É o código 35 da RAIS, que junta comissionados e contratados por lei especial.
  Aparece em 185 prefeituras, com uns 20 mil servidores. Como a Constituição só admite cargo em comissão para
  direção, chefia e assessoramento (art. 37, V), a contagem olha o cargo. Com cargo de chefia (assessor, diretor,
  chefe, coordenador, "CAS-3"), a pessoa conta como comissionada (13,2 mil); nos outros cargos, como temporária (6,3
  mil). Em Içara-SC,
  dos 712 "não efetivos", 400 são professores ACT, o contrato temporário de Santa Catarina.
- **Comissionados fora de cargo de chefia (experimental).** O mesmo teste do cargo, aplicado aos comissionados
  declarados, mede quantos estão em cargo que não é de direção, chefia nem assessoramento. É o que o STF julgou
  inconstitucional no Tema 1010. Medido onde a linha traz o cargo (a Betha às vezes só o tem no filtro), em
  `quadro_resumo.py`. Ainda não vai para a nota: os nomes de cargo variam muito e cada abreviação nova ("DIR.",
  "COORD", "SEC MUNICIPAL") mudava o resultado. Serve, por ora, para a lista de cidades a conferir à mão.
- **Admissões.** Na mediana, de 16% (Núcleo Gov) a 30% (Portal TP) dos que estão na folha entraram nos últimos 12
  meses. Quase todos são temporários recontratados, com data de admissão nova a cada contrato.
- **Acima do prefeito.** São 389 órgãos com alguém que ganhou mais que o prefeito no mês. Os casos maiores são
  Armação dos Búzios-RJ (132), Xaxim-SC (93) e Itapemirim-ES (75). É sinal, não prova: o bruto soma férias,
  indenizações e 13º, que ficam fora do teto.
- **Tradução.** Depois das regras e da tabela, 1,0% dos registros com vínculo (9 mil de 1,03 milhão) ficaram sem
  grupo. O que sobra é, na maior parte, nome de função no lugar do vínculo ("profissional de apoio", "magistério").

O que o teste e o censo corrigiram:

- **Dezembro fica por último.** O bruto de dezembro traz 13º e férias. Em Mandaguaçu, isso dava 60 servidores
  "acima do prefeito" (12 em novembro); em Jaguariaíva, a folha do mês dava 1,8 vez o gasto mensal. Também ficam de
  fora os meses "do futuro": Jaguariaíva tem 01/2027 e 02/2027 no portal, com 1 e 3 registros.
- **"Processo seletivo" não é cargo eletivo.** "SELETIVO" contém "ELETIV": antes da correção, 75 temporários de
  Mambaí-GO viravam agentes políticos.
- **Na Núcleo Gov, os fundos estavam de fora.** O módulo `servidores_cnt` mostra por padrão só o órgão principal. A
  folha do FUNDEB, da Saúde e das fundações está em outros órgãos da mesma API. Lendo todos (menos a Câmara), São
  Luís de Montes Belos passou de 459 para 2.038 registros. A conclusão do teste anterior ("o portal mostra só parte
  da folha") estava errada: o portal mostra tudo, o robô é que não pedia.
- **Na Betha, o vínculo às vezes só existe no filtro.** A linha só traz as colunas da tabela. Quando o vínculo não
  está lá (Cruz Machado-PR, Belmonte-SC, Flor do Sertão-SC), a contagem pede uma vez para cada valor do vínculo.
- **A Núcleo Gov limita o ritmo.** Com três cidades ao mesmo tempo, nove portais passaram a responder vazio por um
  tempo. A contagem da Núcleo Gov vai uma cidade por vez, com 1 segundo entre os pedidos.
- **"Prazo indeterminado" não é temporário.** A regra procurava "DETERM", que casa com "INDETERMINADO": uns 1.500
  contratos por prazo indeterminado (emprego permanente, quase sempre CLT) contavam como temporários.
- **Abreviações.** "C.L.T.", "CONT. PRAZO DETER", "CARGO COMIS", "Serv Efet Prev Cap", "Reg.Jur.Unico", "REDA" (o
  contrato temporário da Bahia), "Estabilitário": com elas, os registros sem grupo caíram de 2,5% para 1,0%.
- **Folha avulsa na Portal TP.** A contagem ficava com o primeiro mês que tinha qualquer registro. Em Canavieiras-BA,
  outubro só tinha uma folha avulsa de 6 pessoas. Agora lê dois meses e fica com o completo.
- **Consulta velha na Betha.** Em 10 prefeituras do Acre, o número de consulta gravado no estado não respondia mais.
  Agora, quando a consulta gravada não tem meses, a contagem acha a consulta pelo link, como o robô dos eleitos.
- **Coluna de valor como vínculo.** Em Capixaba-AC, "Valor geral RGPS R$" casava com "REGIME" e virava o vínculo.
  Coluna de valor nunca é tomada por vínculo.
- **Mês com valor zerado na Betha.** Quando mais da metade vem com bruto zero, a contagem tenta o mês anterior uma
  vez; se continuar zerado, registra "valor zerado no portal". Das 15 prefeituras com novembro zerado, 6 tinham
  outubro com valor (Dourados-MS, 9.483 servidores, entre elas).

**Outros dados do mesmo portal.** O web service da Portal TP (`/api/transparencia.asmx`) tem mais de 90 consultas
abertas, além da folha. Testadas nas 15 prefeituras da amostra:

| Consulta | Com dados | O que dá |
|---|---|---|
| diárias (`json_diarias`) | 14 de 15 em 12 meses | diárias pagas por habitante: de R$ 2 a R$ 42 em 12 meses (mediana de R$ 22) |
| cargos de confiança (`json_cargos_confianca`) | 15 de 15 | confere os comissionados da folha: diferença de até 3% em 11 de 15 |
| frota (`json_frota_veiculos`) | 11 de 15 | quantos veículos, idade mediana (5 a 15 anos), se são do município |
| contratos emergenciais | 8 de 15 | poucos registros (1 a 11 no ano) |
| estagiários, autônomos | 6 e 4 de 15 | já aparecem na folha |
| ordem cronológica de pagamentos | 2 de 15 | dias entre a liquidação e o pagamento e o motivo de furar a fila (Lei 14.133, art. 141) |
| lista de espera da saúde e da creche | 0 de 15 | nada |

No censo, nas 160 prefeituras da Portal TP: diárias em 151, com mediana de R$ 23 por habitante em 12 meses (máximo
de R$ 109); lista de cargos de confiança em 157, a menos de 10% dos comissionados da folha em 90; frota em 116.

As diárias, a lista de confiança e a frota já entram no `quadro` da Portal TP. Duas ressalvas: a `json_obras`, apesar
do nome, devolve todos os empenhos do mês e ficou de fora; e a frota de Pedro Canário tem 89 de 95 veículos "de
2025", o que pede conferência antes de usar a idade. Nas outras empresas, as diárias existem (teste de 07/12: Betha,
Fiorilli e Núcleo Gov, esta com três módulos), cada uma num formato. Falta fazer.

### Compras

| % das prefeituras | até 5 mil | 5–20 mil | 20–100 mil | 100–500 mil | 500 mil+ | todas |
|---|---|---|---|---|---|---|
| PNCP: algum contrato em 2026 (até novembro) | 65 | 69 | 96 | 99 | 100 | 77 |
| PNCP: 20 contratos ou mais em 2026 | 43 | 43 | 83 | 94 | 95 | 56 |
| PNTP: publica as licitações no portal (8.1) | 83 | 81 | 83 | 85 | 77 | 82 |
| licitações só no portal (menos de 20 contratos no PNCP) | 47 | 45 | 13 | 4 | 0 | 35 (1.927) |
| PNCP ou portal | 90 | 88 | 96 | 98 | 95 | 91 |
| PNTP: publica o preço unitário do que contratou (10.2) | 48 | 47 | 52 | 65 | 70 | 49 |

- **O corte nos 20 mil habitantes é a lei.** A Lei 14.133/2021 (art. 176) deu às cidades de até 20 mil habitantes
  seis anos, até 1º de abril de 2027, para cumprir as regras de divulgação. Por estado, com 20 contratos ou mais em
  2026: Roraima 13%, Amapá 14%, Tocantins 15%, Piauí 16%, Acre 18%; Santa Catarina 100%.
- **O PNCP já tem o que os indicadores de compra pedem: a modalidade de cada compra.** Num dia útil (10/11/2026)
  entraram 1.791 pregões eletrônicos, 3.375 dispensas e 1.150 inexigibilidades, de todas as esferas. O pipeline só
  guarda os pregões de remédios (`precos_pncp.py`) e os contratos (`contratos.py`). Para medir a compra sem disputa,
  falta baixar a lista diária das três modalidades: umas 127 páginas por dia, cerca de 20 minutos por dia publicado,
  80 horas por ano de dados em sequência (em partes, no GitHub Actions, como o `precos-pncp --minutos 300`).
- **Robô de licitação no portal teria vida curta.** As 1.927 prefeituras com licitações só no portal são quase todas
  pequenas, e têm de publicar no PNCP a partir de abril de 2027. Vale mais esperar o PNCP (e contar quem não publicar
  depois do prazo como obrigação descumprida) do que fazer um robô de licitações para cada empresa de portal.

### O que isso muda no índice

1. **Compras pelo PNCP, não pelos robôs.** Hoje vale para as cerca de 1.700 cidades de mais de 20 mil habitantes; as
   menores ficam "ainda não obrigadas" até abril de 2027, sem nota e nunca com zero. Depois do prazo, não publicar
   entra em obrigações. Indicadores candidatos, todos "o que os dados mostram", nunca "irregular":
   - parte do valor comprado sem disputa (dispensa e inexigibilidade, Lei 14.133, arts. 74 e 75);
   - licitações com um concorrente só (pede o resultado de cada item: uma consulta por item);
   - compras amontoadas logo abaixo do limite da dispensa;
   - preço pago contra a mediana do país pelo mesmo item (já feito para remédios em `/precos`).
   Concentração de fornecedores fica de fora: cidade pequena tem poucos, e a nota cairia com o porte.
2. **Folha pelos robôs: aí está o que ninguém tem.** Em 3.781 prefeituras (69%) o robô já lê o portal e a
   prefeitura declara a lista inteira. Ampliar é ler todos os servidores e contar na memória, sem guardar nenhuma
   pessoa, como o módulo já faz com os não eleitos: quantos em cada vínculo, quantos acima do teto (no município, o
   subsídio do prefeito, Constituição, art. 37, XI), e a soma bruta, para conferir com o pessoal declarado no RGF.
   Indicadores candidatos: comissionados por servidor (o STF, no Tema 1.010, exige proporção com os efetivos),
   temporários por efetivo, servidores acima do teto, folha do portal dividida pela despesa com pessoal do RGF (se o
   portal mostra 60% do que a prefeitura declarou ao Tesouro, um pedaço da folha não está à vista).
3. **O teste das cinco maiores empresas passou** (acima): 52 de 57 prefeituras lidas mostram o vínculo. A contagem
   já é comando do pipeline (`folha-municipal quadro`) nas quatro empresas sem captcha (até 973 prefeituras), com a
   tabela de tradução e a conferência com o gasto declarado. Indicadores candidatos, como "os dados mostram":
   comissionados por 100 ativos (e, à parte, o efetivo em cargo de confiança, onde o portal separa), temporários por
   100 ativos e a folha do portal dividida pelo gasto declarado. "Acima do prefeito" fica como pista, fora da nota,
   até separarmos as verbas que não contam para o teto. Diárias por habitante, por ora, só na Portal TP.

## No site (v0)

Dezembro de 2026, a partir do mock aprovado em 21/12 (Claude Design, artifact SLDHw5nBaoT6wDfK546WZ4). Onde aparece:
a página `/indice-de-gestao` (`site/src/pages/indice-de-gestao.astro`), o primeiro bloco da aba "A prefeitura" da
página da cidade (`site/src/components/gasto/GestaoCidade.astro`) e o cartão "Quem trabalha na prefeitura?" no grupo
dos servidores (`site/src/components/gasto/QuadroPessoalCidade.astro`).

**O que muda em relação ao protótipo:**

- **Três partes, não cinco.** Contas, regras e portal entram na letra. Planejamento aparece como "em breve" (falta
  baixar a LOA de cada ano) e serviços fica ao lado da letra, não dentro.
- **A letra só sai com as três partes medidas.** Sem as contas do ano (não entregues, ou que não fecham) ou sem a
  nota do portal, a prefeitura fica sem letra e a página diz qual parte falta. Em dezembro de 2026: 4.781 das 5.569
  prefeituras com letra.
- **Mínimos fixos de educação (25%) e saúde (15%).** O mínimo que a prefeitura declara vem com lixo em alguns casos
  (70, 0,25, milhões), então a regra usa o da lei para todas. A saúde abaixo do mínimo caiu de 64 para 44 prefeituras
  com isso.
- **Relatórios no prazo contados por tipo.** O Ranking do Tesouro dá a fração no prazo de cada tipo; a página mostra
  "3 de 6 bimestrais e 2 de 3 do pessoal e da dívida" e a DCA à parte, em vez de um total único (o "13 de 18" do mock
  de Itabuna estava errado: era 0,722 × 18, não uma contagem).
- **Lista padrão: as capitais.** Antes da busca a página mostra as 26 capitais, na ordem da posição entre todas as
  prefeituras com letra, e não uma lista escolhida.

**Como roda:**

- `uv run indice-gestao contas [--ano 2025]`, no Mac, uma vez por ano: lê os caches da DCA (três anos), os mínimos e
  o pessoal declarados, o ISP da previdência e o Ranking do Tesouro (baixa o zip se não for passado) e grava
  `pipeline/referencia/indice-gestao/contas-AAAA.csv`, que vai para o git.
- `uv run indice-gestao site`, todo dia no `dados.sh`: junta o CSV das contas com a transparência verificada da
  Prefeitura (a mesma conta de `/transparencia-verificada`) e com o quadro de pessoal dos robôs, e grava
  `site/public/data/indicadores/indice-gestao.json` (a lista, lida também pela busca) e `indice-gestao-cidades.json`
  (o detalhe, lido só na montagem das páginas).
- O quadro de pessoal entra só como contagem por vínculo. Nenhum nome vai para o site.

## Decisões em aberto

1. **Nome.** "Índice de gestão" é genérico e o IGM-CFA já usa "governança municipal".
2. **A Câmara entra?** O índice é da prefeitura, mas a DCA soma a Câmara, e o morador paga as duas. Proposta: a
   dimensão de contas fica consolidada (não há como separar na DCA); na transparência e no limite de pessoal, só a
   Prefeitura, com a Câmara ao lado.
3. **Serviços da prefeitura dentro ou ao lado da nota?** Dentro, o índice fica mais completo, mas passa a ter resultado
   (o Ideb, ainda que como resíduo) e a cruzar com o desenvolvimento. Proposta: ao lado, com selo de experimental, até
   termos IGD-M e os indicadores da atenção primária.
4. **Letra ou número?** Proposta: letra com sinal, como a transparência, e os pontos ao lado.
5. **Ano de partida:** 2015, como o índice de desenvolvimento, ou 2017, o primeiro ano de um mandato inteiro na série?
6. **Pesos:** iguais entre dimensões? A transparência só tem um tema e começa em 2026; as obrigações são regra de lei.
7. **Liquidez:** a nossa conta consolidada (caixa livre), que existe desde 2013 para todos, ou a da CAPAG, por fonte e sem
   o fundo de previdência, que é melhor mas depende de baixar as edições antigas?
8. **Pessoal:** a nossa conta, igual para todos, ou a da LRF, que é a oficial mas que cada tribunal de contas calcula com
   as suas exclusões? Proposta: a nossa em "contas em dia", a da LRF em "obrigações".
9. **Royalties:** tirar do denominador ou marcar (ver o protótipo).

## Próximos passos

Ordem por custo e ganho:

1. **Ranking Siconfi no pipeline** (um arquivo de 41 MB por ano, aberto): prazo e qualidade das contas de 2019 em
   diante. E **começar a guardar o CAUC** (um CSV por dia útil, sem histórico no Tesouro): uma cópia por mês já dá série.
2. **RGF Anexo 1 de todos os anos e prefeituras** (`uv run pessoal --prefeituras --anos …`, 5.570 consultas por ano,
   1h30): o limite de pessoal da LRF na série, e a conferência da nossa conta.
3. **Os mínimos que faltam** (`uv run minimos --prefeituras --atrasadas`, e entender por que 38% das cidades de até 5
   mil habitantes não têm o Anexo 14).
4. **RREO Anexo 1 do 6º bimestre** de 2015 a 2025 (5.570 consultas por ano): a dimensão de planejamento.
5. **CAPAG de 2018 a 2026** (planilhas no portal de dados abertos do Tesouro): a liquidez por fonte, como conferência e,
   talvez, no lugar do caixa livre.
6. **IGD-M** (MDS) e **FUNDEB 70%** (RREO Anexo 8 ou SIOPE): achar o arquivo em lote.
7. Indicadores da atenção primária (painel do SISAB e Relatórios da APS), Inse e indicadores docentes do Inep dos
   outros anos.
8. **Folha inteira nos robôs:** feito em 20/12/2026 para Betha, Núcleo Gov, Portal TP e IPM (`uv run folha-municipal
   quadro`): 956 das 973 prefeituras contadas no censo do mesmo dia. A folha com nome fica guardada e vai ao bucket
   com `folha-municipal publicar-servidores --enviar`, que confere CPF antes (nada enviado ainda). Falta: as Câmaras;
   ler também os meses anteriores, para ter série (hoje é um mês por rodada); o portal novo da Núcleo Gov (Supabase);
   conferir à mão a lista de comissionados fora de cargo de chefia antes de usá-la; revisar os 1% de vínculos sem
   grupo; deixar mais rápida a Betha com vínculo só no filtro (Lages-SC levou mais de 15 minutos); as verbas da
   Portal TP para o teto; as diárias da Betha e da Núcleo Gov; e a Fiorilli, onde contar pede percorrer a tabela
   página a página.
9. **Lista diária do PNCP** com pregão, dispensa e inexigibilidade, das prefeituras, de 2025 em diante.
10. Calibrar pisos e metas, rodar a sensibilidade e só então juntar as dimensões num índice e fazer o mock da página.
