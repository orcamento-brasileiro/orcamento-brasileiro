# Índice de transparência verificada das prefeituras (proposta)

**Ideia:** medir se o portal de cada prefeitura e Câmara **entrega** a folha, pela tentativa real de extração dos nossos
robôs, e não se ele **declara** ter, como faz o PNTP/Atricon. É um produto separado do índice de desenvolvimento e dos
indicadores de gestão.

Estado: proposta de 20/12/2026. Nada disso está no site. Os números abaixo saem da publicação `2026-12-15-2e34b384`
da folha municipal (`estado.csv`, `pendentes.csv`) e do `orgaos.csv`.

---

## 1. O que existe hoje

### Extratores

| Extrator | O que coleta | Cobertura | O que guarda de cada tentativa |
|---|---|---|---|
| `folha_municipal` (`uv run folha-municipal coletar --robo X`), cerca de 350 robôs em `folha_municipal/robos/`, um por empresa de portal ou por site próprio | só **eleitos** (prefeito, vice, vereadores), escolhidos pelo nome do cargo; nome, cargo, mês, bruto, líquido, link | 11.139 órgãos no mapa (5.570 prefeituras, 5.569 Câmaras); 11.095 com linha no estado; **9.324 coletados** (4.784 prefeituras, 4.540 Câmaras); 390 empresas ou famílias com pelo menos um órgão coletado | **só a última tentativa**: `estado/<robô>.csv` tem uma linha por órgão, que é sobrescrita a cada coleta (`situacao, consulta, ultimo_mes, meses_publicados, linhas, cargos, erro, atualizado_em, link`) |
| `ipm_brightdata` (IPM/Atende.Net pelo navegador da Bright Data) | eleitos e demais servidores | órgãos IPM de PR, RS, MG e SC | `ipm-servidores-mensal/brightdata.csv`: uma linha por órgão, também sobrescrita (`situacao` coletado/parcial/verificacao-humana/sem-consulta/erro, `competencias`, `eleitos`, `demais`, `detalhe`) |
| `ipm_folha_aberta`, `elotech_servidores` | folha inteira (eleitos e demais) | IPM de PR/RS/MG; Elotech por município, à mão | igual: uma linha por órgão, sem histórico |
| `supersalarios_municipios` (piloto PB, TCE-PB/Sagres) | folha inteira, um ZIP por ano | 223 municípios da PB | nada por tentativa: é arquivo de tribunal, não portal |
| `folha_estadual`, `supersalarios_*` | estados, União, Legislativo | fora do escopo municipal | nada por tentativa |

O que já sai por órgão:

- **Situação** (`estado.csv`): `coletado` 9.324, `sem-consulta` 1.230, `erro` 312, `sem-eleitos` 108.
- **Motivo e barreira** (`pendentes.csv`, `bloqueados.csv`): a coluna `bloqueio` sai do texto do erro por expressão
  regular: `anti-robo` 142, `login` 20, `captcha` 19, `cpf`; os órgãos IPM contam como `captcha`.
- **Último mês publicado**: atraso contado de dez/2026: 0 a 1 mês em 5.881 órgãos coletados, 2 meses em 2.052,
  3 meses em 456, 4 a 12 meses em 709, mais de um ano em 220. Em 4 casos o último mês fica no futuro, o que é erro de dado.
- **Qualidade** (`qualidade.py`, `qualidade.csv`): órgão trocado, valor fora de escala, líquido maior que o bruto,
  mais vereadores pagos do que cadeiras, nomes que não batem com os eleitos do TSE, só mandato antigo. Tudo por pessoa,
  só para uso interno.
- **Mapa** (`orgaos.csv`): empresa do portal, link, e as respostas do PNTP no critério 6.2 (`publica` =
  disponibilidade, `exporta` = gravação de relatórios).

### O que falta para um índice

1. **Histórico de tentativas.** Sem ele não dá para separar um portal fora do ar numa tarde de um portal que não
   entrega nunca, nem mostrar a quem contesta o que vimos e quando.
2. **Formato.** Nenhum robô grava se leu API/CSV, tabela HTML ou PDF. Hoje isso só se deduz pelo robô e não está escrito
   em lugar nenhum.
3. **Barreira vencida.** Uns 25 robôs passam captcha, Turnstile ou pedido de identificação (CapSolver, Bright Data,
   a identidade do usuário em Contagem). Quando passam, o órgão fica `coletado` e a barreira some do registro. Por isso
   o `pendentes.csv` de 15/12 não tem nenhum órgão com `cpf`: os que pedem CPF foram justamente os que conseguimos passar.
