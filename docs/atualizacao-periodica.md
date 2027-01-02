# Atualização periódica dos dados

Objetivo: todos os dados do site se atualizam sozinhos, de tempos em tempos. Este documento diz, para cada fonte, como
ela chega ao site hoje, o que ainda depende de alguém e o plano para automatizar o resto. Leitura do `origin/main` em
16/12/2026 (commit `aed7d0a8`). Complementa o [docs/rodar-a-mao.md](rodar-a-mao.md), que traz o passo a passo das
cargas à mão.

## Como os dados chegam ao site hoje

- **Publicação diária** (`publicar.yml`, 6h de Brasília e a cada push na `main`): roda `.github/scripts/dados.sh`, que
  chama uns 60 comandos do pipeline em quatro filas. Uns baixam a fonte de novo todo dia; outros rodam com
  `--sem-baixar` e só copiam a **cópia de referência** guardada em `pipeline/referencia/`. Para estes, o dado só muda
  quando alguém (pessoa ou outro workflow) atualiza a cópia.
- **Workflows mensais ou semanais**: baixam a fonte, guardam o bruto (no B2 ou num release do GitHub) e abrem um
  pull request em rascunho com a cópia de referência nova, para conferir antes de ir ao ar.
- **Caixa `claude-browser`** (servidor de casa; sai para a internet com IP do Brasil; 2 núcleos, 8 GB de memória,
  50 GB livres): hoje só um timer de dados, `supersalarios-ce-al-pi` (dia 24), que baixa e sobe o cache para um release;
  o workflow do dia 25 monta e abre o PR. Os outros timers da caixa são do agente Sua Cidade, do Lean e do LinkedIn,
  que não geram dados do site.
- **Espelho** (`dados.orcamentobrasileiro.com.br`, B2 + Cloudflare): Parquet e pastas versionadas que as páginas leem
  no navegador (exploradores, mapa das emendas, folha municipal). Os segredos `B2_KEY_ID`, `B2_APPLICATION_KEY`,
  `CF_PURGE_TOKEN` e `CF_ZONE_ID` estão gravados no GitHub.

"Última carga" é a data do último commit da cópia de referência no `origin/main` (pode ser a data do merge, não a do
download).

## Inventário por fonte

### Já rodam sozinhas

