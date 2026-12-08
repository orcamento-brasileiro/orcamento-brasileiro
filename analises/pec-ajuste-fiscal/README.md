# Novo pacote fiscal: de onde sai o corte, e o que pode dar errado?

**Análise preliminar, 08/12/2026.** Página: https://orcamentobrasileiro.com.br/analises/pec-ajuste-fiscal

Em 07/12/2026 o governo anunciou uma PEC (limite de 1,8% para o gasto quando a dívida sobe, com cortes em emendas,
custeio, INSS e BPC, precatórios e FUNDEB) e um projeto de lei de receitas. Até a noite do anúncio, **nenhum dos dois
textos estava publicado** no Senado nem na Câmara. Esta análise confere o que foi dito na coletiva contra os números
oficiais que já existem. Quando os textos saírem, ela precisa ser refeita (ver "O que conferir").

Todos os números da página saem de `uv run analise-pec-ajuste-fiscal` e estão em [resultados.json](resultados.json).
A página não refaz conta nenhuma.

## As respostas

1. **O gatilho já começa ligado.** A dívida bruta foi de 76,3% do PIB (dez/2024) para 78,6% (dez/2025) e estava em
   83,7% em out/2026.
2. **O limite de 2027 cai R$ 17,6 bi**: de R$ 2.576,5 bi para R$ 2.558,9 bi. Se as economias prometidas não vierem, o
   corte cai no gasto livre (R$ 266,9 bi no projeto, contando as emendas obrigatórias): 6,6% a menos.
3. **R$ 48 bi dos R$ 78 bi** prometidos dependem de estimativa do governo ou do Congresso: emendas (17), INSS e BPC
   (16) e precatórios (15).
4. **A saúde de 2027 está programada exatamente no mínimo** (R$ 272,2 bi), e R$ 22,4 bi desse mínimo são emendas. O
   corte de 30% nas emendas tira até R$ 6,7 bi da saúde. Para repor, a economia real das emendas cai para uns R$ 10,5 bi.
5. **FUNDEB:** a merenda e o ônibus (R$ 7 bi) passam a sair da complementação da União (R$ 74 bi em 2027), que vai só
   para as redes mais pobres. Com os 8% para tempo integral, uns R$ 20 bi do fundo ganham destino fixo.
6. **BPC:** o gasto foi de R$ 67,7 bi (2021) para R$ 127,2 bi (2025). Os R$ 16 bi da meta equivalem a cerca de 770 mil
   benefícios, 1 em cada 9, se viessem só do BPC.
7. **Precatórios:** os R$ 15 bi por ano seriam 29% dos R$ 51,3 bi de precatórios do projeto de 2027.
8. **O efeito nas contas fica entre R$ 61 bi e R$ 100 bi**, porque metade da economia de despesa pode ir para um fundo
   de investimento enquanto a dívida subir.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-pec-ajuste-fiscal
```

Roda em menos de um segundo e não usa a rede. Lê:

| Arquivo | O que tem | De onde vem |
|---|---|---|
| [insumos.json](insumos.json) | O que o governo disse; os números do projeto de orçamento de 2027; os mínimos de saúde e educação de 2025; o PNAE; os pentes-finos anteriores | Coletiva de 07/12/2026; Informativo das consultorias de orçamento sobre o PLN 24/2026; RREO em Foco e Ministério da Saúde; FNDE; reportagens com o link de cada uma |
| `pipeline/referencia/gasto-obrigatorio.json` | BPC e complementação do FUNDEB por ano; benefícios assistenciais por mês | Resultado do Tesouro Nacional; Boletim Estatístico da Previdência (o mesmo de /gastos-obrigatorios) |
| `pipeline/referencia/divida-federal.json` | Dívida bruta do governo geral em % do PIB | Banco Central (o mesmo de /divida) |
| `pipeline/referencia/regra-fiscal.json` | Limite de gasto de 2027 | Projeto de orçamento (o mesmo de /regra-fiscal). O comando para se ele divergir do Informativo |

## As contas

- **Limite com 1,8%**: limite de 2027 do projeto × 1,018 / 1,025. O projeto já usa o máximo de hoje (2,5%).
- **Gasto livre**: despesas discricionárias do Executivo (R$ 222,1 bi) + emendas obrigatórias (R$ 44,8 bi). O
  Informativo diz que as discricionárias são 8,3% do gasto primário.
- **Emendas**: individuais (R$ 28,5 bi) + de bancada (R$ 16,3 bi) + o teto das de comissão (R$ 12,7 bi) = R$ 57,5 bi.
- **Emendas na saúde**: 30% dos R$ 22,4 bi de emendas que o projeto conta no mínimo da saúde. Supõe que o corte seja
  igual em todas as emendas; o texto pode mudar isso.
- **BPC em benefícios**: R$ 16 bi / (R$ 1.741 × 12). O BPC não tem 13º. A meta mistura INSS e BPC, então isso dá só
  a escala.
- **Efeito nas contas**: mínimo = receitas + metade da despesa; máximo = receitas + despesa.

## O que não dá para dizer

- **Se as economias vão acontecer.** INSS, BPC, Justiça e precatórios são estimativas do governo, sem memória de
  cálculo pública.
- **O que é "custeio administrativo".** Depende do texto.
- **Quanto cada rede de ensino perde.** Depende de como a merenda vai entrar no FUNDEB.
- **Os números de saúde e educação de 2025** vêm do RREO em Foco e do relatório do Ministério da Saúde, porque os
  anexos 8 e 12 do RREO da União não estão na API do SICONFI. Os dois números da saúde diferem por critério (pago ou
  empenhado).

## O que conferir quando os textos saírem

1. O corte de 30% das emendas mexe na regra que manda metade das emendas individuais para a saúde?
2. O que entra em "custeio administrativo"?
3. Como a merenda passa a contar no FUNDEB (LDB, art. 71, e Constituição, art. 212-A)? A complementação continua indo
   só para as redes mais pobres?
4. A meta do INSS e do BPC tem algum limite? O bônus por revisão continua?
5. O corte de 20% nos benefícios fiscais alcança a CBS? (Na LC 239, quase toda a base era PIS/Cofins, que deixam de
   existir em 2027.)
6. Quem escolhe os projetos do fundo de investimento?
