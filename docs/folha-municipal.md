# Folha dos políticos municipais, portal por portal

**Objetivo:** juntar quanto ganham, mês a mês, o prefeito, o vice e os vereadores de cada um dos 5.571 municípios,
lendo o portal de transparência de cada prefeitura e Câmara. Até onde sabemos, ninguém fez isso para o país inteiro.

Por que pelos portais: os Tribunais de Contas recebem essa folha, mas poucos a publicam (ES, PB, CE e MA;
`docs/levantamento-mandatos-locais.md`), e os que não publicam respondem à LAI mandando procurar nos portais
(TCE-AC, 04/12/2026; TCE-MT, 03/12/2026).

Código: `pipeline/src/orcamento_pipeline/folha_municipal/` (`uv run folha-municipal`).

## Como funciona

1. **Mapa** (`folha-municipal mapa`): o PNTP/Atricon avalia todo ano o portal de quase todo órgão público. No critério
   6.2 ("Divulga a remuneração nominal…") o avaliador guarda o link. Do link sai a empresa que faz o portal;
   para sites próprios (.gov.br, .leg.br), `--visitar` abre a página e procura a marca da empresa.
   Saída: `pipeline/referencia/folha-municipal/orgaos.csv`.
2. **Um robô por empresa** (`folha-municipal coletar --robo X`): portais da mesma empresa são iguais em todas as
   cidades. O robô acha a consulta de remuneração, lista os cargos, pede só os de mandato e grava um eleito por mês em
   `data/folha-municipal/politicos/X.csv` (nome, cargo, mês, bruto, líquido, link da fonte).
3. **Estado de cada órgão** (`folha-municipal estado`; `pipeline/referencia/folha-municipal/estado/X.csv`): sem fonte →
   fonte conhecida → sem consulta / sem eleitos / erro → coletado. É o placar do projeto e mostra onde cada robô quebrou.
   O estado guarda só a última tentativa; o histórico de todas fica em `data/folha-municipal/tentativas/X.csv`
   (uma linha por órgão a cada coleta, só acrescentada; ver `docs/indice-transparencia-verificada.md`).
4. **Pendentes** (`folha-municipal pendentes`, `pendentes.csv`): todo órgão ainda sem dado, com o motivo.
   `foco_final = sim` marca os que nenhum robô resolve sozinho (captcha, sem link, site próprio...): ficam para o fim.
5. **Publicar** (`folha-municipal publicar`): junta os arquivos de todos os robôs e envia ao bucket público, numa pasta
   nova a cada vez (`b2://orcamento-brasileiro-dados/folha-municipal/<versão>/`); o endereço fica em `espelho.json`.
6. **Câmara que não publica a folha dos vereadores** (`sem-folha.csv`): quando o subsídio aparece em outro documento
   da própria Câmara (o empenho do 13º, em Salvador), o valor entra à mão nesse arquivo, sem nomes, com o documento e
   a explicação de como sai o número. `folha-municipal-site` (com e sem `--sem-baixar`) põe na página, que diz que a
   Câmara não publica a folha; se a folha aparecer, ela ganha.

Regras: ir devagar (uma chamada por vez em cada portal); guardar só os eleitos; nunca guardar CPF. Portal com captcha ou
Cloudflare: usar navegador real (Playwright) e resolver o Turnstile/CAPTCHA (CapSolver) quando necessário. O CapSolver
não resolve hCaptcha; nesse caso o Bright Data Browser API resolve (ver a seção da Centi, abaixo).

## Coleta mensal (sozinha)

Todo dia 10, a máquina de casa (no Brasil) roda todos os robôs com os 3 últimos meses e `--manter-historico`, repete
os órgãos que deram erro e sobe o resultado para o release `dados-folha-municipal`
(`.github/scripts/fora-do-github/folha-municipal-mensal.sh`). Roda sem as chaves do CapSolver, do Bright Data e de
proxy: captcha fica para a coleta à mão. No dia 11, o `folha-municipal.yml` baixa a pasta `por-robo/` do bucket,
aplica a coleta robô a robô (`.github/scripts/folha_municipal_conferir.py`), publica e abre um PR em rascunho com o
`site.json` e o `espelho.json`. Um robô fica com a cópia do bucket, e aparece no PR, quando:

- alguém publicou o mesmo robô enquanto a máquina coletava (a coleta foi feita em cima de uma versão velha);
- há algo parecido com CPF nas linhas novas;
- algum mês de algum órgão que está no bucket sumiria.

