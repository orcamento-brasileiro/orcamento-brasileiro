# Lei do streaming: de cada R$ 100 da nova cobrança, para onde vai o dinheiro?

Página: https://orcamento.com.br/analises/streaming

A Lei 15.616, publicada em 29/12/2026, cria uma nova forma da Condecine, a contribuição que financia o audiovisual
brasileiro. Ela incide sobre a receita bruta anual, no Brasil, de streamings (vídeo sob demanda), TVs por aplicativo e
plataformas de compartilhamento de vídeos.

Todos os números da página saem de `uv run analise-streaming` e estão em [resultados.json](resultados.json). A página
não refaz conta nenhuma.

## As respostas

| De cada R$ 100 devidos | Empresa abate (obras independentes que ela escolheu) | Livre para o governo | Fundo do audiovisual |
|---|---|---|---|
| Streaming ou TV por aplicativo que abate o máximo | 60 | 12 | 28 |
| Quem não abate nada e as plataformas de compartilhamento | 0 | 30 | 70 |

1. **A empresa pode abater até 60%** com o que gastou, no ano anterior, em direitos de obras brasileiras independentes
   (MP 2.228-1, art. 33-C, I). A lei não exige que o gasto seja novo, e a divisão por região não vale para essa parte
   (Lei 11.437, art. 4º, § 6º).
2. **O que é pago vai para o Fundo Setorial do Audiovisual** (MP 2.228-1, art. 34), depois da desvinculação de 30%.
3. **Um streaming que fatura R$ 1 bilhão deve R$ 28,8 milhões**; abatendo o máximo, paga R$ 11,52 milhões.
4. **A lei vale a partir de 30/12/2027.**

## Como refazer

De dentro de `pipeline/`, com o [uv](https://docs.astral.sh/uv/):

```bash
uv run analise-streaming
```

Roda em menos de um segundo e não usa a rede. Lê:

| Arquivo | O que tem | De onde vem |
|---|---|---|
| [insumos.json](insumos.json) | O que a lei, os vetos e a Constituição dizem; os números da Ancine, com a página de cada um | Senado e Planalto; relatório do fundo de 2025 e panorama do vídeo por demanda de 2025, da Ancine |
| [contas-lean.json](contas-lean.json) | Quanto cada empresa deve, em sete receitas de exemplo | As funções da lei em Lean, no commit gravado no arquivo |
| `pipeline/referencia/receitas-uniao.json` | A Condecine arrecadada por ano e por ministério | Portal da Transparência |

As contas da lei usam `TaxasFederais.condecineInternet`, escrita em Lean no repositório
[legislacao-tributaria-em-lean](https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean/blob/main/Legislacao/TaxasFederais.lean).
Para refazer também essa parte, com o [Lean](https://lean-lang.org/) instalado e o repositório baixado:

```bash
uv run analise-streaming --lean <pasta do repositório>
```

O comando roda [Contas.lean](Contas.lean) lá dentro e grava `contas-lean.json`. O teste
`pipeline/tests/test_analise_streaming.py` refaz as mesmas contas em Python, com a tabela copiada da lei publicada, e
exige o mesmo resultado.

## As contas

- **Quanto deve**: a alíquota da faixa vezes a receita, menos a parcela a deduzir (Anexo I da MP 2.228-1). Streaming e
  TV por aplicativo: nada abaixo de R$ 4,8 milhões; 1,5% − R$ 60 mil até R$ 96 milhões; 3% − R$ 1,2 milhão a partir daí.
- **Os saltos**: a parcela a deduzir das duas faixas não encaixa uma na outra. A contribuição passa de zero para
  R$ 12 mil em R$ 4,8 milhões, e de R$ 1,38 milhão para R$ 1,68 milhão em R$ 96 milhões. A tabela das plataformas de
  compartilhamento não tem salto.
- **Os R$ 100**: abatimento = 60; do que sobra (40), 30% ficam livres (12) e 70% vão para o fundo (28).
- **As fatias do fundo** (Lei 11.437, art. 4º, § 5º): cada percentual vezes R$ 28.
- **A cota**: 2% um ano depois da publicação, mais 1,6 ponto por ano, até 10% (arts. 10 e 11).
- **A assinatura**: R$ 40 × 3% = R$ 1,20. É um teto: a parcela a deduzir deixa a conta sempre abaixo disso.

## O que é leitura nossa

- **Os 30% livres nesta cobrança.** A lei não fala da desvinculação. A Constituição (ADCT, art. 76) a aplica às
  contribuições de intervenção no domínio econômico, inclusive às criadas até 2032. A Condecine de hoje já passa por
  isso: a Ancine mostra a receita do fundo "após abatimento da DRU", e 30% da arrecadação de 2024 e de 2025 aparecem no
  Ministério da Fazenda no Portal da Transparência.
- **As fatias contadas depois dos 30%.** A lei fala em percentuais "das receitas". Se fossem contadas antes, cada
  fatia seria maior.
- **O dia em que a lei começa a valer.** "Após decorrido 1 (um) ano de sua publicação oficial" é a frase do art. 1.045
  do Código de Processo Civil, publicado em 17/3/2015, que o STJ contou até 18/3/2016 (Enunciado Administrativo 1). Pela
  mesma conta, 29/12/2026 leva a 30/12/2027.

## O que não dá para dizer

- **Quanto vai arrecadar.** Não achamos estimativa oficial com a tabela que virou lei. A imprensa publicou, em 2025,
  números da Ancine para versões anteriores, muito diferentes entre si; não usamos.
- **Quanto as empresas vão abater.** Não há dado público do gasto de cada uma com obras independentes.
- **Se a receita de 2027 já conta.** O texto não diz.
- **A ordem dos dois descontos** (os 60% e a redução de metade para catálogo com mais da metade brasileira, art. 40, V).
- **Se alguma plataforma já cumpre a cota.** Os catálogos da Ancine são de agosto de 2025, contam cada série como um
  título e só obras com Certificado de Produto Brasileiro. A cota também aceita obras feitas em prestação de serviço por
  produtoras independentes, e a Ancine ainda vai definir como contar.

## O que conferir daqui para a frente

1. O Congresso mantém ou derruba os vetos (VET 66/2026)? O do abatimento com formação mudaria a primeira linha da tabela só no
   destino de uma parte pequena dos R$ 60: de 1% a 3% do total abatido.
2. Que método a Ancine define para a cota? A lei manda fazer consulta pública antes (art. 10, § 5º), aberta a qualquer interessado (Lei 13.848/2019, art. 9º, § 1º).
3. A Receita e a Ancine publicam quanto cada tipo de serviço pagou e abateu?
4. O projeto de orçamento de 2028 traz a previsão de arrecadação?
