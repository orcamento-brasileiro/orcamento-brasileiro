# Análises em Lean: o caminho do dinheiro público

As **leis** escritas em Lean (Constituição, impostos federais, os 26 estados e o DF, previdência,
repasses) ficam num pacote público à parte,
[legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean),
que qualquer pessoa pode usar. Esta pasta guarda só o que o Orçamento Brasileiro faz **com** essas
leis: o caçador de falhas, os estudos, as propostas e as conferências com os dados do site. O
`lakefile.toml` declara o pacote como dependência; nada da lei é copiado para cá.

| Pasta ou arquivo | O que é |
|---|---|
| [Analises/Cacador.lean](Analises/Cacador.lean) e [Achados.lean](Analises/Achados.lean) | caçador de degraus e brechas, e os achados provados ([achados.md](achados.md)) |
| [Analises/Crescer.lean](Analises/Crescer.lean) | quanto custa crescer R$ 1 no MEI e no Simples |
| [Analises/Familias.lean](Analises/Familias.lean) | quanto imposto cada família paga, por faixa de renda (POF do IBGE) |
| [Analises/Grupos.lean](Analises/Grupos.lean) | quanto cada grupo paga (cor ou raça, sexo, região, campo, fonte de renda), com os microdados da POF |
| [Analises/Topo.lean](Analises/Topo.lean) | quanto imposto de renda paga o topo, com as declarações da Receita (Grandes Números do IRPF 2025) |
| [Analises/MesmaRenda.lean](Analises/MesmaRenda.lean) | a mesma renda vinda de carteira, empresa, aluguel, aposentadoria, dividendos ou aplicação |
| [Analises/Propostas](Analises/Propostas) | propostas de mudança, como a herança do RJ por faixas |
| [Analises/Confere2025.lean](Analises/Confere2025.lean) | a repartição da Constituição com os valores de 2025 |
| `pof_grupos.py`, `pof_grupos_lean.py` | leem os microdados da POF e geram `pof-grupos.json` e `Analises/GruposDados.lean` |
| `receita_faixas.py` | lê a Tabela 8 dos Grandes Números do IRPF e gera `Analises/TopoDados.lean` |
| `*.py` e `tabela_*.lean` | conferências com os dados das cidades e as tabelas que o site usa |

```bash
lake update                     # baixa o pacote das leis (só na primeira vez)
lake build                      # confere todas as provas das análises
lake env lean Analises/Cacador.lean
uv run --no-project --with openpyxl python -I mensal.py seriehistoricajul26.xlsx
```

Lean 4.37, sem Mathlib. Nenhum `sorry`.

A seção abaixo é o registro de tudo o que foi escrito até 16/12/2026, na ordem em que saiu. Os
links das regras apontam para o pacote público.

## O que já saiu

### 1. A conta da Constituição fecha ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Reparticao.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Reparticao.lean))

- `alineas_somam_metade`: as seis alíneas do art. 159, I (FPE 21,5%, FPM 22,5%, fundos
  regionais 3% e as três parcelas extras de 1%) somam exatamente os 50% do caput.
- `uniao_fica_com`: do imposto de renda a União fica com metade; do IPI, com 40%.
- `nada_some`: para quaisquer números, o que fica com União, estados, prefeituras e fundos
  regionais é exatamente o que se arrecadou. É a conferência que `caminho_impostos.py` faz com os
  dados de um ano; aqui ela vale para todos.
- `fundeb_cesta`: o Fundeb de cada estado é 20% da cesta inteira (ICMS, IPVA, ITCMD, FPE, FPM
  regular, IPI-exportação e ITR), não importa se o dinheiro passou pelo estado ou pela cidade.

### 2. A diferença do FPM no Portal da Transparência tem explicação na Constituição

[docs/conciliacao-federal.md](../conciliacao-federal.md) achou que o FPM do Portal da
Transparência é 71% do que as prefeituras declaram, igual em todas as cidades. Lá ficou como
hipótese que as três parcelas extras de 1% não aparecem no Portal.

A Constituição explica o número. O art. 212-A, II, c põe no Fundeb as alíneas "a" e "b" do
art. 159, I, mas não as alíneas "d", "e" e "f", que são as parcelas extras. Então:

- `portal_mostra_12_17`: o FPM regular, já sem o Fundeb, é **12/17 = 70,6%** do FPM inteiro, em
  qualquer cidade e em qualquer ano. É o 0,71 que a conciliação achou.
- `portal_contra_liquido`: contra o FPM sem o Fundeb, a razão é 6/7 = 85,7%. A conciliação achou
  0,87; a pequena sobra ainda não está explicada.

Os números batem com a regra. Que o Portal mostra só o FPM regular líquido é a explicação mais
simples, mas ainda não foi confirmada com a CGU.

### 3. A regra contra o Tesouro em 2025 ([Analises/Confere2025.lean](Analises/Confere2025.lean), [mensal.py](mensal.py))

Pela regra, com o IR (R$ 867,3 bi) e o IPI (R$ 88,4 bi) que o Tesouro registra, FPE, FPM e
IPI-exportação deveriam somar R$ 458,0 bi. O Tesouro registra R$ 454,7 bi: **R$ 3,3 bi a menos
(0,73%)** (`diferenca_2025`).

Isso não quer dizer que faltou dinheiro. O repasse é feito a cada dez dias, com o que se arrecadou
nos dez dias anteriores, então o ano do repasse não coincide com o ano da arrecadação. Testando
defasagens com os dados mensais, a diferença no ano vai de −0,2% a +0,7%. Mês a mês, porém, as
diferenças chegam a R$ 12 bi e se compensam no ano. Para fechar a conta mês a mês falta a base de
cálculo por decêndio, que o Tesouro publica à parte.

**As três vozes:** a lei diz 50% do IR e do IPI. O Tesouro diz R$ 454,7 bi. Os dados mostram uma
diferença de 0,7% no ano, compatível com o atraso do repasse, mas ainda não explicada mês a mês.

### 4. Camada 5: mínimos de saúde e educação e limite de pessoal ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Minimos.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Minimos.lean), [conferir_cidades.py](conferir_cidades.py))

Regras lidas no Planalto em 15/12/2026: LC 141/2012, art. 7º (saúde), Constituição, art. 212
(educação), e LRF, arts. 19 a 23 e 59 (pessoal).

O que o Lean provou:

- `bases_diferem` e `extras_do_fpm`: a base da saúde, ao pé da letra da LC 141, cita só a alínea
  "b" do art. 159, I. Então as três parcelas extras do FPM ficam de fora da saúde, mas entram na
  educação. Numa cidade que vive de FPM, a base da saúde fica até 11,8% (2/17 do FPM) menor.
- `base_maior_exige_mais`: contar as parcelas extras na saúde só deixa a regra mais exigente.
  Quem errar para esse lado não está fugindo do mínimo.
- `partilha_municipio`, `partilha_estado`, `partilha_uniao`: os limites de pessoal de cada Poder
  somam exatamente o limite global (60%, 60% e 50%).
- `degraus_em_percentual`: o alerta começa em 48,6% da receita e o "prudencial" em 51,3%.
- `corte_cedo_cumpre` e `corte_tarde_falha`: pelo art. 23, quem passou do limite tem de cortar
  pelo menos um terço do excesso no primeiro quadrimestre. Quem deixa tudo para o segundo
  descumpre, mesmo que chegue ao limite no fim.

O que os dados de 2025 mostram (declarados pelas próprias prefeituras ao Tesouro):

| Regra | Prefeituras com o dado | Fora da regra |
|---|---:|---:|
| Pessoal do Executivo ≤ 54% da receita (LRF, art. 20) | 3.216 | **432 acima**; mais 331 no prudencial e 443 no alerta |
| Saúde ≥ 15% (LC 141, art. 7º) | 3.761 | **79 abaixo**, das quais 12 declararam menos de 5% (provável erro de digitação) |
| Educação ≥ 25% (Constituição, art. 212) | 3.761 | **205 abaixo** (46 abaixo nas duas); 7 com menos de 5% ou negativo |
| Fundeb = 20% do FPM mensal e nada das extras (art. 212-A) | 5.500 | **600** declaram outro desconto; 27 descontaram das extras |

Como ler:

- Pessoal e mínimos: o número é o que a própria prefeitura apurou e declarou. Quem declara que
  está fora da regra está dizendo isso sobre si mesma; não é cálculo nosso. Falta ver se o
  tribunal de contas aceitou as contas e se a cidade compensou no ano seguinte (LC 141, art. 25).
- Fundeb no FPM: o desconto é feito na fonte, pelo Tesouro, antes do dinheiro chegar. Então a
  diferença quase certamente é de lançamento na contabilidade, não dinheiro a menos no fundo. As
  600 se espalham por todos os estados (de 0% no AM a 29% no AC), então não é uma regra de algum
  estado. As 70 que não lançaram desconto nenhum são as primeiras a olhar.
- Ainda em andamento: descobrir, com o valor aplicado em reais (Anexo 14, `baixar_a14.py`), qual
  base cada prefeitura usou e se ela bate com o que declarou ter recebido. Nas 12 primeiras, a
  base bate com a declaração de contas (DCA) e deixa as parcelas extras de fora da saúde, como diz
  a lei.

### 4b. Estudo de impacto: e se as parcelas extras do FPM entrassem no mínimo da saúde? ([estudo_fpm_saude.py](estudo_fpm_saude.py))

A pergunta: a Constituição (art. 198, § 2º, III, de 2000) e a LC 141 (art. 7º, que repete a lista) deixam as três parcelas extras do FPM fora da base da saúde. O que mudaria
em 2025 se elas contassem, como já contam na educação?

O que o Lean garante (`impacto_limitado`, `quem_gasta_mais_nao_muda`): a mudança nunca reduz o
que uma prefeitura tem de gastar e aumenta no máximo 15% das parcelas extras dela. Quem já gasta
15% da base maior não muda nada.

Os números (3.641 prefeituras com os dados; 10 ficaram de fora porque declararam menos de 5% em
saúde, quase certamente erro de digitação no relatório, como 0,19% em vez de 19%):

| | Cenário A (extras que a prefeitura separou) | Cenário B (extras = 2/17 do FPM) |
|---|---:|---:|
| Parcelas extras dessas prefeituras | R$ 18,3 bi | R$ 20,3 bi |
| Teto do impacto (15% das extras) | R$ 2,75 bi | R$ 3,04 bi |
| Queda mediana do % aplicado em saúde | 1,3 ponto | 1,4 ponto |
| Prefeituras que passariam a ficar abaixo de 15% | **273** | **304** |
| Dinheiro a mais que teria de ir para a saúde | **R$ 115 mi** | **R$ 137 mi** |

- O efeito real é pequeno perto do teto (cerca de 4%), porque quase todas as prefeituras já gastam
  bem mais que 15% em saúde. A conta de "até R$ 4,3 bi" feita antes era o teto, não o efeito.
- Pesa em cidades pequenas e médias do Norte e do Nordeste, que vivem do FPM: Maranhão (45 a 53
  prefeituras), Piauí (43 a 46) e Bahia (34 a 37) lideram. Nenhuma cidade acima de 500 mil
  habitantes seria afetada.
- Os maiores valores ficam em Macapá (R$ 4,5 a 5,3 mi), Paranaguá, Campo Largo, Caxias e
  Abaetetuba.
- A PEC 231/2019 (pronta para o plenário) cria uma quarta parcela, a alínea "g", também fora da
  base. Contar só ela (cenário G) deixaria cerca de 100 prefeituras abaixo e exigiria R$ 22 mi, sem
  tirar receita de ninguém. Nota técnica para o relator: Claude Doc 6wg6iTzFKnyZHCKSUDgdAn.
- Mudar a regra não é obviamente bom: essas prefeituras teriam de tirar dinheiro de outra área
  para pôr na saúde. O estudo mostra o tamanho da escolha, não qual é a certa.
- Limites: o gasto em saúde vem do % declarado vezes a base da DCA, exceto nas 447 cidades em que
  já baixei o valor em reais. O cenário A subestima: muitas prefeituras lançam o FPM inteiro na
  cota mensal, e nelas o efeito sai zero. O cenário B supõe que todas seguem a letra da lei.


**Com os dados completos (15/12, Anexo 14 em reais de 3.643 prefeituras):** cenário A, 265 prefeituras
passariam a ficar abaixo e R$ 134 mi a mais; cenário B, 274 e R$ 140 mi; cenário G (só a nova parcela
da PEC), cerca de 95 além das 83 já abaixo e R$ 31 mi (a nota enviada ao relator dizia "cerca de 100" e
"R$ 22 mi", com os dados parciais). Base usada: 3.396 prefeituras ficam mais perto da letra (sem as
extras); 171 ficam mais perto da base com as extras, ou seja, contam as extras por conta própria. A
tabela acima é da versão parcial.

### 5. Limite de pessoal: a conta declarada e as leituras da lei ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Pessoal.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Pessoal.lean), [conferir_pessoal.py](conferir_pessoal.py), [baixar_rgf.py](baixar_rgf.py))

Por que olhar leituras: o número de pessoal que a prefeitura declara depende do que ela desconta,
e cada tribunal de contas aceitou descontos diferentes. Textos lidos: LRF, arts. 18 a 23, e LC
178/2021, arts. 15 e 16 (Planalto, 15/12/2026).

O que já está decidido e não é mais leitura:

- O IR retido do salário e os aposentados entram na conta. O STF decidiu assim na ADC 69 e
  derrubou um parecer do TCE-RO que tirava o IR. A LC 178 escreveu na LRF (art. 18, § 3º) que vale
  "a remuneração bruta do servidor, sem qualquer dedução ou retenção".
- Não pode descontar o dinheiro que cobre o rombo da previdência dos servidores (art. 19, § 3º).

As leituras em Lean:

- **Declarada:** a conta como a prefeitura lançou.
- **Da lei:** só saem as deduções que a LRF e o manual do Tesouro listam. Qualquer outra volta.
- **Do "e":** o art. 19, § 1º, IV fala em despesa "decorrente de decisão judicial e da competência
  de período anterior". Lido como uma condição só, despesa de ano anterior que não veio de decisão
  judicial não pode sair.
- **Organizações sociais:** o Tesouro (nota SEI 2454/2023) e o TCE-MT mandam contar o pessoal das
  organizações que tocam hospitais e postos. O TCE-SP e o TCE-PR têm entendimento contrário. Como
  não se sabe quanto do contrato é salário, o script mede quanto teria de ser para a prefeitura
  passar de 54%.

O que o Lean provou:

- `leituras_em_ordem` e `acima_continua`: cada leitura mais estrita só aumenta a conta. Nenhuma
  tira prefeitura de cima do limite; elas só podem pôr mais prefeituras acima.
- `linear_fecha` e `geometrico_nao_fecha`: a LC 178 manda cortar o excesso "à razão de, pelo
  menos, 10% a cada exercício" de 2023 a 2032. Se fossem 10% do que sobra a cada ano, depois de
  dez anos ainda sobraria mais de um terço do excesso, e a prefeitura não chegaria ao limite em
  2032 como o próprio artigo exige. Só a leitura de 10% do excesso de 2021 por ano é coerente.
- `teto_2025`: no fim de 2025, quem estava acima em 2021 pode ter no máximo 70% daquele excesso.

Cruzamento com os repasses voluntários de 2026 ([voluntarias.py](voluntarias.py)), parcial (RGF de 2021
ainda baixando): das 101 prefeituras que cortaram menos que o exigido pela LC 178, 47 receberam R$ 87 mi
em repasses que a LRF manda suspender. Antes, a conta dava 48 e R$ 113 mi.

A conferência de Bagé (RS), o maior caso da primeira conta, mudou o método:
- R$ 25,2 mi dos R$ 27,7 mi eram do **Novo PAC** (Barragem Arvorezinha). Pela Lei 11.578/2007, art. 1º,
  repasse do PAC é **transferência obrigatória**, e o Decreto 11.855/2023 (art. 1º, § 1º) diz que o
  termo de compromisso não depende de adimplência. O Portal põe esses repasses no mesmo grupo dos
  voluntários ("Legais, Voluntárias e Específicas"). Agora saem da conta quando o plano orçamentário diz
  "PAC". PAC lançado com plano genérico ("0000") ainda fica dentro e pede conferência caso a caso.
- Calamidade não explica o caso. O art. 65 da LRF tem duas regras:
  - Calamidade reconhecida pela Assembleia suspende os prazos do art. 23.
  - Só a reconhecida pelo Congresso libera repasse voluntário, e só para atos ligados à calamidade
    (§§ 1º e 2º).
  - Para Bagé, achei só o reconhecimento da Covid (2020). O decreto legislativo 11.263/2024 da
    Assembleia, com efeito até 30/06/2026, é do Estado do RS, não do município.
- O excesso de Bagé em 2021 era de 0,2 ponto. Atraso desse tamanho pede cuidado antes de qualquer conclusão.

Conferência dos casos do Pará (mesmo dia): os repasses eram quase todos da ação **00TI** (FNHIS, Minha Casa
Minha Vida "Sub-50"). No mapa do SIOP de 2026 (data/raw/siop/rp-2026.json), essa ação pagou 100% como
**RP 3 (Novo PAC)**, então é transferência obrigatória, com plano orçamentário genérico ("0000"). O mesmo
vale para 00TN e 00TO (água e esgoto). Agora o script tira toda ação que paga 90% ou mais como RP 3 ou
RP 1. O cruzamento caiu para **15 prefeituras e R$ 10,2 mi**. Desses casos:
- São Geraldo do Araguaia (PA), o único do Pará que sobrou, declarou receita corrente líquida de
  R$ 35,7 mi para 24 mil habitantes. Por isso o índice dá 222%: o relatório está errado, não dá para concluir.
- Pelo mesmo motivo, outros dois estão com dados quebrados: 1600501 (AP), com 238%, e 3547205 (SP),
  com 89 pontos acima do limite em 2021 e em 2025.
- Conclusão provisória: quase todo o "repasse voluntário a quem não podia" era PAC classificado junto
  com os voluntários no Portal. O que sobra é pequeno e precisa de conferência caso a caso.

Resultados (download completo em 15/12: RGF 2025 de 1.856 prefeituras com pessoal ≥ 45% e RGF 2021 de 763): a conta fecha em todas as 1.855 completas; acima de 54%: 432 pela conta declarada, 441 sem deduções fora da lista, 460 na leitura do "e"; LC 178: 164 dentro da transição, 101 fora, 143 com excesso novo, 24 sem RGF 2021. Nas 81
primeiras prefeituras, todas acima de 54%, a conta do relatório fecha (despesa bruta menos
deduções mais restos a pagar dá a despesa total declarada).

### 6. Quem pode receber o quê, mesmo estando irregular ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Repasses.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Repasses.lean), [tabela_repasses.lean](tabela_repasses.lean))

A regra estava espalhada em oito textos: a LRF (arts. 23, 25 e 65), a LC 178, a Constituição
(art. 166, § 16), o ADCT (art. 116, § 7º, da EC 136/2025), a lei eleitoral (art. 73, VI, "a"), a
lei do PAC com o decreto do Novo PAC e a lei da defesa civil. Agora ela é uma função só,
`podeReceber leitura repasse situação`. O que está provado:

- FPM e cotas, SUS, PAC e defesa civil chegam sempre, em qualquer situação da prefeitura.
- Nada para a saúde é barrado.
- A emenda só pode ser barrada pela exclusão do parcelamento com a Previdência; nunca por
  pessoal, inadimplência, mínimos ou eleição.
- Quem passou do limite de pessoal só perde o convênio comum fora de saúde, educação e
  assistência (prova de "se e somente se"). É exatamente o que o cruzamento deve contar.

O que o Lean mostrou que não é óbvio:

- **Dois textos brigam.** Para uma emenda de obra a um município excluído do parcelamento com a
  Previdência, o art. 166, § 16 diz que ela "independerá da adimplência"; o ADCT, art. 116, § 7º
  diz que o município fica impedido "inclusive de emendas parlamentares". O modelo tem as duas
  leituras e prova que elas dão respostas opostas. A regra nova e específica (EC 136/2025)
  provavelmente vence, mas isso é leitura nossa, não decisão de tribunal.
- **A proteção da educação não é total.** O art. 25, § 3º da LRF só tira a educação e a
  assistência das sanções "constantes desta Lei Complementar". Um convênio de educação continua
  barrado para quem foi excluído do parcelamento e nos três meses antes da eleição.
- **Calamidade:** a reconhecida só pela Assembleia não libera repasse; a do Congresso libera só o
  que é ligado a ela (art. 65, § 2º).

O [voluntarias.py](voluntarias.py) agora classifica cada linha do Portal numa origem e área do
modelo e consulta a tabela gerada pelo Lean (`repasses-pessoal.json`), em vez das exceções
escritas à mão. O resultado de 2026 ficou idêntico ao anterior (2.254 prefeituras, sobra de
R$ 1,20 bi), o que confirma que as exceções à mão já seguiam a regra; a diferença é que a próxima
exceção entra no Lean, com prova, e não no script.

Escolhas do modelo, a conferir: dinheiro voluntário para a saúde conta como do SUS; a emenda fica
fora da regra eleitoral (o § 16 a chama de transferência obrigatória); a emenda da saúde fica fora
do ADCT 116, § 7º (vai fundo a fundo).

#### 6b. O CAUC e a lista dos excluídos do parcelamento ([cauc.py](cauc.py))

