# Sonner e Cecam: o que já sabemos (nota para continuar)

Nota de passagem (10/12/2026). Projeto: `orcamento-br`, worktree `.claude/worktrees/folha-municipal`,
branch `feat/folha-municipal`. Os robôs estão em `pipeline/src/orcamento_pipeline/folha_municipal/robos/`
(`sonner.py`, `cecam.py`). Hoje ambos devolvem `sem-consulta`; a meta é coletar prefeito/vice/vereador.

## Sonner (55 órgãos; o maior dos bloqueados)

- Portal novo (Angular) em `<órgão>/portal/`; o link do PNTP (`/portalcidadao/#hash`) aponta para o antigo (GWT).
  `sonner.py` já sabe checar `/GRP/webservices/public/portal-direcionamento/portal-novo-ativo` e listar a árvore
  em `/GRP/pic/api/funcionalidade`.
- Componentes relevantes (todos `requerAutenticacao: false`):
  - `grh-visualiza-salario-funcionario` — **busca por nome** ("Digite o nome do funcionário") + reCAPTCHA v2.
  - `grh-folha-pagto-sintetico` — **assistente "1 Filtro" → "2 Relatório gerado"**, botão **Emitir**; deve gerar a
    folha inteira do mês (melhor que nome a nome).
  - `grh-lista-funcionario` (PDF) e `grh-contra-cheque`.
- Como abrir um componente: carregar `<base>/portal/`, preencher a busca ("Buscar serviços…") e clicar no resultado.
  A URL vira `.../portal/transparencia/(inline:item/<id>)`, ex.:
  `.../portal/transparencia/(inline:item/transparencia-folha-de-pagamento-sintetico-7jsyqd)`.
- **reCAPTCHA v2**, o mesmo sitekey em todos: `6LfWQFspAAAAAKkgCUbieWPcFmAAq6-hzD1STXhP`.
- **CapSolver resolve esse sitekey** (`ReCaptchaV2TaskProxyLess`, ~2 s, token de ~2.788 chars).
- O clique em **Emitir** abre o reCAPTCHA (Google anchor/bframe) e **só dispara o request depois de resolvido**.
  O app envia o token no header **`Recaptcha-Token`** (string encontrada no `main-*.js`).
- **O que falta:** descobrir como o Angular consome o token. Injetar só no `textarea[name=g-recaptcha-response]` e
  sobrescrever `grecaptcha.getResponse` **não** dispara a geração (o clique caiu em
  `/GRP/pic/api/agente/identidade/disponibilidade`). Caminhos a tentar:
  1. capturar o `callback` do reCAPTCHA (Google `___grecaptcha_cfg`) e chamá-lo com o token; ou
  2. achar o método/estado do componente que monta o header `Recaptcha-Token` e setá-lo; ou
  3. interceptar a chamada do reCAPTCHA e devolver o token do CapSolver direto (route/proxy do widget).
- Depois de emitir: capturar o request do relatório (URL, headers) e baixar/parsear o PDF/planilha; filtrar
  prefeito/vice/vereadores (nome do cargo) e montar `Linha`.

## Cecam (44 órgãos)

- Portal ASP.NET/DevExpress (`<cidade>.cecam.com.br/<pasta>/Pages/Geral/wfFolhaPagamentoServidor.aspx`), com popup
  "VALIDAÇÃO CAPTCHA": imagem de 4 letras em `controle/ImageHandler.ashx` (JPEG ~2 KB, confirmado em Cananéia).
- `cecam.py` já acha a tela, confere o captcha e devolve `sem-consulta`.
- **CapSolver `ImageToTextTask` falhou** com `ERROR_TASK_NOT_FOUND` ("task data has expired") logo após criar a
  tarefa — investigar (tipo/conta) ou usar **OCR local** (Tesseract) na imagem.
- Falta: resolver a imagem, enviar o formulário (ASP.NET `__VIEWSTATE`/`__EVENTVALIDATION` + DevExpress callback)
  e parsear a grade.

## Ambiente

- CapSolver e Floppydata em `~/.config/orcamento-br/ipm.env`; Bright Data em `~/.config/orcamento-br/brightdata.env`.
- Browser com display: `ssh claude@claude-browser`, `~/folha` (código + venv + rebrowser + xvfb).
- Reproduzir a sondagem do Sonner: Playwright headless (local), abrir `/portal/`, buscar "folha de pagamento",
  clicar no resultado, ler o sitekey, clicar "Emitir", resolver via CapSolver.

## Sugestão de ordem

Sonner (55) pela **Folha de pagamento sintético** (relatório completo) e Cecam (44) pela imagem + OCR. Se a
injeção do reCAPTCHA do Sonner travar, o caminho mais robusto é resolver o captcha dentro de um browser cujo IP a
gente controla (CapSolver ProxyLess costuma funcionar para reCAPTCHA) e disparar o `Emitir` com o token no
`Recaptcha-Token`.
