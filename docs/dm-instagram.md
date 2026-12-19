# Buscar a cidade pela DM do Instagram

Quem manda o nome de uma cidade por DM para o @orcamentobrasileiro recebe, na hora, o link da página da prefeitura e, se já houver, o Reel da série "Sua Cidade". É um protótipo: o código está pronto e testado no computador, mas **nada está ligado na Meta**.

## Como funciona

| Parte | Onde | O que faz |
|---|---|---|
| Endereço que a Meta chama | `site/functions/api/instagram.ts` → `/api/instagram` | Confere a assinatura do aviso, responde 200 e manda a resposta pela API de mensagens. |
| Busca e textos | `site/servidor/instagram.ts` | Lê o aviso, acha a cidade e monta a resposta. Não depende da Cloudflare. |
| Testes | `site/servidor/instagram.test.mjs` | `node --test servidor/instagram.test.mjs`, dentro de `site/`. |
| Cidades | `/cidades/lista.json` | A mesma lista da busca de `/cidades/`. |
| Vídeos | `social/sua-cidade/videos.json` no espelho | A lista que o robô da série refaz de 2 em 2 horas. |

A busca aceita o nome com ou sem acento, com o estado ("Campinas SP", "Bonito no Pará"), no meio de uma frase ("quero o vídeo de Sorocaba"), com erro de digitação ("campnas") e alguns apelidos (Rio, BH, Floripa). Quando o nome existe em mais de um estado, o robô pergunta qual e oferece botões.

**Quando o robô fica quieto.** Elogio, pergunta, reclamação, figurinha, foto, resposta a story e qualquer frase que não tenha o nome de uma cidade ficam sem resposta automática, para uma pessoa responder. A regra é: na dúvida entre responder errado e calar, cala. "Não achei essa cidade" só sai para mensagens de até três palavras.

## Para ligar (uma vez)

Enquanto o app não passa pelo App Review da Meta, o robô só recebe mensagens de quem tem papel no app (administrador ou testador). Dá para testar tudo assim.

1. **No Instagram**, na conta @orcamentobrasileiro: Configurações → Mensagens e respostas ao story → Controles de mensagens → Ferramentas conectadas → ligar "Permitir acesso às mensagens".
2. **No painel do app da Meta**: pedir a permissão `instagram_manage_messages` e gerar um token da página com ela. O app de hoje só publica e lê métricas. Os nomes exatos das permissões e das telas mudam; conferir no painel.
3. **Segredos no Pages** (só produção):
   ```bash
   npx wrangler pages secret put IG_VERIFY_TOKEN --project-name orcamento-brasileiro
   npx wrangler pages secret put IG_APP_SECRET --project-name orcamento-brasileiro
   ```
   `IG_VERIFY_TOKEN` é uma senha qualquer, inventada na hora. `IG_APP_SECRET` é a "chave secreta do app" do painel.
4. **Cadastrar o endereço** no painel do app, em Webhooks, objeto Instagram: `https://orcamentobrasileiro.com.br/api/instagram`, com o mesmo `IG_VERIFY_TOKEN`, campo `messages`.
5. **Ensaio sem enviar.** Sem `IG_TOKEN`, a resposta só vai para o log. Mandar uma DM de uma segunda conta (testadora do app) e olhar o log do Pages: aparece o texto que sairia e o id de quem escreveu.
6. **Ligar só para a conta de teste:** gravar `IG_SO_PARA` com esse id e `IG_TOKEN` com o token do passo 2. Só quem está em `IG_SO_PARA` recebe resposta.
7. **Abrir para todos:** depois do App Review, apagar `IG_SO_PARA`.

Sem `IG_APP_SECRET` o endereço responde 503 a qualquer aviso, e sem `IG_VERIFY_TOKEN` recusa o cadastro. Por isso o código pode ir para a main sem ligar nada.

## Testar no computador

Dentro de `site/`, com uma pasta que tenha `cidades/lista.json` (o `dist` de um build ou uma cópia da lista do site):

```bash
npx wrangler pages dev dist --binding IG_APP_SECRET=segredo-de-teste --binding IG_VERIFY_TOKEN=verificacao-de-teste
```

O aviso precisa ir assinado: o cabeçalho `X-Hub-Signature-256` leva `sha256=` e o HMAC-SHA256 do corpo, feito com o segredo. Sem `IG_TOKEN`, a resposta aparece no terminal.

## O que falta e o que observar

- **App Review.** Para receber mensagens do público, a Meta precisa aprovar a permissão de mensagens, o que costuma pedir a verificação do negócio.
- **Os textos das respostas** são rascunho; estão em `responder()`, em `site/servidor/instagram.ts`.
- **Aviso repetido.** A Meta repete o aviso se o 200 demorar. O robô não guarda o que já respondeu: num caso desses, a pessoa receberia a resposta duas vezes.
- **Tempo de processamento.** Montar a lista das 5.570 cidades leva uns 10 ms no computador, na primeira mensagem de cada servidor. O plano gratuito do Pages dá 10 ms por pedido. Se o log mostrar o limite estourado, a saída é gerar a lista já pronta junto com o site.
- **Botões** de escolha só aparecem no aplicativo do celular. O texto traz as mesmas opções para quem está no computador.
- **O Reel vai como link.** Mandar o Reel como anexo da própria conta pede o id do post, que o `videos.json` não tem.
- **Comentários.** Responder por DM a quem comenta o nome da cidade num Reel não está feito. A busca serviria igual; falta receber o aviso de comentário e mandar a resposta, uma por comentário.
- **Janela de 24 horas.** A Meta só deixa responder até 24 horas depois da última mensagem da pessoa. Como o robô responde na hora, isso só importa se ele ficar fora do ar.