| Comando (`uv run …` em `pipeline/`) | Fonte | A fonte atualiza | Onde roda |
| --- | --- | --- | --- |
| `orcamento` | Portal da Transparência, despesa do orçamento federal (CSV do Explorer) | todo dia | publicar (diário) |
| `cidades`, `mapa` | SICONFI (DCA, RREO e RGF de estados e prefeituras); FINBRA antigo pelo release `dados-siconfi` | anual (DCA) e bimestral | publicar |
| `rreo` | SICONFI, RREO do ano em andamento | a cada bimestre | publicar (estados) + `bimestral.yml` (prefeituras, dias 1 e 31 e toda segunda) |
| `divida`, `pessoal`, `minimos` | SICONFI, RGF Anexos 1 e 2 e RREO Anexo 14 | anual, com entregas atrasadas | publicar (estados) + `rgf-prefeituras.yml` (prefeituras: segundas de mar–jul, dia 1 nos outros meses) |
| `divida-federal`, `juros`, `credito-publico`, `capag` | Tesouro, Banco Central (SGS), FRED, Tesouro Transparente | mensal | publicar |
| `contas-federal` | Banco Central e Resultado do Tesouro (RTN) | mensal | publicar |
| `tesouro-bc` | Banco Central (balancete mensal e SGS) + `tesouro-bc-manual.json` | mensal; a parte à mão é anual | publicar — **misto** (ver "Dados digitados à mão") |
| `gasto-obrigatorio` | RTN + `gasto-obrigatorio-manual.json` | mensal | publicar — **misto** |
| `previsoes-orcamento` | Banco Central (PIB e IPCA) + `previsoes-orcamento-manual.json` | anual; a parte à mão é de setembro e abril | publicar — **misto** |
| `estado-pb 2025` | Governo da Paraíba | ano fechado | publicar (ano fixo no `dados.sh`) |
| `estado-mg 2025` | Governo de Minas | ano fechado | publicar, mas **a fonte vem incompleta desde 21/11/2026** (primeiro só o cabeçalho; em 30/12, a lista de municípios com uma cidade só): o programa recusa e fica a última versão boa |
| `ideb`, `escolas`, `matriculas`, `saneamento` | INEP e Censo 2022 | anual | publicar (se o INEP recusar, cópia de referência) |
| `analfabetismo` | IBGE: PNAD Contínua (estados e Brasil) e Censos 2010 e 2022 (cidades) | a PNAD é anual, no meio do ano; o Censo não muda | publicar (se o IBGE recusar, cópia de referência). Ainda não aparece em nenhuma página |
| `gasto-federal 2025`, `fluxo 2025` | Portal da Transparência e Compras.gov.br | ano fechado | publicar (ano fixo) |
| `populacao`, `previdencia` | IBGE, Ministério da Previdência (ISP-RPPS) | anual | publicar |
| população dos valores por morador (`moradores.py`, dentro de `cidades`, `mapa` e `rreo`) | IBGE, estimativas (tabela 6579) | anual, no fim de agosto | publicar; se o IBGE recusar, a última cópia (`pipeline/referencia/moradores.json`) |
| `emendas` | CGU, arquivo "Emendas Parlamentares" | todo dia | publicar (os números por cidade; o explorador é à mão, abaixo) |
| `saude`, `seguranca` | DATASUS (mortalidade infantil), homicídios | anual | publicar |
| `rfb`, `icms`, `irpf`, `inss` | Receita Federal, SEFAZ-SP, INSS | anual ou mensal | publicar |
| `federal 2025` | Portal da Transparência (transferências) + somas do Bolsa Família e do BPC em `referencia/beneficios/` | ano fechado | publicar — **misto**: Bolsa Família e BPC são à mão (captcha) |
| `obras-paradas --atualizar` | Transferegov (convênios) sobre a lista do TCU | todo dia / semestral | publicar — **misto**: a lista do TCU é exportada à mão |
| `saiu-voltou` | junta saídas acima + PIB do IBGE | — | publicar |
| `contratos`, `explorador-contratos` | PNCP | todo dia (o ano fecha em março) | `contratos.yml` (segundas de jan–abr; bruto e Parquet no B2, PR) |
| `supersalarios` | DadosJusBr | mensal | `supersalarios.yml` (dia 20, PR) |
| `supersalarios-legislativo` | Câmara, Senado, TCU | mensal | `supersalarios-legislativo.yml` (dia 22, PR) |
| `supersalarios-municipios` | TCE-PB | mensal | `supersalarios-municipios.yml` (dia 23, PR) |
| `supersalarios-estados` | portais dos estados | mensal | `supersalarios-estados.yml` (dia 25, PR); CE, AL e PI pela caixa (dia 24) |
| `precos-pncp`, `precos` | PNCP, Compras.gov.br, LicitaCon (TCE-RS) | todo dia | `precos.yml` (segunda, PR) |
| `politicos` | Câmara, Senado, seis Assembleias, emendas | mensal | `politicos.yml` (dia 5, PR) — **misto**: a parte do TSE é à mão |
| `duas-esferas` | emendas federais (explorador) | mensal | `politicos.yml`, junto com `politicos` — a lista de quem mudou de esfera (`FOI_ESTADUAL` e `FOI_FEDERAL`) é à mão |
| `painel-tcu-emendas` (em construção) | Painel de Transferências e Emendas do TCU (Power BI) | ~mensal | outra sessão, ramo `claude/funny-volhard-bc9107`: Actions toda quinta, bruto no B2 numa pasta por atualização, tratado em `explorador/` |
| `emendas-apoio` | CGU, apoiamento de emendas parlamentares (quem apoiou cada emenda de comissão) | toda semana | `emendas-explorador.yml` (terça, no mesmo PR do explorador; só a cópia de referência, nada no B2) |
| `emendas-pix-notas` | Transferegov, relatórios das emendas Pix (API pública) | todo dia | `emendas-pix-notas.yml` (dia 5; bruto, Parquet e uma ficha por cidade no B2, PR) |

`boletim.yml` (dia 27) manda o e-mail de quem segue uma cidade; não gera dado.

### Dependem de alguém