Coleta à mão continua valendo: publicar como sempre; a do mês seguinte parte do que estiver no bucket.

## Tamanho do desafio (mapa de 04/12/2026, PNTP 2026)

- Avaliados: 5.262 prefeituras e 5.015 Câmaras. 88% dizem publicar a remuneração com nome.
- 290 empresas. As 10 maiores cobrem 36% dos órgãos; as 50 maiores, 60%. 22% são sites próprios sem empresa
  identificada; 8% estão sem link ou fora do ar.
- Maiores: Betha 673, Fiorilli 542, Núcleo Gov 411, IPM 400 (Turnstile; robô com CapSolver), cidade360 313, CR2 312,
  Elotech 299, PortalTP 284, Assesi 228, Memory 220.
- Estudo completo (fora do git): `docs/estudo-portais-folha/README.md`.

## Como fazer um robô novo

Cada robô é um arquivo e só mexe nos seus próprios arquivos, então várias pessoas (ou sessões) podem fazer robôs de
empresas diferentes ao mesmo tempo.

1. **Escolha os órgãos.** No `orgaos.csv`, a coluna `empresa` diz quem faz o portal (`fiorilli`, `nucleogov`,
   `outra:cidade360.cloud`...). Abra três ou quatro links dessa empresa, de estados diferentes, de prefeitura e de Câmara.
2. **Descubra como a página busca os dados.** Quase todo portal novo chama uma API JSON por baixo (veja as chamadas de
   rede no navegador). Procure: a lista dos meses, a lista dos cargos (ou um filtro por cargo) e a busca paginada.
   Se o portal pedir captcha para consultar, o robô resolve com navegador real + CapSolver; sem isso, o órgão fica
   `sem-consulta` com o motivo.
3. **Crie `pipeline/src/orcamento_pipeline/folha_municipal/robos/<empresa>.py`** com:
   - `EMPRESAS = ("<valor da coluna empresa>", ...)`;
   - `coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]`, que devolve os eleitos dos últimos `meses` meses
     publicados (`comum.Linha`, um por pessoa e mês) e o resumo `{"consulta", "ultimo_mes" (AAAA-MM),
     "meses_publicados", "cargos"}`;
   - `raise comum.SemConsulta("motivo")` quando o portal não tiver a remuneração por mês com cargo e valor;
     qualquer outra exceção vira `erro` no estado.
   Use `comum.Http` (pausa entre chamadas e novas tentativas), `comum.mandato(cargo)` para saber se o cargo é de
   prefeito, vice ou vereador, e, se o portal deixar, peça só esses cargos. O `robos/betha.py` é o exemplo.
4. **Teste sem rede** em `pipeline/tests/test_folha_municipal_<empresa>.py`, com respostas falsas do portal
   (ver `BethaFalso` em `tests/test_folha_municipal.py`).
5. **Rode num estado pequeno** (`uv run folha-municipal coletar --robo <empresa> --uf AC` ou `--limite 10`) e confira à
   mão dois ou três órgãos no navegador: o nome, o cargo e o valor batem? Depois rode no Brasil todo.
6. **Commite** o robô, o teste e `pipeline/referencia/folha-municipal/estado/<empresa>.csv`. O
   `data/folha-municipal/politicos/<empresa>.csv` fica fora do git e vai ao bucket pelo `publicar`.

Regras de sempre: ir devagar (`--paralelo 4` no máximo, uma chamada por vez em cada portal); guardar só os eleitos
(nome, cargo e valores são públicos: Lei 12.527/2011, art. 8º; STF, ARE 652.777); nunca pedir nem guardar CPF; não
mexer nos arquivos de outro robô nem no `orgaos.csv` (mudança no mapa é um PR à parte).

## Feito

- **Betha** (04/12/2026): acesso anônimo igual ao do navegador, sem captcha. Acre: 34 de 35 órgãos coletados,
  2.400 linhas (12 meses). A Câmara de cada cidade mostra de 7 a 14 vereadores por mês. Falha: Acrelândia
  (prefeitura) só publica a "remuneração contratual", sem mês.