4. **Campos que o portal tem.** Os robôs guardam só nome, cargo, bruto e líquido. Não registram se o portal também mostra
   lotação, vínculo, ou 13º, férias e indenizações em separado.
5. **`meses_publicados` não é comparável.** Uns robôs gravam o tamanho da janela pedida (12), outros o total de meses
   do portal (167). Esse número tem de sair dos dados, não do resumo do robô.
6. **Escopo.** A folha municipal é só dos eleitos. Conferir a soma da folha com a despesa com pessoal (RGF) ou o número
   de vínculos com a RAIS só dá onde temos a folha inteira (PB pelo Sagres, IPM aberta, Elotech), e não no país todo.

### Dados de apoio que já estão no checkout

- PNTP 2026: `data/raw/pntp/dados_2026/avaliacoes_pntp_2026.xlsx` (índice e nível por órgão) e `respostas/` (uma
  planilha por UF). O critério 6.2, "Divulga a remuneração nominal…", tem 5 itens: Disponibilidade, Atualidade, Série
  Histórica, Gravação de Relatórios e Filtros de Pesquisa. As respostas são de abril de 2026.
- Despesa com pessoal: `data/raw/siconfi/rgf-a01/` e `pipeline/referencia/pessoal-prefeituras.json` (RGF anexo 1 do
  Executivo, por ano).
- RAIS 2025: `data/raw/rais/2025`.

### O que o PNTP diz e o que a extração mostra

Cruzamento do `orgaos.csv` (respostas do PNTP) com o `estado.csv` publicado:

| PNTP diz | Órgãos | Coletados | Sem consulta | Erro | Sem eleitos | Sem robô |
|---|---:|---:|---:|---:|---:|---:|
| publica e exporta | 8.212 | 7.281 | 553 | 220 | 67 | 91 |
| publica, não exporta | 876 | 663 | 163 | 25 | 8 | 17 |
| não publica | 1.201 | **809** | 310 | 44 | 23 | 15 |
| não avaliado | 850 | 571 | 203 | 23 | 10 | 43 |

- Dos órgãos que o PNTP marcou como "publica e exporta", **840 (10%)** não deram folha de eleitos ao robô.
- Dos que o PNTP marcou como "não publica", tiramos a folha de **809 (67%)**.

Esses números ainda não são um resultado. O PNTP olhou em abril e nós em dezembro; ele avalia a remuneração de todos os
servidores e nós só a dos eleitos; parte dos `sem-consulta` e `erro` pode ser limite do nosso robô, não do portal.
Ainda assim, mostram que declarar e entregar divergem bastante, nas duas direções.

---

## 2. Proposta do índice

### Unidade e ciclo

- **Unidade:** o órgão (Prefeitura e Câmara em separado, como faz o PNTP). A página da cidade mostra os dois lado a
  lado e, acima, o índice da cidade (a média dos dois; ver o item 1 de "O que decidir").
- **Ciclo:** a coleta mensal (dia 10). Uma nota por componente, por órgão e por ciclo, com pelo menos **2 tentativas em dias diferentes**
  antes de dar falha como definitiva.

### Componentes (todos medidos pela extração)

**Sem número único** (decisão de 20/12/2026): cada componente tem a sua nota, de 0 a 100, e o site mostra as cinco lado a
lado. Não há pesos nem média. Assim fica claro onde o portal falha ("entrega, mas com 4 meses de atraso"), e ninguém
precisa defender uma escolha de pesos.

| Componente | Como se mede | Já dá hoje? |
|---|---|---|
| **Disponibilidade** | extraiu folha com valor? quantos dos últimos 12 meses vieram com valor (n/12) | sim (eleitos) |
| **Atualidade** | atraso = mês da tentativa − último mês com valor. 0–1 mês = 100; 2 = 75; 3 = 50; 4–6 = 25; mais = 0 | sim |
| **Formato** | dados abertos (API documentada ou arquivo para baixar: CSV, planilha) = 100; API que a página usa sem oferecer nem documentar = 85; tabela na página = 75; PDF com texto = 50; PDF digitalizado = 25. Só o formato do dado; a barreira vai na marca abaixo | sim, por `formatos.csv` (um formato por robô) |
| **Completude** | presença no portal de: cargo, bruto, líquido, lotação, tipo de vínculo, 13º/férias/indenizações em separado, série de 12 meses ou mais. Basta saber se a coluna existe, sem guardar o valor | parcial: bruto e líquido medidos na folha; lotação, vínculo e 13º/férias à parte declarados por robô em `formatos.csv`, onde o robô os mostra |
| **Consistência** | as conferências do `qualidade.py` que apontam erro do portal (folha de outra cidade, valor fora de escala, mês no futuro, líquido maior que bruto); onde há folha inteira, soma bruta ÷ "Vencimentos e vantagens" do RGF anexo 1, e vínculos ÷ RAIS | parcial: os eleitos já dão; RGF e RAIS só no subconjunto com folha inteira, como **selo** à parte até cobrir o país |