| Comando | Fonte | A fonte atualiza | Última carga | Por que é à mão |
| --- | --- | --- | --- | --- |
| `explorador-emendas` | CGU, "Emendas Parlamentares" (o mesmo zip que `emendas` baixa todo dia no GitHub) + `fns-destinos.json.gz` e `comissao-destinos.json.gz` | todo dia | 01/12 | os Parquet vão ao bucket à mão (`espelho`, que pede o OK) |
| `emendas-mapa` | Parquet do explorador de emendas + APIs da Câmara e do Senado (fotos) | todo dia | 01/12 | depende do explorador; a pasta versionada vai ao bucket à mão |
| `folha-municipal coletar/publicar` e `folha-municipal-site` | portais de folha de prefeituras e Câmaras (354 robôs) | mensal | 15/12 | horas de coleta; portais que só respondem do Brasil ou têm Cloudflare; **15 robôs resolvem captcha** (ver "Pontos de atenção") |
| `supersalarios-federal` | Portal da Transparência: folha SIAPE, honorários e jetons | mensal | 22/11 | o Portal pede captcha depois de alguns downloads; o comando para e completa em outra rodada |
| `defesa` | orçamento (Explorer), RREO da União, folha dos militares (3 zips do Portal), Banco Mundial | mensal (folha); anual (o resto) | 04/12 | três zips do Portal, que bloqueia download em série; os anos antigos ficam em `defesa-manual.json` (fixo) |
| `receitas-uniao` | Portal da Transparência, "Receitas" (um zip por ano, ~25 MB) | todo dia | 20/11 | sem motivo técnico: o comando já baixa de novo o ano corrente depois de 7 dias; só nunca entrou num workflow |
| `bndes` | BNDES (~1,3 GB) + cadastro de CNPJ da Receita (~1,3 GB) | mensal | 23/11 | arquivos grandes; o WebDAV da Receita **não responde ao GitHub** (`testar-fontes.yml`, 22/11) |
| `divida-ativa` | PGFN (~1,5 GB) + cadastro de CNPJ (~6,7 GB) | trimestral | 23/11 | idem: a Receita não responde ao GitHub |
| `beneficios-fiscais` | Dirbi da Receita (~1,6 GB) + cadastro de CNPJ + PGFN | semestral | 23/11 | idem; os Parquet vão ao bucket |
| `emendas-estaduais` | portais dos 26 estados e do DF (painéis Power BI, planilhas, APIs, PDF) | trimestral: caixa (dia 10 de jan, abr, jul e out) + `emendas-estaduais.yml` (dia 11, PR); **falta instalar o timer na caixa** | 24/12 | alguns portais só respondem do Brasil |
| `emendas-mapa-estadual` | as linhas lidas por `emendas-estaduais` + fotos de urna do TSE (2022) | trimestral, no mesmo `emendas-estaduais.yml` | 24/12 | a pasta versionada vai ao bucket antes de o PR entrar; **falta o primeiro envio** |
| `obras-paradas` (lista do TCU) | Painel de Obras Paralisadas do TCU (Power BI embutido) | semestral (abr e out, publicadas ~3 meses depois) | 27/11 | sem arquivo: a tabela é exportada à mão no navegador |
| `obras-tcesp` | Painel de Obras do TCE-SP (Pentaho, JSON) | contínuo | 27/11 | responde vazio aos servidores do GitHub |
| `pagamentos [--uf XX]` | TCE-PB, AC, AM, CE, ES, MG, PE, PR, RS, SC, SP, TO | anual (ano fechado) | 20/11 a 02/12 | arquivos de 0,2 a 2 GB, horas de API; AC, SC, PE, SP e RS só do Brasil; **MG tem verificação anti-robô** |
| `estado-pr 2025`, `estado-sc 2025` | portais do PR e de SC (folha) | ano fechado | 21/11 | servidor do PR trava em série; SC leva 45 s por mês; o ano não muda |
| `unidades-saude` | CNES, SIH, SIA (~28 GB), SISAB, SI-PNI, cobertura da APS | mensal, com meses de atraso | 21/11 | o SIA levaria ~10 h do GitHub; a API da cobertura não responde ao GitHub |
| `internacoes` | SIH (FTP do DATASUS, ~10 GB/ano), espelhado em `brutos/datasus/sih/` | mensal, com meses de atraso | 01/12 | só lê ano inteiro; ~10 GB lidos e apagados |
| `saude-entidades` | MSC de dezembro de cada prefeitura (SICONFI) | anual | 29/11 | ~3 h a 1 consulta por segundo |
| `onibus-area` | MSC de dezembro (SICONFI), só as cidades que podem ter o ônibus noutra área | anual (DCA até maio) | 01/01/2027 | ~10 min depois do `saude-entidades`; 1 consulta por segundo |
| `caminho-impostos` | DCA (cache do SICONFI), RTN, gastos tributários da Receita | anual (DCA até maio) | 21/11 | ano fixo em 2025 no código |
| `politicos --tse` | TSE (candidaturas, bens, votos, ~2 GB) | a cada eleição | 23/11 | só depois de eleição; **o código lê só 2018 e 2022** |
| `federal 2025 --beneficios` | Portal: zips do Bolsa Família e do BPC (~6,5 GB/ano) | mensal | 19/11 (só 2025) | **captcha** em downloads seguidos: o Guilherme baixa no navegador |
| `finbra` | FINBRA no SICONFI (anos antigos) | — | release | **captcha**; só serve para refazer anos antigos |
| `rodovias` | Base Cartográfica do IBGE (355 MB) | raramente | 29/11 | o traçado das BRs quase não muda |
| `fns` | Fundo Nacional de Saúde (2016–2024) | anos fechados | 01/12 | não precisa repetir: desde 2025 o Portal já traz a cidade |
| `comissao-destino` | CGU: lista de apoio das emendas de comissão e pagamentos por favorecido (2022–2024), com a sobra das planilhas do `fns` | anos fechados | 31/12 | só repetir se o `explorador-emendas` avisar que o Portal mudou os pagamentos ao Banco do Brasil |

