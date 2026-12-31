# MCP do Orçamento Brasileiro

Liga uma IA (Claude, ChatGPT e outras que falam MCP) aos dados do site: receita, gasto, dívida e resultados das prefeituras e dos governos estaduais, e as emendas parlamentares de cada deputado federal e senador. Só leitura, sem login. Endereço: `https://mcp.orcamentobrasileiro.com.br/mcp`.

| Ferramenta | Para quê |
|---|---|
| `buscar_lugar` | Achar uma cidade ou um estado pelo nome |
| `ver_lugar` | As contas e os resultados de um lugar: resumo ou detalhe por assunto |
| `comparar` | De 2 a 10 lugares lado a lado |
| `ranking` | Ordenar cidades ou estados por um indicador e achar a posição de um lugar |
| `emendas_de_politico` | O que um deputado federal ou senador mandou: total pago, por ano, Pix, cidades, estados, áreas e quem recebeu |
| `quem_mandou_emendas` | Quem mais mandou num ano, no país ou para uma cidade ou estado; separa Câmara e Senado, só Pix e o estado do político |

## Como funciona

`gerar.mjs` chama as funções de `site/src/lib`, as mesmas que montam as páginas, e grava em `dados/` um arquivo por lugar. O servidor (`src/`) é um Worker da Cloudflare que só lê esses arquivos: não há banco de dados, e os números são os do site. A cada publicação do site, o GitHub Actions gera, testa e publica o MCP com os mesmos dados.

Os rankings das contas usam só o ano mais recente e deixam de fora as cidades com valor que parece erro de declaração.

### As emendas por político

`uv run mcp-emendas` (`pipeline/src/orcamento_pipeline/mcp_emendas.py`, chamado por `npm run gerar`) baixa o arquivo público de pagamentos, o mesmo da busca de emendas do site, e grava `dados/emendas/`: um arquivo por político, um por ano e os lugares em grupos. Nada disso vai para o bucket.

- O valor é o pago, de 2014 em diante. O que cada emenda prometia pagar (os planos de trabalho) não entra, então plano de emenda Pix não liberado nunca aparece como destino.
- Para uma pessoa contam só as emendas individuais e Pix. As de bancada, comissão e relator vêm à parte, com o nome do grupo.
- As emendas de deputados estaduais não estão aqui: a resposta explica e dá o link.
- O dinheiro que o Portal mostra como pago ao Banco do Brasil não conta como destino, nem para Brasília: o banco só repassa. Ele aparece num campo próprio.
- Quem recebeu só sai com nome se for órgão, entidade ou sociedade. Pessoa física e firma que pode levar o nome do dono contam só na soma. A gravação para se achar CPF, telefone ou e-mail.

A CGU identifica o autor só pelo nome. O gerador liga cada nome a uma pessoa com a lista `pipeline/referencia/congresso-desde-2011.json` (Câmara e Senado): soma quem aparece com mais de um nome e separa quem tem o mesmo nome. Por isso alguns políticos têm aqui um valor diferente do da página deles no site, que ainda usa um nome só; a resposta avisa quando soma nomes.

A cada legislatura nova (a próxima começa em 1º de fevereiro de 2027), ou quando o gerador avisar que um nome está "fora do cadastro", refaça a lista e faça o commit dela (na legislatura nova, acrescente antes o número em `LEGISLATURAS`, no gerador):

```bash
cd ../pipeline && uv run mcp-emendas --cadastro
```

## Rodar neste computador

Precisa de `site/public/data` preenchido, das dependências do site instaladas e do `uv`.

```bash
npm install
npm run gerar     # cerca de 40 s; só as emendas: npm run gerar:emendas
npm run dev       # http://localhost:8787/mcp
npm run testar    # confere tudo, inclusive contra o site no ar
```

## Publicar

O fim de `.github/workflows/publicar.yml` faz isso sozinho na `main`; num pull request, só gera e testa. Precisa do secret `CF_WORKERS_TOKEN`: um token da Cloudflare criado pelo modelo "Edit Cloudflare Workers", limitado a esta conta e a orcamento.com.br.

À mão, com os dados novos em `site/public/data`:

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