### Notas calculadas (20/12/2026)

`uv run folha-municipal notas --politicos <politicos.csv>` grava `pipeline/referencia/folha-municipal/notas.csv`:
uma linha por órgão que entregou folha, com as quatro notas que já dá para calcular. Só agregados por órgão.

- **Disponibilidade:** meses com valor nos 12 meses antes do mês da coleta.
- **Atualidade:** atraso entre o mês da coleta e o último mês com valor, nos degraus da tabela acima.
- **Formato:** vem de `formatos.csv`, um formato por robô, porque o formato é do sistema da empresa e não do órgão.
  - 72 robôs foram revisados à mão, lendo o cabeçalho e o código. São os 40 maiores e os que dependem de outros.
    Cobrem 70% dos órgãos com nota de formato. Os outros 272 têm o formato dado por regra sobre o código, com
    `revisado = nao`.
  - Robô com duas versões de portal ganha a menor das duas.
  - Robô que só aponta para o sistema de outra empresa (CR2, Ingá Digital...) fica `varia`, sem nota.
  - É o formato **que o robô conseguiu ler**, um piso: o portal pode ter um botão de exportar que o robô não usa.
- **Completude:** fração dos itens conferidos que vêm com a folha.
  - Bruto e líquido são medidos na folha de cada órgão. Contam quando aparecem em pelo menos metade das linhas.
  - Lotação, vínculo e 13º/férias à parte vêm de `formatos.csv`, só onde o cabeçalho do robô lista as colunas.
  - `itens_conferidos` diz quantos dos 5 entraram. Em 45% dos órgãos são só 2 (bruto e líquido), e aí 100 quer dizer
    apenas "vem bruto e líquido".
- **Folha que veio do TCE** (Sagres na PB, TCE-CE, TCE-MA, TCE-ES) não dá nota de formato ao órgão: o portal do órgão
  não foi medido.

Primeira rodada, com a folha publicada em 15/12/2026, em 9.432 órgãos:

| Nota | Órgãos | Mediana | Distribuição |
|---|---:|---:|---|
| Disponibilidade | 9.320 | 92 | 100: 4.358; 92: 2.320; 83: 749; o resto abaixo |
| Atualidade | 9.251 | 100 | 100: 5.732; 75: 2.115; 50: 471; 25: 419; 0: 514 |
| Formato | 8.771 | 85 | aberto (100): 757; API (85): 3.792; tabela (75): 3.970; PDF (50): 252 |
| Completude | 9.320 | 100 | 100: 7.136; 50: 667; 80: 481; 67: 433 |

A completude ainda separa pouco: só os robôs revisados declaram as colunas.

**Colunas vistas a cada coleta (20/12/2026).** Agora o robô anota, em cada coleta, que colunas o portal mostrou. É o
mesmo jeito da barreira:
- `comum.ver_colunas(cabeçalho ou registro)` compara os nomes das colunas, sem acento, com três grupos:
  - lotação: lotação, secretaria, setor, organograma, unidade (menos "unidade gestora")...;
  - vínculo: vínculo, regime, natureza...;
  - 13º/férias à parte: tipo de folha, tipo de cálculo...
- Num registro de API, a chave só conta se tiver texto: campo sempre vazio ou só número não mostra nada.
- `completo=True` quando o robô tem tudo o que o portal mostra (o cabeçalho inteiro, o registro inteiro). Só aí a
  coluna que falta vira "não"; sem isso, o robô só anota o que viu.
- O resultado vai para a coluna `colunas` de `tentativas/<robô>.csv` ("lotacao=sim; vinculo=nao; ..."). As notas
  usam a última coleta com folha e, para o que ela não disser, a declaração de `formatos.csv`. A coluna
  `colunas_de` de `notas.csv` diz de onde veio.
- Nenhum valor é guardado: só se a coluna existe.

Robôs que já anotam: Betha, Fiorilli, Núcleo Gov, cidade360, IPM, Elotech, PortalTP, cidadesmg, Memory, Fator e
Megasoft. São 11 dos 15 maiores (a CR2 só aponta para outros sistemas) e cobrem cerca de 40% dos órgãos com folha.
As notas passam a usar isso a partir da próxima coleta mensal.

### Marca de barreira (à parte das notas)

