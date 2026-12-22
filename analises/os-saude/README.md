# OS e Santas Casas na saúde das prefeituras

**Pergunta:** quanto do dinheiro que as prefeituras gastam com saúde vai para organizações sociais (OS), Santas
Casas e outras entidades privadas? Onde isso se concentra, desde quando e quem recebe?

Contas refeitas em 22/12/2026, com a população do IBGE no porte de cada cidade e os pagamentos do Rio de Janeiro e de Goiás.

Página: [orcamentobrasileiro.com.br/analises/os-saude](https://orcamentobrasileiro.com.br/analises/os-saude).
Números: [`resultados.json`](resultados.json), gravado pelo comando abaixo. Todo número da página sai desse arquivo.

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run saude-entidades       # MSC de 2025 de todas as prefeituras (~3 h: a API aceita 1 consulta por segundo)
uv run analise-os-saude      # 2019–2024 só das cidades do painel (~2 h na primeira vez) e as contas
uv run analise-os-saude --so-cache   # refaz as contas com o que já foi baixado: segundos
```

Os downloads ficam em `data/raw/siconfi/msc-liquidado/{ano}.json.gz`, já reduzidos ao que a análise usa. Os
pagamentos por credor vêm de `pipeline/referencia/pagamentos*.json` (no repositório) e o cadastro de
estabelecimentos do SUS (CNES) é baixado do OpenDataSUS.

## De onde vêm os números

**Quanto vai para entidades privadas.** A Matriz de Saldos Contábeis (MSC) que cada prefeitura manda todo mês ao
Tesouro Nacional (SICONFI, `msc_orcamentaria`). A de dezembro, classe 6, traz cada gasto com a função (10 = saúde)
e a natureza da despesa completa, inclusive a **modalidade de aplicação**, que diz quem recebe. Nenhum relatório
anual (DCA, RREO) cruza as duas coisas.

- Conta "liquidada" = 6.2.2.1.3.03 (liquidado a pagar) + 6.2.2.1.3.04 (liquidado e pago) + 6.2.2.1.3.07
  (liquidado inscrito em restos a pagar processados), sem a modalidade 91 (operações entre órgãos da mesma
  prefeitura). No encerramento do ano, a maioria das prefeituras passa o liquidado e não pago da .03 para a .07;
  até dezembro de 2026 a análise somava só .03 e .04 e, nessas cidades, contava o pago no lugar do liquidado.
- **Entidades privadas** = modalidade 50 (instituições privadas sem fins lucrativos), 60 (com fins lucrativos) e
  67 (PPP). Dentro da 50, o elemento 85 é o contrato de gestão das OS; o resto, convênios e contratos com Santas
  Casas, filantrópicos, APAEs e também OS que a prefeitura lança no elemento 39. Por isso a página soma tudo.
- **Servidores** = grupo 1 (pessoal e encargos), sem o elemento 34 (terceirização).
- A conta de cada cidade é conferida com a DCA (Anexo I-E): o liquidado da saúde tem de ficar entre o pago e o
  empenhado, com 2% de folga. Quem não bate sai (uma das duas prestações de contas está errada e não dá para saber
  qual). Também ficam de fora as prefeituras que não mandaram a MSC de dezembro e o Distrito Federal.
- "Menos de R$ 1 de cada R$ 100" é o corte de "quase nada" (parte privada abaixo de 0,5%).

**Desde quando.** A MSC começa em 2019. Para não baixar 7 anos de 5.570 cidades, a série usa um painel: as cidades
com mais de 100 mil habitantes que mandaram a MSC de todos os anos de 2019 a 2025. As que passam da metade em 2025
são baixadas também, para saber se já passavam em 2019.

**Quem recebe.** Os tribunais de contas de 13 estados, o TCM-SP, o Contas Rio e, em Goiás, os portais de 166
prefeituras publicam o que cada prefeitura pagou a cada fornecedor (`pagamentos.py` e os coletores de cada estado). O pipeline guarda os 15 maiores fornecedores de cada
prefeitura. Desses, entram os cujo CNPJ (pela raiz, os 8 primeiros dígitos) está no CNES:

- como dono ou mantenedor de um estabelecimento sem fins lucrativos (natureza jurídica 3xxx);
- como empresa (natureza 2xxx), só se pelo menos um terço das unidades dela atende pelo SUS. Isso tira, por
  exemplo, a companhia de saneamento e a de energia, que têm ambulatório próprio, e o plano de saúde dos servidores.
  Empresas públicas e de economia mista (2011, 2038) ficam de fora;
- como CNPJ de uma unidade pública (natureza 1xxx) diferente do CNPJ da mantenedora: é o de quem administra a
  unidade, quase sempre uma OS ("administra unidades da prefeitura"). Fundações estatais de direito privado, como
  a de Curitiba, também caem aqui.

O valor de cada entidade é **tudo** o que a prefeitura pagou a ela no ano, de qualquer área, não só saúde.

## A série de 2019 a 2025 não mede crescimento

No painel das cidades com mais de 100 mil habitantes, a parte lançada como entidade privada sobe de 18% (2019) para
34% (2025). Mas a conta de "serviço contratado" (3.3.90.39, aplicação direta) cai de 31% para 22% no mesmo período,
e a soma das duas fica entre 49% e 56%. O elemento 85 (contrato de gestão) não aparece nas MSC de 2019 a 2021 e passa
a 23% da saúde do painel em 2022. Até 2021, muitas prefeituras lançavam o pagamento à OS ou à Santa Casa como serviço
contratado. Exemplo do `resultados.json` (`serie.exemplo_troca_de_conta`): São Bernardo do Campo lançou R$ 875 mi
como serviço contratado em 2019 e R$ 1,36 bi como entidade privada em 2025, com o serviço contratado caindo para
R$ 49 mi. Como o 3.3.90.39 também tem exames, aluguel e limpeza, não dá para separar quanto da subida é real. A página
mostra as duas contas juntas e não afirma crescimento.

## Limites

- **Não mede resultado.** A conta é de dinheiro. Não diz se o atendimento de uma OS é melhor ou pior, nem se sai
  mais caro do que a prefeitura fazendo sozinha.
- **Só o dinheiro da prefeitura.** O que o governo do estado paga direto a hospitais (regionais, Santas Casas) não
  entra.
- **OS e Santa Casa misturadas.** A separação depende de como cada prefeitura lança o contrato de gestão.
- **O nome de quem recebe só em 14 estados** (AC, AM, CE, ES, GO, MG, PB, PE, PR, RJ, RS, SC, SP, TO) e só entre os 15
  maiores fornecedores de cada prefeitura. Os pagamentos por credor da Bahia e dos outros estados ainda não
  estão no site.
- **Salários.** O que uma OS paga a médicos e diretores não está em base pública nacional. Para saber, só com
  pedido de acesso à informação à prefeitura, à OS ou ao tribunal de contas.
