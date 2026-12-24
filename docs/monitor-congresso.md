# Monitor do Congresso

Para que serve: saber **o que vai a voto e quando** na Câmara, no Senado e no Congresso, e **o que foi votado e por quanto**,
para não ficar esperando sem saber se a matéria está na pauta. Em 10/12/2026 esperamos a Câmara votar a PEC do ajuste
fiscal, e a pauta oficial da sessão não mostrava a PEC.

```
uv run agenda-congresso                      # agenda de hoje a +14 dias, votações dos últimos 3 dias
uv run agenda-congresso --hoje 2026-12-10    # como se fosse esse dia
uv run agenda-congresso --acompanhar "PLP 108/2024"
```

- Código: `pipeline/src/orcamento_pipeline/congresso.py`. Testes: `pipeline/tests/test_congresso.py`.
- Matérias acompanhadas: `pipeline/referencia/congresso-acompanhar.json`, editado à mão.
- Saída: `data/congresso/agenda-congresso.json`. A rodada anterior fica em `agenda-congresso.anterior.json`, e o que mudou
  entre as duas vai em `novidades`.

## Fontes

Nenhuma das APIs pede chave. Uma rodada completa (14 dias à frente, 3 para trás) faz umas 440 chamadas e leva uns 45 s.

| API | O que dá | O que não dá |
|---|---|---|
| Câmara `/eventos?dataInicio&dataFim` | Sessões e reuniões, com `situacao` (Convocada, Em Andamento, Encerrada, Cancelada) e órgão. Lista também as sessões do Congresso (órgão CN). | Sessões que ainda não foram convocadas. O Plenário é convocado um ou dois dias antes, então não há agenda das próximas semanas. A pauta das sessões do Congresso vem vazia. |
| Câmara `/eventos/{id}/pauta` | Os itens em ordem, com fase (`topico`), regime e a proposição (id, sigla, ementa). Quando o item é um parecer (PEP), a matéria de fato vem em `proposicaoRelacionada_`. | Matérias que entram "sobre a mesa" ou por acordo depois que a pauta sai, e matérias apensadas a um item. |
| Câmara `/votacoes?dataInicio&dataFim` | Todas as votações (simbólicas e nominais), com `descricao`, `aprovacao`, evento e proposição. O placar está **no texto** da descrição ("Sim: 361; Não: 122; Abstenção: 2; Total: 485"). | Placar em campo próprio. **Volta vazio quando `dataInicio == dataFim`**: o coletor pede o fim um dia adiante. |
| Câmara `/votacoes/{id}/votos` e `/orientacoes` | O voto de cada deputado e a orientação de cada partido. | (Ainda não usado no coletor. Serve para "como votou a bancada do seu estado".) |
| Câmara `/proposicoes/{id}` | Situação, último despacho e `uriPropPrincipal` quando a matéria foi apensada a outra. | — |
| Câmara `/proposicoes/{id}/tramitacoes?dataInicio` | Os despachos, inclusive "Apense-se a PEC X à PEC Y". | — |
| Câmara `/proposicoes/{id}/votacoes` | O histórico de votações da matéria. | — |
| Senado `/plenario/agenda/mes/{AAAAMM01}` | Todas as sessões do mês, do Senado e do Congresso, com as matérias quando a pauta sai, a `PautaConfirmada` e o tipo do item (Pauta, **Extrapauta**). Para o Congresso, a pauta sai dias antes, com vetos e PLNs. | A pauta das sessões do Senado antes de ser confirmada (15, 16 e 22/12 aparecem marcadas, sem itens). |
| Senado `/votacao?dataInicio&dataFim` e `?codigoMateria` | Votações **nominais**, com o voto de cada senador e o texto do informe legislativo. | Votações simbólicas. Os campos de total (`totalVotosSim`...) vêm nulos: o coletor conta os votos. |
| Senado `/processo?sigla&numero&ano` | Código da matéria, situação atual e data da última atualização. | A situação atrasa: às 17h40 de 10/12 o PL 6.155 ainda aparecia "INCLUÍDA EM ORDEM DO DIA", já votado. |
| Senado `/processo/documento?codigoMateria` | Os PDFs da matéria: texto, emendas, pareceres, adendos, listagens de votação, autógrafo. | O texto em si (é PDF; `pdfplumber` já está no projeto). |
| Senado `/materia/{codigo}` e `/materia/textos/{codigo}` | Ainda respondem. | Estão **depreciadas** desde 18/03/2025 (o aviso diz desativação em 01/02/2026). Não usar: a troca é `/processo`. |