Pedido de 20/12/2026: quando o portal põe uma barreira antes da folha, isso aparece como **marca**, à vista e com nome,
e não escondido dentro de uma nota. A marca vale **mesmo quando o nosso robô conseguiu passar**.

| Marca | O que o portal faz |
|---|---|
| `cpf` | pede o CPF de quem consulta |
| `login` | pede cadastro, login ou senha |
| `captcha` | pede para provar que não é robô (captcha, Turnstile) |
| `anti-robo` | bloqueia programas (desafio da Cloudflare, 403 para robôs) |
| `token` | só responde com um código de sessão ou de aplicativo |

A página separa as três vozes: o fato ("o portal pede o CPF de quem consulta, visto em dd/mm"), o que a lei diz, citado
sem interpretação, e nada de "ilegal" escrito por nós. Trechos a citar:
- LAI (Lei 12.527/2011), art. 8º, § 3º, III: os sites devem "possibilitar o acesso automatizado por sistemas externos
  em formatos abertos, estruturados e legíveis por máquina";
- LRF, art. 48, § 1º, II: informações da execução "em meios eletrônicos de acesso público".

O PNTP não pergunta isso sobre a página da folha. O item mais perto é o 15.4 (acesso automatizado em dados abertos, no
portal em geral), e o 12.4 trata só do e-SIC. A marca é algo que só a tentativa real mostra.

Como se registra (coluna `bloqueio` de `tentativas/<robô>.csv`; vários tipos ficam separados por `; `):
- **barreira fixa:** o robô declara `BARREIRA` no módulo, para todos os órgãos (`"captcha"`) ou por órgão
  (`{"camara": "cpf"}`). Vale mesmo quando a coleta falha, como na rodada mensal sem as chaves do CapSolver e do
  Bright Data;
- **barreira que só aparece em alguns portais:** o robô chama `comum.anotar_barreira("captcha")` na hora em que a
  encontra, antes de tentar passar;
- sem nenhuma das duas, vale a regra do `pendentes`, que lê o texto do erro.

Robôs marcados em 20/12/2026:

| Robô | Marca | Como |
|---|---|---|
| barueri | cpf | fixa |
| campinas | cpf (Prefeitura) | fixa por órgão |
| contagem | cpf (Câmara) | fixa por órgão |
| saopaulo | cpf (Câmara) | fixa por órgão |
| indaiatuba | cpf; captcha | fixa |
| gpmod | cpf | anotada (portão de identificação, ex.: Itapecerica da Serra) |
| centi, embu, ribeiraopreto, saoluis, ipm | captcha | fixa |
| curitiba | captcha; anti-robo | fixa |
| cecam, sonner | captcha | anotada (só nos portais que pedem) |
| barcodigital | captcha | anotada (quando a folha fica na Centi) |
| transparenciamunicipal | anti-robo | fixa |
| portalfacil | anti-robo | anotada (quando a Cloudflare desafia) |

Os robôs que param na barreira sem passar (abase, epublica, oliveiragois, softcam no reCAPTCHA) já gravam o motivo no
erro, e a regra do `pendentes` dá a marca. O caminho do IPM pela Bright Data tem registro próprio e não passa por aqui.

### Marca de quando não há dado (no lugar das notas)

Pedido de 20/12/2026: o órgão sem folha não fica em branco nem com nota zero. Ele recebe uma marca que diz **o que
aconteceu**, sem afirmar o que não sabemos. A regra de escrita: **"não achamos" nunca vira "não existe"**. Às vezes o
portal existe e só ainda não o encontramos.

| Marca | Quando | O que a página diz | Órgãos hoje* |
|---|---|---|---:|
| `fora-do-ar` | o portal não respondeu em pelo menos 2 tentativas, em dias diferentes, de um IP do Brasil | "O portal estava fora do ar nas nossas tentativas (dd/mm e dd/mm)." | 165 |
| `nao-achamos` | o PNTP não tem link (ou só um print), o órgão não foi avaliado, e nós também não achamos a página da folha | "Ainda não achamos a folha deste órgão." | 3 |
| `sem-folha-mensal` | achamos o portal, mas nele não há a remuneração por mês com cargo e valor | "No portal que achamos, não há a remuneração mês a mês com cargo e valor." | 1.230 |
| `sem-eleitos` | achamos a folha, mas sem prefeito, vice ou vereadores | "A folha publicada não traz o prefeito, o vice nem os vereadores." | 108 |
| `erro` | o portal respondeu, mas a coleta falhou | não aparece no site: é nosso, até repetir e conferir; vira uma das marcas acima ou dado | 312 |
| `nao-avaliado` | tem link, mas ainda não temos robô para o portal | "Ainda não avaliamos este portal." | 1 |