- **IPM/Atende.Net** (05/12/2026; direto em 10/12/2026): o relatório "Relação Funcionário x Salário" pede Cloudflare
  Turnstile. O robô abre um Chromium headless (Playwright), resolve o Turnstile no CapSolver e chama o callback do
  widget com o token; descobre a `action` (`rot_aca_processaDados`) na 1ª requisição e pede `registros=5000` para
  trazer o mês inteiro. **O padrão agora é o proxy residencial compartilhado** (`IPM_USAR_PROXY` ligado): o Chromium
  local e o CapSolver saem pelo mesmo IP (task `AntiTurnstileTask`), que é o que mais reduz "atividade incomum";
  `IPM_USAR_PROXY=0` vai direto (ProxyLess), só para teste. Guarda só prefeito, vice e vereador. Rodar em lotes:
  `uv sync --project pipeline --extra atende`, `uv run --project pipeline playwright install chromium` e
  `CAPSOLVER_API_KEY=... uv run --project pipeline folha-municipal coletar --robo ipm --paralelo 1`.
  Custo ~US$0,0012 por token (um por mês e órgão, só quando o portal pede).
- **IPM no Cloud Browser (10/12/2026):** `IPM_BROWSER_NUVEM=1` usa o Chromium hospedado da Floppydata via CDP
  (`POST /v2/browser/sessions` com proxy residencial BR, depois `connect_over_cdp`), sem browser nem servidor local;
  sessões grátis, paga só o   tráfego do proxy. Só precisa de `FLOPPY_API_KEY` com saldo (a chave antiga estava com
  0 GB). O CapSolver continua resolvendo o Turnstile (ProxyLess).
- **IPM com o widget nativo (10/12/2026):** `IPM_CAPTCHA_NATIVO=1` deixa o Turnstile resolver sozinho no Chrome
  (sem CapSolver e sem injetar token), de preferência com o Cloud Browser. No teste, Aurora e Balneário Arroio do
  Silva coletaram com 0 "atividade incomum"; os erros que sobraram foram "não carregou" (proxy/portal). É o caminho
  que deve virar o padrão.
- **TCE-MA (14/12/2026), robô `tcema`:** o painel público "Contas de Gestão" do TCE-MA (Metabase,
  `metabase.apps.tcema.tc.br`) tem a folha que as prefeituras e Câmaras do MA mandam ao tribunal, com nome, cargo e
  remuneração bruta (sem líquido). A API pública do painel responde por GET com filtros de ente e cargo (busca por
  trecho: "PREFEIT", "VEREAD"). Só 2025 e 2026, um painel por ano: o de 2027 precisa entrar em `PAINEIS` no robô.
  Ligado aos órgãos do MA que nenhum outro robô coletava (empresa `tcema` no `orgaos.csv`, troca em
  `correcoes.csv`). O painel de 2025 às vezes demora minutos; se ele não responder, o robô fica com os meses de 2026.
- **TCE-CE (14/12/2026), robô `tcece`:** a API de dados abertos do SIM (`api-dados-abertos.tce.ce.gov.br/sim`,
  Swagger em `/sim/`, sem login) tem a folha de todos os órgãos dos 184 municípios, item a item (subsídio, INSS,
  IRRF...), e o cadastro com nome, cargo, CBO e vínculo. O robô junta os dois pelo código da pessoa (não é o CPF; é
  trocado por um resumo com sal e nunca gravado) + vínculo + ato de posse. Bruto = proventos orçamentários da folha
  mensal ("AN"); 13º ("AD"), complementar ("AC"), férias e diárias vão para `situacao`; líquido = proventos −
  descontos quando o mês não tem nada à parte. A classificação de cada linha (O/E/vazio) vale mais que a tabela de
  itens, que em alguns municípios está velha. Os dados chegam com ~2 meses de atraso (em 14/12, até 10/2026).
  Ligado aos órgãos do CE que nenhum outro robô coletava (empresa `tcece`, troca em `correcoes.csv`).
