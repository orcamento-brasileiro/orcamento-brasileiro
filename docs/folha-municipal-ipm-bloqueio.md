# IPM/Atende.Net no PR/RS/MG: onde travou e o que tentar

## Coleta mensal com Bright Data

O comando `coletar --robo ipm` aceita `IPM_BROWSER_BRIGHTDATA=1` e usa a credencial
`BRIGHTDATA_BROWSER_WSS`. No diretório `pipeline/`, com a credencial exportada no ambiente, execute:

```sh
IPM_BROWSER_BRIGHTDATA=1 uv run --extra atende folha-municipal coletar --robo ipm \
  --uf PR --municipio Apucarana --orgao prefeitura --meses 12 --paralelo 1
```

O robô seleciona a entidade do município e cada competência no formulário, aciona **Consultar**
e confere a quantidade de registros com o total da grade. Cada competência completa atualiza os
valores mensais dos eleitos em `politicos/ipm.csv` e os demais vínculos em
`ipm-servidores-mensal/<ibge>/<orgao>/<AAAA-MM>.csv`. Uma consulta interrompida preserva os meses anteriores.
O resultado da última tentativa de cada órgão fica em `ipm-servidores-mensal/brightdata.csv`.

Para acompanhar uma consulta em seu computador, use `IPM_VERIFICACAO_MANUAL=1` no mesmo comando, com
`--paralelo 1`. Ao aparecer a verificação humana, o robô abre a sessão da Bright Data no navegador
e aguarda até três minutos. O link temporário da sessão fica fora dos relatórios.
Em modo automático, uma solicitação de verificação visível encerra a tentativa daquele órgão.

Em 13/12/2026, o robô testou nove prefeituras e três Câmaras em PR, RS e MG. A consulta de novembro
pediu verificação humana nas prefeituras de Apucarana, Arapoti, Bom Despacho, Carmópolis de Minas,
Guaíba e Santa Rosa e nas Câmaras de Guaíba e Muriaé. A consulta expirou na Câmara de Anahy.
A abertura do relatório falhou nas prefeituras de Cascavel, Ouro Verde do Oeste e Terra Roxa.
Essas tentativas acrescentaram zero registros. A resolução automática de CAPTCHA estava desligada.

O [manifesto da captura de 13/12/2026](../pipeline/referencia/folha-municipal/resultados-ipm-pr-rs-mg-2026-12-13.json)
registra o nome do ZIP em `data/folha-municipal/resultados/`, os totais e o SHA-256 de cada arquivo.
A folha mensal da Prefeitura de Paranaguá estava em coleta no momento da captura.

## Histórico dos testes de 10/12/2026

Nota de passagem (10/12/2026) para outra LLM continuar. Projeto: `orcamento-br`, worktree
`.claude/worktrees/folha-municipal`, branch `feat/folha-municipal`. Robô:
`pipeline/src/orcamento_pipeline/folha_municipal/robos/ipm.py` (`folha-municipal coletar --robo ipm`).

## Objetivo

Quanto ganham prefeito, vice e vereadores, mês a mês, nos portais IPM/Atende.Net (`*.atende.net` e afins):
437 órgãos em SC (220), RS (95), PR (93), MG (22), SP (4), BA (2), ES (1). Só os eleitos; nunca CPF.

## O que já funciona

- **SC: 127/220 coletados**, via Floppydata Cloud Browser (CDP) + widget nativo. Sem WAF.
- **PR: algumas prefeituras** (ex.: Apucarana) coletam via **Bright Data Scraping Browser (Browser API)** + nativo:
  3 meses em ~69 s (prefeito + vice).
- **Endpoint de dados descoberto:** o "Consultar" faz `POST .../transparencia/item/embed/data/<b64>/item/atende.php?rot=3344&aca=101&ajax=...`
  e devolve **JSON** `{"dados":[{"valor":{...}}]}` (o parser `linhas_da_resposta` já entende). O hook `GANCHO`
  foi corrigido para capturar `atende.php` (antes só olhava `processaDados`).