\* `pendentes.csv` da publicação de 15/12 (1.819 órgãos sem dado). Cuidados com esses números:
- os 165 `fora-do-ar` vêm de **uma** visita (a do mapa), e o motivo gravado admite bloqueio de IP de fora do Brasil.
  Com o registro de tentativas, a marca só aparece depois de 2 tentativas em dias diferentes;
- dos `sem-folha-mensal`, parte pode ser link do PNTP apontando para outra página (o `qualidade.md` achou casos assim).
  Antes de mostrar, cada um precisa de uma busca à mão no site oficial, e a data dessa busca entra na frase;
- `nao-achamos` é pequeno hoje porque as correções à mão (`correcoes.csv`) acharam o link de quase todos os órgãos que o
  PNTP deixou sem.

**Implementado (20/12/2026):** `uv run folha-municipal marcas` grava `pipeline/referencia/folha-municipal/marcas.csv`,
uma linha por órgão sem folha e por órgão coletado atrás de barreira (`marca`, `barreira`, `mostrar`, `frase`, `datas`,
`motivo`). `mostrar = nao` segura o que ainda não pode ir ao site:
- `a-confirmar`: falha da coleta que pode ser nossa, ou portal fora do ar num dia só. É interna;
- `sem-folha-mensal`: só vai ao site depois de uma busca à mão, anotada em `buscas-a-mao.csv`
  (`ibge, orgao, data, achou, link, nota`).

Além das situações acima, o texto do erro separa os `sem-consulta` em três grupos:
- o robô não achou a página (código do portal não achado, link sem código): `nao-achamos`;
- portal ainda sem robô: `nao-avaliado`;
- o resto: `sem-folha-mensal`.

`uv run folha-municipal revisitar-fora-do-ar` abre de novo o link de cada órgão que não respondeu. É uma chamada por
órgão, sem robô, e a tentativa vai para `tentativas/visita.csv`. Rodado em dias diferentes, confirma `fora-do-ar` ou
tira o órgão dela.

Primeira revisita (20/12/2026, do Mac, IP do Brasil), 368 órgãos:
- 172 não responderam e esperam o 2º dia;
- 68 dos 165 que o mapa viu fora do ar responderam: viraram `nao-avaliado` (o site está no ar, falta robô);
- 117 que tinham dado erro na coleta responderam: repetir a coleta.

Marcas em 20/12/2026: 361 `a-confirmar`, 873 `sem-folha-mensal` (à espera da busca à mão), 224 `barreira`,
134 `nao-avaliado`, 119 `nao-achamos`, 108 `sem-eleitos`, e 364 coletados atrás de barreira (quase todos IPM, captcha).
Ainda não há nenhum `fora-do-ar`: a marca pede o 2º dia.

Para a marca ver os 2 dias, o histórico de tentativas tem de ficar no mesmo lugar entre uma rodada e outra. Hoje ele
está na pasta de dados do checkout principal do Mac; a rotina mensal roda na máquina de casa, com pasta própria. Juntar
os dois (ou publicar o histórico) é a decisão 4 abaixo.

"Não existe" só pode aparecer quando o próprio órgão disser, por escrito, que não publica (resposta oficial, citada com a
data). Mesmo assim, a frase é "a Câmara informou que não publica", na voz do órgão.

**LAI fica fora dos componentes na primeira versão.** A regra do projeto é não mandar LAI a município pequeno, porque o
pedido revela quem pediu. Pedir LAI a 5.570 prefeituras para medir resposta seria fazer isso em massa. Se um dia entrar,
que seja como indicador separado, com pedidos a Tribunais de Contas ou com dados de painéis públicos de LAI. A Escala
Brasil Transparente da CGU já mediu a resposta a pedidos LAI.

### Comparação com o PNTP

| Item do PNTP 6.2 | O PNTP pergunta | Nós medimos |
|---|---|---|
| Disponibilidade | o portal declara ter? (link guardado) | o robô tirou a folha com valor, e em quantos meses |
| Atualidade | está atualizado? | quantos meses de atraso no dia da tentativa |
| Série histórica | tem meses anteriores? | quantos meses vieram de fato |
| Gravação de relatórios | dá para exportar? | o formato que o robô leu, e a marca de barreira |
| Filtros de pesquisa | tem filtros? | não medimos. Filtro serve a quem busca à mão; para quem extrai, importa o formato |

Publicar as duas lado a lado ("o Tribunal de Contas diz" e "os dados mostram"), seguindo a regra das três vozes. As
divergências são a notícia.

### Cuidados

