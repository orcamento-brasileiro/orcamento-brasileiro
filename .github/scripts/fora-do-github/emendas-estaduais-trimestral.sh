#!/usr/bin/env bash
# Cópia do que está instalado na máquina de casa (usuário claude, ~/bin/ e /etc/systemd/system/).
# Emendas dos deputados estaduais: a leitura trimestral dos portais dos 26 estados e do DF. Roda aqui, e não no GitHub,
# porque alguns portais só respondem do Brasil; daqui, a conexão é a da casa, sem proxy.
#
# Roda no dia 10 de janeiro, abril, julho e outubro (timer emendas-estaduais-trimestral.timer), um dia antes do workflow
# emendas-estaduais.yml do GitHub. Lê os portais (uns 2 minutos), tenta de novo os que falharam, tira o CPF dos arquivos
# originais e sobe tudo para o release "dados-emendas-estaduais" (coleta.tar.gz). No dia 11, o workflow confere, guarda os
# originais no bucket e abre o pull request em rascunho.
#
# O CPF sai aqui, antes do envio, porque o release é público (pipeline/src/orcamento_pipeline/emendas_estaduais_carga.py).
#
#   ENVIAR=0 ~/bin/emendas-estaduais-trimestral.sh                  # roda sem subir nada (teste)
#   ENVIAR=0 REF=meu-branch ~/bin/emendas-estaduais-trimestral.sh   # o código de outro branch (teste)
set -euo pipefail

REPO=orcamento-brasileiro/orcamento-brasileiro
RELEASE=dados-emendas-estaduais
DIR="${DIR:-$HOME/orcamento-emendas-estaduais}"   # uma cópia própria do repositório, para não mexer nas dos outros programas
ENVIAR="${ENVIAR:-1}"
REF="${REF:-main}"
ESPERA="${ESPERA:-900}"                           # segundos até tentar de novo os portais que falharam
LEITURA=data/emendas-estaduais/leitura.json
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export PATH="$HOME/.local/bin:$PATH"

[ -d "$DIR/.git" ] || git clone -q --depth 1 "https://github.com/$REPO.git" "$DIR"
cd "$DIR"
git fetch -q --depth 1 origin "$REF"
git reset -q --hard FETCH_HEAD                    # esta cópia só lê: nada é commitado aqui
rm -rf data/raw/emendas-estaduais data/emendas-estaduais   # todos os portais são lidos de novo, do zero

# Os nomes das cidades, como o site usa (o arquivo é gerado na publicação e não fica no repositório).
mkdir -p site/public/data/mapa
curl -fsSL --retry 3 -o site/public/data/mapa/nomes.json https://orcamentobrasileiro.com.br/data/mapa/nomes.json

# O comando sai com erro se algum estado falhou, mas grava o resumo: os que falharam ficam para a segunda tentativa.
uv run -q --project pipeline emendas-estaduais --resumo "$LEITURA" || true
[ -f "$LEITURA" ] || { echo "a leitura não chegou ao fim"; exit 1; }
falharam="$(python3 -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1]))["falhou"]))' "$LEITURA")"
if [ -n "$falharam" ]; then
  echo "falharam: $falharam; nova tentativa em $((ESPERA / 60)) min"
  sleep "$ESPERA"
  # shellcheck disable=SC2086
  uv run -q --project pipeline emendas-estaduais --uf $falharam --resumo "$LEITURA" || true
fi

uv run -q --project pipeline emendas-estaduais-carga empacotar
tar -czf "$TMP/coleta.tar.gz" -C data/emendas-estaduais/coleta .
echo "coleta.tar.gz: $(du -h "$TMP/coleta.tar.gz" | cut -f1)"
if [ "$ENVIAR" != 1 ] || [ "$REF" != main ]; then
  cp "$TMP/coleta.tar.gz" data/emendas-estaduais/coleta.tar.gz
  echo "teste (ENVIAR=0 ou outro branch): nada foi para o release (cópia em $DIR/data/emendas-estaduais/coleta.tar.gz)"
  exit 0
fi
gh release view "$RELEASE" -R "$REPO" >/dev/null 2>&1 || gh release create "$RELEASE" -R "$REPO" --latest=false \
  --title "Emendas dos deputados estaduais (leitura da máquina de casa)" --notes \
  "A leitura trimestral das emendas dos deputados estaduais, feita na máquina de casa (.github/scripts/fora-do-github/emendas-estaduais-trimestral.sh) e conferida pelo workflow emendas-estaduais.yml: o resultado e os arquivos originais dos portais, sem CPF. Não é uma versão do código."
gh release upload "$RELEASE" "$TMP/coleta.tar.gz" --clobber -R "$REPO"
echo "coleta enviada ao release $RELEASE"