### Dados digitados à mão (só existem em PDF ou em lei)

| Arquivo | Página | O que é digitado | Fonte e ritmo |
| --- | --- | --- | --- |
| `referencia/regra-fiscal.json` (`regra-fiscal`) | /regra-fiscal | limite, meta, descontos, gasto segurado; o máximo menor para quando a dívida sobe (`regra.freio`) | Relatório de Avaliação de Receitas e Despesas Primárias (PDF, a cada 2 meses) e LDO (anual); o máximo menor é da Emenda Constitucional 143/2026 |
| `referencia/impostos-renuncias.json` (`impostos-renuncias`) | /impostos/carga-e-renuncias | carga por esfera, base e imposto; renúncias por tributo | boletim da carga tributária do Tesouro e anexo de renúncias do PLDO (PDF, abril) |
| `referencia/gasto-obrigatorio-manual.json` | /gastos-obrigatorios | benefícios do INSS por faixa, salário mínimo, valor mínimo do Bolsa Família, custo de cada R$ 1 de aumento | Boletim Estatístico da Previdência (mensal); decreto do mínimo (fim de dezembro: pôr o valor em `valores`, e a previsão do projeto some da página sozinha); decreto do Bolsa Família, quando sai; Anexo de Riscos Fiscais (anual) |
| `referencia/previsoes-orcamento-manual.json` | /previsoes | aposta do projeto, previsões antigas, sensibilidade, o que o Congresso mudou | informativo das consultorias (setembro), PLDO (abril) |
| `referencia/tesouro-bc-manual.json` | /tesouro-e-banco-central | resultado do BC e o que vai ao Tesouro | demonstrações financeiras anuais do BC (PDF) |
| `referencia/defesa-manual.json` | /defesa | anexo 14 do RREO antes de 2023 | fixo (anos passados) |
| `politicos_estaduais.py` (`SUBSIDIO_GOVERNADOR`, `SAIDA_GOVERNADOR`) | /politicos | salário e saída dos governadores | leis estaduais, quando mudam |

## Inventário por página

O que cada página lê e de qual comando vem. "Situação" segue as tabelas acima: **sozinho**, **misto** (parte à mão) ou
**à mão**. As páginas leem `site/public/data/…` (gerado na publicação, fora do git) e, nos exploradores, Parquet e
pastas do espelho, pelo DuckDB no navegador. Nenhuma página lê `pipeline/referencia/` direto.

### Páginas gerais

