# Seguir uma cidade ou um estado por e-mail

Quem visita a página de uma cidade ou de um estado pode deixar o e-mail e receber, no máximo uma vez por mês, o que saiu de novo nas contas daquele lugar. O e-mail sai pelo servidor do Homerow (`mail.inout.email`) como `boletim@orcamentobrasileiro.com.br`, sem serviço de e-mail pago.

Mock aprovado em 26/11/2026: [Seguir cidade — mock](https://claude.ai/artifact/XeNu2DYPLS9enfPH678Tv3) (Claude Design).

## Como funciona

| Parte | Onde | O que faz |
|---|---|---|
| Botão e formulário | `site/src/components/Seguir.astro` | Na cabeça das páginas de cidade e de estado. Só aparece com `PUBLIC_SEGUIR=1` no build. |
| Resumo de cada lugar | `site/src/lib/resumo.ts` → `/seguir/resumo/<alvo>.json` | Gerado com o site. Cada seção (ano em andamento, contas, emendas, contratos, nota do Tesouro) tem uma `chave` que muda quando sai dado novo. |
| Inscrição | `site/functions/api/seguir.ts` | Guarda o pedido no D1 e manda o e-mail de confirmação. |
| Confirmação | `site/functions/api/confirmar.ts` → `/seguir/confirmado` | O link do e-mail de confirmação. |
| Saída | `site/functions/api/sair.ts` → `/seguir/sair` | Pede um clique e apaga. Os três e-mails têm o link: no boletim, um por lugar e um para sair de tudo; na confirmação e no lembrete, um só, que apaga o endereço e tudo o que a pessoa segue. Atende também o "cancelar inscrição" com um clique do Gmail (RFC 8058). |
| Coleta das novidades | `pipeline/src/orcamento_pipeline/novidades_lugares.py` (`uv run novidades-lugares`) | Antes do envio, só para os lugares seguidos: licitações abertas e contratos novos (PNCP) e emendas pagas no último mês fechado (CGU). |
| Envio mensal | `.github/scripts/boletim.py`, `.github/workflows/boletim.yml` | Dia 27 de cada mês. Só manda para quem tem novidade. |
| O texto do e-mail | `.github/scripts/boletim_email.py` | Escolhe o que é novo para cada pessoa e escreve o assunto, a prévia, o HTML e o texto puro. |
| Lembrete | `boletim.py --lembretes`, mesmo workflow | Todo dia. Um lembrete só, 3 dias depois do pedido, para quem não confirmou. |

Os alvos se escrevem `mun-<IBGE de 7 dígitos>` e `uf-<UF>`. O Distrito Federal é sempre `uf-DF`.

O banco tem duas tabelas, `pessoas` e `seguindo`, criadas pela própria função na primeira inscrição (`site/servidor/seguir.ts`). Pedidos sem confirmação são apagados depois de 30 dias, a cada envio de verdade (lembretes ou boletim).

Quem não confirma recebe um único lembrete no 3º dia (todo dia às 12h UTC, pelo workflow Boletim). A data fica em `pessoas.lembrado_em`, coluna criada pelo próprio script. Pedido com mais de 7 dias não recebe lembrete: até dezembro de 2026, o e-mail de confirmação prometia apagar o endereço em 7 dias. Quem não recebeu nem a confirmação (`pedido_em` vazio, o servidor recusou) também não.

## O que entra no e-mail

Mock aprovado em 31/12/2026: [Boletim por e-mail: proposta](https://claude.ai/artifact/FrRfqnPk9SxsQpuB4oLmP5) (Claude Design).

- **Primeiro e-mail:** de cada R$ 100, para onde foi o dinheiro; o ano em andamento; as obras em licitação; os contratos dos últimos 30 dias; as emendas do ano e do último mês fechado.
- **Os seguintes:** só o que saiu depois do último e-mail da pessoa. Seção sem novidade some; sem nenhuma novidade, não sai e-mail.

"O último e-mail da pessoa" está na coluna `enviado`: a chave de cada seção das contas, `novidades_ate` (o último dia de licitações e contratos já contado; o dia do envio fica para o próximo) e `emendas_mes`. Quem ficou mais de 62 dias sem e-mail recebe só os últimos 62.

- **Obras** são as concorrências com texto de obra. Projeto, supervisão e fiscalização não contam. A mesma licitação costuma estar duas vezes no portal, e o coletor junta as duas.
- **Órgãos:** só os do Executivo do lugar. Câmara, Assembleia, Justiça e consórcios de cidades ficam de fora.
- **Valor errado:** o portal aceita qualquer número. Os maiores contratos são conferidos um a um, como no site, e a licitação acima de metade do gasto do ano sai sem valor.
- **Privacidade:** os textos passam pelo filtro do site (`textos_contratos.Limpador`), e o nome de pessoa física contratada não vai no e-mail.
- **Ritmo:** o portal bloqueia quem pede rápido. As licitações vão uma consulta a cada 2,5 s (uns 15 minutos para 80 lugares) e os contratos, dois dias por vez (uns 30 minutos por mês).
- **Portal sem resposta:** se a coleta de um lugar falha, quem segue esse lugar fica para a próxima rodada. Rodar de novo no mesmo dia é seguro: quem já recebeu não recebe outra vez.

## Para ligar (uma vez)

1. **Caixa de e-mail.** No repositório do Homerow, acrescentar `boletim@orcamentobrasileiro.com.br:<hash>` em `EXTRA_MAILBOXES` no `config.env` (fora do git), com uma senha só dela, e publicar com `./hrow deploy`. O script local `.claude/seguir-senhas.sh` faz isso e grava as senhas nos dois lados, sem mostrá-las. O domínio já tem MX, SPF, DKIM e DMARC.
2. **Banco D1.** Feito em 26/11/2026: o banco `orcamento-seguir` está ligado ao site como `DB` em `site/wrangler.toml`, que vale para produção e para as prévias. Com esse arquivo, as ligações e variáveis do Pages ficam no repositório, não no painel.
3. **Senha do e-mail no Pages:** `npx wrangler pages secret put SMTP_SENHA --project-name orcamento-brasileiro` (só produção; as prévias ficam sem e-mail e só registram no log). As outras variáveis têm padrão (`mail.inout.email`, porta 465, usuário = remetente).
4. **Segredos do GitHub** para o envio mensal:
   ```bash
   gh secret set D1_SEGUIR_ID
   gh secret set CF_D1_TOKEN
   gh secret set BOLETIM_SMTP_SENHA
   ```
   `CF_D1_TOKEN` é um token da Cloudflare com permissão "D1 Edit" na conta. `CLOUDFLARE_ACCOUNT_ID` já existe.
5. **Testar o e-mail** antes de ligar o botão: rodar o workflow Boletim à mão com `teste_para` = seu endereço. Ele manda um exemplo sem tocar no banco.
6. **Ligar o botão:**
   ```bash
   gh variable set SEGUIR_LIGADO --body 1
   ```
   A próxima publicação do site já mostra o botão, e o envio do dia 27 passa a rodar sozinho.

## Cuidados

- O boletim sai pelo mesmo IP do e-mail pessoal. Se muita gente marcar como spam, o e-mail do dia a dia também sofre. Por isso: confirmação obrigatória, cancelar com um clique, no máximo 400 e-mails por rodada e 1,5 s entre um e outro.
- Para olhar o que sairia sem mandar nada: workflow Boletim com `modo = ensaio`. Os e-mails ficam como artefato da execução por 7 dias. O repositório é público, e o artefato também: por isso o ensaio sai sem o endereço nem o código de cada pessoa.
- Testar no computador: `PUBLIC_SEGUIR=1 npm run build` e depois `npx wrangler pages dev dist` dentro de `site/` (usa um D1 local, em `site/.wrangler/`). Sem `SMTP_SENHA`, o e-mail de confirmação só aparece no log.
