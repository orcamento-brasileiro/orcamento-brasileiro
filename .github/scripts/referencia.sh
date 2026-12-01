#!/usr/bin/env bash
# O que fazer quando uma fonte falha na publicação. Usado por dados.sh (source); fica à parte para poder ser
# testado sozinho (pipeline/tests/test_referencia_sh.py).
#
# Algumas fontes recusam as conexões que vêm do GitHub na maioria das publicações (o site do Tesouro derruba
# 10 de cada 12). Cada uma tem uma cópia em pipeline/referencia/, feita à mão daqui do Brasil, mas ela só muda
# quando alguém roda o programa e commita. Sem mais nada, o site alternaria: dado novo quando a publicação
# consegue baixar, dado da cópia quando não consegue.
#
# Por isso, quando a fonte falha, vale a versão que está no ar, desde que ela seja pelo menos tão nova quanto a
# cópia. Para saber isso sem olhar dentro do arquivo, cada publicação grava ao lado dele uma marca (<arquivo>.ref)
# com a identificação da cópia de referência que existia naquela hora:
# - a marca no ar é igual à da cópia de agora: a cópia não mudou desde aquela publicação, então o que está no ar
#   ou foi baixado da fonte ou é a própria cópia. Vale o que está no ar.
# - a marca é outra, ou não existe: alguém atualizou a cópia depois (ou é a primeira vez). Vale a cópia.
#
# A versão "no ar" é lida do próprio site, e não do espelho: o espelho só reenvia arquivo que mudou de tamanho,
# e a marca tem sempre o mesmo tamanho.

SITE_NO_AR="${SITE_NO_AR:-https://orcamentobrasileiro.com.br}"

# marca_de <cópia>: a identificação da cópia de referência como está no commit (e não no disco: um programa que
# deu certo pode ter regravado a cópia durante a publicação).
marca_de() { git rev-parse --verify --quiet "HEAD:$1"; }

# no_ar <cópia> <destino>: põe em <destino> a versão que está no ar, se a marca dela for a da cópia de agora.
# O site responde 200 com a página inicial para endereço que não existe: por isso a marca tem de ter cara de
# marca e o arquivo .json tem de ser JSON.
no_ar() {
  local ref="$1" dest="$2" caminho="${2#site/public/}" marca atual tmp
  atual="$(marca_de "$ref")" || return 1
  marca="$(curl -fsSL --max-time 30 "$SITE_NO_AR/$caminho.ref" 2>/dev/null | tr -d '[:space:]')"
  [[ "$marca" =~ ^[0-9a-f]{40,64}$ ]] && [ "$marca" = "$atual" ] || return 1
  tmp="$(mktemp)"
  if curl -fsSL --max-time 180 "$SITE_NO_AR/$caminho" -o "$tmp" 2>/dev/null && [ -s "$tmp" ] &&
     { [[ "$dest" != *.json ]] || python3 -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' "$tmp" 2>/dev/null; }; then
    mkdir -p "$(dirname "$dest")" && mv "$tmp" "$dest"
  else
    rm -f "$tmp"; return 1
  fi
}

# com_referencia <cópia> <destino> <comando…>: roda o comando; se ele falhar, põe no site a última versão boa (a
# que está no ar ou a cópia em pipeline/referencia/, ver acima) em vez de deixar o site sem a parte, e sai com 3.
# Nos dois casos grava a marca ao lado do destino.
com_referencia() {
  local ref="$1" dest="$2" marca; shift 2
  marca="$(marca_de "$ref")" || marca=""
  if "$@"; then
    [ -n "$marca" ] && [ -f "$dest" ] && echo "$marca" >"$dest.ref"
    return 0
  fi
  [ -f "$ref" ] || return 1
  if no_ar "$ref" "$dest"; then
    echo "a fonte falhou: o site sai com a última versão publicada ($SITE_NO_AR/${dest#site/public/})"
  else
    mkdir -p "$(dirname "$dest")" && cp "$ref" "$dest"
    echo "a fonte falhou: o site sai com a cópia de referência ($ref)"
  fi
  [ -n "$marca" ] && echo "$marca" >"$dest.ref"
  return 3
}