## O caso de 10/12/2026 (o que o coletor achou)

- **PEC 26/2026 (ajuste fiscal), Senado.** Calendário especial aprovado em 9/12, 52 a 23. O item entrou como
  **Extrapauta** na sessão de 9/12. Em 10/12: substitutivo aprovado no 1º turno, 68 a 7, e a PEC no 2º turno, 66 a 8.
- **PEC 26/2026, Câmara.** Chegou às 15h08 e, às 15h31, a Mesa despachou "Apense-se a PEC 26/2026 à PEC 287/2016". A
  PEC 287/2016 (a reforma da Previdência de 2016, que já passou pela comissão especial) é o **item 7** da pauta da sessão
  das 16h, em "Discussão Especial". A pauta mostrava a PEC 287/2016, com a ementa de 2016, e não a PEC 26/2026. O coletor
  liga as duas pelo `uriPropPrincipal` e pelo despacho de apensação.
- **PL 6.155/2026 (CIDE digital), Câmara.** Substitutivo aprovado em 9/12, 361 a 122, 2 abstenções. Urgência aprovada
  em 8/12, 318 a 153. No Senado, aprovado em 10/12, 47 a 25 (ressalvados os destaques).
- **LDO 2027 (PLN 2/2026).** Na pauta da sessão do Congresso de 15/12, às 10h, junto com 35 vetos e quatro PLNs de crédito.
- **Câmara, próximos dias.** Nenhuma sessão deliberativa do Plenário convocada depois de 10/12. O coletor avisa a ausência.

## Itens fora da pauta

Uma matéria pode ser votada sem aparecer na pauta publicada. O coletor cobre os caminhos que vimos:

1. **Apensação.** Para cada matéria acompanhada, pega `uriPropPrincipal`. Se ela foi apensada, procura a principal nas
   pautas. Para cada item do Plenário de hoje em diante, lê os despachos dos últimos cinco dias e lista as apensações
   recentes (`apensacoes_recentes`). Assim aparece a matéria nova "escondida" sob um número antigo.
2. **Extrapauta e "sobre a mesa".** O Senado marca o item como Extrapauta. A Câmara põe requerimentos em "Matéria Sobre
   a Mesa". Os dois aparecem quando a agenda é atualizada, o que pode ser durante a sessão.
3. **Votação de matéria que não estava na pauta.** Para cada votação da Câmara, compara a proposição (e a principal,
   se for apensada) com a pauta do evento. Quando não bate, marca `fora_da_pauta: true`.
4. **Rodar mais vezes em dia de sessão.** As pautas mudam no próprio dia, e a `situacao` da Câmara atrasa (a sessão das
   16h ainda estava "Convocada" às 17h40). A diferença entre rodadas (`novidades`) mostra o item que entrou, a apensação
   nova e a sessão que começou.

Não cobre: o acordo de líderes que ainda não virou documento. Ninguém publica isso antes da sessão.

## O que mexe com dinheiro público

`temas()` marca a matéria pela sigla e pela ementa: PLN é sempre orçamento (LDO, LOA, PPA, créditos). Pela ementa:
orçamento, crédito, tributo, emendas, regra fiscal (dívida, precatórios, limite de gasto), pessoal (cargos, reajustes),
benefícios (Previdência, BPC, salário mínimo) e fundos. É um filtro para gente ler, não uma classificação. Ele erra
quando a ementa engana: a PEC 287/2016 aparece como "benefícios", e o conteúdo que vai a voto é o da PEC 26/2026.

## Saída

```
alertas       frases curtas e factuais: vai_a_voto, apensada, dinheiro_na_pauta, pauta_nao_divulgada,
              sem_sessao_marcada, votada (com placar e "não estava na pauta" quando for o caso)
acompanhadas  por matéria: camara {id, situacao, ultimo_andamento, apensada_a, votacoes}, senado {codigo, situacao,
              votacoes}, na_pauta [{casa, data, hora, item, via: "direto" | "apensada à ..."}]
sessoes       Câmara, Senado e Congresso na janela, com itens, temas e link oficial
votacoes      Câmara (Plenário e comissões quando a matéria mexe com dinheiro) e Senado (nominais), com placar e links
novidades     o que mudou desde a rodada anterior
falhas        chamadas que falharam (o coletor segue sem elas)
```