| Rota | Comandos | Situação |
| --- | --- | --- |
| `/`, `/explorer`, `/orgaos`, `/busca.json`, `/aprenda/*` | `orcamento` (+ `supersalarios-federal`, `supersalarios-legislativo` em `/orgaos`) | sozinho (os dois supersalários: federal à mão) |
| `/receitas` | `receitas-uniao` | **à mão** |
| `/contas` | `contas-federal`, `fluxo`, `divida-federal`, `mapa`, `rreo`, `inss`, `cidades` | sozinho (`fluxo` com ano fixo) |
| `/divida`, `/juros`, `/credito-publico` | `divida-federal`, `juros`, `credito-publico`, `contas-federal`, `regra-fiscal`, `orcamento` | sozinho; textos com exemplos e a história da Selic digitados no `.astro` |
| `/regra-fiscal` | `regra-fiscal`, `contas-federal`, `divida-federal` | **misto** (regra fiscal digitada a cada relatório bimestral) |
| `/previsoes` | `previsoes-orcamento`, `regra-fiscal` | **misto** |
| `/gastos-obrigatorios` | `gasto-obrigatorio`, `regra-fiscal`, `explorador-emendas`, `emendas` | **misto** |
| `/defesa` | `defesa`, `gasto-obrigatorio` | **à mão** (folha dos militares) |
| `/tesouro-e-banco-central` | `tesouro-bc`, `divida-federal` | **misto** (demonstrações anuais do BC) |
| `/impostos` | `caminho-impostos`, `saiu-voltou`, `divida-ativa`, `beneficios-fiscais`, `cidades` | **à mão** (caminho, dívida ativa, benefícios) |
| `/impostos/carga-e-renuncias` | `contas-federal`, `caminho-impostos`, `impostos-renuncias`, `beneficios-fiscais` | **misto** (carga e renúncias digitadas) |
| `/impostos/reforma` | `caminho-impostos`; calendário da lei em `lib/reforma-tributaria.ts` | **à mão** (texto da lei não muda) |
| `/impostos/empresas` | `beneficios-fiscais` (Parquet no espelho), `bndes` | **à mão** |
| `/contratos` | `explorador-contratos` (Parquet no espelho), `beneficios-fiscais` | sozinho (`contratos.yml`), menos os benefícios |
| `/bndes` | `bndes` | **à mão** |
| `/emendas`, `/emendas/explorar`, `/emendas/buscar` | `explorador-emendas` (Parquet e fichas no espelho), `emendas`, `politicos`, `cidades` | **à mão** (o explorador) |
| `/emendas/mapa` | `emendas-mapa` (pasta versionada no espelho), `politicos` | **à mão** |
| `/emendas/mapa?de=estaduais` | `emendas-mapa-estadual` (pasta versionada no espelho) | trimestral (PR) |
| `/emendas/estados` | `emendas-estaduais`, `cidades` | trimestral (PR) |
| `/obras`, `/obras/paradas`, `/obras/todas`, `/obras/mapa` | `obras-paradas` (com `obras-tcesp` dentro), `fluxo`, `rodovias`, `mapa` | **misto** (lista do TCU e TCE-SP à mão; Transferegov sozinho) |
| `/mapa` | `mapa`, `rreo`, `federal`, `inss`, `rfb`, `icms`, `irpf`, `gasto-federal`; camadas de Ideb, saúde, segurança, saneamento, escolas e emendas montadas no build | sozinho (Bolsa Família e BPC à mão; anos fixos) |
| `/supersalarios` | `supersalarios`, `-federal`, `-estados`, `-legislativo`, `-municipios`, `federal`, `cidades` | sozinho, menos o federal |
| `/politicos`, `/politicos/[uf]/[nome]` | `politicos`, `emendas-estaduais`, `cidades` | **misto** (TSE e emendas estaduais à mão) |
| `/precos`, `/precos/[codigo]` | `precos` | sozinho (`precos.yml`) |
| `/cidades`, `/estados`, `/comparar`, `/dados/fichas/…` | `cidades`, `divida`, indicadores | sozinho |
| quadro do estado em `/transparencia-verificada` ("O que mais conferimos"; a antiga `/quem-publica`, que agora leva para lá) | `lib/quem-publica.ts` (pesquisa de 19 a 21/11/2026), `pagamentos` | **digitado no site** |
| `/glossario`, `/dados` | `lib/glossario.ts`; lista de fontes e links do espelho | digitado no site (não é dado periódico) |

### Páginas de cidade e de estado

`cidade/PaginaCidade.astro`, `PaginaDistritoFederal.astro` e `PaginaEstado.astro` (também
`/governo`). Uma linha por seção.

