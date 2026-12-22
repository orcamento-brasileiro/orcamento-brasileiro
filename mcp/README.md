# MCP do Orçamento Brasileiro

Liga uma IA (Claude, ChatGPT e outras que falam MCP) aos dados do site: receita, gasto, dívida e resultados das prefeituras e dos governos estaduais. Só leitura, sem login. Endereço: `https://mcp.orcamentobrasileiro.com.br/mcp`.

| Ferramenta | Para quê |
|---|---|
| `buscar_lugar` | Achar uma cidade ou um estado pelo nome |
| `ver_lugar` | As contas e os resultados de um lugar: resumo ou detalhe por assunto |
| `comparar` | De 2 a 10 lugares lado a lado |
| `ranking` | Ordenar cidades ou estados por um indicador e achar a posição de um lugar |

## Como funciona

`gerar.mjs` chama as funções de `site/src/lib`, as mesmas que montam as páginas, e grava em `dados/` um arquivo por lugar. O servidor (`src/`) é um Worker da Cloudflare que só lê esses arquivos: não há banco de dados, e os números são os do site. Quando os dados do site mudam, é preciso gerar e publicar de novo; isso ainda é feito à mão.

Os rankings das contas usam só o ano mais recente e deixam de fora as cidades com valor que parece erro de declaração.

## Rodar neste computador

Precisa de `site/public/data` preenchido e das dependências do site instaladas.

```bash
npm install
npm run gerar     # cerca de 25 s
npm run dev       # http://localhost:8787/mcp
npm run testar    # confere tudo, inclusive contra o site no ar
```

## Publicar

Depois de baixar os dados novos para `site/public/data`:

```bash
npm run gerar
npm run testar
npx wrangler deploy
MCP=https://mcp.orcamentobrasileiro.com.br npm run testar
```

## Conectar

No Claude: Configurações, Conectores, adicionar conector personalizado, com o endereço acima e sem login. No Claude Code:

```bash
claude mcp add --transport http orcamento https://mcp.orcamentobrasileiro.com.br/mcp
```
