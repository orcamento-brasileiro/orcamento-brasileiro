"""Procura CPF (11 dígitos seguidos, com ou sem pontos, traço e espaços) nos arquivos que vão sair daqui.

    python sem-cpf.py [--digito] <pasta ou arquivo> …

Lê todo Parquet (cada coluna de texto) e todo JSON (cada texto) nas pastas dadas. As colunas e chaves que são
números de outra coisa ficam de fora: CNPJ, conta, emenda, código do IBGE e do SIAFI. Sai com 1 e mostra os
casos (o CPF trocado por [CPF]) se achar algum; com 0 se não achar nada. Usado pelo
painel-tcu-emendas.yml antes de enviar ao bucket.

No campo do CNPJ, o TCU manda às vezes 000 + o CPF de quem recebeu ("Não consta dos extratos"). Por isso o CNPJ
também é conferido: um número de 14 dígitos cujos verificadores não conferem, ou um "Não consta" com número,
conta como achado (só a contagem aparece, sem o número).

Com --digito, só conta nas colunas de texto o número cujos dígitos verificadores conferem como CPF: os outros 11
dígitos seguidos não podem ser CPF. É o caso da folha das prefeituras (`folha-municipal publicar-servidores`), em que a
lotação traz o código da despesa ("33903600000 - ESTAGIARIOS", Anchieta-ES) e o cargo, o número do processo SEI.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb

CPF = re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[\s.\-\u2010-\u2015]{0,3}\d{2}(?!\d)")   # "123.456.789 - 00" também
FORA = re.compile(r"(?i)^(cnpj|cnpj_favorecido|conta|emenda|ibge|siafi)$")
# Nos JSON do site, as chaves e os campos de código: o CNPJ (14 dígitos) e o código da emenda (o número do mapa).
CODIGO = re.compile(r"^\d{14}$|^\d{8}$|^\d{12}$|^\d{7}$")


def cnpj_valido(c: str) -> bool:
    if len(c) != 14 or not c.isdigit() or len(set(c)) == 1:
        return False
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        r = sum(int(d) * p for d, p in zip(c[:n], pesos, strict=True)) % 11
        if int(c[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


DIGITO = False   # --digito


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        if (sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def tem_cpf_valido(s: str) -> bool:
    return any(cpf_valido(re.sub(r"\D", "", m.group(0))) for m in CPF.finditer(s))


def esconder(s: str) -> str:
    """Nenhum dígito do CPF no aviso: o log do Actions é público, e o CPF mascarado (dígitos 4 a 9) já está nos dados."""
    return CPF.sub("[CPF]", s)


def no_parquet(arq: Path, con) -> list[str]:
    achados = []
    cols = con.execute(f"DESCRIBE SELECT * FROM '{arq}'").fetchall()
    nomes = {n for n, *_ in cols}
    for nome, tipo, *_ in cols:
        if tipo == "VARCHAR" and nome in ("cnpj", "cnpj_favorecido"):
            ruins = sum(1 for (v,) in con.execute(f"""SELECT DISTINCT "{nome}" FROM '{arq}' WHERE "{nome}" <> ''""").fetchall()
                        if not cnpj_valido(v))
            if ruins:
                achados.append(f"{arq}: {nome} com {ruins} números que não são CNPJ")
            if nome == "cnpj" and "nome" in nomes:
                [(n,)] = con.execute(f"""SELECT count(*) FROM '{arq}' WHERE cnpj <> '' AND nome ILIKE 'n_o consta%'""").fetchall()
                if n:
                    achados.append(f"{arq}: {n} linhas \"Não consta\" com número no CNPJ")
        if tipo != "VARCHAR" or FORA.match(nome):
            continue
        valores = [v for (v,) in con.execute(
            f"""SELECT DISTINCT "{nome}" FROM '{arq}'
                WHERE regexp_matches("{nome}", '(^|[^0-9])[0-9]{{3}}[. ]?[0-9]{{3}}[. ]?[0-9]{{3}}[ .\u2010-\u2015-]{{0,3}}[0-9]{{2}}([^0-9]|$)')
                {"" if DIGITO else "LIMIT 5"}"""
        ).fetchall()]
        if DIGITO:
            valores = [v for v in valores if tem_cpf_valido(v)][:5]
        for v in valores:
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
            # As linhas de fornecedor: [nome, CNPJ, …]. Um "Não consta" não pode levar número.
            if len(x) > 1 and isinstance(x[0], str) and x[0].lower().startswith("não consta") and x[1]:
                achados.append(f"{arq}: \"Não consta\" com número")
            for v in x:
                ver(v, chave)
        elif isinstance(x, str) and len(x) == 14 and x.isdigit() and x.startswith("0") and not cnpj_valido(x):
            achados.append(f"{arq}: um número de 14 dígitos que não é CNPJ")
        elif isinstance(x, str) and not CODIGO.match(x) and not FORA.match(chave) and CPF.search(x):
            achados.append(f"{arq}: {esconder(x)}")

    ver(json.loads(arq.read_text(encoding="utf-8")))
    return achados


def main() -> None:
    global DIGITO
    args = sys.argv[1:]
    DIGITO = "--digito" in args
    con = duckdb.connect()
    achados: list[str] = []
    n_parquet = n_json = 0
    for alvo in (Path(a) for a in args if a != "--digito"):
        arquivos = [alvo] if alvo.is_file() else sorted(alvo.rglob("*"))
        for arq in arquivos:
            if arq.suffix == ".parquet":
                n_parquet += 1
                achados += no_parquet(arq, con)
            elif arq.suffix == ".json":
                n_json += 1
                achados += no_json(arq)
    o_que = "textos com um CPF de dígito válido" if DIGITO else "textos com 11 dígitos seguidos"
    print(f"{n_parquet} Parquet e {n_json} JSON conferidos: {len(achados)} {o_que} (até 5 por coluna).")
    for a in achados[:50]:
        print("  " + a)
    sys.exit(1 if achados else 0)


if __name__ == "__main__":
    main()
