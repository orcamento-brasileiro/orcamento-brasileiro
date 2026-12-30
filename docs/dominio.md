# Mudança do endereço do site: orcamentobrasileiro.com.br → orcamento.com.br

O site passa a morar em `orcamento.com.br`, mais fácil de lembrar e de falar. O nome do projeto e os perfis nas redes continuam "Orçamento Brasileiro".

**O que não muda de endereço:** os e-mails (`contato@` e `boletim@orcamentobrasileiro.com.br`), os dados (`dados.orcamentobrasileiro.com.br`) e o MCP (`mcp.orcamentobrasileiro.com.br`). Por isso **o domínio antigo tem de continuar registrado e na Cloudflare**, sem prazo para acabar. Ele vence em 19/11/2028.

**Situação em 30/12/2026:** passos 1 a 4 feitos, com o redirecionamento ainda temporário (302). Faltam o 301 e os passos 5 e 6.

## A virada, na ordem

Cada passo deixa o site funcionando nos dois endereços, e dá para parar ou voltar entre um e outro. Depois de cada um, o conferidor diz se está certo (ele só lê):

```bash
.github/scripts/conferir-dominio.sh dados
```

### 1. Liberar os dados para o endereço novo

O balde do Backblaze B2 (`orcamento-brasileiro-dados`) só aceita consultas do site antigo e das prévias. Sem este passo, as buscas de contratos, obras e emendas param no endereço novo. Em vez de mudar o balde, duas regras na zona `orcamentobrasileiro.com.br` da Cloudflare, que fica na frente dele, valem só para pedidos vindos de `https://orcamento.com.br`:

- **Response Header Transform Rule "dados: liberar orcamento.com.br":** põe na resposta `Access-Control-Allow-Origin: https://orcamento.com.br`, `Access-Control-Expose-Headers` e `Vary`. Atua depois do cache, então não é preciso limpá-lo.
- **Request Header Transform Rule "dados: consulta previa de orcamento.com.br":** navegadores mais antigos perguntam antes, com um `OPTIONS`, e o balde recusaria. A regra faz só essa pergunta chegar ao balde com o endereço antigo.

Se um dia o balde trocar de lugar ou de regra de CORS, acrescentar `https://orcamento.com.br` lá e apagar as duas.

Conferir com `conferir-dominio.sh dados`.

### 2. Pôr o site no endereço novo

1. Em Workers & Pages → `orcamento-brasileiro` → Custom domains, acrescentar `orcamento.com.br`. A Cloudflare troca o A `192.0.2.1` e o AAAA `100::`, que não levam a lugar nenhum, pelo registro do projeto. A regra de redirecionamento continua ligada, então nada sai do ar enquanto o certificado é feito. Ela só não pode pegar `/.well-known/`, onde a Cloudflare confere o domínio: com o desvio, ele fica em "Verifying" (condição `not starts_with(http.request.uri.path, "/.well-known/")`).
2. Na zona nova, ligar SSL/TLS → Edge Certificates → Always Use HTTPS, como na antiga.
3. Com o domínio "Active" no Pages, editar a regra "Levar ao orcamentobrasileiro.com.br" da zona nova para virar "www leva ao endereço sem www": condição `http.host eq "www.orcamento.com.br"`, destino `concat("https://orcamento.com.br", http.request.uri.path)`, 301, mantendo a query. **Se ela continuasse valendo para todas as visitas, o passo 4 deixaria os dois endereços se mandando um para o outro.**
4. O `robots.txt` do site aceita robôs de IA: conferir em AI Crawl Control que a Cloudflare não os bloqueia nem acrescenta nada ao arquivo. Em 30/12/2026, os interruptores de Security → Settings das duas zonas eram iguais.

Conferir com `conferir-dominio.sh novo`.

### 3. Juntar o PR

A publicação leva cerca de 20 minutos. A partir dela, as páginas se apresentam com o endereço novo, e o boletim e o MCP mandam para ele. Não juntar outro PR enquanto ela roda, porque cancela a publicação.

Conferir com `conferir-dominio.sh site`.

### 4. Levar o endereço antigo para o novo

Na zona `orcamentobrasileiro.com.br`, em Rules → Redirect Rules, criar a regra "Levar ao orcamento.com.br":

```
(http.host in {"orcamentobrasileiro.com.br" "www.orcamentobrasileiro.com.br"}
 and not starts_with(http.request.uri.path, "/api/")
 and not starts_with(http.request.uri.path, "/aprenda")
 and not starts_with(http.request.uri.path, "/_astro/")
 and not starts_with(http.request.uri.path, "/data/")
 and not starts_with(http.request.uri.path, "/.well-known/")
 and not ends_with(http.request.uri.path, ".json"))
```

Redirecionamento dinâmico para `concat("https://orcamento.com.br", http.request.uri.path)`, mantendo a query. Começar com **302** e trocar para **301** um ou dois dias depois: o navegador guarda o 301, e com ele não se volta atrás de uma hora para outra. O `#` do link (por exemplo, `#emendas`) o navegador leva sozinho.

A regra diz os dois endereços um por um para não pegar `dados.` nem `mcp.`. As exceções:

- `/api/`: os e-mails já enviados têm o link de cancelar no endereço antigo, e o "cancelar inscrição" do Gmail se perde num redirecionamento.
- `/aprenda`: as lições lidas ficam guardadas no navegador, presas ao endereço antigo. A página as lê e passa para o novo (`site/src/lib/licoes-lidas.ts`). Quem entra direto pelo endereço novo começa sem as marcas.
- `/_astro/`: os arquivos que essas páginas e as abas já abertas usam.
- `/data/` e os `.json`: programas que leem as listas do site, como `docs/video-vox/caixa/dia.sh` e a lista de cidades das respostas do Instagram. O `curl` sem `-L` não segue o redirecionamento nem acusa erro, e gravaria um arquivo vazio por cima do bom.
- `/.well-known/`: a renovação do certificado do endereço antigo.

Os dois endereços continuam ligados ao projeto no Pages: é ele que atende as exceções.

Conferir com `conferir-dominio.sh antigo` (aceita 302 ou 301 e diz qual está valendo) e, no fim, com `conferir-dominio.sh`.

### 5. Avisar o Google

No Search Console, só depois do 301: acrescentar a propriedade `orcamento.com.br` e, na do endereço antigo, usar Configurações → Mudança de endereço. As visitas vindas da busca podem oscilar por algumas semanas.

### 6. Trocar o que está fora do site

O link da bio do Instagram, do TikTok, do YouTube e do X, e o site no GitHub. Os vídeos e posts antigos ficam como estão, porque o endereço deles continua funcionando.

## Voltar atrás

Desligar a regra do passo 4 e o endereço antigo volta a mostrar o site na hora, exceto para quem já recebeu o 301. Se for para desistir de vez: reverter o PR, devolver a regra da zona nova ao que era (todas as visitas menos `/.well-known/`, para `https://orcamentobrasileiro.com.br`, só depois de desligar a do passo 4) e tirar o domínio do Pages.

## Depois

- As visitas passam a ser contadas na zona `orcamento.com.br` do painel da Cloudflare. Para comparar com antes, somar as duas.
- Conferir por alguns dias, no navegador, uma cidade grande, a busca de contratos e o "Seguir".
- Uns seis meses depois, tirar a exceção `/aprenda` da regra e o trecho do endereço antigo em `licoes-lidas.ts`. A exceção `/api/` fica.
