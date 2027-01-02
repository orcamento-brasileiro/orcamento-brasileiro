# Análises

Cada pasta aqui é uma análise do Orçamento Brasileiro: uma pergunta, o que os dados respondem, como chegamos lá e
como refazer. As contas ficam num comando do pipeline (`pipeline/src/orcamento_pipeline/analise_*.py`). O que ele
baixa e reduz vai para o espelho público (`dados.orcamentobrasileiro.com.br`), para que dê para refazer a análise sem
baixar as fontes de novo.

| Análise | Pergunta | Comando |
|---|---|---|
| [emendas-votos](emendas-votos/) | Os deputados mandam emendas para onde tiveram voto? | `uv run analise-emendas-votos` |
| [os-saude](os-saude/) | Quanto da saúde das prefeituras vai para OS e Santas Casas? | `uv run analise-os-saude` |
| [folha-ministerios](folha-ministerios/) | De cada R$ 100 da folha de cada ministério, quanto vai para quem já saiu do serviço? | `uv run analise-folha-ministerios` |
| [juro-inflacao](juro-inflacao/) | O juro alto segura a inflação? | `uv run analise-juro-inflacao` |
| [emendas-saude](emendas-saude/) | O dinheiro das emendas de saúde constrói posto novo ou mantém o que já existe? | `uv run analise-emendas-saude` (depois de `uv run fns`) |
| [pec-ajuste-fiscal](pec-ajuste-fiscal/) | Pacote fiscal aprovado: o que entrou, o que saiu e quem fica com o dinheiro? | `uv run analise-pec-ajuste-fiscal` |
| [imposto-topo](imposto-topo/) | O sistema de impostos favorece alguma classe social? | `uv run analise-imposto-topo` |
| [trava-beneficios](trava-beneficios/) | Com déficit nas contas, o Congresso ainda pode dar benefício de imposto? | `uv run analise-trava-beneficios` |
| [emendas-repasses](emendas-repasses/) | As emendas chegam às cidades pobres? E o dinheiro que o governo escolhe mandar? | `uv run analise-emendas-repasses` |
| [emendas-impacto](emendas-impacto/) | As emendas parlamentares deram certo? | `uv run analise-emendas-impacto` |
| [streaming](streaming/) | Lei do streaming: de cada R$ 100 da nova cobrança, para onde vai o dinheiro? | `uv run analise-streaming` |

## Como refazer qualquer uma

Os comandos rodam de dentro de `pipeline/` e precisam do [uv](https://docs.astral.sh/uv/).

```bash
uv run analise-<nome> --do-espelho   # baixa os insumos já reduzidos do espelho e roda: minutos
uv run analise-<nome>                # baixa tudo das fontes originais e roda: pode levar horas
```

Os números saem em `data/analises/<nome>/resultados.json`. O texto de cada análise cita esses mesmos números.
