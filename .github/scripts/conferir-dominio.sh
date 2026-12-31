#!/usr/bin/env bash
# Confere, só lendo, se a mudança para orcamento.com.br está certa. O roteiro está em docs/dominio.md.
#
#     .github/scripts/conferir-dominio.sh dados    passo 1: o servidor de dados aceita o endereço novo
#     .github/scripts/conferir-dominio.sh novo     passo 2: o endereço novo mostra o site
#     .github/scripts/conferir-dominio.sh site     passo 3: a versão no ar já se apresenta com o endereço novo
#     .github/scripts/conferir-dominio.sh antigo   passo 4: o endereço antigo leva ao novo
#     .github/scripts/conferir-dominio.sh          tudo
#
# Sai com erro se alguma conferência falhar.
set -uo pipefail

NOVO=orcamento.com.br
ANTIGO=orcamentobrasileiro.com.br
DADOS=https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/social/sua-cidade/videos.json
PAGINA=/cidades/sp/sao-paulo/
falhas=0

confere() { # nome, esperado, obtido
  if [ "$2" = "$3" ]; then echo "ok     $1"; else echo "FALHA  $1: esperava '$2', veio '$3'"; falhas=$((falhas + 1)); fi
}
pedir() { curl -sS --max-time 15 "$@" 2>/dev/null; }
codigo() { pedir -o /dev/null -w '%{http_code}' "$@"; }
destino() { pedir -o /dev/null -w '%{http_code} %{redirect_url}' "$@"; }
libera() { pedir -o /dev/null -D - -H "Origin: $1" "$DADOS" | tr -d '\r' | awk 'tolower($1) == "access-control-allow-origin:" { print $2 }'; }

dados() {
  local o
  for o in "https://$NOVO" "https://$ANTIGO"; do confere "os dados abrem a partir de $o" "$o" "$(libera "$o")"; done
}

novo() {
  local js
  confere "https://$NOVO/ abre sem desvio" 200 "$(codigo "https://$NOVO/")"
  confere "uma cidade abre no novo" 200 "$(codigo "https://$NOVO$PAGINA")"
  confere "http leva a https" "301 https://$NOVO$PAGINA" "$(destino "http://$NOVO$PAGINA")"
  confere "www leva ao endereço sem www" "301 https://$NOVO$PAGINA?a=1" "$(destino "https://www.$NOVO$PAGINA?a=1")"
  confere "as funções de e-mail respondem no novo" 303 "$(codigo "https://$NOVO/api/sair")"
  # A Cloudflare pode acrescentar ao robots.txt de um domínio novo um bloqueio a robôs de IA. O site os aceita.
  confere "o robots.txt é o do site, sem acréscimo da Cloudflare" "$(cksum < "$(dirname "$0")/../../site/public/robots.txt")" "$(pedir "https://$NOVO/robots.txt" | cksum)"
  confere "um robô de IA consegue abrir uma página" 200 "$(codigo -A 'Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)' "https://$NOVO/juros/")"
  js="$(pedir "https://$NOVO$PAGINA" | grep -oE '/_astro/[^"]+\.js' | head -1)"
  confere "um arquivo .js volta como .js, e não como página" 1 "$(pedir -o /dev/null -w '%{content_type}' "https://$NOVO$js" | grep -c javascript)"
}

site() {
  confere "a página se apresenta com o endereço novo" "https://$NOVO$PAGINA" "$(pedir -L "https://$NOVO$PAGINA" | grep -oE '<link rel="canonical" href="[^"]+"' | cut -d'"' -f4)"
  confere "o resumo do boletim também" 1 "$(pedir -L "https://$NOVO/seguir/resumo/mun-3550308.json" | grep -c "\"https://$NOVO/cidades/")"
}

antigo() {
  local tipo
  # 302 nos primeiros dias, porque dá para voltar atrás; depois, 301.
  tipo="$(codigo "https://$ANTIGO$PAGINA")"
  case "$tipo" in 301) echo "       redirecionamento definitivo (301)" ;; 302) echo "       redirecionamento temporário (302)" ;; *) tipo="301 ou 302" ;; esac
  confere "o antigo leva à mesma página, com o que vem depois do ?" "$tipo https://$NOVO$PAGINA?a=1" "$(destino "https://$ANTIGO$PAGINA?a=1")"
  confere "o www do antigo também" "$tipo https://$NOVO/juros/" "$(destino "https://www.$ANTIGO/juros/")"
  # Programas que leem as listas com curl sem -L gravariam um arquivo vazio por cima do bom.
  confere "a lista de cidades continua no antigo" 200 "$(codigo "https://$ANTIGO/cidades/lista.json")"
  confere "os arquivos de /data/ também" 200 "$(codigo "https://$ANTIGO/data/cidades/municipios.json")"
  # Um clique em "cancelar inscrição" no Gmail manda um POST, que se perde num redirecionamento.
  confere "os links dos e-mails já enviados são atendidos no antigo" 303 "$(codigo "https://$ANTIGO/api/sair")"
  confere "Aprenda abre no antigo, para levar as lições lidas" 200 "$(codigo "https://$ANTIGO/aprenda/")"
  confere "o servidor de dados continua no endereço dele" 200 "$(codigo "$DADOS")"
  confere "o MCP continua no endereço dele" 200 "$(codigo https://mcp.orcamentobrasileiro.com.br/)"
}

case "${1:-tudo}" in
  dados | novo | site | antigo) "$1" ;;
  tudo) dados; novo; site; antigo ;;
  *) echo "Uso: $0 [dados|novo|site|antigo]"; exit 2 ;;
esac

if [ "$falhas" -gt 0 ]; then echo "$falhas conferência(s) falharam."; exit 1; fi
echo "Tudo certo."
