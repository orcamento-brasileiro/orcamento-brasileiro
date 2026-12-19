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

O app da Meta é o "Orçamento Brasileiro", caso de uso "Manage messaging & content on Instagram", com o "Unified login". Nesse tipo de app tudo passa por `graph.facebook.com` com o id da conta, e o token é o de usuário do sistema.

Enquanto o app não passa pelo App Review, o robô só recebe mensagens de quem tem papel no app (administrador ou Instagram Tester). Dá para testar tudo assim.

1. **Permissão de mensagens.** No painel: Casos de uso → Manage messaging & content on Instagram → Personalizar → "API setup with Unified login". Em "Edit permissions", incluir `instagram_manage_messages`. Depois, em "2. Generate access tokens", gerar um token novo: o antigo não ganha a permissão sozinho.
2. **Segredos no Pages** (só produção). O valor entra pela área de transferência, sem aparecer na tela:
   ```bash
   pbpaste | npx wrangler pages secret put IG_TOKEN --project-name orcamento-brasileiro
   ```
   O mesmo para `IG_APP_SECRET` (Configurações do app → Básico → Chave secreta do app) e `IG_VERIFY_TOKEN` (uma senha qualquer, inventada na hora, que volta a ser usada no passo 4).
3. **Publicar o site.** Segredo novo só vale na publicação seguinte: mesclar na main ou rodar o workflow Publicar à mão.
4. **Cadastrar o endereço.** Na mesma aba do painel, "Configure webhooks": `https://orcamentobrasileiro.com.br/api/instagram`, o `IG_VERIFY_TOKEN`, e marcar o campo `messages`.
5. **Ligar os avisos para a conta**, uma vez, com o token do passo 1:
   ```bash
   curl -X POST "https://graph.facebook.com/v21.0/<id da conta>/subscribed_apps" -d "subscribed_fields=messages" -d "access_token=$IG_TOKEN"
   ```
6. **Pôr o app no modo Live.** A Meta só manda avisos de verdade para app publicado. Pede o endereço da política de privacidade (`/privacidade`).
7. **Testar.** De uma segunda conta, convidada como Instagram Tester e com o convite aceito, mandar uma DM com o nome de uma cidade. Para ver o que o robô fez:
   ```bash
   npx wrangler pages deployment tail --project-name orcamento-brasileiro
   ```
8. **Abrir para todos.** Pedir o Advanced Access de `instagram_manage_messages` no App Review. Pede a verificação do negócio dono do app.

Para um ensaio sem enviar nada, pular o `IG_TOKEN` no passo 2: a resposta só vai para o log, com o id de quem escreveu. Com `IG_SO_PARA` (ids separados por vírgula), só essas pessoas recebem resposta.

Sem `IG_APP_SECRET` o endereço responde 503 a qualquer aviso, e sem `IG_VERIFY_TOKEN` recusa o cadastro. Por isso o código pode ir para a main sem ligar nada.

A documentação da Meta lida em 19/12/2026 não mostra o endereço de envio para o Unified login. O código usa `graph.facebook.com/<id da conta>/messages`, por analogia com a publicação; só o primeiro teste confirma.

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
