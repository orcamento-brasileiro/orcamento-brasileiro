# Ouvidorias das prefeituras

O arquivo `pipeline/referencia/ouvidorias.csv` traz, para cada cidade, a página, o telefone e o e-mail da ouvidoria.
Quem faz é o `pipeline/src/orcamento_pipeline/ouvidorias.py`. Esta é a carga de 01/01/2027.

## As colunas

| Coluna | O que é |
| --- | --- |
| `ibge`, `uf`, `cidade` | a cidade; são 5.571 linhas, com Brasília |
| `pagina` | a página da ouvidoria, ou o canal em que ela recebe a manifestação |
| `telefone`, `email` | o contato que a página liga à ouvidoria |
| `telefone_geral`, `email_geral` | o contato da prefeitura; mostrar com esse nome, nunca como "ouvidoria" |
| `fonte` | a página de onde saiu o contato da ouvidoria ou, sem ele, o da prefeitura |
| `data` | o dia da visita |

O telefone pode ter três dígitos (156, 162), ser 0800 ou terminar em "ramal 12". Quem for montar o link de ligar tem
de tirar o ramal.

O telefone geral pode estar vazio ou ser igual ao da ouvidoria: muita prefeitura pequena tem um número só.

## De onde vem

1. **PNTP 2026 (Atricon).** O avaliador de cada portal guardou o link que abriu. Os critérios 14.1 (endereço e telefone
   da ouvidoria) e 14.2 (canal eletrônico) levam à ouvidoria, o 2.4 aos contatos e o 1.1 ao site. Há link de ouvidoria
   para 5.023 cidades; faltam 548. O PNTP só dá o link, não o telefone.
2. **O site da prefeitura.** O programa abre até cinco páginas por cidade e lê o telefone e o e-mail. Quando o PNTP não
   tem o link, procura a ouvidoria a partir da capa.

O **Fala.BR**, da CGU, não serviu de lista: a consulta de ouvidorias da API pede senha, e não achamos lista pública das
prefeituras que o usam. Pelo PNTP, 328 prefeituras têm o Fala.BR como canal eletrônico.

## Cobertura

| | Cidades |
| --- | ---: |
| Com a página | 5.102 |
| Com telefone da ouvidoria | 1.644 |
| Com e-mail da ouvidoria | 1.500 |
| Com telefone ou e-mail da ouvidoria | 2.133 |
| Sem contato da ouvidoria, mas com o da prefeitura | 2.003 |
| Só com a página | 1.148 |
| Sem nada | 287 |

As quatro últimas linhas somam as 5.571 cidades. Nas 2.133 com contato da ouvidoria moram 52% dos brasileiros. Santa
Catarina é o ponto fraco: 16 de 295 cidades.

**Página não conferida.** Das 5.102 páginas, o programa leu e confirmou 3.233. As outras 1.869 são o link do PNTP, que
um avaliador abriu em 2026 mas que o programa não conseguiu ler. Algumas levam ao portal da transparência, não direto à
ouvidoria. O arquivo não tem coluna para essa diferença; ela está em `pagina_conferida`, no `visitas.jsonl`.

## O que falta e por quê

Cidades em que pelo menos uma página não pôde ser lida (uma cidade pode estar em mais de uma linha):

| Motivo | Cidades |
| --- | ---: |
| A página é montada no navegador, e o texto não vem no HTML | 1.164 |
| O `robots.txt` não deixa robô entrar | 662 |
| O site recusou (403) | 473 |
| Não respondeu | 279 |
| Página de outro órgão ou sem o nome da cidade | 178 |
| Página não existe mais (404) | 149 |

Site que recusa fica de fora, sem contorno. O e-mail que o site esconde de robôs ("[email protected]") também não é lido.
Brasília só tem a página, não conferida, porque `df.gov.br` não aceita robôs.

## O que fica de fora de propósito

- A ouvidoria da Saúde, do SUS, do transporte ou da Câmara.
- Telefone com DDD de outro estado e e-mail ou site de outra cidade.
- Contato que se repete em várias cidades: costuma ser da empresa que fez o site.
- Nome de ouvidor ou de servidor, e e-mail com nome de pessoa.
- E-mail do serviço de informação (SIC), que não recebe reclamação.

## Conferência à mão

Contatos sorteados, comparados com a página de onde saíram:

| Sorteio | Certos | Errados |
| --- | ---: | --- |
| 1º: 30 da ouvidoria | 29 | 1: o e-mail da prefeitura, no rodapé, saiu como da ouvidoria |
| 1º: 12 da prefeitura | 11 | 1: um CEP saiu como telefone |
| 2º: 30 da ouvidoria | 30 | nenhum |
| 2º: 10 da prefeitura | 10 | nenhum |

Os dois erros do primeiro sorteio foram corrigidos no programa, e as 1.816 cidades que podiam ter o mesmo problema foram
visitadas de novo. O segundo sorteio é de depois disso. Em seguida, uma leitura da lista de e-mails tirou ou consertou
mais oito endereços. São amostras pequenas: ainda deve haver contato errado. Ninguém ligou nem escreveu para conferir, então
"certo" quer dizer "igual ao que está na página".

## Como rodar de novo

Uma vez por ano, depois do PNTP novo, ou quando alguém avisar de um contato errado. Leva uns 45 minutos.

```bash
uv run --project pipeline ouvidorias links       # os links do PNTP (os arquivos ficam em data/raw/pntp)
uv run --project pipeline ouvidorias coletar     # visita; se parar, rode de novo e ele continua
uv run --project pipeline ouvidorias coletar --falhas   # tenta outra vez os sites que não responderam
uv run --project pipeline ouvidorias juntar      # grava pipeline/referencia/ouvidorias.csv
```

Para começar do zero, `coletar --refazer`. Para uma cidade só, `coletar --ibge 3550308 --refazer --trechos`: o
`--trechos` guarda o pedaço do texto, que ajuda a conferir. As visitas ficam em `data/ouvidorias/`, fora do git.
