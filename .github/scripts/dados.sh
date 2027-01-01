#!/usr/bin/env bash
# Os programas de dados da publicação (.github/workflows/publicar.yml), em quatro filas ao mesmo tempo.
#
# - Fila SICONFI: tudo que consulta a API do SICONFI, que aceita uma consulta por segundo. Fica em
#   fila única para não passar do limite. Começa pelas cidades e pelo mapa, de que as outras precisam.
# - Fila independente: o que não depende de nenhum outro passo.
# - Fila das cidades: espera municipios.json (passo das cidades).
# - Fila do mapa: espera nomes.json (passo do mapa); as camadas do mapa também escrevem na pasta dele.
#
# Cada passo grava a saída num arquivo próprio, mostrado inteiro no fim (num grupo recolhível do
# GitHub), para as filas não se misturarem. Um passo obrigatório que falha faz a publicação falhar;
# um opcional ("pode falhar") só gera um aviso, como o continue-on-error de antes.
set -uo pipefail

LOGS="$(mktemp -d)"
CIDADES_OK="$LOGS/cidades.ok"
MAPA_OK="$LOGS/mapa.ok"
uv sync --project pipeline --quiet   # uma vez só, antes das filas, para elas não disputarem o ambiente

# passo <obrigatorio|pode-falhar> <nome> <comando…>
passo() {
  local tipo="$1" nome="$2"; shift 2
  local arq="$LOGS/$(date +%s%N)-${nome//[^a-zA-Z0-9]/_}"
  local ini=$SECONDS
  if "$@" >"$arq.log" 2>&1; then echo ok >"$arq.status"
  elif [ $? -eq 3 ]; then echo referencia >"$arq.status"   # falhou, mas o site sai com a última versão boa
  else echo "$tipo" >"$arq.status"; fi
  echo "$nome" >"$arq.nome"
  echo "$((SECONDS - ini))" >"$arq.tempo"
}
pipe() { local tipo="$1" nome="$2"; shift 2; passo "$tipo" "$nome" uv run --project pipeline "$@"; }

# com_referencia <cópia> <destino> <comando…>: se o comando falhar, põe no site a última versão boa (a que está no
# ar ou a cópia em pipeline/referencia/, feita à mão daqui do Brasil) em vez de deixar o site sem a parte. Sai
# com 3 nesse caso. Ver referencia.sh.
source "$(dirname "${BASH_SOURCE[0]}")/referencia.sh"
# pipe_ref <nome> <cópia> <destino> <comando do pipeline…>: um passo opcional com cópia de referência.
pipe_ref() { local nome="$1" ref="$2" dest="$3"; shift 3; passo pode-falhar "$nome" com_referencia "$ref" "$dest" uv run --project pipeline "$@"; }

