# Folha municipal: lotes do grupo "portal próprio, sem robô"

Em 06/12/2026, depois de juntar onze ramos, sobraram 1.285 órgãos (991 prefeituras e 294 Câmaras) com
`empresa = site-proprio` ou `site-camara` no `orgaos.csv` e nenhuma folha coletada. Eles estão em
`pipeline/referencia/folha-municipal/familias-site-proprio.csv`, cada um com a família do site:

| Coluna | O que é |
|---|---|
| `uf`, `municipio`, `orgao`, `ibge` | o órgão |
| `familia` | o sistema do site, do levantamento da sessão Fornecedores escondidos (`docs/folha-familias-sem-robo.md`) |
| `link`, `site` | o link da folha que o PNTP guardou e o site do órgão |
| `captcha` | `sim` se a visita viu captcha em alguma página |
| `tec`, `caminhos` | sinais técnicos e os caminhos que pareciam levar à folha |

A família vem de sinais das páginas e pode errar: confira.

O objetivo é esgotar o grupo antes de passar a outros. Ele foi dividido em nove lotes, um por sessão:

| Lote | Órgãos | O quê |
|---|---:|---|
| A | 180 | famílias que já têm robô no ramo: ligar os órgãos e ampliar o leitor onde precisar |
| B | 155 | Minas Gerais (Portal pt.<cidade>, servicosaocidadao, SGC e outros) |
| C | 170 | São Paulo e RS (GeneXus, BW, Webline, Syssolution, Tche e outros) |
| D | 146 | Norte e Goiás (Portal RO, Portal TO, Diretório Digital e outros) |
| E1 | 110 | PI e MA: Adianti, Portal v2 PI, Simples Internet |
| E2 | 89 | PI e MA: Laravel e outros menores |
| F | 118 | RN, PE, AL, BA, PB: Sispublic, Lógica App, Kalana e outros |
| G1 | 160 | sem família, no Nordeste (BA, AL, PB, PI, MA, RN, CE, PE, SE) |
| G2 | 157 | sem família, nas outras UFs |

## Como trabalhar num lote

Terminar o lote quer dizer: todo órgão dele passou por um robô e ficou `coletado`, `sem-consulta` (com o motivo),
`sem-eleitos` ou `erro` (com o motivo). Nenhum fica só na lista.

1. Para cada família, da maior para a menor, descubra como a folha mensal nominal chega ao navegador (API, arquivo
   por mês, formulário). Use o navegador embutido só se precisar de JavaScript.
2. Se a folha está no portal de uma empresa que já tem robô, ligue o órgão a ele. Se é um sistema que se repete,
   escreva um robô `pipeline/src/orcamento_pipeline/folha_municipal/robos/<nome>.py`, no molde de
   `robos/voltaredonda.py`:
   - uma docstring dizendo como o portal funciona;
   - `EMPRESAS = ("<nome>",)`;
   - `coletar(orgao, meses)` devolvendo `(list[Linha], resumo)`;
   - `SemConsulta` quando o órgão não publica.

   Use `comum.mandato`. Na prefeitura ficam só prefeito e vice; na Câmara, só vereadores. Uma linha por pessoa e
   mês, só a folha mensal. Se a tabela tiver o nome mas não o cargo, use `comum.eleitos_2024` com nome idêntico,
   como em `robos/fiorilli.py`.
3. Ligue cada órgão ao robô com uma linha em `pipeline/referencia/folha-municipal/correcoes.csv`, que é CRLF:
   - colunas `ibge, uf, municipio, orgao, empresa, link, motivo, data`;
   - `empresa` é o valor de `EMPRESAS` do robô;
   - `link` é a página da folha;
   - o motivo deve ser curto e dizer o que você viu.

   Depois reaplique em `orgaos.csv`:
   ```python
   from orcamento_pipeline.folha_municipal import mapa
   from orcamento_pipeline.folha_municipal.comum import ler_csv, gravar_csv
   o = ler_csv(mapa.ORGAOS); mapa.aplicar_correcoes(o)
   o.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"])); gravar_csv(mapa.ORGAOS, o, mapa.CAMPOS)
   ```
   O órgão que não publica a folha nominal, ou que exige captcha, login ou CPF, segue um destes caminhos:
   - recebe `empresa = sem-consulta`, com o motivo, e entra em `estado/semconsulta.csv` (veja como
     `robos/semconsulta.py` o trata);
   - ou o robô da família devolve `SemConsulta`.
