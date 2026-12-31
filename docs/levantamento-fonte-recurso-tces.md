# Com que dinheiro a prefeitura pagou: a fonte do recurso nos tribunais de contas

Levantamento de 16 e 17/12/2026. Nos 11 estados cujos pagamentos municipais o site já baixa (além de SP), o tribunal de contas publica a **fonte do recurso** de cada empenho ou pagamento? E dá para separar o que a prefeitura informou ter pago com **emenda parlamentar** federal e estadual, como já se faz em SP?

Resposta curta: nove dos onze publicam a fonte, conferido nos dados (SC recusou o acesso e MG não foi verificado, veja abaixo). Mas a emenda com finalidade definida, que é a maior parte, só dá para separar onde o tribunal publica também o **código de acompanhamento** (CO 3110, 3120…) e as prefeituras o preenchem: PB, ES, TO e RS. O PR tem uma tabela própria em que a emenda aparece pela origem do dinheiro, e funciona tão bem quanto. Nos outros (AC, AM, PE, e CE, onde o código existe mas as prefeituras não usam os de emenda), só aparece a emenda que tem fonte própria, a transferência especial (a "emenda Pix", fonte 706 federal e 710 estadual); a emenda com finalidade definida some dentro da fonte da área (saúde, educação…).

No site, o bloco "Com que dinheiro a prefeitura pagou as contas?" passa a aparecer em PB, ES, PR, RS e TO, além de SP.

## Como a fonte funciona (a regra da STN)

Desde 2023, estados e municípios usam a mesma tabela de fontes, da Secretaria do Tesouro Nacional (Portaria STN 710/2021 e Portaria Conjunta STN/SOF 20/2021; tabela de cada ano em `gov.br/tesouronacional` → Fonte ou destinação de recursos; usadas aqui as planilhas de 2025, 2026 e 2027 e as Orientações de dez/2024). A fonte tem três dígitos (500 recursos livres, 540 Fundeb, 600 SUS da União…). Quando vem com quatro, o primeiro diz o ano: 1 = do exercício, 2 = de anos anteriores, 9 = condicionado.

A emenda aparece de duas formas:

- **Transferência especial ("emenda Pix")**: fonte própria. **706** = Transferência Especial da União; **710** = Transferência Especial dos Estados. (A 709 é CFEM de recursos hídricos, não emenda.)
- **Emenda com finalidade definida**: vai para a fonte da área (por exemplo 600, SUS) e o que marca a emenda é o **código de acompanhamento (CO)**, um segundo código de quatro dígitos:

| CO | O que é |
|---|---|
| 3110 / 3111 | Emenda individual de deputado federal ou senador |
| 3120 / 3121 | Emenda de bancada estadual no Congresso |
| 3130 | Emenda de comissão |
| 3140 | Emenda de relator |
| 3210 / 3211, 3220 / 3221, 3230, 3240 | As mesmas, mas emendas de deputados estaduais ao orçamento do estado |
| 3101, 3201, 3202 | Calamidade, sem emenda (não contam) |
| 1001, 1002, 1070, 1111 | MDE, saúde (ASPS), Fundeb 70%, previdência: não são emenda |

O robô classifica cada pagamento numa das nove categorias que o site já usa em SP ("Da própria prefeitura", "Fundeb", "Do governo do estado", "Do governo federal", "Emendas de deputados federais e senadores", "Emendas de deputados estaduais", "Emendas dos vereadores", "Empréstimos", "Outras"), em `pipeline/src/orcamento_pipeline/fonte_recurso.py`. Um CO de emenda vale mais que a fonte; sem CO, vale a fonte (706 e 710 são emenda; o resto vai para a origem do dinheiro). Quando o tribunal só dá o nome da fonte, o nome é comparado com a tabela da STN.

As emendas ao orçamento da própria prefeitura (dos vereadores) só ganham código em 2027 (CO 1110 a 1190). Até lá, só aparecem quando a prefeitura escreve na descrição da fonte: no TO, três cidades põem "Emendas Ver" ou "Emenda impositiva" e o nome do vereador na fonte 500 (R$ 9 mi em 2025); o robô conta isso como emenda dos vereadores, que a página mostra dentro do dinheiro livre da prefeitura.

## Estado por estado

"Grau": **visto nos dados** = a coluna e os códigos de emenda aparecem no arquivo baixado; **visto no dicionário** = só na documentação; **não achei** = procurado e não encontrado.

