"""Procura CPF (11 dígitos seguidos, com ou sem pontos, traço e espaços) nos arquivos que vão sair daqui.

    python sem-cpf.py <pasta ou arquivo> …

Lê todo Parquet (cada coluna de texto) e todo JSON (cada texto) nas pastas dadas. As colunas e chaves que são
números de outra coisa ficam de fora: CNPJ, conta, emenda, código do IBGE e do SIAFI. Sai com 1 e mostra os
casos (o CPF trocado por [CPF]) se achar algum; com 0 se não achar nada. Usado pelo
painel-tcu-emendas.yml antes de enviar ao bucket.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb

CPF = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[\s.-]?\s?\d{2}(?!\d)")
FORA = re.compile(r"(?i)^(cnpj|cnpj_favorecido|conta|emenda|ibge|siafi)$")
# Nos JSON do site, as chaves e os campos de código: o CNPJ (14 dígitos) e o código da emenda (o número do mapa).
CODIGO = re.compile(r"^\d{14}$|^\d{8}$|^\d{12}$|^\d{7}$")


def esconder(s: str) -> str:
    """Nenhum dígito do CPF no aviso: o log do Actions é público, e o CPF mascarado (dígitos 4 a 9) já está nos dados."""
    return CPF.sub("[CPF]", s)


def no_parquet(arq: Path, con) -> list[str]:
    achados = []
    cols = con.execute(f"DESCRIBE SELECT * FROM '{arq}'").fetchall()
    for nome, tipo, *_ in cols:
        if tipo != "VARCHAR" or FORA.match(nome):
            continue
        for (v,) in con.execute(
            f"""SELECT DISTINCT "{nome}" FROM '{arq}'
                WHERE regexp_matches("{nome}", '(^|[^0-9])[0-9]{{3}}[. ]?[0-9]{{3}}[. ]?[0-9]{{3}}[ .-]? ?[0-9]{{2}}([^0-9]|$)')
                LIMIT 5"""
        ).fetchall():
            achados.append(f"{arq}: {nome} = {esconder(v)}")
    return achados


def no_json(arq: Path) -> list[str]:
    achados = []

    def ver(x, chave=""):
        if isinstance(x, dict):
            for k, v in x.items():
                if not CODIGO.match(k) and CPF.search(k):
                    achados.append(f"{arq}: chave {esconder(k)}")
                ver(v, k)
        elif isinstance(x, list):
            for v in x:
                ver(v, chave)
        elif isinstance(x, str) and not CODIGO.match(x) and not FORA.match(chave) and CPF.search(x):
            achados.append(f"{arq}: {esconder(x)}")

    ver(json.loads(arq.read_text(encoding="utf-8")))
    return achados


def main() -> None:
    con = duckdb.connect()
    achados: list[str] = []
    n_parquet = n_json = 0
    for alvo in map(Path, sys.argv[1:]):
        arquivos = [alvo] if alvo.is_file() else sorted(alvo.rglob("*"))
        for arq in arquivos:
            if arq.suffix == ".parquet":
                n_parquet += 1
                achados += no_parquet(arq, con)
            elif arq.suffix == ".json":
                n_json += 1
                achados += no_json(arq)
    print(f"{n_parquet} Parquet e {n_json} JSON conferidos: {len(achados)} textos com 11 dígitos seguidos (até 5 por coluna).")
    for a in achados[:50]:
        print("  " + a)
    sys.exit(1 if achados else 0)


if __name__ == "__main__":
    main()