| Seção | Comando | Situação |
| --- | --- | --- |
| cabeçalho, ficha, áreas, receitas, troca de ano, evolução, cidades do estado | `cidades` | sozinho |
| ano em andamento | `rreo` | sozinho |
| avisos de mínimos, dívida, pessoal | `minimos`, `divida`, `pessoal` | sozinho |
| capag, previdência | `capag`, `previdencia` | sozinho |
| educação, escolas | `ideb`, `matriculas`, `escolas` | sozinho |
| saúde (mortalidade), segurança, saneamento | `saude`, `seguranca`, `populacao`, `saneamento` | sozinho |
| benefícios do INSS | `inss` | sozinho |
| imposto que volta, IR | `icms`, `mapa`, `irpf` | sozinho |
| saiu daqui, voltou | `saiu-voltou` | sozinho (ano fixo) |
| federal aqui | `gasto-federal` | sozinho (ano fixo) |
| estado aqui | `estado-pb`, `estado-mg`, `estado-pr`, `estado-sc` | PB sozinho; MG com a fonte quebrada; PR e SC à mão (ano fechado) |
| contratos | `contratos` | sozinho (`contratos.yml`) |
| preços dos remédios | `precos` | sozinho |
| acima do teto (cidade: FPM; estado: juízes e Executivo) | `supersalarios-municipios`, `federal`, `supersalarios`, `supersalarios-estados` | sozinho |
| emendas federais | `emendas`, `politicos` | sozinho |
| **internações** | `internacoes` | **à mão** (anual) |
| **postos** | `unidades-saude` | **à mão** (anual) |
| **obras paradas** | `obras-paradas` | **misto** |
| **dívida ativa** | `divida-ativa` | **à mão** (trimestral) |
| **BNDES** | `bndes` | **à mão** (mensal) |
| **para quem vai a saúde e a educação** | `saude-entidades` | **à mão** (anual) |
| **origem, pagamentos, sem licitação** | `pagamentos` (por UF) | **à mão** (anual) |
| **emendas estaduais** | `emendas-estaduais` | trimestral (PR) |
| **salários dos eleitos** | `folha-municipal-site` | **à mão** (mensal) |
| frase "quem publica" (estado) | `lib/quem-publica.ts` | digitado no site |

### Análises

Todas as `/analises/*` leem `analises/<slug>/resultados.json`, commitado na raiz do repositório, gerado pelo
`analise-*` de cada uma (algumas com `insumos.json` montado à mão: `pec-ajuste-fiscal`, `trava-beneficios`, `streaming`). Nenhuma
roda na publicação. São estudos com data e ano fixos; não entram no plano de atualização periódica.

| Rota | Comando |
| --- | --- |
| `/analises/emendas-votos` | `analise-emendas-votos --publicar` (insumos no espelho) |
| `/analises/os-saude` | `analise-os-saude` |
| `/analises/emendas-saude` | `analise-emendas-saude` |
| `/analises/folha-ministerios` | `analise-folha-ministerios` |
| `/analises/juro-inflacao` | `analise-juro-inflacao` |
| `/analises/imposto-topo` | `analise-imposto-topo` |
| `/analises/pec-ajuste-fiscal` | `analise-pec-ajuste-fiscal` |
| `/analises/trava-beneficios` | `analise-trava-beneficios` |
| `/analises/streaming` | `analise-streaming` |
| `/analises/emendas-repasses` | `analise-emendas-repasses` (`--baixar` refaz os dados guardados; uns 2 minutos) |
| `/analises/emendas-impacto` | `analise-emendas-impacto` (`--baixar` refaz os dados guardados; uns 15 minutos) |

## Plano

Três formas, escolhidas nesta ordem:

1. **Workflow no GitHub Actions**, no modelo do `contratos.yml`: baixa, guarda o bruto no B2 (`brutos/…`), grava o
   tratado em `explorador/` quando for Parquet, limpa o cache da Cloudflare e abre um PR em rascunho com a cópia de
   referência. Só a `main` grava no bucket e abre o PR; em outro ramo o resultado fica como artefato.
2. **Timer na caixa `claude-browser`**, quando a fonte recusa o GitHub (só responde do Brasil, arquivo grande demais
   para o runner). No molde do `supersalarios-ce-al-pi`: a caixa só baixa e sobe o bruto (B2 ou release); um workflow
   do GitHub monta o arquivo e abre o PR. A caixa não faz commit e não publica nada sozinha.
3. **Não automatizar**, quando o dado só existe em PDF, precisa de captcha ou de verificação anti-robô. Aí o
   automático é só o **lembrete**: um workflow que olha a página da fonte e abre uma issue quando sai documento novo.

Ordem: primeiro o que mais aparece no site e mais fica para trás. Cada item é um PR em rascunho.