| UF | Onde está a fonte | Código que marca a emenda | Desde | Grau |
|---|---|---|---|---|
| **PB** | ZIP do TCE-PB: `codigo_fonte_recurso` (3 dígitos), `descricao_fonte_recurso`, `ano_fonte`, `co`, `descricao_co` | CO 3110, 3120, 3130, 3210 e fonte 706/710 | 2023 (CO raro em 2023, comum em 2024) | Visto nos dados |
| **ES** | CSV do TCE-ES: `CodigoGrupoFonte`, `CodigoFonteReduzida`, `NomeFonteReduzida`, `CodigoComplementoFontesDestinacoesRecursos` (o CO; "AAAA" = sem CO) | CO 3110, 3120, 3130, 3140, 3210, 3220 e fonte 706/710 | Fonte desde 2017 (tabela antiga até 2022); CO a partir de 2024 (o arquivo de 2023 vem em outro formato, sem CO) | Visto nos dados |
| **TO** | Planilhas de empenho e de pagamento do TCE-TO: coluna "Rec. Vinculado", 14 dígitos = ano (1) + fonte (3) + CO (4) + detalhe, com a descrição ("Emenda Parl. Individual Manutencao SUS") | CO 3110, 3120, 3210 e fonte 706/710 | Lido em 2025 | Visto nos dados |
| **RS** | Linhas de empenho do ZIP do TCE-RS: `cd_fonte_recurso` (3 ou 4 dígitos) e `cd_acomp_exec_orc` (o CO); há também `cd_recurso`/`nm_recurso`, a tabela antiga do tribunal, quase vazia | CO 3110, 3120, 3130, 3210 e fonte 706/710 | Lido em 2025 | Visto nos dados |
| **CE** | API do TCE-CE (notas de empenho): `codigo_fonte`, 9 dígitos = fonte (3) + CO (4) + detalhe (2); `cd_complem_fonte` vem sempre 0000 | Fonte 706/710; o CO vem preenchido (1002 saúde, 1001 educação), mas nenhum 31xx/32xx em Fortaleza, Juazeiro do Norte e Sobral (setembro e novembro) nem na amostra da carga | Lido em 2025 | Visto nos dados (fonte e CO); CO de emenda: não achei |
| **AM** | API do TCE-AM: `desFonteRecurso` (nome) nos pagamentos; `codFonteRecurso` (4 dígitos, ex.: 1710) e `complementoFonteRecurso` nos empenhos | Só a fonte 706/710; o campo do CO existe, mas veio vazio | Lido em 2025 | Visto nos dados (fonte); CO vazio |
| **PE** | API do TCE-PE (`DespesasMunicipais`): `FONTERECURSO`, só o nome da fonte, igual ao da STN | Só a fonte 706/710; sem CO | Lido em 2025 | Visto nos dados (fonte); CO: não achei |
| **AC** | Painel do TCE-AC (Qlik): `codigo_fonte_recurso` (código do próprio tribunal), `nome_fonte_recurso`, `numero_grupo_fonte_recurso`; a tabela `FONTE_DESTINACAO_RECURSO` liga ao `CODIGO_STN` | Só a fonte 706/710; sem CO | Lido em 2025 | Visto nos dados (fonte); CO: não achei |
| **PR** | ZIP do TCE-PR (PIT): tabela própria do tribunal, `cdFontePadrao`/`dsFontePadrao`, `cdOrigemFonte`/`dsOrigemFonte` (12 = "Emendas Parlamentares"), `cdFonteReceita`, `cdAplicacaoFonte` | Origem 12 com as fontes 1016 ("Emendas Individuais Impositivas – transferência especial"), 1017 (bancada) e 1018 ("finalidade definida"), e também com fontes do SUS (494 a 496, R$ 227 mi), que o robô conta como emenda pela origem | Lido em 2025 | Visto nos dados (tabela própria, não a da STN) |
| **SC** | Painel do TCE-SC (Qlik) | — | — | **Não verificado.** O servidor recusou o acesso (403) duas vezes, do Brasil. Anotado, sem contornar. |
| **MG** | Pacote anual do TCE-MG | — | — | **Não verificado.** O pacote só sai pelo navegador (captcha invisível) e o site não respondeu daqui. O robô ficou pronto para achar a coluna da fonte e do CO pelo cabeçalho, mas os nomes não foram conferidos. |