**CAUC.** O Tesouro publica todo dia útil a situação de cada município em cada requisito
(Tesouro Transparente, dataset 72b5f371-0c35-4613-8076-c99c821a6410, "Relatório da situação dos
municípios no CAUC"). Cada item traz a data de validade da comprovação; "!" é pendência. Na foto
de 15/12/2026: 5.570 municípios, 1.744 sem nenhuma pendência. O CAUC não tem item para o limite
de pessoal. O Lean prova (`mesma_tabela`) que inadimplência e mínimo descumprido barram o mesmo
que o limite de pessoal, então a mesma tabela serve.

- **302 prefeituras** receberam convênio comum em 2026 (fora de saúde, educação, assistência,
  emendas, PAC e defesa civil) e hoje têm pendência de adimplência (itens 1 e 2) ou de mínimo
  (5.1, 5.2): R$ 401 mi. **Não quer dizer irregularidade**: a exigência vale na assinatura, e o
  CAUC é foto de hoje. Muitas do topo são do Amazonas e do Amapá; antes de citar qualquer uma,
  conferir a ação como foi feito com Bagé e o Pará.
- **Saúde (item 5.2):** todos os municípios aparecem regulares, com validade igual ao dia da
  consulta. Entre eles, as 69 que declararam no próprio RREO de 2025 menos de 15% (ignorando
  valores abaixo de 5%, provável erro). Os dados não dizem se o item está sem checagem ou se o
  CAUC usa outra base; perguntar ao Tesouro antes de afirmar.
- **Educação (item 5.1):** 199 prefeituras declararam no RREO de 2025 menos de 25%; o CAUC marca
  186 delas como regulares (só 31 municípios têm pendência no item). Explicações possíveis: o
  CAUC lê o SIOPE, não o RREO; recomposições permitidas; erro de digitação no RREO. A conferir.

**Excluídos do parcelamento (ADCT, art. 116, § 7º).** Não achei lista pública na Receita, na
PGFN, no Tesouro nem na Previdência. A exclusão deve aparecer no CAUC como pendência no item 1.1
(débito previdenciário com a Receita) ou 4.2 (regularidade previdenciária, o CRP): 1.419
municípios têm uma das duas hoje, mas a pendência pode ter outras causas. Caminho para a lista:
pedido de LAI à Receita/PGFN (municípios excluídos do parcelamento da EC 136/2025, com data).

### 7. As Câmaras de Vereadores ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Camara.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Camara.lean), [tabela_camara.lean](tabela_camara.lean), [camaras.py](camaras.py))

Quatro regras da Constituição, quase todas por faixa de população: o número máximo de vereadores
(art. 29, IV, 24 faixas), o salário máximo do vereador (art. 29, VI, de 20% a 75% do deputado
estadual), o total dos salários (art. 29, VII, 5% da receita) e o gasto da Câmara (art. 29-A, de
7% a 3,5%, e a folha até 70% do que ela recebe).

**O texto ao pé da letra tem três defeitos, provados no Lean:**

- art. 29-A: a cidade de **exatamente 100.000** habitantes cabe em dois incisos ("até 100.000",
  7%, e "entre 100.000 e 300.000", 6%);
- art. 29-A: a cidade de **exatamente 8.000.001** habitantes não cabe em nenhum ("entre 3.000.001
  e 8.000.000" e "acima de 8.000.001");
- art. 29, IV: a cidade de **exatamente 1.350.000** cabe em duas alíneas (35 e 37 vereadores),
  porque a alínea "o" diz "de 1.350.000" em vez de "mais de 1.350.000".

Nenhuma cidade tem hoje essas populações exatas, então não muda nada na prática; é o tipo de erro
de redação que só uma conferência sistemática acha. O art. 29, VI não tem furo: o Lean prova que
toda população cai em exatamente uma faixa. Também está provado que o teto do vereador só sobe
com a população e que o limite da Câmara só desce, e que os dois limites dos salários (cada
vereador e o total de 5%) são independentes: há cidade onde só um deles aperta.

**A conferência com a folha publicada (versão 2026-12-15, 4.315 Câmaras com vereadores pagos em
2026).** O teto usado é o mais folgado possível: 75% do deputado federal (R$ 34.774,64) como
salário do deputado estadual. Para cada vereador, a mediana do bruto mensal (tira 13º e férias);
o salário-base da Câmara é a mediana entre os vereadores.

| Grupo | Câmaras |
|---|---:|
| Salário-base acima do teto | 246 |
| Base acima, mas cabe na faixa de cima, com a população a menos de 10% da fronteira | 47 |
| Só o presidente ou a mesa acima (verba de representação; a conferir se a lei local permite) | 451 |

Os cinco casos conferidos à mão em 14/12 (Santo Antônio de Goiás, Monte Alegre de Sergipe,
Aragarças, Campos Belos e N. Sra. do Socorro) aparecem todos no primeiro grupo. Mais casos em Goiás
(80), Minas (27), Mato Grosso (24) e Pernambuco (24). Lista em
`vereadores-acima-teto-2026.csv` (gerada por `camaras.py`, fora do git).

**Antes de citar qualquer Câmara:** abrir o portal e ver se o bruto é só subsídio (há folhas que
somam atrasados, como Indianópolis/MG, uma pessoa com R$ 80.200 de mediana), se o estado paga ao
deputado menos que o máximo (aí o teto é menor e o excesso é maior) e se a população da época em
que o salário foi fixado (2024) era outra (Buíque/PE paga 40%, que vale acima de 50.000; a
estimativa usada dá 49.786).

**Conferência das 20 do topo nos portais (15/12, notas locais, fora do git):**
só 3 confirmadas acima do teto (Alto Taquari/MT, Campo Novo do Parecis/MT e Santo Antônio de
Goiás/GO, esta com excesso menor do que o estimado), 13 dentro, Poções/BA depende da população
usada e 3 sem conferência. Na maioria, o "bruto" soma salário com auxílios, verba indenizatória
ou diárias. O método precisa de duas correções antes de qualquer número sair: comparar só o
subsídio onde o portal separa as verbas, e atualizar a população de `municipios.json` (a de 2024
muda a faixa em 5 das 20). Até lá, os 246 são candidatos, não achados.

O número de vereadores pagos num mês passa do máximo do art. 29, IV em 661 Câmaras, mas isso
mistura suplente e titular no mesmo mês e, em algumas folhas, servidores marcados como vereador
(Farroupilha/RS, 36 num mês para 15 vagas). Não serve como achado sem limpar a classificação.

### 8. O imposto de renda das pessoas em 2026 ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/ImpostoRenda.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/ImpostoRenda.lean))

Textos lidos no Planalto em 15/12: a tabela mensal da Lei 11.482 (redação da Lei 15.191/2025) e a
redução e a tributação mínima da Lei 15.270/2025 (arts. 3º-A, 11-A e 16-A da Lei 9.250).

**Provado para qualquer salário:**

- **Quem ganha até R$ 5.000 por mês não paga**, desde que use pelo menos o desconto simplificado
  de R$ 607,20 (que todo mundo pode usar). A conta fecha no centavo: a tabela sobre
  R$ 4.392,80 dá exatamente os R$ 312,89 da redução. Sem nenhuma dedução, R$ 5.000 pagaria
  R$ 153,38.
- **Entre R$ 5.000 e R$ 7.350, de cada R$ 100 a mais, R$ 40,81 vão para o imposto**: os 27,5% da
  tabela e mais 13,31% porque a redução vai sumindo. Acima de R$ 7.350, são R$ 27,50. Quem ganha
  R$ 6.000 paga mais sobre o aumento do que quem ganha R$ 50.000. É efeito do desenho (a redução
  tinha que acabar em algum lugar), não erro.
- **Não há degrau**: o imposto nunca sobe mais do que o aumento (conferido real a real de R$ 0 a
  R$ 10.000). Ganhar mais nunca deixa menos no bolso.
- **Imposto mínimo de quem ganha mais de R$ 600 mil por ano:** a alíquota sobe sem salto de 0 a
  10%, mas o valor é uma parábola. Perto de R$ 1,2 milhão, cada R$ 100 a mais aumenta o mínimo em
  quase R$ 30; logo acima, em R$ 10. Para quem vive de dividendos (que até 2025 eram isentos),
  essa é a conta inteira.

**Arredondamento das constantes:** o texto diz que a redução zera em R$ 7.350, mas a fórmula dá
R$ 0,00425 ali e só zera em R$ 7.350,03. Na tabela anual, sobra R$ 0,015 em R$ 88.200, e logo
acima de R$ 60.000 a fórmula dá R$ 1,08 a mais do que a faixa de baixo. Frações de centavo, sem
efeito prático; servem para mostrar que o Lean confere cada constante.

Falta: a tabela anual completa (não lida no texto oficial ainda), o 13º, e quanto a isenção tira
do FPM e do FPE (a ponte com a camada 1).

### 9. A reforma tributária: IBS e CBS ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Reforma.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Reforma.lean))

Textos lidos na Constituição: art. 156-A (crédito amplo e cobrança "por fora"), art. 146, § 3º
(o crédito de quem compra do Simples) e ADCT arts. 125 a 131 (transição e divisão até 2077).

**Provado:**

- **Sem cascata, para qualquer cadeia.** Se todas as empresas estão no regime normal, o governo
  arrecada exatamente a alíquota vezes o preço da última venda, com qualquer número de etapas e
  quaisquer preços. Exemplo: com 28%, fornecedor a R$ 100, indústria a R$ 300 e loja a R$ 500, o
  total é R$ 140.
- **Onde a cascata volta.** Uma empresa que não cobra imposto e não toma crédito, no meio da
  cadeia, faz o governo arrecadar **mais**: o imposto que veio antes dela fica preso no preço (no
  exemplo, R$ 168 em vez de R$ 140). Uma empresa do Simples no meio dá o mesmo efeito: quem compra
  dela credita o que ela cobrou, mas ela não credita o que pagou. O § 2º do art. 146 deixa a
  empresa do Simples pagar o IBS e a CBS por fora do Simples, e aí a cascata some.
- **"Por dentro" × "por fora".** 18% de ICMS "por dentro" são 21,95% "por fora"; 28% de IBS+CBS
  "por fora" seriam 21,9% "por dentro". Comparar a alíquota nova com a do ICMS sem converter faz
  a nova parecer maior do que é.
- **A transição tem um degrau no fim.** O ICMS e o ISS caem um décimo por ano de 2029 a 2032 (de
  100% para 60%) e, em 2033, os 60% que sobravam acabam de uma vez.
- **O texto é coerente consigo mesmo.** Os multiplicadores do art. 130 (10, 5, 10/3, 10/4 e 1)
  são exatamente o inverso da parte do ICMS já trocada pelo IBS em cada ano.
- **A divisão do IBS entre estados e cidades** pela receita antiga: 80% de 2029 a 2032, 90% em
  2033, e daí cai 2 pontos por ano, chegando a 2% em 2077, quando o artigo acaba.

**Da LC 214/2025 (lida no Planalto em 15/12, arts. 49 a 52, 112 a 118 e 475):**

- **Isenção e alíquota zero não são a mesma coisa.** Nas duas, quem compra não credita
  (art. 49). Mas a empresa isenta perde os créditos das compras (art. 51) e a de alíquota zero os
  mantém (art. 52). Resultado provado: com alíquota zero na venda ao consumidor, a cadeia inteira
  arrecada zero (o produto sai mesmo sem imposto); com isenção, o imposto da etapa anterior fica
  escondido no preço.
- **Redução no meio da cadeia não muda nada no fim**: a etapa seguinte credita menos e paga a
  diferença. Só a redução na venda ao consumidor chega a ele, e chega inteira.
- **Toda exceção sobe a alíquota de todo o resto.** Para manter a arrecadação, a alíquota padrão
  tem que ser `t₀ / (1 − parte do consumo × redução)`. Com números ilustrativos: se 20% bastariam
  sem exceção, um quarto do consumo com redução de 60% leva a padrão a 23,5%; metade, a 28,6%.
- **Os 26,5% não são teto.** O art. 475, § 11 manda o governo *propor* um projeto de lei se a
  soma estimada para 2033 passar disso; não manda baixar.
- **Cashback** para famílias do CadÚnico com até meio salário mínimo por pessoa, só nas compras
  com nota no CPF: na luz, água, esgoto, gás e telefone volta toda a CBS e 20% do IBS (a família
  fica com 80% do IBS); no resto voltam 20% dos dois (a família paga 80% do imposto; com 28%,
  22,4%). União, estados e cidades podem dar mais, não menos.

Falta: a lista do que tem cada redução (os anexos da LC 214), o Imposto Seletivo e o efeito da
troca na receita de cada cidade (a ponte com a camada 1 e com a página /impostos/reforma).

### 10. O Simples Nacional ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Simples.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Simples.lean))

Texto lido no Planalto em 15/12: LC 123/2006 na redação da LC 155/2016 (em vigor desde 2018),
art. 18 (§§ 1º-A, 1º-B, 5º-J, 24), arts. 19 e 20 e os Anexos I a V. O imposto do ano é
`receita de 12 meses × alíquota nominal − parcela a deduzir`.

**Provado:**

- **Sem degrau até R$ 3,6 milhões, nos cinco anexos.** Nas fronteiras de R$ 180 mil, 360 mil,
  720 mil e 1,8 milhão, as duas faixas dão exatamente o mesmo imposto: a parcela a deduzir foi
  calculada para isso. A ideia de que "mudar de faixa faz pagar mais sobre tudo" é falsa.
- **Cada real a mais custa a alíquota nominal, não a efetiva.** No Anexo III, entre R$ 1,8 e
  3,6 milhões, cada R$ 100 a mais de receita pagam R$ 21, embora a alíquota efetiva seja menor.
- **Em R$ 3,6 milhões o imposto do Simples cai** (de R$ 83 mil a R$ 248 mil, conforme o anexo),
  porque o ICMS e o ISS saem do Simples e passam a ser pagos à parte. A parte federal sobe no
  comércio, na indústria e no Anexo III e cai nos Anexos IV e V. Se há degrau para a empresa
  depende do ICMS ou ISS que ela paga fora; não dá para dizer sem modelar isso.
- **O fator r é um degrau de verdade.** Serviços do Anexo V vão para o III se a folha (com
  pró-labore) chega a 28% da receita. Com receita de R$ 1 milhão, R$ 1.000 a mais de folha
  (de R$ 279 mil para R$ 280 mil) cortam o imposto em R$ 63.540. Daí a prática de subir o
  pró-labore para chegar aos 28%.
- **Na última faixa, o fator r se inverte.** Acima de R$ 4,32 milhões o Anexo V fica mais
  barato que o III, mas a lei manda para o III quem tem folha de 28% ou mais: ali, a empresa
  que emprega mais paga mais (R$ 12 mil a mais em R$ 4,8 milhões). Efeito pequeno e numa faixa
  estreita, mas é o contrário do que a regra pretende.

Falta: a saída do Simples em R$ 4,8 milhões (comparar com o lucro presumido, camada 11), o MEI e
o que muda no Simples com a reforma (IBS e CBS por dentro ou por fora, art. 146, § 2º).

### 11. IRPJ e CSLL: lucro presumido, lucro real e a saída do Simples ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/LucroEmpresas.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/LucroEmpresas.lean))

Textos lidos no Planalto em 15/12: Lei 9.249/1995 (arts. 3º, 15 e 20), Lei 7.689/1988 (art. 3º,
CSLL de 9%), Lei 9.715/1998 (PIS 0,65%), Lei 9.718/1998 (Cofins 3%), Lei 8.212/1991 (art. 22, I,
INSS patronal de 20%) e LC 224/2025 na redação da LC 239/2026 (presunção 20% maior acima de
R$ 5 milhões). RAT e terceiros ficam de fora, o que favorece o lucro presumido na comparação.

**Provado:**

- **Serviços: o lucro presumido empata com o real exatamente na margem de 32%.** Com lucro de
  verdade acima de 32% da receita, o presumido paga menos; abaixo, paga mais. A diferença é 34%
  do quanto o lucro passa ou fica abaixo dos 32% da receita.
- **Comércio: o empate não é em 8% nem em 12%, é em 9,06%.** O IRPJ presume 8% e a CSLL presume
  12%; a mistura dá 9,06% de margem. A regra prática "presumido compensa se a margem passa de 8%"
  está errada.
- **O aumento da LC 224/239 começa em R$ 5 milhões sem degrau**: só a receita acima disso tem a
  presunção maior. Num serviço, cada R$ 100 acima de R$ 5 milhões pagam R$ 13,06 de IRPJ + CSLL,
  contra R$ 10,88 abaixo.

**A saída do Simples em R$ 4,8 milhões** (só tributos federais, porque ICMS e ISS já estão fora
do Simples acima de R$ 3,6 milhões):

| Atividade | Simples em R$ 4,8 mi | Fora do Simples (presumido) | Empate na folha |
|---|---:|---:|---:|
| Comércio (Anexo I) | R$ 534.000 | R$ 299.040 + 20% da folha | 24,5% da receita |
| Serviço com folha ≥ 28% (Anexo III) | R$ 936.000 | R$ 673.440 + 20% da folha | 27,35% |
| Serviço com folha < 28% (Anexo V) | R$ 924.000 | R$ 673.440 + 20% da folha | 26,1% |

Ou seja: **a saída do Simples não é um degrau para quem tem folha pequena; é um alívio.** Um
comércio com folha de 10% da receita paga R$ 139 mil a menos de federais fora do Simples. A 6ª
faixa do Simples é mais cara do que o lucro presumido para quem emprega pouco. O degrau existe
para quem emprega muito: o serviço do Anexo III com folha de 28% paga pelo menos R$ 6.240 a mais
fora (mais ainda com RAT e terceiros), porque fora do Simples a folha paga 20% de INSS.

Falta: o lucro real com PIS e Cofins não cumulativos (9,25% com créditos), os juros sobre capital
próprio e a tributação dos dividendos da Lei 15.270 (camada 8), que muda a conta para o sócio.

### 12. ICMS: entre estados, DIFAL, guerra fiscal e substituição tributária ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Icms.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Icms.lean))

Textos lidos em 15/12: Resolução do Senado 22/1989 (12% entre estados; 7% do Sul e Sudeste para
Norte, Nordeste, Centro-Oeste e Espírito Santo), Lei Kandir (LC 87/1996) arts. 8º, 10 e 13, na
redação da LC 190/2022. O "por dentro" × "por fora" já está na seção 9.

**Provado:**

- **Numa venda entre estados, o consumidor paga a alíquota do seu estado**; a alíquota
  interestadual só decide a divisão. A origem fica com a alíquota interestadual sobre a venda
  entre estados; o destino, com o resto. Vender do Sudeste para o Nordeste a 7% em vez de 12% passa
  ao destino 5% da venda (R$ 50 em R$ 1.000).
- **Guerra fiscal.** Se a origem dá um crédito presumido à fábrica mas a nota segue com a alíquota
  cheia, e o destino aceita o crédito cheio, quem paga o benefício é a origem. Se o destino só
  aceita o que foi recolhido (a "glosa"), o benefício some e a empresa paga a diferença. A briga
  entre estados é sobre isso.
- **DIFAL: o texto admite duas contas.** Na compra de outro estado para uso e consumo, a LC 190
  manda calcular a base do destino com a alíquota interna dele e cobrar "a diferença entre a
  alíquota interna ... e a interestadual". Isso pode ser a diferença entre os impostos (A) ou a
  diferença entre as alíquotas aplicada à base do destino (B). Numa nota de R$ 100 com 12% e 18%,
  A dá R$ 7,32 e B dá R$ 6,44. Só a leitura A faz a compra de fora pagar o mesmo que a compra
  dentro do estado. Qual leitura os estados usam está no convênio do Confaz, não lido.
- **Substituição tributária.** A fábrica recolhe o imposto da cadeia inteira sobre um preço
  presumido (preço dela + margem). O estado arrecada sobre esse preço, não sobre o de verdade: se
  o lojista vende abaixo da margem, o estado fica com imposto sobre um valor que não existiu
  (R$ 3,60 numa venda de R$ 120 presumida em R$ 140, com 18%). A Lei Kandir (art. 10) só garante
  devolução se a venda "não se realizar"; a devolução quando o preço real é menor veio do STF
  (RE 593.849, 2016), não do texto da lei.

Falta: a alíquota de 4% dos importados (Resolução do Senado 13/2012), o convênio do DIFAL e o fim
de tudo isso com o IBS (2029–2033, seção 9).

### 13. Dividendos: a empresa e o sócio juntos ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Dividendos.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Dividendos.lean))

Texto: Lei 15.270/2025 (arts. 6º-A, 16-A e 16-B incluídos na Lei 9.250), lido em 15/12. Dividendos
de lucros até 2025 aprovados até 31/12/2025 ficam de fora.

**Provado:**

- **A soma empresa + sócio não passa de 34% do lucro** (40% e 45% para seguradoras, financeiras e
  bancos). O redutor do art. 16-B corta o imposto mínimo do sócio quando a empresa já paga muito.
  Conferido para alíquotas da empresa de 0% a 34% e lucros de R$ 700 mil a R$ 5 milhões, e
  provado em geral que a parte do mínimo vinda dos dividendos nunca passa de (34% − alíquota da
  empresa) sobre eles.
- **Quanto paga cada tipo de empresa, com R$ 2 a 3 milhões de lucro distribuído a um sócio:**
  - empresa que paga 34% (lucro real cheio): o sócio não paga nada a mais; total 34%;
  - empresa que paga 30%: o sócio paga 4% dos dividendos; total 32,8%;
  - empresa que paga 15% (presumido com margem alta, Simples): o sócio paga os 10%; total 23,5%;
  - empresa que não paga nada sobre o lucro: total 10%.
  A lei aproxima as empresas de baixo imposto do teto, mas não as leva até ele: o mínimo é de
  no máximo 10% e incide sobre o que sobra depois do imposto da empresa.
- **Degrau na retenção mensal**: um centavo acima de R$ 50 mil no mês, da mesma empresa, faz reter
  R$ 5 mil, porque os 10% incidem "sobre o total". Mas a retenção é só adiantamento: entra no
  ajuste anual e o que sobrar volta. Quem recebe 12 × R$ 50.000,01 tem R$ 60 mil retidos no ano e
  quase nada de imposto devido: o dinheiro volta, mas só na declaração do ano seguinte.
- **12 × R$ 50 mil = R$ 600 mil não paga nada**: nem retenção (não passa de R$ 50 mil) nem
  mínimo (a lei diz "superior a" R$ 600 mil).
- **A retenção é por empresa**: R$ 90 mil por mês de uma empresa retêm R$ 9 mil; R$ 45 mil de
  cada uma de duas empresas não retêm nada. O imposto do ano é o mesmo; muda só o caixa.

Falta: o cálculo do lucro contábil simplificado para quem não é do lucro real (art. 16-B, § 6º) e
o caso do sócio com salário alto (o IR do salário já desconta do mínimo).

### 14. A reforma na receita de cada cidade: a cota do imposto estadual ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/CidadesReforma.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/CidadesReforma.lean), [cidades_reforma.py](cidades_reforma.py))

Texto: CF art. 158, IV e §§ 1º e 2º, e ADCT arts. 128 e 131 (redação da EC 132/2023).

**A regra muda.** Hoje, os 25% do ICMS que vão para as cidades são divididos sobretudo pelo
valor adicionado (pelo menos 65%: onde estão a indústria, a usina, o porto, a lavoura). Com o IBS,
os 25% são divididos 80% pela população, 10% por educação, 5% por meio ambiente e 5% em partes
iguais.

**Provado:**

- **A troca é muito lenta.** O critério novo pesa 2% em 2029, 8% em 2032, 10% em 2033, 54% em
  2055, 98% em 2077 e só vale inteiro em 2078: o ICMS sai até 2033, e a retenção do ADCT 131
  divide quase todo o IBS pela receita antiga até 2077. O peso nunca cai de um ano para o outro.
- **Dentro de cada estado é soma zero**: o que uma cidade ganha, outra do mesmo estado perde.

**A conta com a DCA de 2024** (5.512 cidades com cota de ICMS informada; hipóteses: o bolo de cada
estado fica do tamanho de hoje, e os 15% de educação e meio ambiente, que dependem de lei
estadual, seguem a população):

- Quando a troca terminar, **R$ 45,9 bilhões por ano mudam de cidade** (24% do bolo das cotas);
  em 2033, R$ 4,6 bilhões.
- **53% das cidades ganham.** Por tamanho, as de mais de 200 mil habitantes ganham R$ 12 bi no
  saldo; as de até 10 mil perdem R$ 5,9 bi (a maioria delas perde: 951 de 2.477 ganham).
- **Quem mais perde** são cidades pequenas com uma grande fonte de valor adicionado: Paulínia/SP
  (refinaria, −63% da receita de hoje), Ipojuca/PE (porto de Suape, −50%), Goiana/PE (fábrica de
  carros, −56%), Cachoeira Dourada/MG (usina, −63%), São Desidério e Formosa do Rio Preto/BA
  (soja, cerca de −60%).
- **Quem mais ganha** são cidades-dormitório grandes e pobres em valor adicionado: Francisco
  Morato e Rio Grande da Serra/SP (+25% da receita), Carapicuíba/SP, Águas Lindas de Goiás/GO.
- **Capitais** em geral ganham: São Paulo +R$ 3,8 bi (+3,6% da receita), Rio +R$ 2,4 bi,
  Porto Alegre +7,6%, Curitiba +6,6%. Manaus perde (−R$ 0,5 bi, −4,9%): a Zona Franca gera
  valor adicionado.

**Cuidados:** 34 cidades com receita por morador abaixo da metade da mediana do estado (DCA
provavelmente incompleta) ficam marcadas em [cota-ibs-cidades-2024.csv](cota-ibs-cidades-2024.csv)
e fora das listas. A conta é só da cota do imposto estadual: o ISS, que vira IBS municipal
dividido pelo lugar do consumo, fica para depois (falta um dado de consumo por cidade); os 5% do
ADCT 132 para os entes que mais perdem também. Não é previsão de receita: mostra para onde a
regra empurra o dinheiro, com o resto igual.

#### 14b. O ISS vira IBS municipal ([iss_reforma.py](iss_reforma.py), [reforma-cidades-2024.csv](reforma-cidades-2024.csv))

**A regra muda.** O ISS fica com a cidade onde está quem presta o serviço. O IBS municipal vai
para o "local da operação" (LC 214, art. 11): onde o bem é entregue, onde o serviço é prestado à
pessoa (cabeleireiro, hotel, show), ou o domicílio de quem compra (serviços à distância, como
banco, software, plano de saúde). Como quem compra para revender credita o imposto, o que sobra
para cada cidade é, na soma, o imposto sobre o consumo de quem está nela. A troca segue o mesmo
peso da seção 14 (a retenção do ADCT 131 também conta o ISS).

**Não há dado de consumo por cidade**, então a conta usa dois limites: **A**, pela população
(todos consomem igual), e **B**, pela renda do trabalho declarada no IR de 2024 pela cidade onde a
pessoa mora (Tabela 13 das Grandes Números do IRPF; exagera as cidades ricas). O consumo de
verdade fica entre os dois. Bolo nacional: o ISS de 2024, R$ 139,2 bilhões.

- Quando a troca terminar, **R$ 33 a 54 bilhões por ano de ISS mudam de cidade** (24% a 39% do
  ISS); em 2033, R$ 3,3 a 5,4 bilhões.
- **4.624 cidades ganham nos dois limites; 269 perdem nos dois.** O ISS é muito concentrado.
- **Perdem mesmo no limite mais favorável:** Barueri/SP (−36% a −40% da receita: sedes de
  empresas de serviço), Osasco/SP (−20% a −25%: sedes de bancos), Paranaguá/PR (porto),
  Confins/MG (aeroporto), São João da Barra/RJ (porto do Açu), Barcarena/PA, e cidades pequenas
  com mineração ou obra grande (Itatiaiuçu/MG, Alto Horizonte e Mara Rosa/GO, Gentio do Ouro/BA).
- **Somando a cota da seção 14 e o ISS**, a cidade de São Paulo perde de R$ 15,8 a 23,7 bilhões
  por ano (−15% a −22% da receita), São Luís e Guarulhos perdem nos dois limites, e Belém,
  Maceió, Salvador e Fortaleza ganham nos dois. Rio, Belo Horizonte, Curitiba, Porto Alegre e
  Recife dependem do consumo de verdade.
- **Por tamanho**, somando cota e ISS: as cidades de 10 a 200 mil habitantes ganham nos dois
  limites; as de mais de 200 mil perdem (de R$ 1 a 26,7 bilhões); as de até 10 mil ficam entre
  +R$ 0,2 e −R$ 4,4 bilhões.

**Cuidados:** além dos da seção 14, cidades turísticas ficam com mais do que os limites dizem
(o serviço prestado à pessoa é tributado onde é prestado), cada cidade pode fixar alíquota
diferente da de referência, e a renda do IR deixa de fora quem não declara. O cálculo de quanto
vai para quem perde mais (ADCT art. 132, 5%) e o fundo de compensação ficam fora.

### 15. O Imposto Seletivo ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Seletivo.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Seletivo.lean), [notas-seletivo.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-seletivo.md))

O "imposto do pecado": a União cobra a mais sobre o que faz mal à saúde ou ao meio ambiente.
Começa em 2027, no lugar do IPI (o IPI vai a zero, menos nos produtos da Zona Franca de Manaus).

#### Textos lidos (todos no Planalto, em 15/12/2026)

- **Constituição:** art. 153, VIII e § 6º (o imposto e suas regras); art. 156-A, § 1º, IX (o IBS
  não entra na base do IS); art. 159, I, II e § 3º (repartição); art. 62, § 2º (medida provisória
  sobre imposto); ADCT art. 126 (o IPI vai a zero em 2027).
- **LC 214/2025, já com as mudanças da LC 227/2026:** Livro II, arts. 409 a 438 (o IS inteiro);
  art. 12 (base do IBS e da CBS); arts. 149 e 420 (carro de taxista e de pessoa com deficiência);
  arts. 477 a 479 (a compensação pela troca do IPI).
- **Medida Provisória 1.399, de 4/11/2026:** as alíquotas de 2027 (Anexos I a VI).
- **Decreto 12.549/2025, art. 3º, parágrafo único:** a alíquota de carro calculada pelas tabelas
  nunca fica abaixo de 0%. A MP manda usar esse artigo (art. 3º, § 2º, I).

Nenhuma notícia foi usada como fonte. Uma busca na internet só serviu para descobrir que a MP
existia; o texto foi lido no Planalto.

#### A lei diz

**Onde incide** (LC art. 409): veículos; barcos e aviões; cigarro e outros fumígenos; bebida
alcoólica; bebida açucarada; minérios; apostas ("concursos de prognósticos e fantasy sport").
Fumo e bebida alcoólica só pagam na embalagem que vai para o consumidor (§ 2º). Não incide sobre
energia elétrica e telecomunicações (CF art. 153, § 6º, I; LC art. 413, II), nem sobre o que tem
alíquota reduzida pela EC 132 (art. 413, III), nem sobre exportações (CF art. 153, § 6º, I). Mas,
"na extração, o imposto será cobrado independentemente da destinação" (§ 6º, VII).

**Uma vez só, sem crédito** (CF art. 153, § 6º, II; LC art. 410): paga o fabricante na primeira
venda, o importador ou quem extrai (art. 424). Ninguém desconta o IS que veio antes.

**Por fora, mas dentro do IBS/CBS.** O IS não entra na própria base (CF § 6º, III), nem o IBS e a
CBS entram nela (CF art. 156-A, § 1º, IX; LC art. 417, I). O contrário é diferente: o IS **entra**
na base do IBS, da CBS, do ICMS e do ISS (CF § 6º, IV; LC art. 12 não o tira da base).

**Alíquota sobre o valor e/ou por unidade** (CF § 6º, VI). No cigarro e na bebida alcoólica, as
duas somadas; a da bebida vai pelo álcool que ela contém, teor vezes volume (LC art. 422, § 1º).
Minério: no máximo 1% pela Constituição (§ 6º, VII) e 0,25% pela LC (art. 422, § 2º).

**Alíquotas de 2027** (MP 1.399): refrigerante 2,6%; cerveja 4,2%; vinho 8%; cachaça 20%; outros
destilados 24%; cigarro 66,7% sobre 15% do preço de varejo mais R$ 3,50 por vinte cigarros;
outros fumígenos 37,5%; apostas 0,5% da receita da casa (art. 7º); minério 0% até o fim de 2027
(art. 6º, III). Carro: 6,3% mais ou menos cinco ajustes (combustível, eficiência, potência,
segurança, reciclagem), nunca abaixo de 0, vezes 1,21. Em 2027 a parte por unidade da bebida é
zero (art. 6º, II). Caminhão e veículo de polícia e das Forças Armadas não pagam (art. 5º).

**Para quem é a receita** (CF art. 159): o IS se divide como o IPI. Metade vai a estados e
cidades pelo FPE e pelo FPM (inciso I), e 10% aos estados que exportam produtos industrializados,
que passam um quarto disso às suas cidades (inciso II e § 3º).

**A compensação** (LC arts. 477 a 479): de 2027 em diante, se o IPI que sobra mais o IS
entregarem a estados e cidades menos que um valor de referência, a União paga a diferença, mês a
mês. A referência de 2027 é a média do que o IPI entregou de 2022 a 2026, corrigida, mais o IPCA,
mais 2%. Depois, cresce junto com a CBS. O TCU publica o número.

#### O órgão diz

Nada lido ainda. Ficam para ler: a exposição de motivos da MP 1.399 (Ministério da Fazenda),
que explica os fatores de conversão, e os valores de referência que o TCU vai publicar a partir de
2027 (LC art. 478, § 3º).

#### Provado no Lean

- **Exportação.** Carro, bebida ou cigarro exportado não paga. Minério extraído paga mesmo se for
  exportado. Energia e telefone nunca pagam. Bebida a granel não paga.
- **Uma vez só.** Numa cadeia de qualquer tamanho, o IS é a alíquota vezes o preço da primeira
  venda. Exemplo com cerveja a 4,2%: fábrica a R$ 100, distribuidor a R$ 130, bar a R$ 200. O IS
  é R$ 4,20; se cada venda pagasse de novo, seriam R$ 18,06.
- **Imposto sobre imposto.** O IBS/CBS cobrado sobre o IS é sempre a alíquota do IBS/CBS vezes o
  IS. O preço final é o preço sem tributos × (1 + IS) × (1 + IBS/CBS). Com IBS/CBS de 28% (número
  de exemplo; a alíquota real só fica pronta em 2033), num destilado de R$ 100 sem tributos: IS de
  R$ 24, IBS/CBS de R$ 34,72, dos quais R$ 6,72 são imposto sobre o IS. O consumidor paga
  R$ 158,72, e 37% disso são tributos. No refrigerante, o imposto sobre o IS é R$ 0,73.
- **Bebida pelo álcool.** Pela regra da LC, uma cerveja de 1 litro a 5% e 125 ml de cachaça a 40%
  têm o mesmo álcool e pagariam a mesma parte por unidade. Em 2027 essa parte é zero.
- **Minério.** Com o teto da LC, de cada R$ 100 de minério no máximo R$ 0,25 vira IS; o teto da LC
  é menor que o da Constituição.
- **Cigarro.** A parte sobre o valor dá 10,005% do preço de varejo. Num maço de 20 a R$ 10 (preço
  de exemplo), o IS é R$ 4,50, ou seja, 45% do preço da prateleira, antes do IBS/CBS.
- **Carros.** Um elétrico pequeno com todos os bônus daria −2,85%; o piso deixa em 0%. Um flex de
  80 kW sem bônus paga 7,623%. Um carro a gasolina com mais de 290 kW, 23,353% (o máximo). Tanto
  faz aplicar o piso antes ou depois do fator 1,21. Na tabela de potência não há buraco, e mais
  potência nunca diminui o ajuste.
- **Degrau na potência.** De 85 kW para 85,01 kW, a alíquota sobe 0,9075 ponto sobre o preço
  inteiro. Num carro com base de R$ 100 mil, são R$ 907,50 a mais.
- **Degrau dos R$ 200 mil.** Uma pessoa com deficiência não paga IS em carro de até R$ 200 mil.
  Um centavo acima, ela paga sobre o carro inteiro, como qualquer pessoa. Com 7,623% e base de
  R$ 150 mil, são R$ 11.434,50 por um centavo. Para taxista não há teto.
- **Degrau dos pequenos produtores.** A redução vale para todas as vendas. Uma vinícola com
  50 mil litros de álcool no ano anterior paga 4,8%; com um litro a mais, 6,4% sobre tudo. Em
  R$ 1 milhão de vendas, R$ 16 mil a mais.
- **Duas regras para 250 mil litros.** O art. 6º, IV, da MP diz "não exceda" 250 mil litros, e o
  Anexo VI diz "até 250.000": com exatamente 250 mil, há redução de 10%. Já o § 1º, III, define
  pequeno produtor como quem tem volume "inferior" a 250 mil: com 250 mil, não é. O Lean prova que
  as duas regras só discordam nesse número.
- **Repartição.** Cada real de IS rende a estados e cidades o mesmo que um real de IPI. De cada
  R$ 100 de IS: R$ 25,50 vão ao FPM, R$ 21,50 ao FPE, R$ 3 aos fundos regionais e R$ 10 aos
  estados exportadores (R$ 2,50 disso às cidades deles). A União fica com R$ 40.
- **Compensação.** Somando todos os meses, o que estados e cidades recebem (o entregue mais a
  compensação) nunca fica abaixo da soma das referências. A União nunca cobra deles: o pagamento
  de cada mês é zero ou positivo. Isso vale nas duas leituras abaixo.

#### Nossa leitura (não é fato)

- **Minério exportado.** O texto diz que o IS "não incidirá sobre as exportações" e que, "na
  extração", será cobrado "independentemente da destinação". Lemos a segunda frase como exceção
  da primeira: minério paga mesmo se for exportado. O módulo segue essa leitura.
- **O mês em que o IS rende mais que a referência.** O art. 477, § 2º, I, diz que a diferença
  negativa "será deduzido do montante apurado na forma do § 1º no mês subsequente". Isso pode ser
  lido de dois jeitos:
  - **A:** o negativo vai rolando até ser coberto;
  - **B:** só o negativo do mês anterior desconta, e o resto não rola.

  As contas mudam. Por exemplo: dois meses com R$ 10 acima da referência e depois um mês com
  R$ 30 abaixo. Na leitura A, a União paga R$ 10; na B, R$ 20. O texto fala no valor "apurado nos
  termos do § 1º", que é a diferença crua de cada mês, e isso puxa para B. Não sabemos qual leitura
  o TCU e o Tesouro vão usar.
- **"Produção" ou "fornecimento".** O Anexo VI da MP mede o "volume total de produção", mas o
  art. 6º, § 1º, define o "volume total de fornecimento". O módulo usa um número só.

#### Atenção

**Situação da MP 1.399 (conferida em 15/12/2026 na página do Congresso, dados de 14/12):** ainda
na Comissão Mista, com o relator (dep. Reginaldo Lopes). A última ação é de 03/12 (pedido de
audiência pública). Não há parecer votado nem tramitação na Câmara ou no Senado. O prazo para votar
vai até 12/02/2027, e o regime de urgência começa em 19/12/2026.

- **A lei diz** (CF art. 62, § 2º): medida provisória "que implique instituição ou majoração de
  impostos" só produz efeitos no ano seguinte "se houver sido convertida em lei até o último dia"
  do ano em que foi editada. O Imposto Seletivo (art. 153, VIII) não está entre as exceções (que
  são II, IE, IPI, IOF e imposto de guerra).
- **Nossa leitura:** fixar pela primeira vez as alíquotas do IS é "instituição ou majoração", então
  as alíquotas da MP só valem em 2027 se ela virar lei até 31/12/2026. Há quem possa sustentar que
  o IS foi instituído pela LC 214 e a MP só detalha; não achamos texto oficial que decida isso.
- **Os dados mostram:** faltam 16 dias, e a sessão legislativa acaba em 22/12 (CF art. 57). Para
  virar lei a tempo, comissão, Câmara e Senado teriam de votar, e o presidente sancionar, nessa
  semana. Se não der, as contas do módulo com as alíquotas de 2027 ficam sem base legal para 2027.

- **A MP só vale em 2027 se virar lei até 31/12/2026.** A Constituição (art. 62, § 2º) diz que
  medida provisória que cria ou aumenta imposto, fora os da lista de exceções, "só produzirá
  efeitos no exercício financeiro seguinte se houver sido convertida em lei até o último dia
  daquele em que foi editada". O IS (art. 153, VIII) não está na lista de exceções. Não
  conferimos se a MP já virou lei.
- **Números de exemplo:** a alíquota de 28% do IBS/CBS, o preço do maço, as bases dos carros e os
  valores da compensação. As alíquotas do IS são as da MP.
- **Fica de fora:** o atraso de dois meses no pagamento da compensação, o IS na importação (fator
  de ajuste de 1,17 e 1,45, MP art. 8º), os outros ajustes dos carros e o IPI que continua na Zona
  Franca.

### 16. Impostos sobre o patrimônio: ITR, ITCMD e IPVA ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Patrimonio.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Patrimonio.lean))

Textos: CF arts. 153, VI e § 4º; 155, I e III e §§ 1º e 6º; 158, II e III. Lei 9.393/1996 (ITR) e
seu Anexo. Resolução do Senado 9/1992 (ITCMD até 8%). LC 227/2026, Livro II (ITCMD). Leis de
São Paulo 10.705/2000 (ITCMD) e 13.296/2008 (IPVA), no texto consolidado da Alesp.

**ITR, o imposto da terra rural (da União; metade vai para a cidade, ou tudo se ela cobrar).**
A alíquota vem de uma tabela pelo tamanho da fazenda e pela parte da terra que é usada, e vale
sobre o valor inteiro da terra nua.

- **Provado:** a tabela é coerente (mais área ou menos uso nunca baixa a alíquota), vai de 0,03%
  a 20%, e na faixa acima de 5.000 ha a terra pouco usada paga 44 vezes a bem usada.
- **Degraus:** uma fazenda de 5.000 ha com R$ 50 milhões de terra pouco usada paga R$ 4,3
  milhões; com 1 hectare a mais, paga R$ 10 milhões. Numa fazenda grande, passar de 80% para
  80,01% de uso derruba o imposto de R$ 1,5 milhão para R$ 225 mil.
- **Cuidado:** o valor da terra é declarado pelo próprio dono, e o uso também; a lei não diz que
  é baixo, mas é o dono quem informa.

**ITCMD, o imposto sobre herança e doação (dos estados).**

- **A lei diz:** a alíquota é progressiva pelo valor do quinhão (o que cada herdeiro recebe), por
  faixas, como o imposto de renda (CF art. 155, § 1º, VI; LC 227, art. 156), até 8% (Senado).
  Doações seguidas para a mesma pessoa somam (LC 227, art. 155).
- **Provado:** com faixas de até 8%, o imposto nunca passa de 8% do valor, qualquer que seja a
  tabela; fatiar uma doação não reduz o imposto quando as doações somam (vale para qualquer
  tabela); por faixas não há degrau.
- **Exemplo (tabela inventada de 2% a 8%):** uma herança de R$ 4 milhões paga R$ 268 mil com um
  herdeiro e R$ 192 mil com quatro, porque a progressividade é por herdeiro.
- **São Paulo:** a Lei 10.705, no texto da Alesp conferido em 15/12/2026, cobra 4% sobre tudo,
  sem faixas. **Nossa leitura:** isso não é progressivo como a Constituição pede desde a EC 132;
  não vimos decisão sobre isso, e pode haver lei nova que a Alesp ainda não consolidou.

**IPVA (dos estados; metade vai para a cidade onde o veículo é licenciado).**

- **A lei diz:** pode ter alíquotas diferentes por tipo, valor, uso e impacto ambiental (CF § 6º,
  II); desde a EC 132 incide também sobre barco e avião particulares, e desde a EC 137/2025 o carro
  de passeio com 20 anos ou mais não paga.
- **São Paulo:** 4% para carro, 2% para moto e ônibus, 1,5% para caminhão e **1% para carro de
  locadora**. Provado: o mesmo carro de R$ 100 mil paga R$ 4 mil de uma pessoa e R$ 1 mil de uma
  locadora; um carro de R$ 20 mil paga R$ 800 com 19 anos e nada com 20.

### 17. Royalties do petróleo e da mineração ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Royalties.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Royalties.lean))

Textos: Lei 9.478/1997, arts. 47 a 50; Lei 7.990/1989, art. 7º; Lei 12.734/2012 (arts. 49-A a
49-C e 50-A a 50-E da Lei 9.478); Lei 8.001/1990, art. 2º e Anexo (CFEM, redação da Lei
13.540/2017). Só o petróleo do mar em concessão; a partilha do pré-sal fica para depois.

- **O tribunal diz:** a nova divisão de 2012 (mais para os estados e cidades que não produzem)
  está suspensa por liminar do STF desde 2013 (ADI 4917). O julgamento começou em 2026 e, pelo
  noticiário de outubro, saiu da pauta sem data. O módulo tem as duas regras.
- **Provado:** a regra que vale hoje fecha 100%. Com royalties de 10%, de cada R$ 100 do mar os
  produtores (estado e cidades em frente ao campo e cidades com embarque) recebem R$ 61,25 pela
  regra de hoje e R$ 27 pela de 2012. Na participação especial, o estado cai de 40% para 20% e a
  cidade de 10% para 4%.
- **Os dados mostram (a conta da lei):** na regra de 2012, as partes dos royalties do mar somam
  **101% de 2017 em diante**. As cidades em frente ao campo perdem 13 pontos até 2019 (de 17% para
  4%), mas os dois fundos ganham 7 pontos cada (de 20% para 27%). A participação especial fecha
  100% em todos os anos. **Nossa leitura:** parece erro de redação; como a lei está suspensa, nunca
  foi aplicada. Se o STF a liberar, alguém terá de decidir de onde sai o 1% a mais.
- **CFEM (mineração):** de 1% (areia, brita) a 3,5% (ferro), nunca acima de 4%; 60% vai para a
  cidade da mina, 15% para o estado, 15% para cidades afetadas (ferrovia, porto). R$ 1 bilhão de
  minério de ferro dá R$ 35 milhões de CFEM, R$ 21 milhões para a cidade.

### 18. Imposto de renda sobre aplicações, ações e venda de bens ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Investimentos.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Investimentos.lean))

Textos: Lei 11.033/2004, arts. 1º a 3º; Lei 8.981/1995, art. 21 (redação da Lei 13.259/2016);
Lei 9.250/1995, arts. 22 e 23. A MP 1.303/2025, que unificava as alíquotas das aplicações,
perdeu a validade sem virar lei (o Planalto marca "vigência encerrada"): vale a tabela regressiva.

- **Aplicações:** 22,5% até 180 dias, 20% até 360, 17,5% até 720, 15% depois. Provado: esperar
  nunca aumenta a alíquota, mas um dia muda a alíquota sobre o rendimento inteiro (R$ 10 mil de
  rendimento: R$ 2.250 no dia 180, R$ 2.000 no dia 181).
- **Ações:** 15% do lucro, 20% no day trade, nada se as vendas do mês somarem até R$ 20 mil. Quem
  vende R$ 20.001 com R$ 5 mil de lucro paga R$ 750; quem divide em dois meses não paga.
- **Venda de bens (ganho de capital):** 15% a 22,5%, por faixas. Usa os mesmos teoremas gerais do
  ITCMD (seção 16): nunca passa de 22,5%, e vender o mesmo bem em partes não reduz o imposto.
- **Isenções com degrau:** o único imóvel vendido por até R$ 440 mil não paga; por R$ 440.001,
  com R$ 200 mil de ganho, paga R$ 30 mil.

### 19. Cide-combustíveis ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Cide.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Cide.lean))

Textos: CF arts. 177, § 4º, e 159, III e § 4º; Lei 10.336/2001, arts. 5º e 9º; Decreto 5.060/2004
com os Decretos 8.395/2015, 9.391/2018 e 13.134, 13.159 e 13.200 de 2026.

- **A lei diz:** a lei fixa um teto por produto (gasolina R$ 860/m³) e o governo pode baixar ou
  voltar até ele por decreto, sem esperar o ano seguinte.
- **O decreto diz:** gasolina R$ 100/m³ (R$ 0,10 por litro); diesel, querosene, gás de cozinha e
  álcool a zero desde 2018. A gasolina está a zero de 10/10 a 31/12/2026 (prorrogado duas vezes).
- **Provado:** o decreto nunca passa do teto da lei; a gasolina paga 12% do teto (R$ 5 num tanque
  de 50 litros, fora do período a zero); de cada R$ 100, R$ 29 vão aos estados, e deles R$ 7,25
  às cidades.

### 20. INSS sobre o trabalho ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Inss.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Inss.lean); detalhes em [notas-inss.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-inss.md))

Feito em sessão paralela, com Lei 8.212, EC 103, Leis 10.666 e 14.973, LC 123 e LC 238/2026, e a
portaria de 2026 (faixas e teto). 25 teoremas.

- A tabela do empregado não tem degrau: R$ 100 a mais de salário custam no máximo R$ 14 de INSS.
  O desconto para em R$ 988,09 (teto de R$ 8.475,55) e nunca passa de 11,66% do salário.
- O art. 20 da Lei 8.212 ainda traz a regra antiga (alíquota da faixa sobre o salário todo), que
  dava degrau: um centavo acima de R$ 1.621 custaria R$ 24,32.
- A empresa paga sem teto: R$ 1 de salário custa de R$ 1,205 a R$ 1,26 (sem Sistema S).
- R$ 3.000 por mês: fica R$ 2.751,40 com quem trabalha em CLT, R$ 2.670 como autônomo e
  R$ 2.918,95 como MEI (com direitos diferentes na aposentadoria).
- A volta gradual da contribuição sobre a folha (Lei 14.973) nem sempre compensa: no exemplo, a
  empresa paga mais em 2027 no regime misto do que pagando só sobre a folha.

### 21. PIS/Cofins e IPI ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/PisCofins.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/PisCofins.lean), [https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Ipi.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Ipi.lean); detalhes em [notas-piscofins-ipi.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-piscofins-ipi.md))

Feito em sessão paralela, com Leis 9.715, 9.718, 10.637, 10.833, 10.147, 4.502, o RIPI e a
LC 214. 41 teoremas.

- O presumido (3,65% de tudo) e o real (9,25% com desconto do que comprou) empatam quando a
  empresa acrescenta 39,5% do que vende: loja de revenda pesa menos no real, escritório no
  presumido. O limite de R$ 78 milhões para o presumido fecha exato.
- O desconto pode ser maior do que o imposto pago antes (compra de quem pagou 3,65% desconta
  9,25%); na Zona Franca, o governo devolve mais do que recebe naquela venda.
- Remédios (monofásico): só a fábrica paga 12%; arrecada menos que a regra comum se a farmácia
  vende mais de 29,7% acima do preço de fábrica.
- IPI numa cadeia de indústrias: fica a alíquota do último produto sobre o preço dele.
- **Nossa leitura:** em 2027 só sobra IPI em produto que a Zona Franca também faz (com alíquota
  de 6,5% ou mais), pago pela fábrica de fora: uma cerca que protege a Zona Franca.

### 22. Imposto de importação e IOF ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Importacao.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Importacao.lean), [https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Iof.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Iof.lean); detalhes em [notas-importacao-iof.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-importacao-iof.md))

Feito em sessão paralela, com o Regulamento Aduaneiro, a Lei 10.865, a Lei 15.502/2026, a
portaria das remessas e o Decreto 6.306 do IOF. 37 teoremas.

- Compras pela internet: desde 12/05/2026 (Lei 15.502), zero de imposto de importação até
  US$ 50 no Remessa Conforme; acima, 60% menos US$ 30, sem degrau. Fora do programa, 60% sobre
  tudo. US$ 100 no programa viram US$ 156,63 com ICMS de 17%.
- Importação comum (alíquotas de exemplo): R$ 100 viram R$ 175,30, porque um imposto incide
  sobre o outro; o ICMS "por dentro" de 18% pesa 21,95%.
- IOF do empréstimo nunca passa de 3,373% e para de subir depois de um ano (R$ 337,30 em
  R$ 10 mil). No Simples, um centavo acima de R$ 30 mil custa R$ 597,87 de IOF.
- Gasto no exterior: 3,5% em qualquer meio de pagamento.
- O governo muda os dois por decreto ou portaria, valendo no mesmo dia.

### 23. A declaração anual do imposto de renda ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/DeclaracaoAnual.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/DeclaracaoAnual.lean))

Textos: Lei 11.482/2007, art. 1º, parágrafo único (tabela anual = soma das mensais); Lei 9.250/1995,
arts. 8º, 10, 11-A e 12 (redação da Lei 15.270/2025: simplificado até R$ 17.640 e a redução anual
a partir do ano-calendário 2026); Lei 9.532/1997, art. 11 (PGBL até 12%). Ano-calendário 2026,
declarado em 2027.

- **Provado: até R$ 60 mil por ano, ninguém paga**, desde que escolha o simplificado (qualquer
  valor de R$ 0 a R$ 60 mil). Na completa não há essa garantia: R$ 60 mil com só R$ 6 mil de INSS
  pagam R$ 1.349,97.
- O teto do simplificado (R$ 17.640) é exatamente 20% de R$ 88.200, o ponto em que a redução de
  2026 acaba.
- Saúde não tem limite; escola tem (R$ 3.561,50 por pessoa); PGBL só até 12% da renda. A mesma
  despesa vale mais para quem ganha mais: R$ 10 mil de hospital reduzem R$ 2.750 em quem ganha
  R$ 200 mil e nada em quem ganha R$ 30 mil.
- Renda irregular: quem ganha R$ 10 mil por mês em seis meses e nada no resto tem R$ 1.674,29
  descontados por mês, mas no ano (R$ 60 mil) não deve nada e recebe tudo de volta.
- **Os dados mostram (a conta da lei):** a tabela mensal tem constantes arredondadas, e em três
  emendas de faixa a faixa de cima começa uma fração de centavo abaixo. Na anual, R$ 0,01 a mais
  de base em R$ 55.976,16 baixa o imposto em R$ 0,07. Provado que a queda nunca passa de R$ 0,072:
  sem efeito prático, mas a tabela não é exatamente crescente.

### 24. ISS, IPTU, ITBI e taxas das prefeituras ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Municipais.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Municipais.lean); detalhes em [notas-municipais.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-municipais.md))

Feito em sessão paralela, com a CF, a LC 116/2003, o DL 406/1968, o ADCT 88, o Estatuto da Cidade,
a LC 227/2026 (ITBI) e a lei do IPTU de São Paulo (Lei 15.889/2013). 37 teoremas.

- **ISS:** o mínimo de 2% conta pela carga (2% sobre 60% do preço fura o mínimo); se a cidade
  fura, o ISS vai para a cidade do cliente. Na transição da reforma, 2% viram 1,8% em 2029 até
  1,2% em 2032. O ISS fixo de sociedade de profissionais pode dar 0,5% do faturamento.
- **O Planalto ainda mostra a regra que o STF derrubou** (plano de saúde, cartão, leasing pagando
  na cidade do cliente): por ela, o plano paga na cidade do cliente; pelo STF, na da sede.
- **IPTU de São Paulo, conferido:** por faixas não tem degrau (com alíquota única, R$ 1 a mais em
  R$ 150 mil custaria R$ 300). Casa de R$ 500 mil paga R$ 4.600 (0,92%), de R$ 2 milhões,
  R$ 25.500, antes de isenção, desconto e trava. O progressivo no tempo leva um terreno vazio a
  pagar 44% do valor em cinco anos.
- **ITBI:** pela tese do STF de 2021, só paga no registro; pela letra da lei, cada cessão pagaria.
  A base é o valor da venda (STJ), mas a LC 227 abre espaço para a estimativa da prefeitura;
  as duas leituras estão nas notas.
- **Taxas:** iluminação só por COSIP; câmeras de praça pela COSIP só depois da EC 132; taxa de
  lixo pela área construída é válida.

### 25. O pré-sal (partilha) e o Sistema S com o salário-educação ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Royalties.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Royalties.lean), [https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/SistemaS.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/SistemaS.lean))

**Pré-sal.** Lei 12.351/2010, arts. 42, 42-B e 44 (redação da Lei 12.734/2012). Na partilha, os
royalties são de 15% (contra 10% na concessão) e não há participação especial; a União fica ainda
com o óleo excedente do contrato, que não é dividido. A divisão nova (art. 42-B) também está
suspensa pela ADI 4917. **O órgão diz** (ANP, pela imprensa especializada): paga como na concessão,
5 pontos pela regra dos primeiros 5% e 10 pela do excedente.

- De cada R$ 100 de royalties da partilha, os estados e cidades produtores recebem R$ 58,33 hoje
  e R$ 29 pela lei suspensa; os fundos de todo o país, R$ 8,33 hoje e R$ 49 pela lei.
- Por R$ 100 produzidos, a partilha dá R$ 8,75 aos produtores. Uma concessão dá mais a eles
  quando a participação especial passa de R$ 5,25 (provado em geral).

**Sistema S, Incra e salário-educação.** Lidos os decretos-leis do Sesi, Senai, Sesc e Senac, as
Leis 8.029 (Sebrae), 8.036 (art. 30), 9.424 e 9.766 (salário-educação), o DL 1.146 (Incra), a Lei
6.950 e o DL 2.318 (teto). Senar e Sescoop anotados; Sest/Senat ficou de fora (a página não abriu).

- **Indústria e comércio pagam 5,8% da folha a terceiros**: R$ 174 num salário de R$ 3.000,
  metade para a educação pública. Empresa do Simples não paga.
- A lei de 1946 dizia 2% para Sesi e Sesc; a Lei 8.036/1990, a do FGTS, baixou para 1,5%.
- **Os 5,8% da Receita só fecham se o adicional do Sebrae (0,3%) for contado duas vezes**, uma em
  cada alíquota (Sesi e Senai). A lei diz "adicional às alíquotas" e não esclarece.
- A MP 907/2019 tirou 15,75% do adicional do Sebrae para a Embratur, mas a lei de conversão
  (14.002/2020) não repetiu, e o Planalto mostra esse trecho riscado: vale a divisão de 2004 (Sebrae
  85,75%, Apex 12,25%, ABDI 2%). (Corrigido em 16/12: antes dizíamos que o Planalto não riscava.)
- O teto de 20 salários mínimos da Lei 6.950: o STJ decidiu em 2024 que não vale para o Sistema S.
  O Lean mostra quanto ele mudaria, para qualquer salário.
- Salário-educação: de cada R$ 100, R$ 1 de taxa, R$ 39,60 ao FNDE e R$ 59,40 a estados e cidades.
  A lei divide a parte dos estados pelo que cada um arrecadou; o STF (ADPF 188, 2022) mandou dividir
  pelos alunos. Provado: o estado ganha com a decisão exatamente quando tem mais parte dos alunos
  que da arrecadação.

### 26. Sest/Senat e os tributos federais pequenos ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/SistemaS.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/SistemaS.lean), [https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/TaxasFederais.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/TaxasFederais.lean))

**Sest e Senat** (Lei 8.706/1993 e Decreto 1.007/1993). As empresas de transporte pagam o mesmo que
pagariam a Sesi e Senai (1,5% e 1%), mas o dinheiro vai para o Sest e o Senat; o caminhoneiro
autônomo paga 2,5% do salário de contribuição. **A lei manda 10% da receita para a CNT**, a
confederação das empresas de transporte, como "taxa de administração". Um decreto, não a lei,
estendeu a regra a locadoras de veículos e distribuidoras de petróleo.

**Tributos federais pequenos**, os maiores dos "outros federais" (valores de 2025):

- **Cide sobre remessas ao exterior (R$ 18 bi):** 10% do que se paga ao exterior por royalties,
  marcas, assistência técnica e serviços. Licença de software não paga, a menos que venha a
  tecnologia junto. Vai para o fundo de ciência e tecnologia (FNDCT).
- **Adicional ao frete da Marinha Mercante (R$ 3,3 bi):** 8% do frete por mar; 40% para levar
  combustível por rio no Norte e no Nordeste, cinco vezes a carga seca no mesmo rio. **Quem paga é
  o dono da carga, mas na cabotagem com navio brasileiro os 8% vão inteiros para a conta da
  própria empresa de navegação**, para usar com navios.
- **Fust e Funttel:** 1,5% juntos da receita das teles, fora ICMS, PIS e Cofins, cerca de 1,1% de
  uma conta de telefone ou internet.
- **Taxa ambiental do Ibama (TCFA):** valor fixo por porte. **Degrau:** uma fábrica de alto
  potencial poluidor que fatura R$ 12 milhões paga R$ 1.800 por ano; com R$ 0,01 a mais, R$ 9.000.
  Faturar R$ 13 milhões ou R$ 13 bilhões dá a mesma taxa.
- **Taxa do Siscomex:** a lei diz R$ 30 por importação e R$ 10 por item; uma portaria de 2011 subiu
  para R$ 185 e R$ 29,50, e o STF derrubou o aumento por portaria (Tema 1.085). Os valores de hoje
  (portaria de 2021) não conferi.
- **Condecine:** 11% sobre o que se paga ao exterior por filmes e séries, além de valores fixos por
  obra.
- **Apostas (bets):** a MP 1.394, de 25/09/2026, proibiu as bets e revogou a tributação delas; a MP
  ainda não foi votada.

Ficaram de fora: taxas de fiscalização da Anatel, CVM e outras (R$ 6,3 bi somadas) e as loterias.

### 27. Taxas de fiscalização e loterias ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Fiscalizacao.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Fiscalizacao.lean), [https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Loterias.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Loterias.lean))

**Taxas de fiscalização** (R$ 6,3 bi em 2025). Lidas as leis da CVM (7.940/1989, com a Lei
14.317/2022), Aneel (9.427, art. 12), ANS (9.961, art. 20), Cade (12.529, art. 23) e Anatel
(5.070), Anvisa (9.782), Susep (12.249), Inmetro (9.933) e Polícia Federal/armas (10.826).
Passaporte e consulados: Lei 13.445/2017 (Lei de Migração), art. 113 e Anexo. Ficou de fora a ANP
(não achamos taxa própria).

- **CVM, degrau:** uma companhia aberta com patrimônio de R$ 80 bilhões paga R$ 84.866,81 por ano;
  com R$ 0,01 a mais, R$ 559.814,88.
- **CVM, fundos:** a taxa é fixa por faixa, então pesa mais no pequeno. Um fundo de R$ 5 milhões
  paga 0,063% do patrimônio; um de R$ 10 bilhões, 0,00057%, mais de 100 vezes menos por real.
- **ANS:** R$ 2 por usuário do plano por ano, com descontos, e quem tem mais de 60 anos não conta.
- **Cade:** R$ 85 mil por fusão notificada, seja de R$ 100 milhões ou de R$ 100 bilhões.
- **Anatel:** R$ 26,83 quando um celular é habilitado e R$ 8,85 por ano depois. O Portal registra
  só R$ 0,1 bi dessas taxas em 2025; não investigamos onde está o resto.
- **Aneel:** 0,4% do "benefício econômico" da concessão.
- **Anvisa, degrau:** registrar um remédio novo custa R$ 32.000 a quem fatura R$ 6 milhões e
  R$ 56.000 a quem fatura R$ 0,01 a mais (o desconto cai de 60% para 30%). Remédio novo paga 13
  vezes o genérico.
- **Susep, degrau:** a seguradora de danos com margem de R$ 82,7 milhões paga o dobro com R$ 0,01
  a mais (R$ 259,9 mil a mais por ano). Na mesma faixa, uma seguradora "de todos os ramos" paga mais
  do que uma de pessoas e outra de danos somadas.
- **Inmetro:** R$ 132,50 por bomba de combustível a cada verificação.
- **Armas:** registro R$ 60; porte R$ 1.000.
- **Passaporte:** no consulado, a lei fixa 80 "reais-ouro" (o Itamaraty diz quanto vale em cada
  moeda), 160 sem o passaporte anterior. No Brasil, **a Polícia Federal cobra R$ 257,25 (R$ 514,50
  em caso de perda) por uma portaria do Ministério da Justiça; não achamos a lei que fixa esse
  valor** (taxa é tributo e, pela Constituição, depende de lei). Nas duas pontas, perder custa o
  dobro.
- **Consulados:** registro de nascimento e de óbito gratuitos; reconhecimento de assinatura 20
  reais-ouro; visto de visita 80, e 160 para americanos, por reciprocidade.

**Loterias** (Lei 13.756/2018, arts. 15 a 20; R$ 3,1 bi à seguridade e R$ 4,8 bi a outros fundos
em 2025).

- **A MP 1.407, de 10/12/2026, mudou a Mega-Sena:** tirou R$ 2,11 dos prêmios de cada R$ 100
  apostados e deu R$ 1,28 ao esporte e R$ 0,83 à Embratur. Vale desde a publicação.
- De cada R$ 100 na Mega-Sena, voltam R$ 41,68 em prêmios (o imposto de renda sai daí), a Caixa
  fica com R$ 19,13 e R$ 39,19 vão para seguridade, segurança, presídios, cultura e esporte.
- Na raspadinha (Lotex) voltam R$ 65; na Loteria Federal, R$ 60.
- As bets estão proibidas desde a MP 1.394 (25/09/2026), ainda não votada.

### 28. Os anexos da LC 214: o que paga menos IBS e CBS ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/AnexosLc214.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/AnexosLc214.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-anexos-lc214.md))

A reforma tem uma alíquota só, mas a LC 214 lista o que paga menos: zero, 60% a menos ou 30% a
menos. Lemos os Anexos I a XVII inteiros no Planalto (15/12/2026, já com a LC 227) e contamos os
itens de cada um. O arquivo modela uma amostra de uns 100 produtos e serviços e as regras de quem
compra, do *in natura*, da cultura brasileira e da soberania. Usa 28% como alíquota de exemplo; 34
teoremas, sem `sorry`.

**A lei diz:**
- **Zero:** cesta básica (26 itens), hortaliças e frutas (6), 17 dispositivos médicos, 6 de
  acessibilidade, absorventes, soros e vacinas.
- **60% a menos:** os outros anexos, o agro *in natura* e os remédios em geral.
- **Quem compra:** governo e hospitais filantrópicos do SUS têm zero nos dispositivos, na nutrição
  de hospital e nos remédios.
- **Remédios:** a LC 227 revogou o Anexo XIV. A lista nova sai por ato do governo a cada 120 dias e
  ainda não a encontramos (a CMED a entregou ao Ministério da Saúde em novembro, segundo o JOTA).

**Provado:**
- R$ 10 de pão francês pagam R$ 0; de pão de forma, R$ 1,12.
- O mesmo marcapasso de R$ 20 mil paga R$ 2.240 no hospital particular e R$ 0 no público.
- O mesmo código separa a válvula para hidrocefalia (60%) do implante coclear (zero).
- O termômetro comum é zero (Anexo XII) e o falante para cegos tem 60% a menos (Anexo V), dentro do
  mesmo código; a lei não diz qual anexo vence.
- Vacina de R$ 100: de gente R$ 0, de boi R$ 11,20, de gato R$ 28.
- Show de banda brasileira paga R$ 22,40 e de estrangeira, R$ 56; o mesmo firewall tem 60% a menos
  vendido ao Exército e paga tudo vendido a um banco.
- O piso do IBS dos entes (Anexo XVI) bate com a tabela e cobre a parte retida em todos os anos.

**Erros de digitação na lei:** a "água para injeção" do Anexo VI tem o código do tomate em conserva
(2002.10.00), e o item 26 do Anexo I escreve "2106.9090".

**Nossa leitura:** sair do anexo não é pagar tudo. O salmão inteiro e a lagosta congelada caem nos
60% do *in natura* (art. 137); o filé e o bacalhau salgado pagam tudo. O regulamento (Decreto
12.955, Resolução CGIBS 6/2026) não foi lido.

### 29. Previdência dos servidores: a contribuição ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Rpps.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Rpps.lean))

Lidos em 15/12/2026: Constituição (art. 40, § 18; art. 149, §§ 1º a 1º-C), EC 103/2019 (arts. 9º e
11), Lei 10.887/2004 (arts. 4º e 8º), Lei 9.717/1998 (art. 2º) e Portaria Interministerial MPS/MF
13/2026 (Anexo III, as faixas de 2026). É a regra da União; estados e cidades têm leis próprias, e o
módulo só tem o piso que a EC 103 põe para eles. 14 teoremas, sem `sorry`.

**A lei diz:**
- Oito faixas, de 7,5% a 22%. As quatro primeiras são as do INSS; depois 14,5% (até R$ 14.514,30),
  16,5% (até R$ 29.028,57), 19% (até R$ 56.605,73) e 22%.
- Quem entrou depois de 2013, ou optou pelo fundo complementar, só contribui até o teto do INSS.
- Aposentado e pensionista da União pagam só sobre o que passa do teto do INSS. Com déficit, o ente
  pode cobrar a partir do salário mínimo.
- A União paga o dobro do servidor. Estados e cidades pagam entre uma e duas vezes; com déficit, não
  podem cobrar do servidor menos que a União.

**Provado:**
- Até R$ 8.475,55, servidor e empregado de empresa pagam igual, centavo por centavo; o servidor novo
  paga sempre o mesmo que um empregado.
- Sem degrau: R$ 100 a mais de salário custam no máximo R$ 22.
- A faixa de 22% começa acima do teto do serviço público (R$ 46.366,19). No teto, o servidor paga
  R$ 7.552,71, 16,3% do salário; ninguém chega a pagar 22% do salário.
- Com R$ 10 mil, o ativo antigo paga R$ 1.209,14 e o aposentado R$ 221,05.
- O governo põe R$ 2 de cada R$ 3 que entram pelo servidor ativo.

**Nossa leitura:** a emenda manda considerar "a totalidade do valor do benefício" para definir a
alíquota do aposentado. Lemos como tabela faixa por faixa. A outra leitura (a alíquota cheia da
faixa sobre todo o excedente) cobraria mais e teria degrau: R$ 0,01 a mais de aposentadoria em
R$ 14.514,30 custaria R$ 120,78. Não conferimos qual o governo usa na folha.

**Falta:** as leis dos 26 estados, do DF e das cidades com regime próprio; a contribuição
extraordinária (nenhuma lei achada); quanto cada ente arrecada.

### 30. Regimes específicos: combustíveis, planos de saúde e loterias ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesCombustiveisSaude.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesCombustiveisSaude.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-regimes-combustiveis-saude.md))

Lidos em 15/12/2026: LC 214/2025 compilada (com as LC 227 e 235/2026), arts. 172 a 180
(combustíveis), 234 a 243 (planos de saúde), 244 a 250 (loterias e apostas) e 300 a 307, e os
artigos para onde eles mandam (47, 57, 127, 130, 343 a 348, 473 e 501). O texto riscado no Planalto
foi conferido e ficou de fora. Do Executivo, as Portarias MF 3.074 e 3.543/2026, com a CBS por litro,
lidas em cópia de terceiros, não no DOU. 29 teoremas, sem `sorry`.

**A lei diz:**
- Combustível paga uma vez só, na refinaria ou no importador, em reais por litro, igual no país
  todo. Distribuidora e posto não pagam nem creditam; a empresa do regime regular que usa o
  combustível credita tudo.
- O IBS entra com 10%, 20%, 30% e 40% da carga do ICMS de 2029 a 2032, enquanto o ICMS cai na
  mesma medida. Biocombustível paga entre 40% e 90% do fóssil.
- Plano de saúde paga sobre mensalidade menos assistência paga, com 60% a menos de alíquota; plano
  de cachorro, 30% a menos. A empresa só credita o plano dos empregados se ele vier de convenção
  coletiva, e só a parte da operadora.
- Loteria paga a alíquota cheia sobre o que sobra depois dos prêmios pagos e dos fundos.

**Provado:**
- O posto mais caro paga o mesmo imposto por litro; a margem da distribuidora e do posto não paga.
- Na gasolina C, só a mistura real de etanol conta. Com 30% de etanol: R$ 0,65 de CBS por litro em
  março de 2027, R$ 32,56 num tanque de 50 litros.
- ICMS mais IBS fecham 100% em todos os anos da transição.
- Com 28%: plano de saúde 11,2%, plano de cachorro 19,6%, loteria 28%. Num plano de R$ 100, o
  hospital paga R$ 8,06 e a operadora R$ 2,23; a empresa que paga R$ 1.000 de planos credita R$ 17,92.
- Na Mega-Sena a base é a parte da Caixa, R$ 19,13 de cada R$ 100.

**Nossa leitura:** por litro, a tabela de março deixa o etanol em 25% da gasolina e o biodiesel em
39,2% do diesel, abaixo do piso de 40%; só cumpre se a comparação for por energia (a lei manda
considerar a equivalência energética, art. 175, § 2º). A divisão da Mega-Sena fecha em R$ 100 sem
linha para os R$ 5,36 de imposto. O prêmio acumulado é tributado antes e descontado depois, sem
correção. As bets estão na lei, mas a MP 1.394 as proibiu.

**Falta:** ler no DOU as portarias e a metodologia (Portaria Conjunta 14/2026); gás natural,
biometano e GNV; a mistura obrigatória de etanol; sinistralidade real (ANS); quem absorve o
imposto das loterias da Caixa.

### 31. Regimes específicos: serviços financeiros ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesFinanceiros.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesFinanceiros.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-regimes-financeiros.md))

Lidos em 15/12/2026, no compilado do Planalto com a LC 227/2026 (o texto riscado foi conferido e
ficou de fora): LC 214, arts. 181 a 233 e 300 a 307; EC 132, arts. 10 e 22; ADCT, arts. 88 e 128 a
130. Para comparar com hoje: Lei 10.684, art. 18, e Lei 9.718, art. 3º, § 6º. 43 teoremas, sem
`sorry`.

**A lei diz:**
- Bancos, seguradoras, maquininhas, fundos e corretoras pagam sobre a margem, não sobre o preço:
  juros menos captação e calote, prêmios menos sinistros. A alíquota é a mesma no país inteiro.
- IBS + CBS: 10,85% em 2027 e 2028, depois 11%, 11,15%, 11,30% e 11,50%, e 12,5% de 2033 em diante.
  Se o serviço paga ISS, a soma cai 2 pontos (2027–28) até 1,2 (2032). O FGTS vai de 1% a 3%.
- Tarifas de conta, saque e transferência e a anuidade do cartão pagam a alíquota padrão.
- A empresa do regime regular credita os juros acima da Selic, a taxa da maquininha, o prêmio do
  seguro e o leasing. Não credita previdência, fundos, carteira administrada, pontos e empréstimo em
  moeda estrangeira.
- Base negativa passa para os meses seguintes por até 5 anos, sem correção.

**Provado:**
- A redução por causa do ISS é a de um ISS de 2%: onde a cidade cobra 5%, a carga de 2027 (13,85%)
  passa a de 2033.
- No empréstimo à empresa, depois do crédito, sobra a alíquota sobre (Selic − captação − calote).
  Pode ser negativa se o banco capta caro.
- R$ 10 mil por um ano, em 2033: a família paga R$ 312,50 de IBS/CBS mais R$ 337,30 de IOF; a
  empresa, zero de IBS/CBS.
- Seguros, para qualquer carteira: o governo fica com a alíquota sobre (prêmio − sinistro) só das
  famílias.
- No cartão não há cascata. Antecipar vendas do cartão é neutro para o lojista regular; o factoring
  não é.
- Leasing: para a família, paga o mesmo que comprar financiado; para a empresa, sai sem imposto.
- Com o prazo de 5 anos, um calote de R$ 1 milhão seguido de R$ 10 mil de base por mês perde R$ 400
  mil de dedução.

**Nossa leitura:**
- Na prática é um imposto sobre o spread e a margem pagos pelas famílias.
- A Constituição só garante a carga antiga até 2031; a maior alta (1,2 ponto) vem em 2032–2033.
- A proteção veicular (art. 182, XVII) entrou na lista de serviços financeiros sem regra de base.
- Os prazos dos arts. 193 e 219 (sem limite) e do art. 301 (5 anos) não combinam.

**Falta:** a conta por trás de 10,85% e 12,5% (o método antigo foi revogado); o regulamento (fator
da importação, prazos e retenção dos arranjos); a alíquota de referência da CBS de 2027; quais
serviços financeiros pagam ISS hoje; o PIS dos bancos.

### 32. Regimes específicos: imóveis ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesImoveis.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesImoveis.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-regimes-imoveis.md))

Lidos em 15/12/2026 na LC 214/2025 compilada (com a LC 227/2026; texto riscado conferido): arts.
251 a 270 (bens imóveis), 300 a 307 (disposições comuns) e 485 a 490 (transição), mais as remissões
(arts. 4º, 12, 57, 200, 273 a 283). Os valores em reais da lei são corrigidos pelo IPCA e entram
como parâmetros; a alíquota de 28% é ilustrativa. 37 teoremas, sem `sorry`.

**A lei diz:**
- Pessoa física só paga se, no ano anterior, alugou mais de 3 imóveis e recebeu mais de
  R$ 240 mil, ou vendeu mais de 3 imóveis que tinha há menos de 5 anos (herança conta desde a
  compra pelo antigo dono).
- Aluguel: 30% da alíquota, menos R$ 600 por mês por imóvel residencial. Temporada (até 90 dias):
  regra da hotelaria, 60% da alíquota, sem redutor.
- Venda: 50% da alíquota sobre o preço menos o custo corrigido (com ITBI) e, no residencial novo,
  menos R$ 100 mil (lote, R$ 30 mil).
- Transição: fixos de 2,08% (RET), 0,53% (social) e 3,65% (loteamento e aluguel antigo).

**Provado:**
- Degrau de R$ 1: dez apartamentos de R$ 2.000 dão R$ 240.000 e ficam de fora; R$ 240.001 custam
  R$ 14.112 no ano seguinte. Com até 3 imóveis, nunca.
- Aluguel residencial paga no máximo 8,4% (R$ 2.000 pagam 5,88%); temporada paga pelo menos o
  dobro do contrato comum.
- Imóvel novo nunca paga mais de 14% do preço; casa de R$ 200 mil paga 4,2% e a construtora recebe
  dinheiro de volta. Encomendar a obra paga mais que comprar pronto (sem redutor social).
- O fator de dedução do art. 488 é a parte do ICMS que ainda existe em cada ano.

**Nossa leitura:** o § 2º, II, do art. 251 (aluguel acima de R$ 288 mil no próprio ano) não repete
"mais de 3 imóveis"; pela letra, 3 salas caras entram. Venda com prejuízo: base zero e a sobra se
perde. O limite é por pessoa: um casal com tudo meio a meio aluga até R$ 480 mil sem pagar. O
art. 252, § 7º, aponta para um parágrafo que a LC 227 revogou.

**Falta:** o regulamento (Decreto 12.955/2026), os valores corrigidos pelo IPCA, as alíquotas de
2027 a 2032, corretagem, leilão e fundos imobiliários.

### 33. Regimes específicos: cooperativas, bares, hotéis, turismo, transporte, SAF e missões ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesServicos.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/RegimesServicos.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/notas-regimes-servicos.md))

Lidos em 15/12/2026: LC 214/2025 com a LC 227/2026, arts. 271 a 307 (e, para comparar, 49 a 55,
157, 253, 260, 261, 542 e 544; texto riscado conferido); Decreto 12.955/2026, o regulamento da CBS
(arts. 391 a 431); Lei 14.193/2021, arts. 31 e 32 (o regime antigo da SAF). Os exemplos usam 26,5%
como alíquota ilustrativa (os outros módulos usam 28%). 37 teoremas, sem `sorry`.

**A lei diz:**
- Cooperativa: alíquota zero entre associado e cooperativa, e o associado passa seus créditos a ela.
- Bares e restaurantes, hotéis, parques, ônibus intermunicipal, avião regional e agências: 40% de
  redução. Trem e barca urbanos: 100%, sem crédito. Bebida alcoólica e produto comprado pronto: cheia.
- Restaurante: gorjeta de até 15% e a parte do aplicativo saem da base. Quem compra refeição ou
  diária não credita; quem compra passagem e serviço de agência, sim.
- Agência: paga sobre o que cobra menos o que repassa a hotel e companhia aérea.
- SAF: 6% de toda a receita (4% federais, 1% CBS, 1% IBS); só credita compra de atleta.

**Provado:**
- Conta de R$ 100 de comida: R$ 15,90 de imposto, contra R$ 26,50 na regra geral.
- A cooperativa não reduz o imposto da cadeia: muda quem recolhe.
- Aluguel: o mesmo apartamento de R$ 3.000 paga R$ 477 por mês em 90 dias e R$ 190,80 em 91.
- Trem urbano: "redução de 100%" sem crédito deixa o imposto das compras na tarifa.
- Agência e hotel juntos pagam o mesmo que o cliente pagaria direto ao hotel.
- SAF: em 2032 paga 6,2%, mais que os 6% de 2033. A escada de 2029 a 2032 é a do IBS antigo de 3%,
  que a LC 227 trocou por 1% sem mexer no art. 294. De cada R$ 100 que ela recebe, R$ 0,94 vão às
  cidades.

**Nossa leitura:** "desde que" a gorjeta não passe de 15% faz a gorjeta inteira entrar na base se
passar: R$ 0,01 a mais de gorjeta numa conta de R$ 100 custa R$ 2,39. O § 7º do art. 293, ao pé da
letra, não deixaria nada para CBS e IBS; o decreto corrige. Vendendo ao torcedor a SAF paga muito
menos que uma empresa comum; vendendo a TV e patrocinador, o imposto fica preso no caminho.

**Falta:** o regulamento do IBS (Resolução CGIBS 6/2026); o ato das rotas de aviação regional; para
qual estado e cidade vai o IBS da SAF; o ano de 2026, quando o regime novo e o antigo da SAF convivem.

### 34. Minas Gerais ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MG.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MG.lean); detalhes em [estados/MG.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/MG.md))

Lidos em 15/12/2026 no site da ALMG: Lei 6.763/1975 (ICMS), Lei 14.937/2003 (IPVA), Lei
14.941/2003 (ITCD), LC 64/2002 (previdência) e Lei 25.282/2025 (Propag); no Planalto, LC 159
(RRF), LC 212 (Propag), LC 194, LRF e LC 227; dados do RGF e do RREO de 2025 no Siconfi. 32
teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 18%. O texto ainda traz 30% na luz de casa, 25% no telefone e 31% na gasolina.
  Mais 2 pontos para o fundo da miséria em bebida, cigarro de caixinha, arma, refrigerante, perfume
  e celular, até 31/12/2026.
- IPVA de 4% no carro e 1% no avião e no carro de locadora; carro elétrico novo feito em Minas de
  até R$ 208.436,40 não paga.
- Herança e doação: 5% sobre tudo.
- Servidor: 11% a 16%, faixa por faixa; aposentado paga acima de 3 salários mínimos; o estado põe o
  dobro.
- Minas estava no Regime de Recuperação Fiscal e pediu em 2025 para ir ao Propag (juro zero, com
  20% da dívida abatidos e 2% do saldo por ano em contrapartidas).

**Provado:**
- Cinco alíquotas de serviços essenciais no texto da lei passam dos 18% que a LC 194 permite; a
  gasolina a 31% "por dentro" são 44,9% sobre o preço sem imposto.
- Numa cerveja de R$ 100, o estado arrecada R$ 32 e a cidade recebe R$ 7,50: o adicional do fundo
  não é dividido.
- Degraus: R$ 1 a mais num elétrico mineiro de R$ 208.436,40 custa R$ 8.337,50 de IPVA; R$ 1 a mais
  numa doação de R$ 57.899 custa R$ 2.895 de ITCD.
- O ITCD de 5% fixo cobra o mesmo de um herdeiro de R$ 4 milhões e de quatro de R$ 1 milhão.
- Acima de R$ 36 mil de salário, o servidor mineiro paga menos previdência que o da União.
- Em 2025, o Executivo gastou 48,22% da receita com pessoal: acima do limite prudencial (46,55%),
  a R$ 875 milhões do máximo. Dívida em 167% da receita (limite 200%). Saúde 12,29% e educação
  25,53%, acima dos mínimos.
- Os 11,11 pontos por ano do RRF nunca chegam a 100%; em 9 anos o estado paga no mínimo 44,44%.
- No 1º ano do Propag, Minas põe nas contrapartidas três vezes o que paga da dívida.

**Nossa leitura:** a isenção de IPVA só para carro feito em Minas trata diferente pela procedência
(CF art. 152); o ITCD fixo não cumpre a progressividade da EC 132 e da LC 227; a previdência dos
salários altos fica abaixo do piso da União que a própria lei estadual repete. A lei do aposentado
("acima de 3 salários mínimos") admite duas contas: com R$ 8 mil, R$ 492,54 ou R$ 367,81.

**Falta:** o regulamento do ICMS (o que se cobra de fato), a prorrogação do fundo da miséria, a
tabela corrigida da previdência de 2026, se o aditivo do Propag foi assinado e a Resolução do
Senado 40/2001.

### 35. Bahia ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/BA.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/BA.lean); detalhes em [estados/BA.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/BA.md))

Lidos em 15/12/2026: Lei 7.014/1996 (ICMS, texto com notas da Sefaz-BA), e no Legisla Bahia as Leis
6.348/1991 (IPVA), 4.826/1989 (ITD, redação de 2024) e 11.357/2009 (previdência); no Planalto, LRF,
LC 194 e LC 227; dados do RGF e do RREO de 2025 no Siconfi. 24 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 20,5%; luz e telefone na geral desde 2024. Gasolina 28%, cigarro 28%, arma 38%,
  bebida 25%, mais 2 pontos para o fundo de pobreza em bebida, cigarro, arma, refrigerante e
  etanol. Um decreto de 2022 põe os combustíveis na geral.
- IPVA de 2,5% no carro, 1,5% no avião; elétrico até R$ 300 mil e veículo com mais de 15 anos não
  pagam.
- Herança: isento até R$ 100 mil por herdeiro; 4%, 6% e 8% sobre o valor inteiro. Doação: 3% a 4%.
- Servidor: 14%, e 15% acima de R$ 15 mil; o estado paga 28%; aposentado paga acima de 3 mínimos.

**Provado:**
- Mesmo com o decreto, o etanol paga 22,5% pela letra da lei, acima da geral.
- O fundo de pobreza não é dividido com as cidades: numa bebida de R$ 100, o estado arrecada R$ 27
  e a cidade recebe R$ 6,25.
- Herdar entre R$ 300.000,01 e R$ 306.521,73 deixa o herdeiro com menos do que herdar R$ 300 mil.
- Lida por faixas, como manda a LC 227, a mesma tabela cobraria menos em todo quinhão acima de
  R$ 100 mil (R$ 10 mil em vez de R$ 18 mil em R$ 300 mil).
- Doar R$ 600 mil em três anos paga R$ 18 mil; de uma vez, R$ 24 mil.
- Degraus no IPVA: R$ 0,01 acima de R$ 300 mil num elétrico custa R$ 7.500.
- Acima de R$ 25.500 de salário, o servidor baiano paga menos previdência que o da União.
- Em 2025: pessoal do Executivo 40,36% (limite 48,6%), dívida em 35,7% da receita, saúde 15,93% e
  educação 25,48%, todos dentro.

**Nossa leitura:** o adicional do fundo no etanol contraria o ADCT 82 (só supérfluos) e a LC 194;
a tabela do ITD, aplicada sobre o valor inteiro, contraria a LC 227 desde janeiro de 2026; a
previdência dos salários altos fica abaixo do piso da União que a EC 103 põe para quem tem
déficit. O "0,4%" da LRF pode ser 0,4 ponto (48,6%, como o Tesouro usa) ou 0,4% do limite (48,804%).

**Falta:** o regulamento do ICMS e o que se cobra de fato nos combustíveis; leis de 2025 e 2026
ainda não consolidadas; se a Bahia aderiu ao Propag; a Resolução do Senado 40/2001.

### 36. Santa Catarina ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SC.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SC.lean); detalhes em [estados/SC.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/SC.md))

Lidos em 15/12/2026: Leis 10.297/1996 (ICMS), 7.543/1988 (IPVA) e 13.136/2004 (ITCMD) no site da
Sefaz-SC; LC 412/2008 (previdência) no site da Alesc; RGF e RREO de 2025 no Siconfi. 31 teoremas,
sem `sorry`.

**A lei diz:**
- ICMS de 17%; 25% para cerveja, bebida, cigarro, perfume e armas; 12% para energia de casa até
  150 kWh, transporte de passageiros, comida popular, restaurante e **toda venda para outra empresa**.
- IPVA de 2% para carro (o de SP é 4%), 1% para moto, caminhão, ônibus e locadora, 0,5% para avião.
- ITCMD por faixas, de 1% a 7%. Isentos: quem recebe até R$ 20 mil e o herdeiro de uma única casa
  de até R$ 200 mil.
- O servidor paga 14%; o aposentado paga 14% sobre o que passa de 3 salários mínimos (R$ 4.863).

**Provado:**
- Os 12% entre empresas só adiam o imposto: no fim, o estado recebe os mesmos 17% do preço final.
- Energia, telecomunicação e transporte não pagam mais que a alíquota geral, como manda o STF.
- **Degraus:** uma moto de 201 cm³ paga R$ 200 e a de 200 cm³ não paga nada; quem herda R$ 20.001
  paga R$ 200,03 e quem herda R$ 20.000 não paga; uma casa herdada de R$ 200.001 paga R$ 9.600,07 e
  a de R$ 200.000 não paga nada.
- **A multa de trânsito cobra IPVA:** a moto pequena só é isenta se o dono não levou multa no ano
  anterior; com uma multa, a de R$ 15 mil paga R$ 150.
- Herança de R$ 1 milhão paga R$ 65.600 em SC e R$ 40 mil em SP. SC já é progressivo, como pede a
  EC 132.
- Esperar 13 meses entre duas doações de R$ 150 mil economiza R$ 4.400.
- Servidor de SC paga mais que o da União até R$ 21.245,97 de salário e menos acima disso.
- Em 2025 SC cumpriu tudo, com folga: pessoal do Executivo 38,7% da receita (limite 49%), dívida
  líquida 23% (limite 200%), saúde 16,2% (mínimo 12%), educação 26,7% (mínimo 25%).

**Nossa leitura:**
- Barco não paga IPVA em SC: a EC 132 deixou cobrar, mas a lei não deu alíquota (avião tem 0,5%).
- A EC 103 manda o estado com déficit não cobrar "menos que a União". Com 14% retos, SC empata na
  alíquota, mas cobra menos que a União de quem ganha mais de R$ 21 mil. A emenda não diz qual
  comparação vale.

**Falta:** saber se SC entrou no Propag; o regulamento do ICMS e seus regimes especiais; a janela
da LC 227 para somar doações.

### 37. Goiás ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/GO.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/GO.lean); detalhes em [estados/GO.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/GO.md))

Lidos em 15/12/2026: Código Tributário de Goiás (ICMS, IPVA, ITCD) no site da Secretaria da
Economia; LC 161/2020 (previdência) na Casa Civil; LC 159/2017 (Recuperação Fiscal) e LC 212/2025
(Propag) no Planalto; nota técnica do Tesouro sobre o teto do Propag; RGF e RREO de 2025 no Siconfi.
37 teoremas, sem `sorry`.

**A lei diz:**
- ICMS de 19% (SC cobra 17%); cerveja e cigarro 27% (25% mais 2 do fundo Protege); perfume e joias
  21%; cesta básica 12%. Gasolina paga R$ 1,57 por litro.
- IPVA de 3% para carro até 100 cv e 3,75% acima disso; isento com 15 anos.
- ITCD por faixas, de 2% a 8%, desde 2016.
- O servidor paga 14,25%; o aposentado paga sobre o que passa de R$ 3.000.
- Goiás esteve no Regime de Recuperação Fiscal de 2021 a 2025 e entrou no Propag em 24/12/2025.

**Provado:**
- **Degraus:** carro de 101 cv paga R$ 750 a mais que o de 100 cv (R$ 100 mil); carro de 14 anos
  paga R$ 750 e o de 15 não paga (R$ 25 mil); quem herda R$ 20.001 paga R$ 400,02; imóvel de
  R$ 60.001 paga R$ 1.900,04 e o de R$ 60.000 não paga.
- Carro novo comprado em Goiás não paga IPVA no primeiro ano; o mesmo carro comprado em Brasília
  paga R$ 3.750.
- No Propag, somando juros, aporte ao fundo e investimento, o esforço anual só depende de quanto o
  estado abateu da dívida (2%, 3% ou 4% do saldo). Abater 19,99% em vez de 20% custa R$ 208,7 milhões
  por ano na dívida de Goiás.
- Na Recuperação Fiscal, só entra pelo critério do pessoal quem já está no limite da LRF. Nos 9
  anos, o estado paga 44,4% das parcelas, e a escada de 11,11 pontos chega a 99,99%, não a 100%.
- Em 2025 Goiás cumpriu os limites: pessoal do Executivo 40% da receita, dívida líquida 33,5%,
  saúde 15,4%, educação 25,7% (0,7 ponto acima do mínimo). O resultado primário foi de −R$ 4,45
  bilhões.

**Nossa leitura:**
- O adicional de 2 pontos na gasolina não tem onde incidir: a gasolina paga valor por litro.
- A isenção do carro novo só para quem compra em Goiás parece contrariar o art. 152 da
  Constituição, que proíbe tratar diferente um bem por causa de onde ele vem.
- O código ainda cobra 13% "nas exportações", que a Constituição isenta desde 2003.

**Falta:** o texto da emenda estadual que mudou o teto de gastos; qual caminho do Propag Goiás
escolheu; por que o limite do Executivo é 48,6%.

### 38. São Paulo: ICMS, IPVA, ITCMD, previdência, gasto e dívida ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SP.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SP.lean); detalhes em [estados/SP.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/SP.md))

Lidos em 15/12/2026 na Alesp: Lei 6.374/1989 (ICMS), Lei 16.006/2015 (FECOEP), Lei 13.296/2008
(IPVA), Lei 10.705/2000 (ITCMD), LC 1.012/2007 (previdência), Constituição do Estado (EC 55/2024).
Dados de 2025 do Siconfi. 24 teoremas, sem `sorry`.

**A lei diz:**
- ICMS de 18%; cerveja 22% e fumo 32% (com 2 pontos do fundo de pobreza, que não vai para as
  cidades); vinho e destilados 25%; energia residencial até 200 kWh 12%, acima 18%.
- IPVA de 4% no carro, 1% na locadora; isento com mais de 20 anos e, desde 2026, moto de até
  180 cc. ITCMD de 4% sobre tudo, com isenções "até" certo valor.
- Servidor paga 11% a 16% por faixa; o Estado, o dobro. Aposentado, só acima do teto do INSS.
- Educação 25% (era 30% até 2024), saúde 12%, mais 5% em uma das duas.

**Provado:**
- Degraus: 1 kWh a mais (200 → 201) custa R$ 13,48 de ICMS; 1 cc a mais (180 → 181) custa
  R$ 400 de IPVA numa moto de R$ 20 mil; R$ 1 a mais numa doação de R$ 96.050 custa R$ 3.842;
  R$ 1 a mais num híbrido de R$ 250 mil custa R$ 10 mil.
- O texto da lei ainda tem gasolina a 25%, acima dos 18% que o CTN permite desde 2022.
- O servidor de SP paga menos que o da União a partir de R$ 33 mil de salário (R$ 403 a menos no
  teto) e mais que ele embaixo (R$ 344 contra R$ 249 em R$ 3 mil).
- Em 2025: pessoal 41,3% (limite 49%), dívida 1,24 vez a receita (limite 2), saúde 14,2%,
  educação 26,3%. Mas saúde mais educação deram 40,5%, abaixo dos 42% somados da Constituição
  paulista: faltou cerca de R$ 3,3 bi.

**Nossa leitura:** o art. 8º da lei da previdência diz duas coisas (faixas e "totalidade"); pela
segunda haveria degrau de R$ 83 por um centavo e o Estado pagaria mais que o dobro permitido. A
EC 103 proíbe estado com déficit de cobrar menos que a União; SP cobra menos de quem ganha mais.
O texto da Alesp tem "2% (doze por cento)" no item dos materiais de construção.

**Falta:** o regulamento do ICMS (decretos), os convênios da gasolina e do diesel, o parecer do
TCE-SP de 2025, o teto de gastos e os outros Poderes.

### 39. Rio de Janeiro: ICMS e fundo de pobreza, IPVA, ITD, previdência, gasto e dívida ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RJ.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RJ.lean); detalhes em [estados/RJ.md](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/RJ.md))

Lidos em 15/12/2026 na Alerj: Lei 2.657/1996 (ICMS), LC 210/2023 (FECP), Lei 2.877/1997 (IPVA),
Lei 7.174/2015 (ITD), LC 195/2021 (Rioprevidência); LC 212/2025 (Propag) no Planalto. Dados de 2025
do Siconfi. 23 teoremas, sem `sorry`.

**A lei diz:**
- ICMS de 20% mais 2 pontos do fundo de pobreza sobre quase tudo; energia acima de 300 kWh e
  telefone levam 4 pontos de fundo. O texto ainda traz gasolina 32%, telefone 28% e energia até
  28%.
- IPVA de 4% no carro, 0,5% no elétrico e no carro de locadora com frota de 20 ou mais; isento
  com mais de 15 anos. ITD de 4% a 8%, a alíquota da faixa sobre a herança inteira.
- Servidor paga 14% reto; o Estado, 28% ou 22%. Aposentado, só acima do teto do INSS.

**Provado:**
- Gasolina, álcool e telefone, no texto da lei, acima dos 20% que o CTN permite; o fundo de 4
  pontos sobre telefone e energia passa do "até 2" da Constituição.
- Degraus: 1 kWh a mais (300 → 301) leva o ICMS de R$ 52,68 para R$ 67,92 (ou R$ 108,19 pelo
  texto); um carro a mais na frota (19 → 20) baixa o IPVA de R$ 4.000 para R$ 500; R$ 1 a mais
  numa herança de R$ 1,98 milhão custa R$ 19.841,68.
- Herança de R$ 4 milhões paga R$ 320 mil com um ou com quatro herdeiros; por quinhão e por
  faixas, pagaria R$ 183 mil com quatro.
- O servidor do RJ paga menos que o da União a partir de R$ 21.300 (R$ 1.061 a menos no teto).
- Em 2025: pessoal 45,7% (alerta), dívida 2,17 vezes a receita (acima do limite de 2, em
  R$ 17,3 bi), saúde 14,7%, educação 26,9%.

**Nossa leitura:** a lei do RJ não foi atualizada depois da LC 194 (combustível, energia e
telefone) nem depois da EC 132 (ITD por quinhão e por faixas). A dívida acima do limite fica sem
punição enquanto vale o regime de recuperação, trocado pelo Propag em 2026. Dois números da lei
não batem com o extenso ("4,0% (quatro e meio por cento)" e "22% (vinte e um por cento)").

**Falta:** o regulamento e a tabela praticada pela Sefaz-RJ (o portal bloqueia o acesso), os
benefícios setoriais, os termos do Propag, os outros Poderes e os militares.

### 40. Rio Grande do Sul ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RS.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RS.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/RS.md))

Lidos em 15/12/2026: Lei 8.820/1989 e Regulamento do ICMS; Lei 8.115/1985 (IPVA) e regulamento; Lei
8.821/1989 (ITCD); LC 15.429/2019 (previdência); Constituição do Estado (arts. 202 e 244); LC
206/2024 e LC 212/2025; RGF e RREO de 2025 no Siconfi. 32 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 17%. A lei ainda diz 25% para energia, gasolina e comunicação; o regulamento
  suspende e cobra 17%. Bebida, cigarro e perfume pagam 25% mais 2 pontos do fundo de pobreza.
- IPVA de 3% (carro), 2% (moto) e 1% (caminhão e locadora). Isentos: elétrico, imposto abaixo de 4
  UPF e veículo "há mais de 20 anos".
- Herança de 0% a 6% e doação de 3% ou 4%, cada alíquota sobre o valor inteiro.
- Servidor ativo com a mesma tabela da União; aposentado, com déficit, paga acima do salário mínimo.
- Constituição do Estado: 35% da receita de impostos na educação.

**Provado:**
- Depois do regulamento, nenhum produto essencial paga mais que 17% (LC 194 respeitada).
- Degraus: carro de R$ 3.777 paga R$ 113,31 e um de R$ 3.776 nada; R$ 1 a mais de herança em
  R$ 56.652,80 custa R$ 1.699,61.
- A lei do ITCD sempre cobra pelo menos o que a LC 227 cobraria faixa a faixa; herança de R$ 1
  milhão: R$ 50.000 contra R$ 36.969,86.
- Aposentado de R$ 5 mil paga R$ 379,94 por mês (na União, nada).
- 2025: pessoal do Executivo em 44,16% (alerta); dívida líquida de 1,74 vez a receita; educação
  29,58%, cerca de R$ 2,95 bilhões abaixo dos 35% do Estado.
- Propag: em toda opção, o esforço anual continua sendo 4 pontos do saldo, menos 1 por 10%
  amortizados.

**Nossa leitura:** a LC 227 (art. 156, § 2º) já vale e manda cobrar a herança faixa a faixa; a lei
gaúcha não foi mudada e a Receita diz que ela segue em vigor. A EC 137 isenta o carro com "20 anos
ou mais"; a lei gaúcha, só com "mais de 20". Nos dois casos a lei estadual cobra mais que a regra
nacional.

**Falta:** Bom Motorista; valores por litro dos combustíveis; tabela 2026 da previdência publicada
pelo Estado e se a cobrança acima do salário mínimo está ativa; saldo da dívida com a União; a ACO
3774 (teto do RRF).

### 41. Paraná ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PR.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PR.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/PR.md))

Lidos em 15/12/2026: Lei 11.580/1996 (ICMS), Lei 18.573/2015 (fundo de pobreza e ITCMD), Lei
14.260/2003 (IPVA), Lei 12.398/1998 (previdência) e as notas do governo sobre a reforma de 2019; RGF e
RREO de 2025 no Siconfi. 23 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 19,5%; energia 19%, gasolina 18%; cerveja e cigarro 29%, perfume 25%, refrigerante
  20%; na venda ao consumidor, 2 desses pontos vão ao fundo de pobreza.
- IPVA de 1,9% (era 3,5%) e 1% para caminhão, ônibus, locadora e GNV. Isentos: moto até 170 cc,
  veículo "com mais de vinte anos" e imposto abaixo de 1 UPF.
- ITCMD de 4% para qualquer herança ou doação.
- O órgão diz: servidor ativo paga 14% de tudo; aposentado, 14% acima de três salários mínimos.

**Provado:**
- Nenhum produto essencial paga mais que a alíquota geral (LC 194 respeitada).
- O § 9º mais o fundo sempre dá a alíquota do caput; em R$ 100 de cerveja, as cidades ficam com
  R$ 6,75 em vez de R$ 7,25.
- Vinho paga 19,5% e cerveja 29%; o cigarro tem duas alíquotas possíveis no mesmo parágrafo
  (R$ 0,95 de diferença em R$ 10).
- Degraus: moto de 171 cc paga R$ 285 e a de 170 cc nada; o ITCMD é proporcional (dividir a herança
  não muda nada).
- Com 14% único, quem ganha mais de R$ 21.245,97 paga menos que pagaria na União.
- 2025: pessoal em 42,46%; dívida líquida negativa, mas passivo atuarial de 2,6 vezes a receita;
  resultado primário R$ 8,09 bilhões pior que a meta.

**Nossa leitura:** o ITCMD de 4% para tudo não cumpre a progressividade da EC 132 e da LC 227. A
isenção do IPVA só "com mais de vinte anos" fica atrás da EC 137 ("20 anos ou mais"). O § 9º, VIII,
abre uma segunda alíquota para o cigarro que o legislador provavelmente não quis.

**Falta:** UPF/PR de 2026; lei da previdência de 2019 e Constituição do Estado no texto oficial (o
portal bloqueou); teto de gastos; Propag; desconto do IPVA de 2026.

### 42. Pernambuco ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PE.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PE.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/PE.md))

Lidos em 15/12/2026, no site da Sefaz-PE: Lei 15.730/2016 (ICMS), Lei 12.523/2003 (FECEP), Lei
10.849/1992 (IPVA), Lei 13.974/2009 com a LC 563/2025 (ITCMD). Também a LC 423/2019 (previdência,
site da Funape), a EC 137/2025 e o Siconfi de 2024 e 2025. 24 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 20,5%. Cigarro paga 29% e bebida 27%, com 2 pontos do fundo de pobreza (FECEP), que
  também incide em refrigerante, etanol e gasolina. Energia e telecomunicação pagam a geral.
- IPVA: carro 2,4%, moto 2%, ônibus e caminhão 1%. Piso de R$ 120 (moto R$ 72), e esse mesmo valor
  fixo acima de 20 anos. Elétrico isento até R$ 150 mil.
- ITCMD (desde 2026): isento até R$ 80 mil por herdeiro, depois 2%, 4%, 6% e 8%, faixa por faixa.
- Servidor paga 14% sobre tudo; o Estado paga 14% ou 28%.

**Provado:**
- Energia, telecomunicação e etanol não passam da alíquota geral (LC 194).
- Um centavo acima de R$ 50 mil no carro 1.0 custa R$ 1.000 de ICMS.
- No GNV, um centavo acima de R$ 100 mil custa R$ 900 de IPVA; no elétrico, acima de R$ 150 mil,
  R$ 3.600.
- A tabela do ITCMD com parcela a deduzir fecha com a conta faixa por faixa, para todo valor.
- Doar R$ 800 mil de uma vez paga R$ 29.400; em dez anos de R$ 80 mil, nada.
- Em 2025, pessoal ficou em 41,3% da receita, dívida em 31,8% e educação em 25,2%, com R$ 59 a 99
  milhões de folga.

**Nossa leitura:**
- A lei ainda cobra R$ 120 de carro e R$ 72 de moto com mais de 20 anos, e a EC 137 proíbe. Moto é
  veículo de passageiros pelo Código de Trânsito.
- O FECEP no etanol e na gasolina não combina com o "supérfluos" do ADCT nem com a LC 194.
- A reta de 14% cobra menos que a tabela da União acima de R$ 21,2 mil, e PE tem déficit.

**Falta:** a regra dos aposentados (LC 28 consolidada, site da Assembleia fora do ar), a cota do
ICMS das cidades, os benefícios por decreto, Propag/RRF e o que a Sefaz cobra de fato do carro
velho.

### 43. Ceará ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/CE.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/CE.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/CE.md))

Lidos em 15/12/2026, no BELT, na coletânea oficial da Assembleia e no Diário Oficial: Lei
12.670/1996 com a Lei 18.305/2023 (ICMS), Lei 12.612/1996 com a Lei 14.023/2007 (cota do ICMS das
cidades), Lei 12.023/1992 (IPVA), Lei 15.812/2015 (ITCD), LC 12/1999 com as LC 167/2016 e 210/2019
(previdência), Lei 19.915/2026 (anistia). Também o Siconfi de 2024 e 2025. 32 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 20%. Bebida, cigarro e arma pagam 28%, com 3 pontos do fundo de pobreza (FECOP).
  Combustível, energia e comunicação pagam a geral (Lei 18.154).
- Da parte das cidades no ICMS, 18% se dividem pela aprendizagem, 15% pela saúde, 2% pelo meio
  ambiente e 65% pela economia.
- IPVA de 2,5% a 3,5% conforme a potência, isento acima de 15 anos.
- ITCD de 2% a 8% em Ufirces, pela soma da herança inteira.
- Servidor paga 14%; aposentado paga a partir de 2 salários mínimos.

**Provado:**
- Os pesos do ICMS educacional somam 100%, cumprem a Constituição e repartem exatamente 100% entre
  quaisquer cidades. De cada R$ 100 de ICMS, R$ 4,50 se dividem pela nota da educação.
- Um cavalo a mais (100 → 101 cv) custa R$ 500 de IPVA num carro de R$ 100 mil.
- Nas doações, número e extenso da lei dão R$ 6.298,72 de diferença.
- Quatro filhos pagam 30.600 Ufirces pela regra do total e 26.400 pelos quinhões.
- O aposentado de R$ 5 mil paga R$ 246,12, e o da União nada.
- Com a anistia de 2026, atrasar o imposto custa o mesmo que pagar em dia.
- Em 2025, pessoal ficou em 40,9% da receita, dívida em 30,3% e educação em 25,17%.

**Nossa leitura:**
- O ITCD progressivo pelo total, e não pelo quinhão, não segue a EC 132.
- O texto da lei do ICMS no site da Assembleia ainda mostra 17% de geral e a luz a 25%.
- O relatório de 2024 errou o percentual da meta (−0,03 em vez de −3,48).
- A reta de 14% cobra menos que a tabela da União acima de R$ 21,2 mil.

**Falta:** a Lei 17.320/2020 (pesos novos), a LC 37 do FECOP, a lei do IPVA atualizada
(elétricos), os benefícios por decreto e Propag/RRF.

### Auditoria do texto revogado (16/12/2026)

O Planalto marca o texto revogado de dois jeitos: a marca `<strike>` e um estilo de página
(`line-through`). Até 15/12 a limpeza só tirava o primeiro. Refizemos a leitura das 41 páginas de lei
baixadas com os dois, cruzamos os artigos com trecho riscado com os artigos que cada módulo cita e
conferimos à mão cada número suspeito. Só um ponto estava errado: a divisão do adicional do Sebrae
(seção 25), em que dizíamos que o Planalto ainda mostrava a regra da MP 907; ela está riscada. Os
números do módulo não mudam. Conferidos e mantidos: a Cide zerada até 31/12/2026, as faixas da CVM,
o trimestre da Susep, o Siscomex de R$ 30 + R$ 10, a Condecine de 11%, o desconto simplificado de
R$ 17.640, os royalties da Lei 12.734 que somam 101% (arts. 49-A a 49-C em vigor), o teto de 0,25%
do Seletivo nos minérios e o acréscimo do lucro presumido acima de R$ 5 milhões.

Os módulos escritos por outras sessões (INSS, PIS/Cofins, IPI, importação, IOF e municipais) usavam
cópias próprias das leis. Baixamos de novo as 33 leis e decretos federais que eles citam e
repetimos a conferência: nenhum número saiu de texto revogado. Conferidos à mão: o desconto de 45%
do autônomo (Lei 8.212, art. 30, § 4º), o FAP de 0,5 a 2, o crédito de 4,6% da Zona Franca, a
tabela das encomendas (20% até US$ 50; 60% menos US$ 20 acima, ainda na lei; a portaria do programa
Remessa Conforme é que baixa para zero) e o IOF do VGBL (isento até R$ 600 mil no ano, 5% sobre o
que passar). As leis de São Paulo também foram conferidas. Estado: IPVA (Lei 13.296, art. 9º: 1,5%, 2%, 4% e 1%
para locadora) e ITCMD (Lei 10.705, art. 16: 4%), no texto da Alesp, que marca o texto antigo
com outra etiqueta (`<s>`); a cópia usada já o tinha tirado. Cidade: o site de leis da prefeitura
está fora do ar; as faixas, alíquotas, isenção e desconto do IPTU batem com os textos publicados
no arquivo da Câmara Municipal (Leis 13.250, 15.889, 17.719 e 18.330). A trava de aumento passou
a 10% para todos em 2026 (Lei 18.330, art. 10); o módulo não usa a trava.

### 44. Acre ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AC.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AC.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/AC.md))

Lidos em 15/12/2026, no Portal da Legislação da Casa Civil do Acre: LC 55/1997 com as LC 422/2022 e
510/2026 (ICMS), LC 483/2024 (IPVA), LC 373/2020 (ITCMD), LC 154/2005 com as LC 494/2025 e 516/2026
(previdência). Também a EC 137/2025 e o Siconfi de 2024 e 2025. 35 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 19% (desde abril de 2023). Bebida alcoólica 33%, fumo 30%, cerveja 27%, perfume,
  arma e refrigerante 25%, cesta básica 17%. Sem fundo de pobreza. Compra do exterior 20%.
- Luz: isenta até 100 kWh, 16% até 140 kWh, 19% acima.
- IPVA: carro 2%, moto, ônibus e caminhão 1%; moto até 170 cc de quem só tem ela não paga. Isento
  com 20 anos "contados a partir do ano subsequente".
- ITCMD: herança isenta até R$ 50 mil, depois 4% a 7% faixa por faixa; colateral 8% de tudo; doação
  2% a 8%.
- Servidor paga 14%; o Estado 28%, e o Executivo mais 12% extraordinários.

**Provado:**
- Nenhuma alíquota passa de 33%; luz, telecomunicação e combustível não passam da geral.
- Um kWh a mais (100 → 101) faz a conta pagar ICMS de R$ 16,16 com o kWh a R$ 1.
- Moto de 171 cc de R$ 15 mil paga R$ 150; a de 170 cc, nada.
- Herança nunca passa de 7% e doação de 8%. R$ 1 milhão paga R$ 38.000 como herança e R$ 73.500
  como doação.
- A casa única de R$ 250.000,01 paga R$ 8.000; a de R$ 250.000, nada.
- Em 2025, pessoal ficou em 47,99% da receita, acima do prudencial (46,55%); a folha cresceu 14,8% e
  a receita 11,9%. Educação 25,03%, com R$ 2,5 a 3,6 milhões de folga. Dívida 13%.

**Nossa leitura:**
- "Contados a partir do ano subsequente" cobra um ano a mais do carro velho do que a EC 137 deixa.
- O colateral a 8% de tudo não é progressivo, como pede a EC 132.
- Quinhão (art. 7º) e monte-mor (art. 29) não combinam: R$ 4 milhões com quatro filhos pagam
  R$ 152 mil ou R$ 203 mil.
- Os 25% do combustível ficaram no texto até janeiro de 2026, contra a LC 194; os 13% da exportação
  são texto morto.

**Falta:** o regulamento do ICMS, a cota das cidades, Propag, a base da contribuição extraordinária
e o que a Sefaz cobrou de fato do combustível e do carro velho.

### 45. Alagoas ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AL.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AL.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/AL.md))

Lidos em 15/12/2026, no sistema da Assembleia (SAPL da ALE-AL), lei a lei, porque o site da Fazenda
não abriu (certificado não verificado): as leis que mudaram a Lei 5.900/1996 (ICMS) até a Lei
9.776/2025, a Lei 6.558/2004 (FECOEP) pelas Leis 7.742/2015 e 9.127/2023, a Lei 6.555/2004 (IPVA)
até a Lei 9.780/2025, a Lei 5.077/1989 (ITCD) pela Lei 9.440/2024, a LC 52/2019 com as LCs 65/2024 e
71/2025 (previdência). Também o Siconfi de 2025. 37 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 20,5% desde 1º/4/2026 (era 19%), mais 1% do fundo de pobreza em quase tudo. Arma,
  iate, jet ski, ultraleve, avião e gás veicular a 12%; bebida alcoólica 27%; arroz, feijão e café
  com carga de 7%.
- IPVA de 2,75% a 3,25% no carro, 2% a 3,25% na moto, 1% na locadora, no barco e no avião. Isentos: 15 anos ou mais,
  moto até 175 cc se for o único veículo, elétrico no ano da compra.
- ITCD na herança de 4% a 8% e na doação de 1% a 2%, pelo quinhão, com a alíquota sobre o valor
  inteiro.
- Servidor paga 14%; aposentado, 14% acima do salário mínimo. Estado 28% (fundo antigo), 15%
  (novo) e um extra de até 56% para o déficit.

**Provado:**
- Arma e iate pagam 14% de ICMS; luz e telefone, 21,5%. Um jet ski de R$ 100 mil paga R$ 14 mil.
- Lancha de R$ 300 mil paga R$ 3 mil de IPVA; carro do mesmo preço, R$ 9.750.
- A lei do IPVA dá o mesmo valor que a EC 137 em todo caso.
- O quinhão de R$ 1.000.001 paga R$ 20 mil a mais que o de R$ 1 milhão; entre R$ 1 milhão e
  R$ 1,021 milhão, quem herda mais fica com menos.
- O aposentado de R$ 10 mil paga R$ 1.173,06, cinco vezes o da Paraíba e o da União.
- Em 2025: pessoal 38,77%, dívida líquida 71,45% (Paraíba 3,2%, Sergipe 7%), superávit
  primário de R$ 798 milhões contra meta de déficit.

**Nossa leitura:**
- O 1% do FECOEP sobre luz e telefone não combina com os "supérfluos" do ADCT.
- O degrau do ITCD não segue a LC 227, que manda cobrar faixa a faixa.
- A alínea de 29% ainda lista arma, mas o art. 17-A (12%) é mais novo e mais específico.
- O Anexo 14 diz que o primário foi 41,43% da meta; com meta negativa, a conta é −41,43%.

**Falta:** os textos consolidados da Fazenda e as leis originais (alíquotas de 25% e 29% do ICMS,
lista antiga do FECOEP, só em cópia de terceiros), os decretos (extra da LC 71, ônibus), a Lei
10.091/2026 e o Propag.

### 46. Amapá ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AP.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AP.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/AP.md))

Lidos em 15/12/2026, no eLegis da Assembleia (o site da Sefaz não respondeu): Lei 0400/1997
consolidada, art. 37 (ICMS), Lei 3.152/2024 (IPVA), Lei 3.149/2024 (ITCMD), Lei 0915/2005 com a
LC 134/2021 (previdência). Também o Siconfi de 2024 e 2025. 33 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 18% desde 2016. Supérfluos 29%, gasolina 18%, diesel e refrigerante 17%, parte da
  cesta 12% e parte isenta.
- IPVA: carro até 1.0, moto acima de 170 cc, ônibus, caminhão e locadora 1,5%; carro acima de 1.0 e
  picape 3%; lancha e avião a combustível 2%; moto até 170 cc 0%. Isento com 10 anos ou mais.
  Elétrico isento até 2026, depois sobe até 3% em 2030.
- ITCMD: herança de 2% a 6%, doação de 2% a 4%, em UPF/AP, com a alíquota escolhida pelo total
  transmitido.
- Servidor e Estado pagam 14%; aposentado, 14% acima do teto do INSS (do dobro, se doente).

**Provado:**
- O Amapá cumpre a LC 194 e a EC 137 (para qualquer veículo).
- Uma cilindrada acima de 1000 custa R$ 1.200 por ano num carro de R$ 80 mil; o mesmo carro paga
  R$ 2.000 no Pará.
- Acima de R$ 21.245,97 o servidor paga menos que o federal.
- Em 2025, pessoal em 38,46% da receita (limite 49%), dívida líquida negativa, primário positivo.

**Nossa leitura:**
- ITCMD em degrau (uma UPF a mais custa 500 UPF), contra a LC 227, que manda cobrar faixa por faixa;
  e pelo monte, não pelo quinhão como pede a EC 132.
- O art. 7º, § 1º, da lei da previdência proíbe cobrar menos que a União; o art. 88 cobra.
- Refrigerante a 17% e água a 18%; carne congelada com 12% e isenção ao mesmo tempo; comunicação a
  29% ainda no texto.
- A isenção dos 10 anos vale para jatinho e lancha.

**Falta:** o site da Sefaz (valor da UPF/AP, regulamentos do ITCMD e do ICMS), os anexos 8 e 12 do
RREO, RRF e Propag.

### 47. Amazonas ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AM.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/AM.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/AM.md))

Lidos em 15/12/2026, no SILT da Sefaz-AM: Código Tributário (LC 19/1997: ICMS, IPVA e ITCMD), Lei
4.454/2017 (fundo de pobreza) e Lei 4.719/2018 (IPVA até R$ 420). No SAPL da Assembleia: LC 30/2001
com as LC 201/2019 e 262/2024 (previdência). Também o Siconfi de 2024 e 2025. 27 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 20% (desde abril de 2023). Fumo e bebida 30% e arma, joia e iate 25%, mais 2 pontos
  do fundo de pobreza. No texto, luz e combustível 25% e telefone 30%.
- Zona Franca: crédito "igual ao montante que teria sido pago na origem" para o produto de fora.
- IPVA de 2026: 2% acima de 1.000 cc, 1,5% até 1.000 cc, 1% caminhão e ônibus, 0,7% locadora;
  avião isento; isento com mais de 15 anos ou se o imposto for até R$ 420.
- ITCMD: espólio até R$ 1 milhão isento; depois 2%, 3% e 4% pelo quinhão. Doação isenta até R$ 150
  mil por ano civil.
- Servidor paga 14%; o Estado 14% ou 28%.

**Provado:**
- Com o crédito presumido, o Amazonas cobra o mesmo que cobraria se a origem tivesse recolhido; no
  exemplo, R$ 230 em vez de R$ 300.
- Um carro de R$ 21.000 não paga IPVA; com R$ 0,50 a mais, paga R$ 420,01.
- Com 16 anos de uso, nenhum veículo paga (cumpre a EC 137).
- Herança de R$ 1 milhão: nada em Manaus, R$ 38.000 em Rio Branco. ITCMD nunca passa de 4%.
- Em 2025, pessoal 38,1% da receita, dívida 26,4%, educação 25,37%; o primário ficou abaixo da meta
  em 2024 e 2025.

**Nossa leitura:**
- Luz, combustível e telefone acima da geral no texto da lei, contra a LC 194; a Sefaz aplica 20%
  por decreto.
- O fundo de pobreza na TV por assinatura (21,1%) pega serviço essencial.
- A "faixa de isenção" do ITCMD pode ser lida com ou sem um degrau de R$ 20 mil no primeiro
  centavo acima de R$ 1 milhão.
- "1 ano" para somar doações e "ano civil" para a isenção não combinam.

**Falta:** o Decreto 45.973/2022, a LC 30 consolidada de 2024, as decisões sobre o fundo, os
convênios da Zona Franca e Propag.

### 48. Distrito Federal ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/DF.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/DF.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/DF.md))

Lidos em 15/12/2026, no SINJ-DF (texto compilado): Lei 1.254/1996 com as Leis 7.326/2023 e
7.830/2025 (ICMS), Lei 4.220/2008 (fundo de pobreza), Lei federal 7.431/1985 com a Lei 6.445/2019
(IPVA), Lei 6.466/2019 (isenções), Lei 3.804/2006 (ITCD), LC 769/2008 (previdência). Também a LRF,
a LC 141 e o Siconfi de 2025. 34 teoremas, sem `sorry`. IPTU e ISS, que o DF também cobra, ficam de
fora.

**A lei diz:**
- ICMS geral de 20% desde 2024. Cerveja e cigarro pagam 31%, com 2 pontos do fundo de pobreza, que
  só pega supérfluos. O texto ainda põe comunicação e gás em 28%, combustível em 25% e a luz média
  em 21%.
- IPVA: carro 3%, moto 2%, carga e locadora 1%. Isentos: mais de 15 anos, carro novo e elétrico
  comprados no DF. As isenções valem até 31/12/2027.
- ITCD: 4%, 5% e 6%, faixa por faixa, por herdeiro. Herança até R$ 121.404,40 isenta.
- Servidor paga 14%; aposentado paga 11% do mínimo ao teto do INSS e 14% acima.

**Provado:**
- O fundo de pobreza só incide em produto não essencial.
- Na luz, um kWh acima de 200 custa R$ 16,20 de imposto (tarifa de exemplo de R$ 1).
- Um centavo acima de R$ 121.404,40 na herança custa R$ 4.856,18.
- O carro novo de R$ 100 mil comprado fora do DF paga R$ 3.000; comprado no DF, nada.
- A regra do aposentado nunca passa de 14% do que excede o salário mínimo.
- Em 2025, pessoal ficou em 41,5% da receita, dívida em 15,9%, saúde em 14,58% (mínimo misto de
  13,09%) e educação em 25,29%.

**Nossa leitura:**
- Os 28% de comunicação e gás, os 25% de combustível e os 21% da luz não podem ser cobrados (LC 194).
- Na luz, quem gasta 600 kWh paga 20% e quem gasta 400 kWh paga 21%.
- O SINJ mostra três alíquotas de IPVA para o mesmo carro (2%, 3% e 4%); vale 3%.
- A isenção só para carro comprado no DF vai contra o art. 152 da Constituição.

**Falta:** o que a Secretaria cobra de fato nos itens essenciais, o regulamento da luz, Propag, e o
que acontece com as isenções depois de 2027.

### 49. Espírito Santo ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/ES.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/ES.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/ES.md))

Lidos em 15/12/2026, no texto compilado da Assembleia (ALES), conferido com a Sefaz-ES: Lei
7.000/2001 (ICMS), Lei 6.999/2001 com a Lei 12.321/2024 (IPVA), Lei 10.011/2013 (ITCMD), LC
282/2004 (previdência). Também o VRTE de 2026 e o Siconfi de 2025. 29 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 17% (a alta para 19,5% de 2023 foi revogada antes de valer). Bebida e fumo pagam
  27%, com 2 pontos do fundo de pobreza. Luz, comunicação e combustível ficam em 17% "enquanto
  vigorar a LC 194".
- IPVA: carro 2%, moto, ônibus e caminhão 1%, isento acima de 15 anos.
- ITCMD de 4% sobre tudo.
- Servidor paga 14%; aposentado, 14% só acima do teto do INSS.

**Provado:**
- Com a LC 194, nenhum essencial passa de 17%; sem ela, os 25% e 27% voltariam.
- A lei do IPVA cumpre a EC 137 para qualquer carro.
- O ITCMD não é progressivo: dividir a herança não muda o imposto.
- Um centavo acima de R$ 24.691,50 numa doação custa R$ 987,66.
- O carro de R$ 100 mil paga R$ 2.000 no ES e R$ 4.000 no Rio e em Minas.
- Em 2025, pessoal ficou em 35,4% da receita, dívida líquida em −52,5% e educação em 25,28%.

**Nossa leitura:**
- O ITCMD de alíquota única não cumpre a EC 132.
- O leite longa vida e a cachaça de fora pagando mais, e a locadora só com 1% se emplacou primeiro
  no ES, vão contra o art. 152 da Constituição.
- Somar as doações só no ano civil deixa a virada do ano como atalho.

**Falta:** a emenda estadual de 2026 sobre o ITCMD, decisões do STF sobre a procedência, os
militares, Propag e os benefícios por decreto.

### 50. Maranhão ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MA.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MA.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/MA.md))

Lidos em 15/12/2026, em PDF no arquivo oficial da Assembleia (não há texto consolidado acessível;
o site da Sefaz-MA recusa a conexão): Lei 7.799/2002 (sistema tributário) com as leis que mudaram
as alíquotas de 2016 a 2024, Lei 8.205/2004 (FUMACOP), Lei 10.283/2015 (IPVA e ITCD), LC 219/2019
(previdência) e o Siconfi de 2025. 30 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 23% desde fevereiro de 2025 (era 18% até 2023). Cigarro, arma e joia pagam 30,5%,
  mais 2 pontos do fundo de pobreza (FUMACOP); bebida, 28,5% + 2. Energia e telefonia pagam a geral.
- IPVA: carro 2,5% até R$ 150 mil e 3% acima; moto 1% até R$ 10 mil e 2% acima. Isento acima de 15
  anos e a moto até 110 cc.
- ITCD: herança de 3% a 7%, doação de 1% a 2%, com a alíquota da faixa sobre o valor todo.
- Servidor paga a tabela da União (7,5% a 22%); o Estado paga o dobro.

**Provado:**
- Um centavo acima de R$ 150 mil no carro custa R$ 3.000 de ICMS (FUMACOP) e R$ 750 de IPVA.
- A herança de R$ 300 mil paga R$ 9.000; com um centavo a mais, R$ 12.000.
- O Maranhão cumpre a EC 137 com folga, moto incluída.
- O servidor paga exatamente o que paga o da União.
- Em 2025, pessoal ficou em 30,1% da receita, dívida líquida em 5,3% e educação em 25,86%.

**Nossa leitura:**
- O FUMACOP ainda está no diesel, que é essencial (ADCT 82, LC 194).
- No texto da Lei 10.956, a alínea "g" se repete; pela letra impressa, a gasolina ficaria a 28,5%.
- Isentar o elétrico só se comprado no Maranhão esbarra no art. 152 da Constituição.
- O degrau sobre o total no ITCD não segue o "naquilo que a exceder" da LC 227.
- O relatório de 2025 perdeu o sinal do percentual do resultado nominal (372,07 em vez de −372,07).

**Falta:** o texto consolidado (Sefaz fora do ar para nós), a lista inteira do FUMACOP, a LC 73
consolidada, Propag/RRF e os benefícios por decreto.

### 51. Mato Grosso ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MT.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MT.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/MT.md))

Lidos em 15/12/2026, no consolidado da Sefaz-MT: Lei 7.098/1998 (ICMS), Lei 7.301/2000 (IPVA), Lei
7.850/2002 (ITCD) e LC 202/2004 (previdência). Também a UPF de dezembro de 2026 e o Siconfi de 2025.
27 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 17% desde 1998. Arma e cigarro pagam 37%. A comunicação leva 2 pontos do fundo de
  pobreza até 2026: o STF suspendeu a partir de 2027.
- IPVA: carro 2% ou 3% pela cilindrada, moto de 1% a 3,5%, isento acima de 18 anos.
- ITCD em faixas de UPF, de 0% a 8%, por quinhão.
- Aposentado paga 14% acima do salário mínimo, ou acima de R$ 3.300 se ganha até R$ 9 mil.

**Provado:**
- A lei do IPVA cumpre a EC 137.
- O ITCD nunca passa de 8% e é progressivo pelo quinhão: R$ 4 milhões para um herdeiro pagam
  R$ 168.274,50; para quatro, R$ 48.122.
- A partir de 2027, nenhum essencial passa da geral.
- Degraus: 151 kWh custam R$ 7,67 a mais que 150; a moto de 181 cc paga R$ 300 a mais que a de
  180; um centavo acima de R$ 9 mil na aposentadoria custa R$ 235,06 por mês.
- Em 2025, o MT cumpre pessoal, dívida, saúde e educação, com dívida líquida negativa.

**Nossa leitura:**
- O fundo na comunicação em 2026 vai contra a LC 194 e o ADCT 82.
- A locadora só pagar 1% se comprou no MT vai contra o art. 152.
- A dispensa do imposto abaixo de 1 UPF cria um degrau de R$ 265,65.

**Falta:** o compilado da Assembleia, os valores corrigidos do aposentado, os benefícios do agro e o
ICMS por litro.

### 52. Mato Grosso do Sul ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MS.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/MS.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/MS.md))

Lidos em 15/12/2026, no texto compilado do Governo do Estado: Lei 1.810/1997, o Código Tributário
(ICMS, IPVA e ITCD, com as Leis 6.654 e 6.666 de novembro e dezembro de 2026), e Lei 3.150/2005
(previdência). Também o Siconfi de 2025. 23 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 17%, que sobe para 19% em 11/3/2027; bebida e cigarro pagam 30%.
- IPVA do carro de 5% em 2026 e 3% em 2027.
- ITCD de 6% na herança e 3% na doação, isento até R$ 100 mil.
- Aposentado paga 14% acima de um salário mínimo; o Estado paga 28%.

**Provado:**
- O fundo de pobreza só pega supérfluo, e os essenciais ficam na geral antes e depois da alta.
- O IPVA cumpre a EC 137.
- O ITCD não é progressivo e tem degrau de R$ 6.000 em R$ 100 mil.
- R$ 150 mil doados de uma vez pagam R$ 4.500; em duas vezes no mesmo ano, R$ 1.500.
- Em 2025, o pessoal passou do alerta da LRF (44,2% contra 44,1%), a meta de primário ficou
  R$ 805 milhões para trás e a saúde ficou em 12,27%.

**Nossa leitura:**
- O ITCD de alíquota única não cumpre a EC 132.
- A regra das doações seguidas premia quem fatia, o contrário da LC 227.
- A alta do ICMS cumpre as esperas da Constituição.

**Falta:** o Diário Oficial das leis de 2026, decretos de redução, ações no STF, militares e pensões.

### 53. Pará ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PA.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PA.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/PA.md))

Lidos em 15/12/2026, no Banco de Leis da Assembleia (o site da Sefa não respondeu): Lei 5.530/1989
com a Lei 9.755/2022 (ICMS), Lei 5.546/1989 (supérfluos), Lei 6.017/1996 com as Leis 11.233 e
11.282/2025 (IPVA), Lei 5.529/1989 com a Lei 8.868/2019 (ITCD), LC 39/2002 com a LC 128/2020
(previdência). Também o Siconfi de 2024 e 2025. 35 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 19% desde março de 2023. Supérfluos (bebida, fumo, arma, fogos, joias) 30%,
  refrigerante 21%, carro novo 12%. Sem fundo de pobreza.
- IPVA: carro 2,5%, moto, ônibus e caminhão 1%, locadora 1%. Isento acima de 15 anos, elétrico até
  R$ 150 mil e moto até 200 cc de quem não tem outro veículo (conforme as multas).
- ITCD: herança de 2% a 6%, doação de 2% a 4%, faixa por faixa, em UPF-PA, por herdeiro.
- Servidor paga 14%; aposentado, 14% acima do teto do INSS; o Estado, 23% ou 14%.

**Provado:**
- O Pará cumpre a EC 137 para qualquer veículo: a isenção começa aos 16 anos.
- Doar nunca paga mais que herdar o mesmo valor; R$ 1 milhão paga R$ 39.216,68 de herança e
  R$ 30.972,10 de doação.
- Um centavo acima de R$ 150 mil na nota do elétrico custa R$ 3.750 por ano; um cilindro de 201 cc
  na moto, R$ 200.
- Em 2025, pessoal ficou em 38,1% da receita (limite 48,6%, certo para estado com TCM), dívida em
  9,0% e saúde em 14,32%.

**Nossa leitura:**
- O art. 12 ainda cobra 30% da comunicação e 25% da energia, contra a LC 194; e dá dois números
  para o álcool (25% e 26%).
- A consolidação do ICMS no site da Assembleia ainda mostra 17% de geral.
- Somar as doações só dentro do ano civil é o prazo mais curto que a LC 227 permite.
- A isenção da moto amarrada às multas é incomum.

**Falta:** o site da Sefa (UPF-PA oficial, como aplica a LC 194), o inciso II do art. 10 do IPVA, os
benefícios por decreto, a cota do ICMS das cidades, RRF e Propag.

### 54. Paraíba ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PB.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PB.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/PB.md))

Lidos em 15/12/2026, no sistema da Assembleia (SAPL da ALPB), lei a lei, porque o site da Fazenda
não abriu: Lei 6.379/1996 (ICMS) com as leis que mudaram o art. 11 até a Lei 12.788/2023, Lei
7.611/2004 (FUNCEP), Lei 11.007/2017 (IPVA), Lei 5.123/1989 com as Leis 10.507/2015 e 12.585/2023
(ITCD), Lei 7.517/2003 com a LC 161/2020 (previdência). Também o Siconfi de 2025. 33 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 20% desde 2024. Cigarro 29%, bebida e arma 25%, todos com 2 pontos do fundo de
  pobreza (FUNCEP); cesta básica 18%, etanol 15,33%.
- IPVA de 2,5% (1% ônibus e caminhão). Isentos: mais de 15 anos, moto até 170 cc, elétrico de
  qualquer preço.
- ITCD de 2% a 8%, faixa por faixa, sem faixa isenta, pela soma da herança inteira.
- Servidor paga 14%; aposentado, 14% acima do teto do INSS.

**Provado:**
- A lei do IPVA dá o mesmo valor que a EC 137 em todo caso (isenta antes, aos 16 anos).
- Uma moto de 171 cc paga R$ 500 a mais que a de 170 cc do mesmo preço.
- Uma herança de R$ 2 milhões paga R$ 129.500 pelo monte e R$ 78.000 pelos quinhões de quatro filhos.
- Doar R$ 1 milhão em oito anos paga R$ 20.000; de uma vez, R$ 37.500.
- Em 2025, pessoal ficou em 44,74% da receita, acima do alerta (44,1%); o déficit primário passou
  da meta em R$ 117 milhões; a dívida líquida virou positiva (3,2%).

**Nossa leitura:**
- A lei ainda mostra luz a 25% e telefone a 28%, que o STF derrubou a partir de 2024.
- O FUNCEP em gasolina, luz e telefone não combina com os "supérfluos" do ADCT nem com a LC 194; o
  STF já disse isso da comunicação.
- O ITCD pela soma do monte não segue o "quinhão" da EC 132.
- A reta de 14% cobra menos que a tabela da União acima de R$ 21,25 mil, e o Estado tem déficit.

**Falta:** o texto consolidado da Fazenda, o inciso VIII do ICMS (álcool, só em cópia de terceiros),
a UFR-PB de 2026, os acórdãos do STF e Propag.

### 55. Piauí ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PI.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/PI.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/PI.md))

Lidos em 15/12/2026, no SAPL da Assembleia (as leis antigas digitalizadas, lidas com OCR): Lei
4.257/1989 com a LC 269/2022, a LC 289/2023 e a Lei 8.558/2024 (ICMS e FECOP), Lei 4.548/1992 com as
Leis 6.749/2015 e 8.558/2024 e a LC 269 (IPVA), Lei 4.261/1989 com a Lei 6.744/2015 e as LC 289 e
327 (ITCMD), Emenda 54/2019 e LC 328/2025 (previdência) e o Siconfi de 2025. 28 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 22,5% desde abril de 2025. Cigarro 33% + 2 do FECOP (35%); bebida, joia e
  cosméticos 27%. A cesta básica passou de 7% para 12%.
- IPVA: carro 2,5% até R$ 150 mil e 3% acima; moto 2%; avião 1%. Isentos acima de 15 anos e a moto
  até 160 cc.
- ITCMD: 2%, 4% e 6% faixa por faixa, por quinhão, em UFR-PI; isenta a herança inteira até 15 mil UFR.
- Servidor paga 14%; aposentado, 14% acima do salário mínimo; o Estado, 28%.

**Provado:**
- A maior carga de ICMS é 35% (cigarro), acima de MA, PE e CE.
- A cachaça de fora paga R$ 1 a mais numa garrafa de R$ 50.
- O Piauí cumpre a EC 137; a moto de 150 cc não paga (no Maranhão, R$ 300).
- Quatro filhos com 16 mil UFR não pagavam ITCMD em 2023 e pagam 320 UFR desde 2025.
- O aposentado de R$ 5 mil paga R$ 473,06 (Ceará R$ 246,12; Maranhão e União, nada).
- Em 2025, pessoal ficou em 37,8% e dívida líquida em 71,3% da receita; a meta primária foi perdida
  por R$ 74,5 milhões.

**Nossa leitura:**
- O FECOP só na aguardente de fora esbarra no art. 152 da Constituição.
- O relatório de 2025 mostra 106,34% de uma meta que não foi cumprida (divisão de dois negativos).
- A reta de 14% cobra menos que a tabela da União acima de R$ 21,2 mil.

**Falta:** textos consolidados (a Sefaz-PI não os abre), o decreto da cesta básica, o valor da
UFR-PI, a lei do FECOP e Propag/RRF.

### 56. Rio Grande do Norte ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RN.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RN.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/RN.md))

Lidos em 15/12/2026, no site da Assembleia (sem texto consolidado; o site da Fazenda não
respondeu): Lei 6.968/1996 pelas Leis 9.991/2015, 11.314/2022 e 11.999/2024 (ICMS e FECOP), Lei
6.967/1996 pelas Leis 9.428/2010, 9.992/2015 e 12.026/2024 (IPVA), Lei 5.887/1989 pelas Leis
9.993/2015 e 12.963/2026 (ITCD), Lei 11.109/2022 (previdência) e o Siconfi de 2025. 29 teoremas,
sem `sorry`.

**A lei diz:**
- ICMS geral de 20% desde março de 2025 (18% em 2024). Cigarro, bebida e perfume 27% + 2 do FECOP;
  cesta básica 7%.
- IPVA: carro 3%; locadora 1%; GNV 1,5%; elétrico 0,5% subindo até 1,5%.
- ITCD: 3% a 6% faixa por faixa, em reais fixos desde 2016.
- Servidor paga de 11% a 18% em faixas; o Estado, 26% em 2025 e 28% em 2027.

**Provado:**
- Pessoal em 56,4% da receita em 2025, fora da transição da LC 178: o excesso cresceu de 5,57 para
  7,41 pontos.
- O caixa de dezembro fecha em R$ 0,00 exatos em 2024 e em 2025.
- A dívida consolidada subiu R$ 3,45 bilhões entre agosto e dezembro de 2025, quase tudo em
  precatórios.
- Carro de R$ 100 mil: R$ 3.000 de IPVA (o mais caro do lote); R$ 1.000 numa locadora.
- Herança de R$ 1 milhão: R$ 35.000 (o mais barato do lote).

**Nossa leitura:**
- O zero exato no caixa parece o jeito que o manual manda mostrar falta de dinheiro, sem dizer quanto falta.
- TV por assinatura a 25% esbarra na LC 194; carro importado a 25%, no art. 152 da Constituição.
- No topo, o servidor paga menos que na União (EC 103, art. 9º, § 4º).

**Falta:** textos consolidados, alíquota da moto e isenções do IPVA, base do ITCD, Lei 8.371/2003 e
o contrato do Propag.

### 57. Rondônia ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RO.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RO.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/RO.md))

Lidos em 15/12/2026, no portal de legislação da Sefin: Lei 688/1996 (ICMS) com as Leis 5.364/2022,
5.629/2023, 5.634/2023 e 6.287/2025; Lei 950/2000 (IPVA); Lei 959/2000 (ITCD) e a UPF de 2026. No
SAPL da Assembleia: LC 1.100/2021 (previdência). Também o Siconfi de 2024 e 2025. 26 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 19,5% (desde 2024). Cigarro e bebida 37%, cerveja 34%, mais 2 do Fecoep.
  Comunicação 17,5%. Luz de casa até 220 kWh, 17%.
- IPVA: carro até 1.000 cc e moto 2%, carro maior, avião e barco 3%, caminhão, ônibus e locadora 1%;
  moto até 170 cc zero; isento com 15 anos de uso.
- ITCD: 2%, 3% ou 4% sobre o valor inteiro, conforme passe de 1.250 e 6.170 UPFs.
- Servidor paga 14%; o Estado 18%. Aposentado paga 14% acima de 3 salários mínimos enquanto houver
  déficit.

**Provado:**
- Nenhuma alíquota de ICMS passa de 39%; os essenciais ficam abaixo da geral; o Fecoep não pega
  essencial.
- ITCD: R$ 155.575 paga R$ 3.111,50; um centavo a mais, R$ 4.667,25. Nunca passa de 4%.
- Com 15 anos de uso, nenhum veículo paga IPVA (cumpre a EC 137).
- O aposentado de R$ 5 mil paga R$ 19,18 em Rondônia e nada no Acre e no Amazonas.
- Em 2025, pessoal 38,5% da receita, dívida líquida negativa, educação 25,52%; primário de −R$ 293,8
  milhões contra meta de −R$ 33,8 milhões.

**Nossa leitura:**
- O ITCD por alíquota única faz quem herda mais ficar com menos.
- O IPVA de 1% sobre avião de linha e barco de transporte ficou contra o art. 155, § 6º, III da
  Constituição.
- A luz da casa tem degrau nos 220 kWh.
- O "868%" de cumprimento da meta é um déficit nove vezes maior que o previsto.

**Falta:** Diário Oficial, o texto revogado das classes de luz, a Resolução do Senado 15/2022, o
regulamento do ITCD, a previdência dos militares e Propag.

### 58. Roraima ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RR.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/RR.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/RR.md))

Lidos em 15/12/2026, nos PDFs consolidados da Sefaz-RR: Código Tributário (Lei 59/1993: ICMS, ITCD e
IPVA), os regulamentos do ICMS e do IPVA e a tabela do IPVA de 2026. No SAPL da Assembleia: LC
301/2021 (previdência) e a ementa da ADI 7.118. Também o Siconfi de 2024 e 2025. 24 teoremas, sem
`sorry`.

**A lei diz:**
- ICMS geral de 20% (desde março de 2023); 25% para supérfluos; 12% para cesta básica e carro novo.
- IPVA: "alíquotas máximas" de 3% (carro, avião), 2% (moto, caminhão, ônibus), 1% (locadora); não
  incide com mais de 10 anos de fabricação; moto até 160 cc isenta.
- ITCD de 4% sobre tudo, isento abaixo de 50 UFERR.
- Servidor paga de 11% a 14% por faixas fixas em reais; o Estado, 14,5%.

**Provado:**
- Nenhuma alíquota de ICMS passa de 25%.
- Com 11 anos de fabricação, nenhum veículo paga IPVA (cumpre a EC 137).
- No teto do INSS, o servidor paga R$ 954,57 e o empregado do INSS, R$ 988,09; com R$ 40 mil, R$
  5.127,50 contra R$ 6.343,14 na tabela da União.
- Herança de R$ 200 mil e de R$ 2 milhões pagam os mesmos 4%.
- Em 2025, pessoal 44,8% da receita (acima do alerta), dívida 9,5%, educação 25,68%.

**Nossa leitura:**
- ITCD sem progressividade, contra o art. 155, § 1º, VI da Constituição (EC 132).
- Contribuição do servidor abaixo da do INSS numa faixa de salário, contra a EC 103.
- O item da telecomunicação a 25% é texto morto (ADI 7.118).
- A lei do IPVA dá só o máximo e deixa a alíquota à tabela da Sefaz.
- Avião de táxi aéreo paga IPVA, contra a EC 132.

**Falta:** Diário Oficial, UFERR de 2026, a íntegra das ADI, a LC 54 consolidada, o cálculo atuarial,
a previdência dos militares e Propag.

### 59. Sergipe ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SE.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/SE.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/SE.md))

Lidos em 15/12/2026 na versão compilada da Assembleia (ALESE Legis): Lei 3.796/1996 (ICMS), Lei
4.731/2002 (FECOEP), Lei 7.655/2013 (IPVA), Lei 7.724/2013 (ITCMD) e LC 113/2005 (previdência), com
as notas de cada lei que as mudou até 2026. O portal de legislação da Fazenda respondeu 403. Também
o Siconfi de 2025. 38 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 19%, o menor da vizinhança. Supérfluos (barco, arma, joia, avião, cigarro) a 28%
  com mais 2 pontos do fundo; cerveja com suco de laranja a 13%; cesta básica 12%.
- IPVA de 2,5% (3% a partir de R$ 120 mil), moto 2%, barco 3,5%. Isento com mais de 15 anos; o
  elétrico paga.
- ITCMD em degrau: isento até 500 UFP/SE (R$ 44.535 em dez/2026), depois 3%, 6% e 8% sobre o quinhão
  inteiro; quotas de empresa 2%; doação de dinheiro 2%.
- Servidor 14%; aposentado 14% acima do teto do INSS; Estado 28%.

**Provado:**
- Um jet ski de R$ 100 mil paga R$ 30 mil de ICMS em Sergipe e R$ 14 mil em Alagoas.
- O carro de R$ 120 mil paga R$ 600 a mais por ano que o de R$ 119.999.
- Quem herda R$ 44.536 paga R$ 1.336,08; quem herda R$ 44.535, nada.
- R$ 5 milhões de herança pagam R$ 400 mil em bens e R$ 100 mil em quotas de empresa.
- A lei do IPVA dá o mesmo valor que a EC 137 em todo caso.
- Em 2025: pessoal 41,23%, dívida 7,04%, primário R$ 55 milhões abaixo da meta.

**Nossa leitura:**
- O degrau do ITCMD não segue a LC 227 (faixa a faixa).
- A herança em quotas a 2% favorece quem monta uma holding.
- A cerveja com laranja a 13% é um benefício feito sob medida.
- A receita de 12 meses caiu R$ 423 milhões do 2º para o 3º quadrimestre.

**Falta:** os decretos (1% do fundo, Rode Bem), os PDFs das leis de 2021 a 2026 (lidas só no
compilado da ALESE), a UFP de cada mês e o Propag.

### 60. Tocantins ([https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/TO.lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/Estados/TO.lean), [notas](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/estados/TO.md))

Lidos em 15/12/2026, no site da Assembleia: Lei 1.287/2001 compilada (ICMS, IPVA e ITCD), com as
Leis 4.141/2023, 5.039/2026 e 5.061/2026; LC 150/2023 e Lei 3.736/2020 (previdência). Também o
Siconfi de 2024 e 2025. 30 teoremas, sem `sorry`.

**A lei diz:**
- ICMS geral de 20% desde abril de 2023. Supérfluos 27% mais 2 pontos de fundo de pobreza.
- IPVA: carro até 100 cv e moto até 180 cc 2,5%; acima, 3,5%; ônibus e caminhão 1%; avião e barco
  2%. Imposto de até R$ 200 perdoado. Não incide aos 20 anos (desde 2026). Elétrico comprado no
  estado isento em 2026 e 2027.
- ITCD: 2%, 4%, 6% e 8%, a mesma tabela para herança e doação, pelo total transmitido; herdeiro
  isento até R$ 25 mil.
- Servidor 14%; Estado 20,20% ou 28% (36% no professor).

**Provado:**
- Cumpre a EC 137 desde 2026; de 2016 a 2025 não havia isenção por idade.
- Um cavalo acima de 100 cv custa R$ 1.000 por ano; um centavo acima de R$ 2 milhões na herança
  custa R$ 40 mil; a lei cobra mais que a leitura por faixas da LC 227 em toda herança acima de
  R$ 25 mil.
- Em 2025, pessoal em 44,31% da receita, acima do alerta; primário abaixo da meta.

**Nossa leitura:**
- Fundo de pobreza escrito sobre gasolina e comunicação; inciso II sem a exceção dos incisos I e VI.
- Alíquota do ITCD pelo monte, não pelo quinhão; doação entre R$ 1.000 e R$ 25 mil sem alíquota.
- Elétrico isento só se comprado no estado (CF art. 152).
- Com o adicional do professor, o Estado passa do dobro da Lei 9.717.

**Falta:** o site da Sefaz (regulamentos, tabela do IPVA, valor por litro), soma de doações, RRF e
Propag.

## O protótipo já acha falhas sozinho?

Primeiro teste em [achados.md](achados.md). O [caçador](Analises/Cacador.lean) varre 47 regras
e acha os degraus (R$ 0,01 a mais que custa milhares), mede o ganho de fatiar doações e compara
CLT com empresa no Simples. Ele achou de novo todos os degraus que as sessões tinham visto e também
degraus novos no RJ, no RS e na BA. Os achados novos estão provados em
[Achados.lean](Analises/Achados.lean) (12 teoremas). Dois estudos usam o mesmo caminho: quanto custa
crescer R$ 1 no MEI e no Simples ([Crescer.lean](Analises/Crescer.lean)) e quanto imposto cada
família paga por faixa de renda, com os gastos do IBGE ([Familias.lean](Analises/Familias.lean)).
Para rodar o caçador:
`lake env lean Analises/Cacador.lean`.

## Mapa: os impostos da página /impostos/ em Lean

Meta (15/12/2026): formalizar todos os impostos que a página
[/impostos/](https://orcamentobrasileiro.com.br/impostos/) mostra. Valores de 2025 da página.

| Imposto (2025) | Onde está | Falta |
|---|---|---|
| Imposto de renda (R$ 1,0 tri) | pessoas, mês a mês (8); empresas (11); dividendos (13); aplicações, ações e ganho de capital (18); declaração anual (23) | |
| Contribuição ao INSS (R$ 710 bi) | (20); Sistema S, Incra e salário-educação (25); Sest/Senat (26) | FGTS (não é imposto) |
| Cofins e PIS (R$ 497 bi) | (21); presumido em (11) | |
| CSLL (R$ 178 bi) | empresas (11) | |
| Imposto de importação (R$ 90 bi) | (22) | |
| IPI (R$ 88 bi) | (21); o Seletivo que o substitui (15) | |
| IOF (R$ 86 bi) | (22) | |
| Outros federais (R$ 88 bi) | ITR (16); Cide-combustíveis (19); salário-educação (25); Cide-remessas, AFRMM, Fust, Funttel, TCFA, Siscomex e Condecine (26); taxas de fiscalização, passaporte, consulados e loterias (27) | ANP |
| Royalties (R$ 139 bi) | petróleo do mar (concessão) e CFEM (17); partilha do pré-sal (25) | petróleo em terra acima de 5% |
| ICMS (R$ 863 bi) | entre estados, DIFAL, ST (12); cota das cidades (14); leis dos 26 estados e do DF (34–60) | |
| IPVA (R$ 94 bi) | (16), com São Paulo; os 26 estados e o DF (34–60) | |
| ITCMD (R$ 20 bi) | (16), com São Paulo; os 26 estados e o DF (34–60) | |
| Taxas e iluminação (R$ 90 bi) | (24) | |
| ISS (R$ 158 bi) | (24); troca pelo IBS por cidade (14b) | |
| IPTU (R$ 82 bi) | (24) | |
| ITBI (R$ 27 bi) | (24) | |
| Reforma: CBS, IBS, Seletivo | (9), (14), (15); anexos da LC 214 (28); regimes específicos: combustíveis, saúde e loterias (30), financeiros (31), imóveis (32), cooperativas, bares, turismo e SAF (33) | lista de remédios do art. 146; regulamentos (Decreto 12.955, Resolução CGIBS 6/2026) só em parte |
| Simples Nacional | (10) | |
| Previdência dos servidores | União (29); os 26 estados e o DF (34–60) | as cidades |

## Plano do protótipo maior

O objetivo é seguir o dinheiro por todos os níveis e marcar onde ele não bate com a regra. Cada
camada tem três partes: a regra em Lean, o que ela garante (provado) e a conferência com os dados
que o site já tem.

| Camada | Regra | Conferência com dados | Situação |
|---|---|---|---|
| 1. Repartição | Constituição, arts. 157 a 159 | RTN × DCA, no país | **feita** |
| 2. FPM por cidade | CTN art. 91, LC 62, LC 165 | DN do TCU × o que cada cidade declara | regra feita no protótipo do FPM (ainda fora do git); falta comparar valores |
| 3. Cota do ICMS por cidade | art. 158 § 1º (65% valor adicionado, 10 p.p. educação) e a lei de cada estado | índice publicado pelo estado × o que a cidade declara | a fazer; 27 leis diferentes |
| 4. Fundeb por estado | art. 212-A e Lei 14.113 | 20% da cesta × o que estado e cidades põem (`caminho.json`, campo `fundeb`) | regra feita; conferência a fazer |
| 5. Mínimos de gasto | saúde 15% e educação 25% nas cidades; pessoal na LRF | RREO, RGF e DCA de cada cidade | **feita nas cidades**; falta a base em reais e os estados; Câmaras (art. 29 e 29-A) feitas na seção 7 |
| 6. Orçamento da União | arcabouço (LC 200), emendas obrigatórias (2% e 1% da RCL), pisos | LOA × execução (SIOP) | a fazer |
| 5b. Quem pode receber | LRF arts. 23, 25, 65; CF 166 § 16; ADCT 116 § 7º; Lei 9.504 art. 73; PAC; defesa civil | Portal (transferências) × situação de cada prefeitura | **regra feita e ligada ao cruzamento de pessoal**; CAUC ligado (6b); a lista de excluídos do parcelamento não é pública |
| 8. Imposto de renda das pessoas | Lei 15.270/2025 (isenção até R$ 5 mil, desconto até R$ 7.350, imposto mínimo acima de R$ 600 mil/ano) | tabela × casos de salário | **mensal feita** (seção 8) e dividendos × empresa (seção 13); falta anual, 13º e efeito no FPM |
| 9. Reforma tributária | EC 132/2023, LC 214/2025 (IBS e CBS sem cascata, "por dentro" × "por fora", transição 2026–2033) | página /impostos/reforma | **cadeia, por fora, transição, crédito da LC 214, reduções e cashback feitos** (seção 9); falta os anexos; Seletivo (seção 15), cota do IBS e ISS por cidade feitos (seção 14) |
| 10. Impostos das empresas | Simples Nacional (LC 123), IRPJ/CSLL (lucro real × presumido), ICMS (por dentro, substituição tributária, diferencial de alíquota) | casos e tabelas | **Simples, IRPJ/CSLL e ICMS feitos** (seções 10 a 12) |
| 7. Do empenho à obra | Lei 4.320, Lei 14.133 | empenhos e obras (Obrasgov, TCE-SP) | aqui o Lean ajuda pouco; é conferência de dados |

O que cada ferramenta faz:

- **Lean** garante que a regra escrita está certa para todos os casos. Diz, por exemplo, se duas
  regras brigam, se uma porcentagem fecha e se nada some no caminho.
- **A conferência com dados** (Python ou `#eval`) aponta a cidade ou o mês que não bate. É ela
  que encontra "dinheiro passado errado". O Lean não encontra fraude sozinho.
- **Otimizações** ficam para depois que as regras estiverem escritas. Com a regra formal dá para
  perguntar, por exemplo, quanto sobra para uma cidade decidir depois de todos os mínimos, ou o
  que muda se um percentual mudar.

## Limites

- A tradução da lei é minha. Se eu escrever a regra errada, o Lean prova a regra errada.
- Ficaram de fora a CIDE, os royalties, o imposto seletivo e o IBS da reforma (que só começam a
  ser cobrados depois de 2025), as cidades que ficam com o ITR inteiro e o limite de 20% por estado
  do IPI-exportação (art. 159, § 2º).
- O texto da Constituição veio da cópia do Planalto no GitHub (ctresb/leis, obtida em
  20/10/2026), porque o site do Planalto recusou a conexão. Falta conferir no original antes de
  publicar.