| # | O quê | Como | Ritmo | Por que nesta posição |
| --- | --- | --- | --- | --- |
| 1 | **Explorador e mapa das emendas** (`explorador-emendas` + `emendas-mapa`) | Actions, `emendas-explorador.yml`: `emendas` (baixa o zip da CGU), `explorador-emendas`, `emendas-mapa --sem-fotos` (fotos novas só quando aparecer autor novo); Parquet e pasta versionada para `explorador/` no B2, limpeza do cache, PR com os dois resumos | semanal (segunda) | /emendas, /emendas/mapa e a página de cada político leem do bucket; a CGU muda todo dia e o explorador está parado desde 01/12. Tudo já roda no GitHub (o zip é baixado lá todo dia) |
| 2 | **Receitas da União** (`receitas-uniao`) | publicação diária: trocar `--sem-baixar` por `pipe_ref` com a cópia de referência (o comando já rebaixa o ano corrente a cada 7 dias) | diário | /receitas fica com o ano corrente parado; é a mudança menor de todas |
| 3 | **Ano fechado automático** no `dados.sh` (`estado-pb`, `estado-mg`, `gasto-federal`, `fluxo`, `federal`) e nos `ANO = 2025` de `caminho_impostos.py`, `saiu_voltou.py` e `pagamentos.py` | uma variável `ANO_FECHADO` (o ano anterior a partir de março, quando as fontes já fecharam; antes disso, dois anos atrás), com a cópia de referência se o ano novo ainda não tiver dado | — | sem isso, em 2027 as páginas de cidade continuam em 2025 para sempre |
| 4 | **Folha municipal** (salário do prefeito e dos vereadores) | timer na caixa, dia 10: `folha-municipal coletar` com **todos os robôs**, mas sem as chaves do CapSolver e do Bright Data no ambiente (o órgão que precisa de captcha falha e fica com a última coleta), sobe `data/folha-municipal/` para o B2 numa pasta por coleta; workflow no GitHub roda `folha-municipal publicar` + `folha-municipal-site` e abre o PR com `espelho.json` e `site.json` | mensal | a seção aparece em toda página de cidade; hoje a coleta é à mão no dia 10. A caixa tem IP do Brasil (portais que recusam o exterior) |
| 5 | **Defesa** (`defesa`) | Actions, `defesa.yml`: três zips do Portal por mês (o bloqueio é para download em série; três por mês passam), `--sem-folha` se o Portal recusar; PR com `defesa.json` | mensal (dia 15) | /defesa mostra a folha de um mês fixo |
| 6 | **Acima do teto no Executivo federal** (`supersalarios-federal`) | Actions no molde do `supersalarios.yml` (cache no release), em três dias seguidos (12, 13 e 14): cada rodada baixa os meses que faltam e **para quando o Portal pede captcha**, sem tentar resolver; a do dia 14 abre o PR | mensal | é a única dos "acima do teto" que não roda sozinha |
| 7 | **BNDES** (`bndes`) | caixa, dia 20: baixa BNDES e o cadastro de CNPJ, lê e apaga; sobe os agregados (sem pessoa física) para o release `dados-bndes`; workflow monta e abre o PR | mensal | /bndes e a seção da cidade; a Receita recusa o GitHub |
| 8 | **Obras paradas do TCU** (lista) | testar a leitura pelo token que o próprio painel entrega (`paineis.tcu.gov.br/…/getembedinfo?painel=obrasparalisadas` → API do Power BI, como em `powerbi.py`); se responder, `obras-paradas.yml` mensal que só roda quando aparece data-base nova; senão, lembrete | mensal (a fonte é semestral) | /obras/paradas, /obras e as páginas de cidade e estado. É a API interna pública da página, sem login e sem captcha |
| 9 | **Obras do TCE-SP** (`obras-tcesp`) | caixa, dia 1: baixa o painel (Pentaho) e sobe o JSON para o release; workflow abre o PR | mensal | /obras/todas; o painel responde vazio ao GitHub |
| 10 | **Dívida ativa e benefícios fiscais** (`divida-ativa`, `beneficios-fiscais`) | caixa: dívida ativa no dia 15 de fev, mai, ago e nov (quando sai o trimestre da PGFN), benefícios fiscais em seguida duas vezes por ano; ~10 GB lidos e apagados (cabe nos 50 GB livres); Parquet para `explorador/`, PR com os resumos | trimestral / semestral | /impostos/empresas e a seção da cidade |
| 11 | **Emendas dos deputados estaduais** (`emendas-estaduais`) | **feito em 24/12/2026, timer instalado no mesmo dia (primeira leitura em 10/01/2027).** Caixa, dia 10 de jan, abr, jul e out (`fora-do-github/emendas-estaduais-trimestral.sh`): lê os 27 portais, tenta de novo os que falharam, tira dos originais o CPF, a conta bancária e os contatos, e sobe tudo para o release `dados-emendas-estaduais`. No dia 11, `emendas-estaduais.yml` confere (`emendas-estaduais-carga conferir`), guarda os originais em `brutos/emendas-estaduais/<data>/` no B2, refaz o mapa (`emendas-mapa-estadual`), envia a pasta dele e abre o PR. Um estado que falha, ou cujos números caem demais, fica como estava, e o PR diz por quê | trimestral | seção da cidade, /estados, /emendas/estados e /politicos; alguns portais só respondem do Brasil |
| 12 | **Internações e postos** (`internacoes`, `unidades-saude`) | `internacoes`: Actions trimestral (o SIH responde ao GitHub e os arquivos já vêm do espelho), só roda quando o DATASUS tem os 12 meses do ano novo. `unidades-saude`: caixa, uma vez por ano (SIA ~28 GB, cobertura da APS recusa o GitHub) | trimestral / anual | seções da cidade; fonte anual |
| 13 | **Saúde: para quem vai** (`saude-entidades`) e **caminho dos impostos** (`caminho-impostos`) | Actions, no molde do `rgf-prefeituras.yml` (SICONFI, 1 consulta por segundo, cache no release): `saude-entidades` em março e abril, `caminho-impostos` em junho e julho (depois da DCA) | anual | /analises/os-saude, seção da cidade e /impostos; dependem do item 3 |
| 14 | **Pagamentos das prefeituras e folha estadual** (`pagamentos --uf …`, `estado-pr`, `estado-sc`) | caixa, um estado por noite em fevereiro (ano fechado), na ordem PB, AM, TO, ES, PR, CE, AC, PE, SC, SP, RS; sobe as saídas para o release; workflow abre o PR. **MG fica à mão** (verificação anti-robô) | anual | seção da cidade; fonte anual, carga pesada |
| 15 | **Lembretes dos dados digitados à mão** | Actions, `lembretes.yml`, toda segunda: olha a página de cada fonte em PDF (relatório bimestral, boletim da Previdência, boletim da carga, PLDO, informativo das consultorias, demonstrações do BC) e abre uma issue quando há documento novo, com o arquivo e o campo a atualizar | semanal | a extração do PDF fica com uma pessoa (ou um Claude com OK), mas ninguém precisa lembrar |