- **Rodada dos órgãos sem robô (21/12/2026).** Partiu dos órgãos que o índice de transparência mostrava como "ainda
  não medimos" ou sem folha. Quase todos já tinham um robô por trás; faltava ligar o órgão ao robô certo. Quatro
  jeitos de achar o portal, todos em `correcoes.csv` com o motivo:
  - **Lista de portais da Betha** (`/transparencia/auth/portais?filter=uf = "SC"`, com o código IBGE): 38 órgãos de
    7 estados que estavam sem robô, com o link velho ou ligados a outra empresa, entre eles 16 prefeituras de SC cujo
    site (no mesmo servidor de 179 prefeituras, 144.22.172.104) não abre fora do Brasil. Quando o portal da prefeitura
    traz também os vereadores (ou o da Câmara, o prefeito), o órgão vai para `betha-municipio`, que fica só com os
    mandatos dele.
  - **O portal do outro órgão da cidade**, nos sistemas que guardam as duas entidades no mesmo endereço (e-Pública,
    cidade360 `pronimtb` ↔ `pronimtb_cm`, Multi24 `entidade=1|2`, Equiplano, Elotech): 23 órgãos.
  - **O endereço do PNTP já segue o padrão de um robô** (Sonner, RHSys, BW, GCASP, Fiorilli): 7 órgãos, mais 3 achados à mão
    (Câmara de Borá/SP no cidade360, Santana do Araguaia/PA no Sigop, Retirolândia/BA no wpDataTables); a maioria dos outros não respondeu daqui (sites fora do ar ou que recusam acesso de fora do Brasil).
  - **IPM pelo nome** (`<cidade>.atende.net`, `camara<cidade>.atende.net`, conferido pelo título da página): 33 órgãos
    de MG, PR, RS e SC. Nomes que existem em mais de um estado onde a IPM atua (Vera Cruz, Paraíso, Terra Roxa,
    Barra Bonita, Rio Negro) ficaram de fora. A folha mensal (captcha) foi coletada depois, com o `ipm`, proxy
    residencial brasileiro e CapSolver (ASNs Vivo/TIM/Oi/Algar, sem a Claro): 28 dos 33 órgãos coletados — 10 com 12
    meses e 1 com 11 (os portais publicam até nov/2026), 14 com 3 meses e 3 com 1 mês; 3 portais não têm a folha
    mensal (Barão/RS prefeitura, Cristal do Sul/RS e Arabutã/SC Câmaras) e 2 ficaram em erro de WAF (Jaguaruna/SC
    prefeitura, Quatro Barras/PR Câmara). O robô agora reconhece a página "não encontrada" sem esperar 60 s por item
    candidato e lê também as colunas `brutototal`/`liquidototal` (Relação Funcionário x Pagamentos) e
    `total_proventos`/`total_liquido` (Relação Funcionário x Salário Líquido).
    No mesmo dia, só pelos caminhos sem captcha: o botão "Dados Abertos" da folha mensal (`ipm-folha-aberta`) não
    existe em 19 dos 21 portais de MG, PR e RS, e nos outros 2 (Prefeitura de Perdigão/MG, Câmara de Salto da
    Divisa/MG) pede verificação humana; a API de pessoal (`ipm-salario-base`, aberta) respondeu nos 33, e o
    `ipm-cadastro` levou o salário-base a eles e a mais 5 órgãos IPM das mesmas cidades (38 no total). Os nomes batem
    com os eleitos do TSE, fora suplentes no cargo; a Câmara de Parobé/RS tem 26 vereadores no cadastro para 15
    cadeiras, e a Prefeitura de Praia Grande/SC, 2 prefeitos (provavelmente vínculos antigos ainda no cadastro; falta conferir).

  Robôs mudados: `sigop` lê também o mesmo sistema no domínio do órgão (Prefeitura de Santana do Araguaia/PA, sem a
  coluna "Data Exoneração"; as colunas agora saem pelo título). `inertiape` e `legislativoal` reconhecem a verificação
  anti-robô (403 que só manda recarregar por JavaScript em 11 Câmaras de PE e AM; página "Security Check Required" em
  18 Câmaras de AL, cujo link do PNTP, `portal.<cidade>.al.leg.br`, já não existe): o robô não tenta passar, anota
  `anti-robo` e o índice mostra "Bloqueia programas".
  `elotech` pede de novo a resposta que chega cortada (o servidor de Tapejara fecha a conexão no meio do JSON de
  329 KB com o brasão; antes isso virava "sem consulta") e confere o estado das entidades do portal:
  `tapejara.eloweb.net` é de Tapejara/PR, e a Prefeitura de Tapejara/RS, ligada a ele pelo PNTP, mostrava o prefeito
  do Paraná. Agora ela fica "sem consulta" com esse motivo.

  Não resolvidos e por quê: os sites de prefeituras e Câmaras que não abrem daqui (a coleta mensal, no Brasil, vai
  tentar os que foram ligados a um robô); as Câmaras do Piauí do sistema STS cujo link virou outro site (Cocal de
  Telha passou a WordPress); a Prefeitura de Esteio/RS (GRP em JSF, só o líquido, pede sessão de navegador); e a folha
  do `io.org.br` sem o nome do cargo, onde o nome do TSE não aparece (Penedo/AL).

## Centi: Bright Data resolve o hCaptcha (11/12/2026)

