"""Nome e natureza jurídica de cada CNPJ, pelo cadastro aberto da Receita Federal, para os estados cujo tribunal de
contas publica o credor só pelo número (RJ; RN e MA, se as APIs deles voltarem).

O cadastro vem em dez arquivos "Empresas" por mês (cerca de 1,3 GB no total), com a raiz do CNPJ (os 8 primeiros
dígitos), a razão social e a natureza jurídica. Os arquivos são baixados um por vez, lidos e apagados (o disco do Mac
anda cheio); só as raízes pedidas ficam guardadas, em data/raw/cnpj/cadastro-pagamentos.json, com o mês do cadastro.
Uma carga nova só baixa de novo se faltar alguma raiz.

A natureza jurídica diz o que o credor é:
- 1xxx: administração pública (o próprio município, fundos, autarquias, fundações, outros governos, a União);
- 2135 e 4xxx: o empresário individual e o MEI e as "pessoas físicas" com CNPJ: o nome é o de uma pessoa, e por isso
  não aparecem pelo nome (como nos contratos e na dívida ativa: divida_ativa.e_pessoa);
- o resto: empresas e entidades (associações, organizações sociais, cooperativas).
"""

from __future__ import annotations

import csv
import io
import json
import zipfile

from . import cidades as c
from .divida_ativa import URL_RECEITA, _baixar, e_pessoa, ultimo_mes_receita

__all__ = ["cadastro", "e_pessoa", "publica", "MUNICIPAIS"]

CACHE = c.RAIZ / "data" / "raw" / "cnpj" / "cadastro-pagamentos.json"
TMP = c.RAIZ / "data" / "raw" / "receita-federal" / "cnpj-tmp"
# Naturezas da administração pública municipal (tabela de naturezas da Receita): órgãos do Executivo e do Legislativo,
# autarquias, fundações, órgãos autônomos, o próprio município e os fundos.
MUNICIPAIS = {"1031", "1066", "1120", "1155", "1180", "1244", "1279", "1309", "1333"}


def publica(natureza: str) -> bool:
    """Administração pública (grupo 1 da tabela de naturezas)."""
    return natureza.startswith("1")


def cadastro(raizes: set[str]) -> dict[str, tuple[str, str]]:
    """{raiz: (razão social, natureza jurídica)} das raízes pedidas que existem no cadastro da Receita."""
    guardado = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {"mes": "", "raizes": {}, "ausentes": []}
    conhecidas = guardado["raizes"]
    faltam = {r for r in raizes if r not in conhecidas} - set(guardado.get("ausentes", []))
    if faltam:
        mes = ultimo_mes_receita()
        print(f"  cadastro de CNPJ da Receita ({mes}): procurando {len(faltam):,} raízes nos dez arquivos Empresas".replace(",", "."), flush=True)
        achadas = 0
        for i in range(10):
            arq = _baixar(f"{URL_RECEITA}{mes}/Empresas{i}.zip", TMP / f"Empresas{i}.zip", receita=True)
            try:
                with zipfile.ZipFile(arq) as z:
                    for membro in z.namelist():
                        for r in csv.reader(io.TextIOWrapper(z.open(membro), encoding="latin-1", newline=""), delimiter=";"):
                            if len(r) >= 3 and r[0] in faltam:
                                conhecidas[r[0]] = [" ".join(r[1].split()), r[2]]
                                achadas += 1
            finally:
                arq.unlink(missing_ok=True)
            print(f"    Empresas{i}: {achadas:,} achadas".replace(",", "."), flush=True)
        guardado = {"mes": mes, "raizes": conhecidas,
                    "ausentes": sorted(set(guardado.get("ausentes", [])) | {r for r in faltam if r not in conhecidas})}
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(guardado, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {r: tuple(conhecidas[r]) for r in raizes if r in conhecidas}