**Viés de cobertura.** Os portais piores são justamente os mais difíceis de robotizar: site próprio, empresa pequena,
fora do ar. Por isso:
- órgão sem robô fica **"não avaliado"**, nunca zero;
- cada publicação diz a cobertura por UF e por empresa;
- não ordenar UFs nem faixas de população com menos de 80% dos órgãos avaliados;
- os órgãos sem robô podem ser avaliados à mão com a mesma régua e a mesma guarda de evidência.

**Comparabilidade entre empresas.** O mesmo robô mede igual em todas as cidades da empresa, mas robôs diferentes podem
não medir igual. Regras:
- tudo sai dos dados (meses, último mês, campos), nunca do resumo de cada robô;
- uma falha só conta contra o órgão quando (a) se repete em 2 tentativas, em dias diferentes, e (b) outro órgão do
  mesmo robô deu certo na mesma rodada. Se todos os órgãos do robô falham, o robô quebrou, e o portal não perde nada;
- erro conhecido de robô (o `qualidade.md` achou 3 em 19 casos conferidos) é marcado e não pesa;
- publicar a distribuição de cada componente por empresa: uma empresa inteira com nota baixa aponta para o produto dela, não para
  cada prefeitura.

**Evidência por tentativa.** Guardar de cada tentativa: data e hora, versão do código (commit), link, situação, erro,
meses e campos vistos (o PR desta proposta já faz isso). Para a captura do que o portal respondeu (código HTTP, hash
SHA-256 da resposta, e a página ou o print quando falha), a sugestão é guardar num bucket **privado** por 90 dias e
publicar só a data, a situação e o hash. A resposta traz nome e salário de servidores, o que é público por lei, mas
não precisa ficar exposto de novo.

**Contestação.** A página do órgão mostra as últimas tentativas (data, resultado, motivo em palavras simples) e um
"contestar" (formulário ou e-mail). Cada contestação roda o robô de novo e uma conferência à mão em até 15 dias, e o
resultado vai para `contestacoes.csv`. Se o erro foi do robô, ele é corrigido e as notas são refeitas em todos os órgãos da
empresa.

**LGPD.** O índice só tem números por órgão. As conferências por pessoa (TSE, teto, nomes repetidos) rodam na memória e
só a contagem sai. Seguir o mínimo de casos já usado no site (5, como em supersalários): uma taxa ou contagem com menos
de 5 casos não aparece. Nunca CPF.

### O que decidir antes de construir

1. ~~Pesos ou nota por componente?~~ Decidido em 20/12/2026: nota por componente, sem número único. **Revisto em
   20/12/2026, depois de ver a página: um índice de 0 a 100 por órgão, a média simples das quatro notas** (das três
   quando a folha vem do Tribunal de Contas e não há nota de formato). As quatro notas continuam à vista. O índice da
   cidade é a média da Prefeitura e da Câmara que têm nota; o do estado e o do país, a média dos órgãos com nota.
   Órgão sem folha fica sem índice (não zero), com o aviso do motivo. A barreira não tira pontos, mas marca a letra (item 8).
8. **Letra no lugar do número (20/12/2026).** O que se mostra é uma categoria: A de 90 a 100 pontos, B de 75 a 89,
   C de 50 a 74, D abaixo de 50 (os pontos ficam ao lado, menores). A barreira deixa de ficar fora da conta: qualquer
   barreira (captcha, bloqueio de programas, login) põe o sinal de menos (A vira A−); pedir o CPF de quem consulta é
   mais grave, porque obriga a pessoa a se identificar para ver um dado público, e também desce uma letra (A vira B−;
   D com CPF fica D−). A cidade leva o sinal se a Prefeitura ou a Câmara põem barreira. Ao lado do aviso vai o trecho
   da LAI (art. 8º, § 3º, III), sem escrevermos "ilegal". Com os dados de dezembro: A 4.520, B 3.076, C 1.383, D 443
   (dos quais 366 com sinal). Regra em `letra()` de `indice_site.py` e `letraDe()` de `site/src/lib/transparencia-verificada.ts`.
6. **Temas (20/12/2026).** O índice é montado por tema, um por tipo de dado que tentamos tirar do portal. Hoje só existe
   "Folha dos políticos". A folha de todos os servidores, as licitações e os contratos entram como temas novos quando
   houver extrator para eles, cada um com as mesmas quatro notas; o índice do órgão passa a ser a média dos temas
   medidos. A página mostra só os temas já medidos, sem "em breve" (`TEMAS` em
   `pipeline/src/orcamento_pipeline/folha_municipal/indice_site.py`).