## Qualidade: a marcação bate com o dinheiro de emenda que chegou?

A conta: em cada cidade, o que a prefeitura informou ter pago com emenda em 2025, contra o que o Portal da Transparência diz que o governo federal pagou de emenda à prefeitura e aos fundos dela (`pipeline/referencia/emendas.json`) e, para emenda estadual, o que o estado diz ter pago (`emendas-estaduais.json`). A conta não fecha por construção: o dinheiro que chega num ano pode ser gasto no outro, e a marcação vale para o gasto. Mas uma marcação que funciona fica na mesma ordem de grandeza e nas mesmas cidades; uma que não funciona fica perto de zero. Comando: `uv run fonte-recurso --uf XX`.

Critério para mostrar no site: ficar perto de SP, onde o bloco já está no ar, isto é, **razão federal de pelo menos 0,25 e pelo menos 60% das cidades que receberam emenda com algum pagamento marcado como emenda**.

Emendas federais, 2025 (R$ milhões):

| UF | Marcado como emenda nos pagamentos | Pago pela União à prefeitura (Portal da Transparência) | Razão | Cidades que receberam | …e marcaram | Marcaram sem receber | Correlação (postos) | No site? |
|---|---|---|---|---|---|---|---|---|
| SP (já no ar) | 1.247,0 | 2.748,2 | 0,45 | 637 | 493 (77%) | 4 | 0,50 | Sim (já estava) |
| **PR** | 872,3 | 1.489,0 | **0,59** | 398 | 396 (99%) | 1 | 0,65 | **Sim** |
| **RS** | 644,3 | 1.499,7 | **0,43** | 497 | 473 (95%) | 0 | 0,57 | **Sim** |
| **ES** | 213,2 | 554,5 | **0,38** | 77 | 69 (90%) | 0 | 0,40 | **Sim** |
| **TO** | 318,7 | 858,5 | **0,37** | 139 | 124 (89%) | 0 | 0,42 | **Sim** |
| **PB** | 431,9 | 1.285,2 | **0,34** | 222 | 205 (92%) | 0 | 0,42 | **Sim** |
| CE (amostra de 21 cidades) | 16,4 | 136,2 | 0,12 | 21 | 8 (38%) | 0 | 0,12 | Não: o código de emenda não é usado |
| PE (amostra de 7 cidades) | 13,8 | 65,9 | 0,21 | 7 | 4 | 0 | — (amostra pequena) | Não: só a emenda Pix |
| AC | 60,1 | 508,4 | 0,12 | 22 | 19 (86%) | 0 | 0,33 | Não: só a emenda Pix |
| AM | 129,2 | 1.222,7 | 0,11 | 62 | 34 (55%) | 0 | 0,18 | Não: só a emenda Pix |
| **MT** (medido em 31/12/2026) | 200,6 | 566,6 | **0,35** | 141 | 107 (76%) | 1 | 0,40 | **Sim** |
| SC, MG | — | — | — | — | — | — | — | Não verificados |

Emendas estaduais, onde o estado diz quanto pagou a cada prefeitura (`emendas-estaduais.json`):

| UF | Marcado | Pago pelo estado | Razão | Cidades que receberam | …e marcaram | Correlação |
|---|---|---|---|---|---|---|
| SP (já no ar) | 773,2 | 631,7 | 1,22 | 592 | 389 | 0,28 |
| ES | 2,1 | 3,3 | 0,63 | 22 | 4 | 0,30 |
| AC | 8,7 | 16,5 | 0,53 | 20 | 13 | 0,78 |
| MT (medido em 31/12/2026) | 132,1 | 337,2 | 0,39 | 140 | 96 | 0,29 |

Os outros estados não têm, no site, o valor das emendas estaduais por prefeitura, então a emenda estadual não foi medida neles.

Como ler:

- **Nenhum estado chega a 1,0 na federal, nem SP.** Parte do que a União pagou em 2025 fica para gastar em 2026, e parte é gasta em fontes que a prefeitura não marca (o "incremento" do SUS, por exemplo). O que importa é ficar perto de SP.
- **PR, RS, ES, TO e PB ficam perto de SP** (PR e RS acima), e em quase todas as cidades que receberam emenda há algum pagamento marcado, mais do que em SP. Só uma cidade (no PR) marca emenda sem ter recebido. Entram no site.
- **AC e AM ficam em um décimo.** Os dois tribunais não publicam o código de acompanhamento (no AM o campo existe e vem vazio), então só aparece a emenda Pix, que tem fonte própria. A emenda com finalidade definida (a maior parte) vira "governo federal". Mostrar isso como "emendas" diria menos da metade da verdade; **ficam fora do site**. O arquivo guarda a fonte mesmo assim.
- **CE** publica o código de acompanhamento, mas as prefeituras não usam os de emenda: na amostra das primeiras 21 cidades (em ordem alfabética), a razão é 0,12 e só 8 marcaram alguma emenda. Fica fora.
- **PE** tem o mesmo problema (só o nome da fonte, sem código de acompanhamento). Na amostra de 7 cidades (o TCE-PE passou a responder com erro 503 e a carga parou ali), a razão fica abaixo de SP. Fica fora.

## No site

O bloco "Com que dinheiro a prefeitura pagou as contas?" aparece nos estados que passaram: PB, ES, PR, RS e TO (e SP e a capital do RJ, que já estavam). Nos outros, o arquivo guarda a fonte de cada cidade (`fontes` e `deEmenda`), mas sem os rótulos, e a página não mostra o bloco. A lista fica em `fonte_recurso.NO_SITE`; a cópia para o site (`pagamentos --sem-baixar`) aplica a lista também aos arquivos já gravados.

A voz continua a de SP: "a prefeitura informou que pagou com dinheiro de emenda", nunca uma afirmação.

## O que falta

- **PE e CE inteiros.** As APIs levam cerca de 3 minutos por cidade (185 e 184 cidades), e o TCE-PE ainda caiu com erro 503 no meio. Os robôs já gravam a fonte; a medição acima é de uma amostra (o cache fica em `data/raw/tce-{pe,ce}/resumos-2025.json` e `uv run fonte-recurso --uf CE --cache …` mede o que já foi lido). Rodar a carga inteira numa noite e medir de novo.
- **SC:** o painel do TCE-SC recusou o acesso (403) daqui. Pelo levantamento dos portais municipais, as prefeituras de SC usam a tabela da STN com o código de acompanhamento, então o arquivo do tribunal deve ter os dois. Conferir quando o painel voltar a responder.
- **MG:** baixar à mão o pacote de Empenhos de 2025 do TCE-MG (o captcha invisível é do dono, não do robô), rodar `uv run pagamentos --uf MG` e conferir se o robô achou as colunas da fonte e do código de acompanhamento (ele avisa quando não acha).
- **Emenda estadual no PR:** a tabela do TCE-PR só separa a emenda federal (origem 12). A emenda de deputado estadual, se existir, está misturada em "Transferências Voluntárias Públicas Estaduais".
- **Emendas dos vereadores:** com código só a partir de 2027 (1110 a 1190 da STN); antes, só pela descrição.
- **Um classificador só (feito):** o PR #302 tinha trazido `pagamentos_fontes_stn.py`, com a mesma ideia. Agora há um só, `fonte_recurso.classe`, com o que cada um tinha de bom: a tabela inteira da STN e os códigos de emenda daqui; do outro, o código de acompanhamento no mesmo número da fonte ("16003110"), a emenda escrita na descrição ("convênios dos estados originários de emendas parlamentares", sem contar a "Emenda Constitucional 29") e a descrição sem código ("Transferências Federais"). `pagamentos_fontes_stn.py` só repassa, para o robô da BA, que está sendo escrito em outra sessão. Refeitas as cargas: PB, ES, AC e RS não mudaram em nada; no TO, R$ 9 mi de emendas de vereador escritas na descrição saíram de "própria prefeitura"; no AM, R$ 57 mi de descrições do Fundeb fora do nome oficial saíram de "Outras" para "Fundeb"; na capital do RJ, R$ 76 mi passaram a "governo federal" (royalties do petróleo vinculados à educação e à saúde, CIDE), R$ 85 mi de venda de bens foram para "Outras" e R$ 71 mi de "outras vinculações legais" (dinheiro da prefeitura com destino fixado em lei) foram para a própria prefeitura; nenhuma emenda mudou.
- **A fonte 706 nem sempre é Pix:** o levantamento da MSC (docs/levantamento-emenda-siconfi.md) viu cidades que põem toda emenda individual na 706. Para o site isso não muda nada (as duas são emenda federal), mas não dá para dizer "Pix" só pela fonte.
