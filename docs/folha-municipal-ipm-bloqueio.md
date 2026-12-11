# IPM/Atende.Net no PR/RS/MG: onde travou e o que tentar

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