7. **Portal (20/12/2026).** Cada órgão leva o endereço do portal que achamos (o link da folha, ou o site do órgão
   quando o link tem parâmetros como matrícula ou token), na lista, no mapa e na página da cidade.
2. ~~Barreira vencida conta zero no formato?~~ **Decidido em 20/12/2026: a barreira vira marca à parte, com nome, e não entra na nota.**
3. ~~Evidência bruta~~ **Decidido em 20/12/2026: só das falhas.** Quando a coleta falha ou bate numa barreira, guarda a
   página que o link do órgão mostrava naquela hora, por 90 dias, numa pasta privada. Das coletas que deram certo, só
   o hash das linhas coletadas. A resposta de um portal que deu certo traz a folha com nomes e salários; a de uma
   falha quase nunca.
4. ~~Publicar o histórico de tentativas?~~ **Decidido em 20/12/2026: publicar no espelho a cada publicação**, sem
   nome de pessoa e sem o caminho da evidência.
5. ~~Lugar no site~~ **Decidido em 20/12/2026: os dois.** Na aba "A prefeitura" da página da cidade, as notas e marcas
   da Prefeitura e da Câmara lado a lado. E uma página própria com o método, a lista de todos os órgãos e o "contestar".
   Começa por um mock antes do código.

---

### Estados: o Governo e a Assembleia (20/12/2026)

Decidido em 20/12/2026:
- o índice do estado mede o **Governo** e a **Assembleia**, com a mesma letra de A a D e o mesmo sinal de barreira;
- ele aparece no mapa "Por estado" (a cor do estado passa a ser a dele, e a média das cidades fica no quadro) e na aba
  "O governo" de cada estado.

O que medimos em cada um (um tema por órgão; as mesmas quatro perguntas):

| Órgão | Tema | Robô | Vem completo quer dizer |
| --- | --- | --- | --- |
| Governo | folha dos servidores | `supersalarios_estados.py` (14 estados) | o órgão onde a pessoa trabalha, as partes do salário e o corte pelo teto |
| Assembleia | verba dos deputados | `assembleias.py` (SP, MG, GO, MS, PE e CE) | o deputado, o tipo de gasto e o CNPJ de quem recebeu |

A folha da Assembleia, quanto ganham os deputados, entra como segundo tema quando houver robô. Até lá não aparece, nem
como "em breve".

Como as notas são feitas (`uv run folha-municipal notas-estados`, em `folha_municipal/estados.py`):
- **Publica todo mês:** os meses lidos sobre a janela que o robô lê, até 12. No RN o robô só lê 6 meses por limite
  nosso, então a nota é sobre esses 6 e o quadro diz "6 de 6 meses lidos".
- **Está em dia:** o atraso do último mês, contado do mês da coleta, com a mesma régua das cidades.
- **Dá para baixar:** a mesma régua das cidades. "Aberto" é CSV ou API documentada; "api" é a API que a página chama.
- **Vem completo:** os itens da tabela acima. As partes do salário valem 1, ½ (só parte, como fixa e variável) ou 0
  (só o total, ou as partes só na página de cada servidor).

O formato, as partes, o teto, a barreira e a marca de cada portal ficam em
`pipeline/referencia/folha-municipal/portais-estados.csv`, escrito à mão a partir dos levantamentos de 22/11/2026
(`docs/levantamento-supersalarios.md`, "A folha do Executivo nos 27 estados", e `docs/levantamento-parlamentar.md`,
9.2). As notas calculadas ficam em `notas-estados.csv`, no git, como `notas.csv` das cidades.

**Sem robô, sem letra.** Os 13 governos e as 21 Assembleias sem robô aparecem como "Ainda não medimos". A exceção é a
barreira que vimos de verdade ao testar à mão em 22/11:

| Onde | Barreira |
| --- | --- |
| Governo do MT e do AP | captcha |
| Governo do PA | captcha na exportação |
| Governo de MG | recusa download por programa (403) |
| Assembleia do PR | captcha |
| Assembleia do RN | chave de acesso na API |
| Assembleia do RJ | o robots.txt proíbe a leitura por programas |

O Governo do CE entrega o CSV, mas as partes do salário só aparecem na página de cada servidor, que tem desafio
anti-robô: por isso fica B−. As Assembleias do AC e do MT ficam com "Ainda não achamos a verba".

**O que mais conferimos (a antiga página Quem publica).** Decidido em 20/12/2026: a página `/quem-publica` entrou no
índice e passou a levar para `/transparencia-verificada` (`site/public/_redirects`). As duas perguntas dela viram uma
lista curta embaixo do quadro de cada estado (o jeito C do mock "Quadro do estado"):

