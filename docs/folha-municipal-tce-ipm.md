# Folha dos eleitos nos Tribunais de Contas, para os órgãos com portal da IPM

**Pergunta:** os portais da IPM (`<cidade>.atende.net`) pedem captcha para mostrar a folha. Os Tribunais de Contas
do PR, SC, RS, MG e ES publicam, sem captcha, quanto ganham por mês o prefeito, o vice e os vereadores desses
municípios?

**Pesquisa feita em 04/12/2026**, nos sites oficiais de cada tribunal. Nada foi coletado para o projeto ainda; os
arquivos baixados para conferir ficaram fora do repositório e os que traziam CPF foram apagados.

## Os órgãos com portal da IPM

No `pipeline/referencia/folha-municipal/orgaos.csv`, 401 órgãos têm `empresa` = `ipm` ou `outra:ipmbrasil.org.br`:

| UF | Órgãos | Municípios | Prefeituras | Câmaras |
|---|---|---|---|---|
| SC | 207 | 115 | 110 | 97 |
| PR | 89 | 47 | 42 | 47 |
| RS | 76 | 42 | 40 | 36 |
| MG | 23 | 14 | 13 | 10 |
| SP | 4 | 3 | 3 | 1 |
| ES | 1 | 1 | — | 1 (Serra) |
| BA | 1 | 1 | — | 1 (Cândido Sales, diário oficial da IPM) |

## Resposta curta

| Tribunal | Onde | Nome? | Valor por pessoa e mês? | Até quando | Login ou captcha | Órgãos IPM que cobre |
|---|---|---|---|---|---|---|
| **TCE-PR** | Portal Informação para Todos, "Download de Dados", tema Despesas | Não | **Prefeito e vice, sim** (bruto empenhado). **Vereadores, só o total da Câmara** | out/2026 | Nenhum | **89** (47 municípios) |
| TCE-SC | Só o Farol (painel Qlik) | — | — | — | Painel; e hoje todo site do TCE-SC nos responde 403 | 0 |
| TCE-RS | Dados abertos, "Despesa orçamentária por empenhos" | Não | Não: "Subsídios" junta prefeito, vice e secretários; na Câmara, total | fev/2026 | Nenhum | 0 por pessoa |
| TCE-MG | Portal de dados abertos (SICOM) | ? | ? | ? | **reCAPTCHA** em toda consulta | 0 |
| TCE-ES | dados.es.gov.br, área temática Pessoal | Sim | Sim (por rubrica) | set/2026 | Nenhum | 1 (Câmara de Serra) |

Ou seja: **só o PR resolve uma parte**, e com duas limitações (sem nome; vereadores só em total). SC, RS e MG não
resolvem. O ES já é fonte conhecida do projeto, mas só há um órgão IPM lá.

## TCE-PR