4. Escreva testes sem rede em `pipeline/tests/test_folha_municipal_<nome>.py`. Em `pipeline/`, este comando tem de
   passar inteiro:
   ```
   uv run -q python -m unittest discover -s tests -p 'test_folha_municipal*.py'
   ```
5. Colete de verdade, de dentro de `pipeline/`:
   ```
   FOLHA_MUNICIPAL_DADOS=/Users/guilherme.prokisch/Projects/orcamento-br/.claude/worktrees/folha-municipal/data/folha-municipal \
     uv run -q folha-municipal coletar --robo <robô> --meses 12 --paralelo 2
   ```
   Confira à mão, contra o site, o salário de um prefeito e de dois vereadores por família.
6. Faça commit no seu ramo: robôs, testes, `estado/<robô>.csv`, `correcoes.csv` e `orgaos.csv`. Faça commits por
   família, para não perder trabalho. Sem push e sem PR.

Termine com uma tabela de família, órgãos, coletados, sem consulta, sem eleitos e erro, com o motivo principal de
quem ficou de fora, e a lista de órgãos que você não conseguiu fechar.

## Regras

**Dados pessoais e bloqueios**
- Nunca guarde nem imprima CPF, dado bancário, data de nascimento ou PIS. Se um arquivo aberto trouxer CPF, leia só
  nome, cargo e valores, e não salve o arquivo bruto no repositório.
- Não contorne captcha, login, pedido de CPF de quem consulta, token nem desafio anti-robô. Isso inclui a página
  "Just a moment" ou o Turnstile do Cloudflare. Se o portal pede, o órgão fica `sem-consulta`, com esse motivo.
- `comum.UA` é um User-Agent de navegador de propósito: não mude.

**Arquivos que você não mexe**
- Não apague dados sem perguntar.
- Não mexa em `estado/ipm.csv` nem no robô do IPM.
- Sem push e sem PR. Nada é enviado a ninguém.

**Um robô por órgão**
- Antes de ligar um órgão, veja se ele já está em outro `estado/*.csv`.
- Não mexa em órgãos de fora do seu lote.
- Se for rodar um robô que outras sessões também usam, rode só os seus órgãos, com `--uf` e `--municipio`.

**Módulos comuns**
- Já existem `robos/_repasse.py` (`links`, `abrir`, `repassar`, `tentar`) e `robos/_procura.py` (`sistema`,
  `procurar`, `pistas`). Use-os sem mudar a assinatura.
- Se precisar de um ajudante novo, dê a ele o nome do seu robô (`robos/_<robô>_*.py`). Não use nome genérico, porque
  outra sessão pode criar o mesmo.

**Pasta de dados e coleta**
- Os dados (`politicos/<robô>.csv`) vão para a pasta comum de `FOLHA_MUNICIPAL_DADOS`, e cada robô grava só os seus
  arquivos.
- Ponha tempo-limite de uns 60 s nos pedidos, para um portal lento virar `erro` em vez de prender a rodada.

**Ambiente**
- O arquivo do TSE é `data/raw/tse/consulta_cand_2024.zip`, na raiz do worktree. Se faltar, crie o link:
  `ln -s /Users/guilherme.prokisch/Projects/orcamento-br/data/raw/tse data/raw/tse`.
- O shell é zsh com zoxide. Use `builtin cd`, `command cp -f` e `command rm -f`.