- **Sessão reaproveitada:** no Bright Data, meses 2+ não disparam o challenge (0 requests a
  `challenges.cloudflare.com`); só o 1º mês paga o challenge.

## O que falha

- **Arapongas/PR, Oliveira/MG, Planura/MG**: a página carrega, o frame do relatório aparece, o clique envia o
  `atende.php`, mas a **resposta não volta** (o challenge do Cloudflare não é resolvido) →
  `RuntimeError: a consulta não respondeu (resp=''; tela='Entidade...')`.
- Já tentamos, sem sucesso nesses portais:
  - headless e headed; CDP; **rebrowser-playwright** (corrige o `Runtime.enable` leak); stealth
    (`navigator.webdriver`, `chrome`, plugins, WebGL);
  - proxy residencial Floppydata (ASNs Claro/Vivo/TIM/Oi/Brisanet/Algar), IP residencial de casa
    (`claude-browser`, BR);
  - Bright Data Scraping Browser (resolve Apucarana, **não** Arapongas/MG).
- No **browser manual** (GoLogin / Floppydata Cloud Browser live view), o mesmo portal funciona para humano.

## Diagnóstico

O bloqueio é **anti-bot por portal** (Cloudflare Turnstile + WAF do Atende), não país nem "bug do Playwright".
O Bright Data vence alguns portais e não outros. Após o clique, os requests vão para `challenges.cloudflare.com`;
o `atende.php` só responde depois de o challenge resolver.

## Ambiente e credenciais (fora do git)

- `~/.config/orcamento-br/brightdata.env`: `BRIGHTDATA_BROWSER_WSS=wss://...zone-ipm...@brd.superproxy.io:9222`.
- `~/.config/orcamento-br/ipm.env`: `CAPSOLVER_API_KEY`, `FLOPPY_API_KEY`, `FOLHA_MUNICIPAL_DADOS`.
- Container do browser: `ssh claude@claude-browser`, diretório `~/folha` (código + venv + rebrowser).
- Envs do robô: `IPM_BROWSER_BRIGHTDATA=1`, `IPM_BROWSER_NUVEM=1` (Floppydata Cloud Browser),
  `IPM_USAR_PROXY=1`, `IPM_CAPTCHA_NATIVO=1`, `IPM_SO_ATENDE=1`, `IPM_STEALTH`, `IPM_HEADLESS`,
  `IPM_CHANNEL=chrome`, `IPM_PROXY_ASNS`.
- Comando típico:
  `folha-municipal coletar --robo ipm --uf PR --orgao prefeitura --meses 12 --so-falhas --manter-historico --paralelo 2`.

## O que falta decidir/fazer

1. **Vencer o challenge nos portais que o Bright Data não resolve:**
   a. **CapSolver `AntiTurnstileTask`/`AntiCloudflareTask` com o mesmo IP do browser** — exige um browser
      cujo proxy a gente controle (não o Browser API, que esconde as credenciais do proxy); é a via que
      casa token+IP.
   b. Browser mais stealth/Verified (Browserbase Scale, Bright Data Verified, Rebrowser Cloud).
   c. Humano no live view (funciona, mas não automatiza).
2. Rodar **PR/RS/MG prefeituras** no Bright Data e **ficar com os que passam**; LAI/manual para o resto.
3. Sincronizar `pipeline/referencia/folha-municipal/estado/ipm.csv` e
   `data/folha-municipal/politicos/ipm.csv` do `claude-browser` de volta pro Mac, commitar e publicar
   (`folha-municipal publicar` — usar a conta B2 persistida em `~/.b2_account_info`, **não** o `b2.env`,
   que é restrito ao prefixo `social/`).

## Ponteiros

- Logs no container: `/tmp/bd_prpref.log`, `/tmp/bd_pref2.log`.
- Commits relevantes: `393711a6` (hook `atende.php`, `--orgao`, modo Bright Data), `baee6df4`.
- O `GANCHO` (hook XHR/fetch) detecta a URL dados por `processaDados` **ou** `atende.php`; o token do
  Turnstile só é injetado em `processaDados` (o `atende.php` usa a sessão/`cf_clearance`).