**Onde:** `https://pit.tce.pr.gov.br/Dados/DadosConsulta/Consulta` (Portal Informação para Todos, "Download de
Dados"). Escolhe-se município e ano; a página lista um zip por tema. O de despesas segue o padrão
`https://pit.tce.pr.gov.br/Arquivos/<ano>/<ano>_<código>_Despesa.zip`, em que `<código>` é o IBGE sem o dígito
final (Apucarana, IBGE 4101408 → `410140`). A lista de municípios e anos (2013 a 2026) vem no próprio formulário.
Os arquivos são refeitos uma vez por semana, com o que as prefeituras e Câmaras mandam ao tribunal pelo SIM-AM.

**O que tem:** o zip traz XMLs de empenho, liquidação e pagamento de todas as entidades do município (prefeitura,
Câmara, autarquias, fundos). O plano de contas do TCE-PR separa o subsídio dos eleitos no elemento 3.1.90.11,
desdobramento 75:

| `cdDetalhamento` | `dsDesdobramento` |
|---|---|
| 01 | Subsídios do prefeito |
| 02 | Subsídios do vice-prefeito |
| 03 | Subsídios dos vereadores e presidente da câmara |

O desdobramento 74 ("Subsídios (exceto agentes políticos)") é de secretários e não entra.

Conferido em Anahy (2025 e 2026) e Apucarana (2026). Exemplo, Anahy, 2026: prefeito R$ 11.900,00 por mês, vice
R$ 5.500,00, Câmara R$ 32.900,00 por mês para todos os vereadores. Apucarana: prefeito R$ 31.205,74; vice
R$ 15.602,00; Câmara cerca de R$ 137 mil. Nos dois, o último mês era **outubro de 2026**.

**Limites:**
- **Sem nome.** O credor do empenho é a própria prefeitura ou Câmara (CNPJ), não a pessoa. O nome teria de vir de
  outra fonte (os eleitos do TSE, por exemplo).
- **Vereadores só em total.** Um empenho por mês para a Câmara toda, com o presidente junto. Não dá o valor de cada
  vereador; no máximo uma média (total ÷ cadeiras), que esconde o adicional do presidente.
- **É o valor empenhado, bruto.** Não há líquido. Alguns meses vêm maiores (Anahy, jan e set/2026) porque o empenho
  junta acerto, férias ou troca de pessoa; não dá para separar só com esse arquivo.
- **Mês:** sai da data do empenho (o histórico também diz "ref. Janeiro de 2025"). Quase sempre bate com o mês da
  folha, mas não é garantido.
- CPF: nos arquivos de liquidação e pagamento o CPF aparece mascarado (`***.365.***-**`). Não precisamos dele.

**Cobertura:** o arquivo é por município, com todas as entidades, então cobre as 89 linhas IPM do PR: prefeito e
vice nas 42 prefeituras, e o total dos vereadores nas 47 Câmaras. Vale para os 399 municípios do PR, não só os da IPM.

**Outros conjuntos do TCE-PR, conferidos e sem folha:** o portal de dados abertos
(`servicos.tce.pr.gov.br/servicos/srv_dados_abertos.aspx`) só tem Mural de Licitações e Obras. O PIT não tem painel
de folha; o painel de Diárias traz nome e cargo de quem viajou, mas não o salário. O SIAP (atos de pessoal, que
recebe a folha) é só para os órgãos fiscalizados, com login.

## TCE-SC

- Não há dados abertos de pessoal dos municípios. A folha que o tribunal recebe (e-Sfinge) só aparece no **Farol**,
  um painel Qlik (`paineistransparencia.tce.sc.gov.br`). O levantamento de 22/11
  (`docs/levantamento-mandatos-locais.md`) já tinha visto ali lista nominal sem valor e pagamentos agregados.
- O Farol é o painel da falha de segurança avisada ao TCE-SC em 24/11. Por isso não o abri de novo.
- Hoje, todos os endereços do TCE-SC (`www.tcesc.tc.br`, `www.tce.sc.gov.br`, `servicos.tce.sc.gov.br`,
  `paineistransparencia.tce.sc.gov.br`) respondem **403** às nossas chamadas. Pode ser bloqueio do nosso endereço
  depois do aviso; não fiquei testando.
- A busca na web não achou outro lugar (nem no dados.sc.gov.br) com a folha dos municípios de SC.

**Cobertura: 0 dos 207 órgãos de SC.** Para SC, sobra a LAI ao TCE-SC (já estava na lista de pedidos que mais
rendem) ou os portais da IPM com o captcha passado à mão.

## TCE-RS

**Onde:** `https://dados.tce.rs.gov.br` (CKAN). Os conjuntos são só contábeis: balancete de despesa, de receita, de
verificação, empenhos, licitações e contratos. Não há folha nem pessoal.

**Empenhos** (`despesa-orcamentaria-por-empenhos-<pm|cm>-de-<cidade>-<ano>`, arquivo
`https://dados.tce.rs.gov.br/dados/municipal/empenhos/<ano>/<código>.csv.zip`): conferido em Barra do Guarita
(prefeitura e Câmara), Carazinho, Cruz Alta e Estrela, todos com portal da IPM.
- Prefeituras: o subsídio fica na rubrica 3.1.90.11.74 "Subsidios", que junta prefeito, vice e secretários, espalhada
  pelas secretarias. O credor é a pessoa que responde pela folha, não o eleito. Barra do Guarita nem usa essa rubrica.
  Não dá para separar o prefeito.
- Câmaras: a mesma rubrica traz o total dos vereadores por mês (Barra do Guarita: R$ 33.212,00 em jan/2026), como o
  levantamento de novembro já tinha visto.
- Atraso: o arquivo de 2026, atualizado em 08/11/2026, só tinha janeiro e fevereiro.

**Atenção, CPF:** a coluna `cnpj_cpf` traz o **CPF completo** de credores pessoas físicas (em Carazinho, 853 CPFs
válidos em 2026). Não guardei nada: as cópias baixadas para conferir foram apagadas. Fica o aviso, como no caso da
STS. Isso é do TCE-RS (dados abertos oficiais), não da IPM.

**Cobertura: 0 dos 76 órgãos do RS** com valor por pessoa. Com o total da Câmara, as 36 Câmaras teriam uma média
por vereador, e mais atrasada que a do PR.

## TCE-MG

- Portal de dados abertos: `https://dadosabertos.tce.mg.gov.br` (dados do SICOM). Toda consulta passa pela API
  `arabiasaudita.tce.mg.gov.br:8443/TCEMG-proxy-web/publico/apimoci/dados-abertos/`, que responde **401** e abre um
  **reCAPTCHA** de login. Conferido no código da página e com uma chamada à API (401).
- "Fiscalizando com o TCE" (`fiscalizandocomtce.tce.mg.gov.br`) usa o mesmo proxy e mostra o gasto com pessoal
  somado por município, não por pessoa.
- Detalhe técnico: o site de dados abertos não envia o certificado intermediário (Sectigo OV R36); para conferir, baixei
  esse certificado da Sectigo e validei a conexão com ele, sem desligar a verificação.

**Cobertura: 0 dos 23 órgãos de MG** sem captcha. O caminho continua sendo a LAI ao TCE-MG (já estava na lista).

## TCE-ES

Já era fonte conhecida (`docs/levantamento-mandatos-locais.md`): `https://dados.es.gov.br/dataset/area-tematica-pessoal`,
sem login nem captcha.
- "Vínculo" (um CSV por trimestre, `;`, latin-1): nome, unidade, cargo, tipo de vínculo ("Eletivo"), ano e mês.
  O de 2026, 3º trimestre (atualizado em 04/12/2026), tem a **Câmara Municipal de Serra** com 27 nomes de cargo
  "VEREADOR - SERRA" e vínculo "Eletivo" em jul, ago e set/2026 (o número passa das cadeiras; deve incluir
  suplentes que assumiram).
- "Vantagens e descontos" (zip por semestre, de 2019 a 2026): os valores por rubrica e mês, ligados ao vínculo.
- CPF: vem mascarado em todas as linhas.

**Cobertura: 1 órgão IPM** (Câmara de Serra), com nome e valor por mês. Os outros 77 municípios do ES também estão
lá, então um robô do TCE-ES serviria para o estado todo, não só para a IPM.

## SP e BA

Fora do pedido. O levantamento de novembro diz que o TCE-SP não publica a folha dos municípios ("Mapa das Câmaras"
só traz custo e número de vereadores) e que o TCM-BA pede reCAPTCHA em cada consulta. A Câmara de Cândido Sales (BA)
está marcada como IPM por publicar no diário oficial da IPM, não pelo Atende.Net.

## Se formos para a fase 2

Só o PR rende um robô. Pontos para decidir antes:
1. **Nome do eleito.** O TCE-PR não dá o nome. Juntar com os eleitos de 2024 do TSE (prefeito e vice de cada
   município)? Sem isso, a linha sai com o cargo e o valor, sem nome.
2. **Vereadores.** Guardar o total mensal da Câmara (e a média por cadeira, avisando que é média) ou deixar as
   Câmaras do PR como "sem-eleitos por pessoa"? Hoje o formato do projeto (`comum.Linha`) é um eleito por mês.
3. **Alcance.** O arquivo do TCE-PR tem os 399 municípios do PR. O robô pode cobrir só os 89 órgãos da IPM ou todo
   o PR (e servir para conferir os outros robôs).
4. **Bruto empenhado, sem líquido**, com meses inflados por acertos.

## Fontes

- TCE-PR, Download de Dados: https://pit.tce.pr.gov.br/Dados/DadosConsulta/Consulta
- TCE-PR, dados abertos: https://www.tce.pr.gov.br/transparencia/dados-abertos-tce-pr.htm e
  https://servicos.tce.pr.gov.br/servicos/srv_dados_abertos.aspx
- TCE-SC, notícia do Farol: https://www.tcesc.tc.br/farol-tcesc-reune-dados-sobre-servidores-estaduais-e-municipais
- TCE-RS, dados abertos: https://dados.tce.rs.gov.br
- TCE-MG, dados abertos: https://dadosabertos.tce.mg.gov.br
- TCE-ES (dados.es.gov.br): https://dados.es.gov.br/dataset/area-tematica-pessoal
- Levantamento anterior: `docs/levantamento-mandatos-locais.md`
