# De cada R$ 100 da folha de cada ministério, quanto vai para quem já saiu do serviço?

02/12/2026. Página: https://orcamentobrasileiro.com.br/analises/folha-ministerios

Todos os números da página saem de `uv run analise-folha-ministerios` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma.

## As respostas

1. **R$ 49 de cada R$ 100**, somando todo o Poder Executivo federal em 2025: R$ 148,4 bilhões de R$ 302,6 bilhões
   foram para aposentados, militares da reserva e pensionistas.
2. **Muda muito de um órgão para outro.** Defesa R$ 63,40, Saúde R$ 60,30, Justiça R$ 42,40, Educação R$ 26,60.
3. **Em quatro ministérios a conta de 2025 não dá para fazer** (Fazenda, Gestão, Trabalho e Transportes): os
   aposentados deles passaram para uma conta única do orçamento, de R$ 17 bilhões, que não diz de onde cada um veio.
4. **Fora do Executivo**, pelo relatório do Tesouro: Senado R$ 58,20, Câmara R$ 43,10, Justiça R$ 28,20,
   Ministério Público da União R$ 15,80.
5. **Quase não cresceu**: R$ 47,80 em 2014, R$ 50,10 de 2022 a 2024, R$ 49,00 em 2025.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-folha-ministerios              # tudo: orçamento, relatório do Tesouro e folha de dezembro
uv run analise-folha-ministerios --sem-folha  # sem baixar a folha (nove zips, ~200 MB, uns 5 minutos)
uv run analise-folha-ministerios --so-cache   # sem rede: o orçamento do cache e o resto da última rodada
```

O orçamento da despesa é o mesmo do Explorer (`data/raw/orcamento-despesa/`). O relatório do Tesouro fica em
`data/raw/siconfi/rgf-a01-uniao/`. Da folha ficam só as somas, em `data/raw/folha-federal/2025-12.json`: os zips
têm nome e CPF parcial de cada pessoa, são lidos linha a linha e apagados.

## De onde vêm os números

**O orçamento.** Portal da Transparência, orçamento da despesa, só o Poder Executivo. Vale o que foi pago
("realizado") no grupo de despesa 1, pessoal e encargos sociais. Pelo elemento de despesa: 01 são aposentadorias,
reserva remunerada e reformas; 03 são pensões; o resto é a ativa.

Três escolhas mudam a conta:

1. **Sai a contribuição do governo como empregador** ao regime dos servidores (ação 09HB, R$ 17,3 bilhões). É o
   governo pagando a si mesmo, e o dinheiro volta como aposentadoria: contar os dois seria contar duas vezes. Com
   ela, a resposta seria R$ 46. O resto das obrigações patronais (INSS e FGTS de empregados e temporários) fica na
   ativa.
2. **Três unidades do orçamento não são de nenhum ministério** e viram linhas próprias:
   - 73901, Fundo Constitucional do Distrito Federal (aparece dentro da Fazenda): a União paga a polícia e os
     bombeiros de Brasília e ajuda na saúde e na educação (Constituição, art. 21, XIV);
   - 73113, servidores e militares dos ex-territórios (Amapá, Rondônia, Roraima e Acre) e do antigo estado da
     Guanabara (aparece dentro da Gestão). A identificação é pelo plano orçamentário de cada linha, na execução
     mensal da despesa do Portal;
   - 72146, 72225 e 72140, a conta única de aposentados e pensionistas (aparecem dentro da Gestão). Existe desde
     2025 e é paga inteira por uma unidade gestora, a 170597, Diretoria de Centralização de Serviços de Inativos,
     Pensionistas e Órgãos Extintos.
3. **Vale o elemento, não o nome da ação.** No fundo do Distrito Federal, ações chamadas "pessoal ativo" pagam
   R$ 4,8 bilhões de aposentadorias.

**Os três grupos de órgãos.**
- "Mudou": o órgão tinha pelo menos R$ 300 milhões de aposentadorias e pensões no ano anterior e perdeu mais da
  metade. São os quatro que foram para a conta única. A página mostra o ano anterior ao lado.
- "Pequeno": menos de R$ 100 milhões de pessoal, ou menos de R$ 0,50 de cada R$ 100 para quem já saiu (o órgão não
  tem aposentado no próprio orçamento; é o caso das Cidades, cuja folha é das empresas de trens urbanos).
- Os outros entram na comparação.

**De onde saíram os aposentados da conta única.** `origem_da_conta_unica` lista as unidades que tinham pelo menos
R$ 50 milhões de aposentadorias e pensões em 2024 e perderam mais da metade em 2025: Receita Federal (R$ 8,1
bilhões), o próprio Ministério da Gestão (R$ 3,1 bilhões), Trabalho (R$ 2,6 bilhões), Transportes (R$ 2,4
bilhões), Procuradoria da Fazenda, Imprensa Nacional, Comissão de Valores Mobiliários e Instituto Federal de
Alagoas. A soma de 2024 mais o reajuste dá o valor da conta em 2025, mas em 2025 não há como separar.

**Os outros Poderes.** Relatório de Gestão Fiscal da União, Anexo 1, 3º quadrimestre (API do SICONFI,
`co_esfera=U`, um pedido por Poder). De cada órgão: pessoal ativo menos obrigações patronais, aposentadorias e
pensões. Os tribunais regionais entram somados por ramo. Dois critérios são diferentes do orçamento: a despesa é a
liquidada, não a paga, e sai toda a contribuição patronal, não só a do regime próprio. Por isso a figura dos
outros Poderes não soma com a do Executivo. Pelo mesmo relatório, o Executivo dá R$ 49,70, contra R$ 49,00 pelo
orçamento: é a conferência de que as duas contas medem a mesma coisa.

**As pessoas.** Download de dados dos servidores do Portal da Transparência, dezembro de 2025, nove arquivos:
servidores, aposentados e pensionistas do SIAPE, do Banco Central e das Forças Armadas. Conta quem tem
remuneração no mês. Ficam fora os médicos residentes e do Mais Médicos, que recebem bolsa.

**A lei.** Os artigos citados na página foram conferidos no texto do Planalto em 02/12/2026: Constituição,
art. 40 (regime próprio "mediante contribuição do respectivo ente federativo, de servidores ativos, de aposentados
e de pensionistas") e art. 21, XIV; Lei 6.880/1980, art. 53-A.

## Limites

- **Não dá para devolver a conta única aos ministérios.** O orçamento não desce abaixo da unidade orçamentária;
  quem paga é uma unidade só; na folha publicada, esses aposentados e pensionistas estão no órgão 40806 com a
  lotação "Inválido". Só o cargo aparece: 44% do valor pago aos aposentados é de auditores e analistas da Receita
  e 9% de auditores do trabalho. Pedimos a origem ao Ministério da Gestão pela Lei de Acesso à Informação em
  02/12/2026 (protocolo 18002.015966/2026-34).
- **Pessoas por ministério não fecham com o orçamento**, e por isso a página só mostra o total. O Portal não
  publica os policiais federais e rodoviários federais na ativa; 114 mil pessoas estão no cadastro sem
  remuneração publicada, quase todas empregadas de empresas públicas; aposentados e pensionistas centralizados
  não têm órgão de origem.
- **Quem se aposenta pelo INSS não aparece como aposentado.** Empregados de empresas públicas contam na ativa do
  ministério, e a aposentadoria deles está no INSS. Sem a empresa dos hospitais universitários, a Educação iria
  de R$ 26,60 para R$ 29,70. Sem a Embrapa, a Agricultura iria de R$ 31,70 para R$ 65,90.
- **A série por órgão só vale onde o órgão é o mesmo.** Defesa, Educação, Saúde e Banco Central atravessaram
  2014 a 2025 sem fusão nem divisão. Os outros mudaram: a Funai saiu da Justiça em 2023, por exemplo.
- **A conta é de dinheiro.** Não diz se é muito ou pouco, nem quanto cada aposentado contribuiu.