| Pergunta | Quem responde | Sim, Em parte, Não | Pontos |
| --- | --- | --- | --- |
| O governo diz quanto gasta em cada cidade? | Governo | cada gasto com a cidade = Sim; só a folha = Em parte; só obras ou convênios, ou quase nada = Não | 100, 50, 25, 0 |
| O Tribunal de Contas mostra para quem as prefeituras pagaram? | Tribunal de Contas | a resposta da pesquisa | 100, 50, 0 |

As respostas vêm da pesquisa feita à mão de 19 a 21/11/2026 (`site/src/lib/quem-publica.ts`). Só entram na letra onde
um robô nosso também leu o dado: o gasto por cidade de PB, MG, PR e SC, e os pagamentos dos tribunais que têm arquivo de
pagamentos no site. Se o tribunal não publica e mesmo assim temos o dado, ele veio de outro lugar (em GO, dos portais
das prefeituras), e a resposta do tribunal fica só como pesquisa, fora da letra. As barreiras que a pesquisa achou nos tribunais também põem o −: captcha no TCM-BA e no TCM-PA, login
no TCE-RO, filtro contra programas no TCE-MT, chave de acesso no TCM-GO.

**A letra do estado** é a média dos pontos de tudo o que um robô leu (o Governo, a Assembleia, o gasto por cidade e os
pagamentos das prefeituras), com as barreiras de todos. A conta fica em `site/src/lib/transparencia-quadro.ts`
(`letraDoEstado`), a mesma no mapa e na aba "O governo".

Em 20/12/2026, com a coleta de novembro:

| | A | B | C | D | sem letra |
| --- | --- | --- | --- | --- | --- |
| Governo | 9 | 5 | 0 | 0 | 13 |
| Assembleia | 3 | 0 | 0 | 0 | 24 |

Faltam as notas da verba de MG, GO e PE: o cache da coleta no release "dados-politicos" estava vazio para elas. Entram
na próxima rodada do robô.

## 3. Registro por tentativa (implementado neste PR)

`folha-municipal coletar` passa a acrescentar uma linha por órgão em `data/folha-municipal/tentativas/<robô>.csv`.
O arquivo só cresce: nada é sobrescrito, e o `estado/<robô>.csv` e o `politicos/<robô>.csv` continuam iguais.

Campos: `momento` (UTC), `duracao_s`, `robo`, `versao` (commit), `uf`, `municipio`, `orgao`, `ibge`, `empresa`,
`link`, `situacao`, `bloqueio` (a barreira que o robô informou no resumo, ou, sem isso, a regra do `pendentes`), `consulta`, `meses_pedidos`, `ultimo_mes` (o que o robô
disse), `meses_com_valor`, `primeiro_mes_dados` e `ultimo_mes_dados` (calculados das linhas), `linhas`, `com_bruto`,
`com_liquido`, `cargos`, `erro`, `colunas` (lotação, vínculo e 13º/férias à parte que o portal mostrou) e
`evidencia`.

**Evidência** (decisão 3):
- **Coleta que falhou ou bateu numa barreira:** o `coletar` abre o link do órgão uma vez, com 20 segundos de prazo.
  A página vai para `data/folha-municipal/evidencias/<AAAA-MM-DD>/<robô>/<ibge>-<órgão>.html`, e o campo guarda
  `sha256:<hash> http <status> <caminho>`. Se o portal não responde, guarda `sem resposta: <erro>`.
- **Coleta que deu certo:** só `linhas:sha256:<hash>`, o hash das linhas coletadas. Dá para conferir com a folha
  publicada sem guardar a página, que traria nomes.
- **Prazo:** pastas com mais de 90 dias são apagadas no começo de cada coleta.
- **Pasta privada:** o `publicar` não envia a pasta de evidências.
- **Desligar:** `FOLHA_MUNICIPAL_SEM_EVIDENCIA=1` desliga a visita ao link (para testes).

Não muda: o caminho do IPM pela Bright Data, que tem o seu próprio `brightdata.csv`, nem os coletores de folha inteira.
O `publicar` junta as tentativas de todos os robôs em `tentativas.csv` e manda para o espelho com a folha
(decisão 4). Na versão pública:
- o erro vira `motivo`, sem os parâmetros das URLs (às vezes levam token de sessão) e com CPF trocado por "[cpf]";
- a evidência fica só com o hash e o status, sem o caminho da página;
- ficam de fora `link`, `consulta`, `cargos` e `duracao_s`.

O arquivo leva o histórico inteiro e cresce a cada rodada: com cerca de 10 mil órgãos por mês, são uns 2 MB por
mês. Se ficar grande, dá para publicar um arquivo por ano.