## Coleta pública de PR, RS e MG em dezembro de 2026

A exportação mensal “Relação Funcionário x Salário” fornece o bruto e o líquido da competência selecionada. O cadastro
aberto de pessoal fornece o salário-base do vínculo na data da consulta. Uma captura do cadastro representa uma única
observação, mesmo que a pessoa trabalhe no órgão há mais tempo.

Execute os comandos a partir de `pipeline`.

```sh
uv run --extra atende folha-municipal ipm-folha-aberta --uf PR RS MG --meses 12
uv run folha-municipal ipm-salario-base --uf PR RS MG
```

O primeiro comando procura a opção **Dados Abertos** no relatório municipal, seleciona a entidade e tenta exportar
as últimas competências oferecidas.
`ipm-servidores-mensal/coleta.csv` registra o resultado do download por órgão, inclusive verificações humanas,
arquivos ausentes e competências efetivamente recebidas. As linhas de eleitos entram em `politicos/ipm.csv`.
Os outros vínculos ficam em `ipm-servidores-mensal/<ibge>/<orgao>/<AAAA-MM>.csv`.

Um CSV obtido pelo próprio cidadão no portal também pode ser importado. O relatório exige que se informe o município,
o órgão, a competência e o link público usados na exportação. A importação preserva as pessoas e competências
ausentes de um arquivo filtrado.

```sh
uv run folha-municipal ipm-importar-folha --arquivo relatorio.csv --ibge 3169406 \
  --orgao prefeitura --competencia 2026-11 \
  --fonte https://trespontas.atende.net/transparencia/item/relacao-funcionario-x-salario
```

O segundo comando lê todas as páginas da API pública de funcionários, cuja consulta padrão inclui vínculos
trabalhando e afastados. Confere a página, o total e as repetições de vínculo antes de aceitar os dados. A API
pode reunir prefeitura, Câmara e outras entidades no mesmo domínio. A entidade original acompanha cada linha.
O diretório `ipm-salario-base/AAAA-MM-DD/` contém `salarios.csv` para eleitos, `servidores.csv` para os demais e
`estado.csv` para a cobertura dos eleitos nos órgãos mapeados. O salário-base é contado por vínculo. Uma pessoa pode
ter mais de um. A coleta pode ser retomada no mesmo dia pelos arquivos locais de cada município. Todos os caminhos
de dados são relativos a `FOLHA_MUNICIPAL_DADOS` (por padrão, `data/folha-municipal`).

A documentação do web service está no [portal de Carazinho](https://carazinho.atende.net/transparencia/item/api-de-dados-abertos-de-pessoal).

A consulta de 13 de dezembro de 2026 percorreu os 210 órgãos então atribuídos à IPM em PR, RS e MG. O cadastro
forneceu 206.832 vínculos de outros servidores e 1.473 de eleitos em 110 municípios. O arquivo mensal dos eleitos
reúne valores de 29 órgãos em 23 municípios. A fonte e a competência acompanham cada registro, inclusive quando
o portal informa zero ou fornece apenas o bruto.

Paranaguá transferiu a consulta para a Elotech. A listagem simples desse portal pode divergir da ficha individual
na mesma competência. O comando abaixo lê os vencimentos e descontos da ficha de cada vínculo, soma as folhas da
competência e exclui as diárias. O arquivo inclui os demais servidores da prefeitura e da Câmara com valores no período.
Os totais mensais dos eleitos vêm do comando de coleta da Elotech.

```sh
uv run folha-municipal elotech-servidores --ibge 4118204 --desde 2025-12 --ate 2026-11
uv run folha-municipal ipm-juntar-eleitos
```

A folha dos servidores de Paranaguá fica em
`elotech-servidores-mensal/4118204/2025-12_2026-11/AAAA-MM-DD/servidores.csv`.
A coleta retoma as fichas já lidas no mesmo dia. A junção dos eleitos grava
`ipm-servidores-mensal/eleitos-pr-rs-mg.csv` e identifica o fornecedor de cada órgão.