# Os anos dos dados de ano fechado, sem nada escrito à mão (antes era 2025 em cada passo):
# - ANO_FECHADO: o ano anterior a partir de março, quando o Portal e os estados já fecharam dezembro; antes, o retrasado.
# - ANO_FEDERAL (dinheiro federal por cidade, gasto federal direto, fluxo da despesa e "saiu daqui, voltou"): o ano
#   fechado, mas só quando as somas do Bolsa Família e do BPC dele estão em pipeline/referencia/beneficios/ (12 meses de
#   cada, baixados à mão por causa do captcha: docs/rodar-a-mao.md). Até lá, o último ano que as tem. Os quatro passos
#   andam juntos porque o "saiu daqui, voltou" soma os três primeiros.
ANO_FECHADO=$(( $(date -u +%Y) - ( 10#$(date -u +%m) >= 3 ? 1 : 2 ) ))
ano_com_beneficios() {
  local a n
  for ((a = ANO_FECHADO; a >= 2025; a--)); do
    n=$(find pipeline/referencia/beneficios -name "bpc-${a}[01][0-9].csv" -o -name "novo-bolsa-familia-${a}[01][0-9].csv" 2>/dev/null | wc -l)
    [ "$n" -ge 24 ] && { echo "$a"; return; }
  done
  echo 2025
}
ANO_FEDERAL=$(ano_com_beneficios)
# O ano da cópia de referência (cargas de ano fechado feitas à mão: PR, SC e MG).
ano_da_copia() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["ano"])' "$1"; }
ANO_MG=$(find pipeline/referencia -name 'estado-mg-*.json' | sed -E 's/.*estado-mg-([0-9]{4})\.json/\1/' | sort | tail -1)
# ano_ou_anterior <ano> <comando…>: o comando para o ano; se falhar (o ano ainda não saiu na fonte), para o anterior.
ano_ou_anterior() { local a="$1"; shift; uv run --project pipeline "$@" "$a" || uv run --project pipeline "$@" "$((a - 1))"; }
echo "ano fechado: $ANO_FECHADO; ano federal: $ANO_FEDERAL; MG: $ANO_MG"

fila_siconfi() {
  # Histórico dos municípios (FINBRA, baixado à mão por causa do captcha): vem do release
  # "dados-siconfi" e preenche o que falta no cache. Sem ele, o site sai sem a receita e o
  # histórico das cidades.
  passo pode-falhar "Cache do SICONFI (release)" uv run --project pipeline semente aplicar
  # Estados e municípios: ~11 mil consultas na primeira vez; o limite deixa o resto para as execuções
  # seguintes (o cache de data/raw acumula).
  pipe obrigatorio "Estados e cidades (SICONFI)" cidades --max-chamadas 1000
  touch "$CIDADES_OK"
  # Dados da página /mapa, a partir dos caches do SICONFI.
  pipe obrigatorio "Mapa" mapa --max-chamadas 300
  touch "$MAPA_OK"
  # O ano em andamento (RREO): estados pela API; municípios do release mantido pelo bimestral.yml.
  pipe pode-falhar "Ano em andamento (RREO)" rreo --max-chamadas 200
  # Dívida dos governos estaduais (RGF, Anexo 2): o cache em data/raw guarda os anos já baixados.
  pipe pode-falhar "Dívida dos estados" divida
  # Dívida das prefeituras (RGF, Anexo 2): baixada pelo rgf-prefeituras.yml, que guarda o cache no release
  # "dados-siconfi" (rgf-a02-mun.tar, trazido pelo semente aplicar acima). Sem consultas: monta a saída com a
  # cópia de referência mais o que o cache tiver.
  pipe pode-falhar "Dívida das prefeituras" divida --prefeituras --max-chamadas 0
  # Gasto com pessoal (RGF, Anexo 1): estados pela API; prefeituras como a dívida (rgf-a01-mun.tar).
  pipe pode-falhar "Gasto com pessoal dos estados" pessoal
  pipe pode-falhar "Gasto com pessoal das prefeituras" pessoal --prefeituras --max-chamadas 0
  # Mínimo em saúde e em educação (RREO, Anexo 14, 6º bimestre), para os avisos das páginas: estados pela API;
  # prefeituras como o pessoal (rreo-a14.tar do release e a cópia em pipeline/referencia/minimos-prefeituras.json).
  pipe pode-falhar "Mínimos de saúde e educação dos estados" minimos
  pipe pode-falhar "Mínimos de saúde e educação das prefeituras" minimos --prefeituras --max-chamadas 0
  # Dívida pública federal (/divida): Tesouro, Banco Central e o RGF dos 27 estados. Se o download
  # falhar, usa a cópia em pipeline/referencia/divida-federal.json.
  pipe pode-falhar "Dívida federal" divida-federal
  # Juros e Banco Central (/juros): séries do Banco Central, taxas do Tesouro Direto e o juro dos Estados Unidos
  # (FRED). Se o download falhar, usa a cópia em pipeline/referencia/juros.json.
  pipe pode-falhar "Juros e Banco Central" juros
  # Tesouro e Banco Central (/tesouro-e-banco-central): o balancete mensal do Banco Central (API de saldos
  # contábeis) e séries do SGS. Se o download falhar, usa a cópia em pipeline/referencia/tesouro-bc.json.
  pipe pode-falhar "Tesouro e Banco Central" tesouro-bc
  # Crédito público (/credito-publico): séries do Banco Central (crédito com recursos direcionados, bancos públicos,
  # juros e inadimplência) e o Orçamento de Subsídios da União. Se o download falhar, usa a cópia em
  # pipeline/referencia/credito-publico.json.
  pipe pode-falhar "Crédito público" credito-publico
  # CAPAG (Tesouro Transparente): aqui, e não na fila independente, para não consultar o Tesouro ao mesmo
  # tempo que o SICONFI (o servidor derrubava a conexão). Se falhar, fica a última versão boa (ver referencia.sh).
  pipe_ref "CAPAG" pipeline/referencia/capag.json site/public/data/indicadores/capag.json capag
}

fila_independente() {
  # Obrigatório: sem ele o Explorer não sai. O IPCA dele vem do IBGE, que às vezes recusa (403) as conexões do
  # GitHub; nesse caso o programa usa a última cópia boa (o arquivo em data/raw/ipca, guardado de uma publicação
  # para a outra, ou pipeline/referencia/ipca.json) e segue, com um aviso (fontes.baixar_ipca).
  pipe obrigatorio "Orçamento federal (Explorer)" orcamento
  # Gasto do governo da Paraíba e de Minas Gerais por município.
  passo pode-falhar "Gasto estadual localizado (PB)" ano_ou_anterior "$ANO_FECHADO" estado-pb
  # MG: em 21/11/2026 a fonte passou a vir só com o cabeçalho; sem os dados, fica a cópia de referência.
  # O ano é o da última cópia de referência (pipeline/referencia/estado-mg-AAAA.json): um ano novo entra com a cópia dele.
  pipe_ref "Gasto estadual localizado (MG)" "pipeline/referencia/estado-mg-$ANO_MG.json" "site/public/data/estados/mg/$ANO_MG.json" estado-mg "$ANO_MG"
  # Paraná e Santa Catarina: só a folha de pagamento, pela cidade onde cada servidor trabalha. Cargas feitas
  # à mão (uv run estado-pr <ano>, uv run estado-sc <ano>; o ano fechado não muda): o servidor do PR trava por
  # minutos depois de alguns downloads e o portal de SC leva 45 s por mês. Aqui só as cópias de referência.
  pipe pode-falhar "Folha estadual por cidade (PR)" estado-pr "$(ano_da_copia pipeline/referencia/estado-pr.json)" --sem-baixar
  pipe pode-falhar "Folha estadual por cidade (SC)" estado-sc "$(ano_da_copia pipeline/referencia/estado-sc.json)" --sem-baixar
  # INEP: quando recusa a conexão do GitHub, cada comando usa a cópia em pipeline/referencia/.
  pipe pode-falhar "Ideb" ideb
  pipe pode-falhar "Escolas" escolas
  pipe pode-falhar "Matrículas" matriculas
  pipe pode-falhar "Saneamento (Censo 2022)" saneamento
  # Analfabetismo (IBGE): baixa só a PNAD, que ganha um ano por ano; os Censos não mudam e vêm da cópia versionada.
  pipe pode-falhar "Analfabetismo (PNAD e Censos)" analfabetismo
  # O explorador e o mapa das emendas (/emendas, /emendas/mapa): o emendas-explorador.yml refaz os Parquet e a pasta
  # versionada do mapa toda terça, envia ao bucket e abre um pull request com os dois resumos; aqui só esses resumos,
  # que dizem às páginas qual versão está no ar.
  pipe pode-falhar "Explorador de emendas" explorador-emendas --sem-baixar
  pipe pode-falhar "Mapa das emendas" emendas-mapa --sem-baixar
  # O mesmo mapa com as emendas dos deputados estaduais (o botão "Deputados estaduais"): a pasta é feita a cada três meses
  # pelo emendas-estaduais.yml; aqui só o resumo.
  pipe pode-falhar "Mapa das emendas estaduais" emendas-mapa-estadual --sem-baixar
  # Os vídeos da série "Sua Cidade" (o bloco "Em vídeo" da aba A prefeitura): a lista que o robô da série sobe ao bucket
  # de 2 em 2 horas (docs/video-vox/caixa/videos_site.py). Se o download falhar, fica a versão no ar ou a cópia.
  pipe_ref "Vídeos das cidades" pipeline/referencia/videos-cidade.json site/public/data/cidades/videos.json videos-cidade
  # Receitas da União (/receitas): um zip por ano do Portal da Transparência (~25 MB no total, no cache de data/raw); o
  # ano corrente e o anterior são baixados de novo a cada 7 dias. Se um ano não baixar, usa a última versão boa.
  pipe_ref "Receitas da União" pipeline/referencia/receitas-uniao.json site/public/data/receitas/uniao.json receitas-uniao
  # As contas fecham? (/contas): resultado primário e nominal (Banco Central) e despesas obrigatórias e
  # discricionárias (Resultado do Tesouro). Se o download falhar, usa pipeline/referencia/contas-federal.json.
  pipe pode-falhar "Contas federais" contas-federal
  # O gasto obrigatório (/gastos-obrigatorios): cada linha da despesa federal desde 1997 (Resultado do Tesouro),
  # mais os benefícios do INSS e o salário mínimo, anotados à mão em pipeline/referencia/gasto-obrigatorio-manual.json
  # a cada boletim da Previdência. Se o download falhar, usa pipeline/referencia/gasto-obrigatorio.json.
  pipe_ref "Gasto obrigatório" pipeline/referencia/gasto-obrigatorio.json site/public/data/federal/gasto-obrigatorio.json gasto-obrigatorio
  # A Defesa e os militares (/defesa): o orçamento da Defesa, o relatório do Tesouro, a folha dos militares (três
  # zips do Portal, que bloqueia download em série) e o Banco Mundial. O ano é fechado e a folha é de um mês:
  # o defesa.yml refaz o arquivo todo dia 15 e abre o PR. Aqui só a cópia de referência.
  pipe pode-falhar "Defesa e militares" defesa --sem-baixar
  # A regra fiscal (/regra-fiscal): limite, meta, descontos e gasto segurado saem de relatórios em PDF e de leis,
  # então o arquivo é atualizado à mão a cada relatório bimestral (docs/regra-fiscal.md). Aqui só confere e copia.
  pipe pode-falhar "Regra fiscal" regra-fiscal --sem-baixar
  # As previsões do orçamento (/previsoes): o crescimento e a inflação de cada ano vêm do Banco Central; a aposta do
  # projeto, o histórico das previsões e o que o Congresso mudou são anotados à mão em
  # pipeline/referencia/previsoes-orcamento-manual.json. Se o download falhar, usa a cópia de referência.
  pipe_ref "Previsões do orçamento" pipeline/referencia/previsoes-orcamento.json site/public/data/federal/previsoes-orcamento.json previsoes-orcamento
  # O IBDM, índice de desenvolvimento das cidades (/onde-se-vive-melhor): o cálculo roda à mão, a partir de arquivos baixados à mão e em horas
  # (docs/rodar-a-mao.md); aqui só confere pipeline/referencia/indice-cidades.json e o copia para o site.
  pipe pode-falhar "IBDM" indice-cidades --sem-baixar
  # A carga tributária e as renúncias de imposto (/impostos/carga-e-renuncias): os números só existem em PDF (boletim
  # do Tesouro e anexo de renúncia de receita das diretrizes), então o arquivo é atualizado à mão. Aqui só confere e copia.
  pipe pode-falhar "Impostos e renúncias" impostos-renuncias --sem-baixar
  # O caminho dos impostos (/impostos): montado à mão (uv run caminho-impostos) com a DCA de todos os estados e
  # prefeituras e o Resultado do Tesouro; o ano é fechado, então aqui só a cópia de referência.
  pipe pode-falhar "Caminho dos impostos" caminho-impostos --sem-baixar
  # O que o governo federal gasta ele mesmo em cada cidade (execução da despesa do Portal e cidade de
  # cada unidade no Compras.gov.br). Se um dos dois não responder, usa a cópia em pipeline/referencia/.
  pipe pode-falhar "Gasto federal direto nas cidades" gasto-federal "$ANO_FEDERAL"
  # Quando o dinheiro sai (/contas#quando): empenhado, liquidado, pago e restos a pagar mês a mês, por tipo de
  # despesa. Lê os mesmos zips mensais que o passo acima já baixou e o cache rp-{ano}.json que o "Orçamento
  # federal" grava — por isso depende dos dois e fica aqui, no fim da fila. Ano fechado, como o gasto-federal.
  pipe pode-falhar "Fluxo mensal da despesa" fluxo "$ANO_FEDERAL"
  # Dívida ativa da União (PGFN) por cidade, com a cidade de cada empresa no cadastro de CNPJ da Receita: carga
  # feita à mão (uv run divida-ativa; ~1,5 GB da PGFN e ~6,7 GB da Receita, lidos e apagados), uma vez por
  # trimestre. Aqui só a cópia de referência.
  pipe pode-falhar "Dívida ativa da União" divida-ativa --sem-baixar
  # Obras paradas (/obras/paradas e as páginas das cidades e dos estados): a lista do Painel de Obras Paralisadas do
  # TCU, um Power BI sem arquivo para baixar. Cada data-base é exportada à mão do painel e lida por uv run obras-paradas
  # (ver o começo de obras_paradas.py), uma vez por ano. Aqui, a cópia de referência com os valores dos convênios
  # atualizados pelo arquivo de hoje do Transferegov (~18 MB); se o Transferegov não responder, fica a cópia como está.
  pipe pode-falhar "Obras paradas (TCU e Transferegov)" obras-paradas --atualizar
  # O traçado das rodovias federais (/obras/mapa/, os traços das obras que o TCU registra só com o estado): vem da
  # Base Cartográfica ao Milionésimo do IBGE, 355 MB para 600 KB de saída, numa carga à mão (uv run rodovias) —
  # o traçado das BRs não muda de um mês para o outro. Aqui só a cópia de referência.
  pipe pode-falhar "Rodovias federais (IBGE)" rodovias --sem-baixar
  # As obras do governo de SP e das prefeituras paulistas (/obras/todas, obras_tcesp.py) não têm passo próprio: o
  # obras-paradas acima já junta a cópia de referência delas. O painel do TCE-SP responde vazio aos servidores do
  # GitHub (testado em 27/11/2026), então a carga é feita à mão no Mac (uv run obras-tcesp) e a cópia vai pelo git.
  # Benefícios fiscais por empresa (/impostos/empresas): a Dirbi da Receita (~1,6 GB por três anos), o cadastro de CNPJ
  # (natureza jurídica, ~1,3 GB) e a dívida ativa, numa carga à mão (uv run beneficios-fiscais), a cada atualização
  # semestral da Dirbi. Os Parquet ficam no bucket; aqui só a cópia de referência do resumo.
  pipe pode-falhar "Benefícios fiscais por empresa" beneficios-fiscais --sem-baixar
  # BNDES e estatais (/bndes e a seção da cidade): as operações do BNDES (~1,2 GB), o cadastro de CNPJ (~1,3 GB), o
  # Orçamento de Subsídios, o Resultado do Tesouro e a SEST, numa carga à mão (uv run bndes) quando o BNDES atualiza
  # (todo mês). Aqui só as cópias de referência.
  pipe pode-falhar "BNDES e estatais" bndes --sem-baixar
  # Juízes e promotores acima do teto (DadosJusBr): o supersalarios.yml baixa os meses novos todo dia 20 e abre um
  # pull request com a cópia de referência; aqui só essa cópia.
  pipe pode-falhar "Acima do teto (DadosJusBr)" supersalarios --sem-baixar
  # Acima do teto no Executivo federal (Portal da Transparência, servidores civis, honorários e jetons): carga à mão
  # (uv run supersalarios-federal; o Portal pede captcha depois de alguns downloads, e o comando completa os 12 meses
  # em mais de uma rodada). Aqui só a cópia de referência.
  pipe pode-falhar "Acima do teto: Executivo federal" supersalarios-federal --sem-baixar
  # Acima do teto no Executivo dos estados: o supersalarios-estados.yml baixa os meses novos de cada estado todo dia
  # 25 (um job por estado) e abre um pull request com a cópia de referência; aqui só essa cópia. CE, AL e PI recusam os
  # servidores do GitHub e rodam no dia 24 numa máquina de casa (.github/scripts/fora-do-github/).
  pipe pode-falhar "Acima do teto: Executivo dos estados" supersalarios-estados --sem-baixar
  # Acima do teto no Legislativo federal (Câmara, Senado e TCU): o supersalarios-legislativo.yml baixa os meses novos
  # todo dia 22 e abre um pull request com a cópia de referência; aqui só essa cópia.
  pipe pode-falhar "Acima do teto: Legislativo federal" supersalarios-legislativo --sem-baixar
  # Prefeituras da Paraíba (quem ganha mais que o prefeito, pela folha do TCE-PB): o supersalarios-municipios.yml baixa
  # todo dia 23 e abre um pull request com a cópia de referência; aqui só essa cópia.
  pipe pode-falhar "Acima do teto: prefeituras da Paraíba" supersalarios-municipios --sem-baixar
  # O preço dos remédios (Compras.gov.br, PNCP e LicitaCon do TCE-RS): o precos.yml baixa toda segunda e abre um pull request
  # com as cópias de referência; aqui só essas cópias.
  pipe pode-falhar "Preço dos remédios" precos --sem-baixar
  # Políticos (deputados federais e senadores: cota, gabinete, emendas e TSE): o politicos.yml baixa todo dia 5 e abre
  # um pull request com a cópia de referência; aqui só essa cópia.
  pipe pode-falhar "Políticos" politicos --sem-baixar
  # As emendas de quando a pessoa estava na outra esfera (a página do político): o politicos.yml refaz junto.
  pipe pode-falhar "Políticos nas duas esferas" duas-esferas --sem-baixar
  # Emendas dos deputados estaduais (a seção da cidade e "Para onde mandou emendas" em /politicos): cada estado publica
  # de um jeito, e alguns portais só respondem do Brasil; uma máquina de casa lê os 27 a cada três meses
  # (.github/scripts/fora-do-github/emendas-estaduais-trimestral.sh) e o emendas-estaduais.yml confere e abre um pull
  # request com a cópia de referência; aqui só essa cópia.
  pipe pode-falhar "Emendas dos deputados estaduais" emendas-estaduais --sem-baixar
}

# Espera um passo da fila SICONFI (ou a fila acabar: aí os passos seguintes usam o que houver).
esperar() { while [ ! -e "$1" ] && kill -0 "$PID_SICONFI" 2>/dev/null; do sleep 2; done; }

fila_cidades() {
  esperar "$CIDADES_OK"
  pipe pode-falhar "População de cada ano (IBGE)" populacao
  # Fundo de aposentadoria dos servidores (ISP-RPPS, Ministério da Previdência): planilha anual, achada pelo nome
  # da cidade em municipios.json. Se o site do Ministério não responder, usa pipeline/referencia/previdencia.json.
  pipe pode-falhar "Previdência dos servidores (ISP)" previdencia
  # Postos e hospitais: CNES, SIH e SIA baixados à mão; aqui só a cópia de referência.
  pipe pode-falhar "Postos e hospitais" unidades-saude --sem-baixar
  # Internações dos moradores (SIH/SUS, ~10 GB por ano lidos à mão: uv run internacoes); aqui só a cópia de referência.
  pipe pode-falhar "Internações dos moradores" internacoes --sem-baixar
  # Salário do prefeito e dos vereadores (folha de cada prefeitura e Câmara, lida pelos robôs de folha_municipal na
  # máquina de casa todo dia 10; o folha-municipal.yml publica e abre o PR no dia 11); aqui só a cópia de referência.
  pipe pode-falhar "Salário dos eleitos municipais" folha-municipal-site --sem-baixar
  # Transparência verificada: notas e avisos de cada órgão, de notas.csv e marcas.csv (no git)
  pipe pode-falhar "Transparência verificada" folha-municipal indice-site
  # Índice de gestão: as contas do ano (pipeline/referencia/indice-gestao/contas-AAAA.csv, feitas à mão uma vez por ano
  # com `uv run indice-gestao contas`) com a transparência da Prefeitura e o quadro de pessoal dos robôs (no git)
  pipe pode-falhar "Índice de gestão" indice-gestao site
  # Para quem vai o dinheiro da saúde e da educação (MSC do SICONFI, ~3 h a 1 consulta por segundo): carga à mão
  # (uv run saude-entidades); aqui só a cópia de referência.
  pipe pode-falhar "Saúde e educação: para quem vai" saude-entidades --sem-baixar
  # Ônibus anotado na Administração e noutras áreas (MSC do SICONFI, 1 consulta por segundo): carga à mão
  # (uv run onibus-area, depois do saude-entidades); aqui só a cópia de referência.
  pipe pode-falhar "Ônibus noutra área" onibus-area --sem-baixar
  # Contratos (PNCP) e pagamentos (TCE-PB; TCE-AC e TCE-SC pelos painéis e TCE-PE pela API, que só respondem
  # do Brasil, e este robô roda fora do país): cargas feitas à mão (uv run pagamentos [--uf AC|SC|PE]); aqui
  # só as cópias (pipeline/referencia/pagamentos*.json, todas de uma vez).
  # CE (API do TCE-CE) e ES (arquivos do TCE-ES) também: uv run pagamentos --uf CE|ES, à mão; aqui só as cópias.
  # Os contratos (PNCP) vêm do contratos.yml, que baixa os dias novos de janeiro a abril e abre um pull request
  # com pipeline/referencia/contratos.json e contratos-resumo.json; aqui só essas cópias.
  pipe pode-falhar "Contratos das prefeituras" contratos --sem-baixar
  pipe pode-falhar "Pagamentos das prefeituras" pagamentos --sem-baixar
  # (O passo acima copia também AM e TO, pagamentos-am.json e -to.json: uv run pagamentos --uf AM|TO, à mão,
  # e PR e RS, pagamentos-pr.json e -rs.json: uv run pagamentos --uf PR|RS, à mão; o TCE-RS só responde do Brasil.)
}

fila_mapa() {
  esperar "$MAPA_OK"
  # Emendas: precisam de nomes.json, que o passo do mapa grava (por isso aqui, e não na fila independente).
  pipe_ref "Emendas parlamentares (CGU)" pipeline/referencia/emendas.json site/public/data/indicadores/emendas.json emendas
  # Quem as prefeituras pagaram com o dinheiro das emendas (painel do TCU): o painel-tcu-emendas.yml refaz o resumo toda
  # semana e abre um pull request com pipeline/referencia/emendas-fornecedores.json; aqui só a cópia.
  pipe pode-falhar "Fornecedores das emendas (TCU)" emendas-fornecedores --sem-baixar
  # Quem apoiou as emendas de comissão (a cidade e o político): o emendas-explorador.yml refaz toda semana, no mesmo pull
  # request do explorador; aqui só a cópia.
  pipe pode-falhar "Quem apoiou as emendas de comissão" emendas-apoio --sem-baixar
  # O que as prefeituras já mostraram que pagaram com emenda Pix (Transferegov): o emendas-pix-notas.yml refaz o resumo
  # todo mês e abre um pull request com pipeline/referencia/emendas-pix-notas.json; aqui só a cópia.
  pipe pode-falhar "Notas das emendas Pix (Transferegov)" emendas-pix-notas --sem-baixar
  # As notas fiscais na página de cada emenda Pix: só a cópia da referência; os arquivos estão no bucket.
  pipe pode-falhar "Notas fiscais das emendas" emendas-notas --sem-baixar
  pipe pode-falhar "Mortalidade infantil" saude
  pipe pode-falhar "Homicídios" seguranca
  # Os Parquet do explorador vão para o bucket pelo contratos.yml; aqui só o resumo (cópia de referência).
  pipe pode-falhar "Explorador de contratos" explorador-contratos --sem-baixar
  # Camadas do mapa: arrecadação federal por município, imposto de renda por residência, dinheiro
  # federal (o Portal da Transparência às vezes responde com CAPTCHA) e INSS.
  pipe pode-falhar "Arrecadação federal por município" rfb
  # ICMS oficial por município (hoje só São Paulo, Tabela 1.10 da SEFAZ-SP). Se o portal da SEFAZ não responder,
  # usa a cópia em pipeline/referencia/icms-mun.json. O cache de data/raw guarda a planilha entre as execuções.
  pipe_ref "ICMS por município (SEFAZ-SP)" pipeline/referencia/icms-mun.json site/public/data/mapa/icms-mun.json icms
  pipe_ref "Imposto de renda por cidade de residência" pipeline/referencia/irpf-res.json site/public/data/mapa/irpf-res.json irpf
  pipe pode-falhar "Dinheiro federal" federal "$ANO_FEDERAL"
  pipe pode-falhar "INSS" inss
}

ini=$SECONDS
fila_siconfi & PID_SICONFI=$!
fila_independente & PID_INDEP=$!
fila_cidades & PID_CIDADES=$!
fila_mapa & PID_MAPA=$!
wait "$PID_SICONFI" "$PID_INDEP" "$PID_CIDADES" "$PID_MAPA"
# Saiu daqui, voltou: junta o que três filas gravaram (imposto recolhido, dinheiro federal e INSS na do mapa, emendas
# também; gasto federal direto na independente) com o PIB do IBGE. Por isso vem depois de todas. Se faltar uma
# entrada, usa pipeline/referencia/saiu-voltou.json.
pipe pode-falhar "Saiu daqui, voltou" saiu-voltou

falhou=0
for st in "$LOGS"/*.status; do
  base="${st%.status}"; nome="$(cat "$base.nome")"; tempo="$(cat "$base.tempo")"; status="$(cat "$st")"
  echo "::group::$nome (${tempo}s, $status)"
  cat "$base.log"
  echo "::endgroup::"
  case "$status" in
    obrigatorio) echo "::error::$nome falhou"; falhou=1 ;;
    pode-falhar) echo "::warning::$nome falhou; o site sai sem essa parte ou com a cópia de referência" ;;
    referencia) echo "::warning::$nome: a fonte falhou; o site sai com a última versão boa (a que está no ar ou a de pipeline/referencia/)" ;;
  esac
done
echo "Programas de dados: $((SECONDS - ini))s no total, em quatro filas."
exit "$falhou"