Fica de fora, com o motivo:

- **Bolsa Família e BPC** (`federal --beneficios`): o download pede captcha. Alternativa a testar: a API de dados do
  Portal da Transparência (chave gratuita por e-mail), que tem as somas por município; se der, vira item do Actions.
- **FINBRA antigo** (`finbra`): captcha; só serve para refazer anos antigos.
- **Pagamentos de MG**: verificação anti-robô no site do TCE-MG; o Guilherme baixa no navegador uma vez por ano.
- **Captcha na folha municipal**: os robôs rodam todos, mas o job automático não tem as chaves dos resolvedores;
  os órgãos que pedem captcha ficam com a última coleta feita à mão.
- **Políticos, parte do TSE** (`politicos --tse`): não é periódico, mas é urgente (ver "Pontos de atenção").
- **`rodovias`, `fns`, `comissao-destino`, `defesa-manual.json`**: dados que não mudam mais.
- **As análises** (`analise-*`): são estudos com data e ano fixos de propósito; refazer é decisão editorial, não carga.
- **`estado-mg`**: a fonte quebrou (só cabeçalho desde 21/11); primeiro investigar.

## Pontos de atenção

- **Captcha na folha municipal.** Alguns robôs usam CapSolver ou Bright Data quando o portal pede captcha. No
  automático, todos os robôs rodam, mas sem essas chaves: nenhum captcha é resolvido por job, e o órgão fica com a
  última coleta. A coleta à mão continua como hoje.
- **Eleição de 2026.** O `politicos --tse` lê só 2018 e 2022 e a legislatura 57. Em fevereiro de 2027 começa a 58, e os
  governadores eleitos tomam posse em janeiro: /politicos e as fotos do mapa das emendas ficam errados se o código
  não mudar antes.
  A lista de `duas_esferas.py` (quem foi deputado estadual e está no Congresso, e o contrário) também é conferida aí.
- **Anos fixos.** Além do `dados.sh`, `ANO = 2025` em `caminho_impostos.py` e `saiu_voltou.py`, e `--ano 2025` em
  `pagamentos.py` (item 3).
- **Cópias de referência que não se renovam.** `capag`, `emendas`, `irpf` e `estado-mg` não regravam a própria cópia
  ao rodar: se a fonte cair por meses, o site volta para uma cópia velha. Vale gravar a cópia no bucket a cada
  publicação boa (fica para depois).
- **Painel do TCU de emendas.** Está sendo feito em outra sessão (ramo `claude/funny-volhard-bc9107`); não entra aqui.
