#!/usr/bin/env bash
# Cópia do que está instalado na máquina de casa (usuário claude, ~/bin/ e /etc/systemd/system/).
# Folha municipal (salário de prefeito, vice e vereadores): a coleta mensal de todos os robôs. Roda aqui, e não no
# GitHub, porque os servidores do GitHub (EUA) perdem ~21% dos órgãos por bloqueio (teste de 07/12/2026: 585 de 649
# órgãos no Mac, 494 no Actions); daqui, a conexão é a da casa, no Brasil, sem proxy.
#
# Roda no dia 10 (timer folha-municipal-mensal.timer), um dia antes do workflow folha-municipal.yml do GitHub.
# Coleta com folha_municipal_mensal.py (todos os robôs, 3 meses, sem chave de resolvedor de captcha) e sobe o resultado
# para o release "dados-folha-municipal" (coleta.tar.gz): os arquivos de cada robô, a situação de cada órgão e o
# resumo. Só eleitos, com nome, cargo e valores, que são públicos; nenhum CPF. No dia 11, o workflow confere, publica no
# bucket e abre o pull request em rascunho.
#
# Usa uma cópia própria do repositório (~/orcamento-folha), para não mexer na do supersalarios-ce-al-pi.sh.
#
#   ENVIAR=0 ~/bin/folha-municipal-mensal.sh                      # roda sem subir nada (teste)
#   ENVIAR=0 ROBOS="betha elotech" ~/bin/folha-municipal-mensal.sh  # só estes robôs
#   ENVIAR=0 REF=meu-branch ROBOS=betha ~/bin/folha-municipal-mensal.sh  # o código de outro branch (teste)
set -euo pipefail

REPO=orcamento-brasileiro/orcamento-brasileiro
RELEASE=dados-folha-municipal
DIR="$HOME/orcamento-folha"
ENVIAR="${ENVIAR:-1}"
REF="${REF:-main}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export PATH="$HOME/.local/bin:$PATH"

[ -d "$DIR/.git" ] || git clone -q "https://github.com/$REPO.git" "$DIR"
cd "$DIR"
git fetch -q origin
git reset -q --hard "origin/$REF"   # esta cópia só lê: nada é commitado aqui
rm -rf data/folha-municipal       # o histórico vem do espelho, baixado de novo a cada mês

# Os robôs que abrem um navegador usam o Playwright, que não está nas dependências do pipeline.
uv run -q --project pipeline --with playwright python -m playwright install chromium >/dev/null

robos=()
for r in ${ROBOS:-}; do robos+=(--robo "$r"); done
uv run --project pipeline --with playwright --with requests \
  python .github/scripts/fora-do-github/folha_municipal_mensal.py "${robos[@]}"

tar -czf "$TMP/coleta.tar.gz" data/folha-municipal/coleta.json data/folha-municipal/politicos \
  pipeline/referencia/folha-municipal/estado pipeline/referencia/folha-municipal/pendentes.csv
echo "coleta.tar.gz: $(du -h "$TMP/coleta.tar.gz" | cut -f1)"
if [ "$ENVIAR" != 1 ] || [ "$REF" != main ]; then
  cp "$TMP/coleta.tar.gz" "$DIR/data/coleta.tar.gz"
  echo "teste (ENVIAR=0 ou outro branch): nada foi para o release (cópia em $DIR/data/coleta.tar.gz)"
  exit 0
fi
gh release view "$RELEASE" -R "$REPO" >/dev/null 2>&1 || gh release create "$RELEASE" -R "$REPO" --latest=false \
  --title "Folha municipal (coleta da máquina de casa)" --notes \
  "A coleta mensal da folha dos eleitos municipais, feita na máquina de casa (.github/scripts/fora-do-github/folha-municipal-mensal.sh) e lida pelo workflow folha-municipal.yml. Só eleitos, com nome, cargo e valores; nenhum CPF. Não é uma versão do código."
gh release upload "$RELEASE" "$TMP/coleta.tar.gz" --clobber -R "$REPO"
echo "coleta enviada ao release $RELEASE"