## Do evento ao rascunho (proposta, ainda não construída)

Nada é publicado sozinho. O monitor só escreve rascunhos em `docs/divulgacao/congresso/` (fora do git), e eles saem
quando o usuário mandar.

**Gatilhos.** São três tipos de alerta, sobre matéria acompanhada ou com tema de dinheiro:
- `vai_a_voto` com data de amanhã ou de hoje → rascunho **"A Câmara vota X amanhã"**;
- `votada` com placar, na votação do texto principal ou do 2º turno → rascunho **"Aprovado por X a Y"**;
- `apensada`, `fora_da_pauta` e `sem_sessao_marcada` → só aviso interno, sem rascunho.

**O que entra no rascunho.**
1. Fatos do coletor: matéria, casa, data, hora, placar e link oficial. Vêm prontos e não passam por redação.
2. Um dado do site, pela tabela `pipeline/referencia/congresso-dados.json` (a criar), que liga matéria ou tema ao
   arquivo e ao campo:
   - PEC 26/2026 → `analises/pec-ajuste-fiscal/resultados.json` (limite, corte, emendas);
   - LDO → `regra-fiscal.json`;
   - créditos → o valor no texto do PLN (PDF);
   - tributo → `impostos-renuncias.json`.
3. As três vozes, separadas:
   - "o texto diz": ementa, autógrafo ou parecer;
   - "o governo, o relator ou o Senado diz";
   - "os dados mostram": o dado do site.

   Nada de intenção ("manobra") como fato. A apensação vira "a PEC foi juntada a outra, de 2016, que já estava pronta
   para o Plenário".
4. Aviso quando o texto aprovado muda o que o site calculou. Por exemplo: "os R$ 17,6 bi são da proposta original; o
   Senado aprovou um substitutivo, e a conta precisa ser refeita".

**Formatos.**
- **Nota para o site:** título em pergunta, três ou quatro parágrafos curtos, o dado em reais ("de cada R$ 100 do gasto
  livre...") e o link oficial da votação ou da pauta.
- **Roteiro de Reel** para a skill `reels-orcamento`: gancho, três ou quatro cenas e fecho. O placar e o dado em reais
  viram cenas; a data e o link vão na legenda.

**Quem escreve.** Os fatos saem do JSON por modelo fixo. O texto corrido sai de uma sessão do Claude com as regras do
projeto (tom, três vozes, mote), e o usuário revisa. Exemplo com os dados de hoje, só para mostrar a forma:

> **A Câmara pode votar a PEC do ajuste fiscal hoje?** (vai_a_voto, 10/12)
> A PEC 26/2026 chegou do Senado às 15h08 e foi juntada à PEC 287/2016, que é o item 7 da sessão das 16h. *O texto diz* (ementa):
> "mecanismo de contenção de despesas acionado quando constatado o crescimento da dívida pública". *Os dados mostram:* com esse
> limite, o orçamento de 2027 teria R$ 17,6 bi a menos (proposta original, a conferir com o texto do Senado).
> Pauta: camara.leg.br/evento-legislativo/85715

> **Senado aprova a PEC do ajuste fiscal por 66 a 8** (votada, 10/12)
> 2º turno, 66 a 8; no 1º turno, 68 a 7. Agora vai à Câmara. ...

## Onde roda

Na caixa de casa `mao`, como o aloudible e o agente da série "Sua Cidade". As Actions do GitHub ficam para depois do
servidor de casa.

- **Quando:** em dia útil, a cada 30 minutos das 8h às 22h (horário de Brasília), porque as pautas e as votações mudam
  durante a sessão; fora disso, às 8h e às 20h. Cada rodada leva uns 45 s.
- **O que guarda:** o JSON de cada rodada (o par atual e anterior basta para `novidades`). Um histórico diário em
  `data/congresso/AAAA-MM-DD.json` serve para conferir depois.
- **Aviso:** quando `novidades` traz algo de matéria acompanhada ou de dinheiro, um aviso só para o usuário. O canal
  (e-mail pelo homerow, Telegram, ntfy) ainda está por decidir. O aviso não é publicação.
- **No site:** mais tarde, uma página "Vem aí no Congresso" pode ler o JSON pelo espelho. Isso fica para outra etapa.