A busca da Centi (`POST /servidor/remuneracao`) exige hCaptcha. O sitekey é o mesmo nos 9 portais vivos:
`75fe64cc-53ce-4838-ba1a-8130a498d7c4`. O token vai em dois lugares, como o navegador manda: no campo
`h-captcha-response` e no cabeçalho `X-HCaptcha-Response`. Sem token, o servidor responde 403
`{"success":false,"captcha":"necessario"}`; com token inválido, 403 `{"captcha":"invalido"}`. Mês sem folha
publicada responde 400.

O POST é form-urlencoded (`idorgao`, `mes`, `ano`, `nome`, `cargo`, `decreto`, `admissao`, `pagina`,
`itensporpagina`) para a própria URL da tela e devolve o fragmento HTML da tabela (nome, cargo, bruto, líquido). O
`?idorgao=N` do link escolhe o órgão; sem ele, o robô escolhe o option que casa com Câmara/Prefeitura (a Câmara de
Itumbiara, por exemplo, tem link sem `idorgao` e o primeiro option é a prefeitura). O token do Centi vale ~1 min no
servidor (o `/js/hcaptcha-helper.js` diz que o ticket de 1 min dispensa o token seguinte); passado isso, precisa de
outro.

**O CapSolver não resolve hCaptcha** (`ERROR_INVALID_TASK_DATA: We don't support this service`), então o `centi.py`
usa o **Bright Data Browser API**:

- `playwright.chromium.connect_over_cdp(BRIGHTDATA_BROWSER_WSS)` abre a tela no navegador remoto e espera o resolver
  embutido do Bright Data (`Captcha.solve` via CDP é o fallback se o automático demorar);
- a consulta é submetida pelo próprio formulário/JS da página (o handler jQuery põe o token e faz o AJAX), mês a mês,
  não por POST cru;
- a tabela vai a 1000 linhas por página e o robô percorre as páginas restantes;
- se o ticket de 1 min vencer e o servidor devolver 403, o robô pede outro captcha ao Bright Data e repete o mês;
- o caminho direto com `CENTI_HCAPTCHA_TOKEN` (token manual) continua disponível, sem navegador.

Precisa de `BRIGHTDATA_BROWSER_WSS`, do grupo `atende` (playwright) e de `--paralelo 1` (uma sessão do Bright Data por
vez; o navegador remoto demora ~30-90 s para resolver o hCaptcha).

Testado em 11/12/2026 (novembro/2026, último mês publicado): Cachoeira Dourada/GO (Câmara) 9 linhas — 8 vereadores e
o presidente da Câmara, R$ 6.601,27; Itumbiara/GO (Câmara) 13 linhas de VEREADOR (R$ 19,6-20,3 mil); Araguacema/TO
(Prefeitura) prefeito R$ 15.000,00 e vice R$ 7.500,00. Dezembro/2026 ainda respondia 400 e foi pulado.

## Próximos passos

1. Betha no Brasil todo (657 órgãos) e conferir os casos estranhos (ex.: "PREFEITO EM EXERCÍCIO" com R$ 1.600 em
   Feijó, provável substituição de poucos dias).
2. ~~Mapa nacional com `--visitar` dentro do pipeline.~~ Feito em 04/12: 10.289 órgãos. 512 sites não responderam
   à visita (fora do ar ou bloqueio de IP de fora do Brasil).
3. Robôs, na ordem do tamanho: Fiorilli, Núcleo Gov, CR2, cidade360, Elotech, PortalTP, Assesi, Memory, Megasoft
   (Megasoft já tem API JSON sem captcha; falta o endereço da folha).
4. Rodar de um IP brasileiro para os portais que bloqueiam acesso de fora (o Querido Diário usa proxy só nesses).
5. Alarme quando um robô para de trazer dados (lição do Querido Diário: "nada em 7 dias" = quebrou).
6. Conferir com a lei: o diário oficial publica a lei que fixa o subsídio (dá para buscar na API do Querido Diário).
7. Página no site: o custo do mandato na página de cada cidade e um placar nacional da cobertura.
8. Onde guardar: o Acre deu 500 KB para 12 meses; o país inteiro passaria de 50 MB. O `politicos.csv` nacional vai
   para `data/` e o espelho (dados.orcamentobrasileiro.com.br), e o git fica só com o mapa e o estado.
9. ~~Centi (9 órgãos)~~: fechado em 11/12/2026 com o Bright Data Browser API (ver a seção da Centi); rodar o robô
   nos 9 órgãos com `--paralelo 1`.
