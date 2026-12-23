"""CPF nunca aparece em arquivo público: tirar o número dos textos e parar a geração se algum sobrar.

O nome de empresa do microempreendedor antigo termina com o CPF da pessoa ("FULANO DE TAL 12345678909"), e há quem
escreva o próprio CPF no texto de um contrato. Outros números também têm 11 dígitos (o registro de um CRAS, um processo)
e ficam: o que separa é a conta dos dois últimos dígitos, que só fecha num CPF (e, por acaso, em 1 de cada 100 dos outros).
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb

# Com ou sem pontos, traço, espaços e a palavra "CPF" antes. A vírgula antes dos dois últimos dígitos fica de fora: é dinheiro.
_CPF = re.compile(r"(?i)[\s,;:-]*(?:\bcpf(?![a-z])[\s.:ºo-]*(?:n[\s.ºo°]*)?)?(?<!\d)"
                  r"(\d{3})[.,\s]?(\d{3})[.,\s]?(\d{3})[\s./-]?\s?(\d{2})(?!\d)")
# O mesmo, sem olhar em volta, para o DuckDB separar os candidatos.
_CANDIDATO = r"[0-9]{3}[.,\s]?[0-9]{3}[.,\s]?[0-9]{3}[\s./-]?\s?[0-9]{2}"


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    return all((sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 == int(d[n]) for n in (9, 10))


def tem_cpf(s: str) -> bool:
    return any(cpf_valido("".join(m.groups())) for m in _CPF.finditer(s))


def texto_sem_cpf(s: str | None) -> str:
    """O texto sem CPF: sai o número de 11 dígitos escrito depois de "CPF" ou cujos dígitos verificadores conferem.
    Os outros (número de processo, de nota) ficam."""
    def troca(m: re.Match) -> str:
        return "" if "cpf" in m.group(0).lower() or cpf_valido("".join(m.groups())) else m.group(0)
    return _CPF.sub(troca, s or "").strip()


def _parar(n: int, onde: str) -> None:
    # Só a contagem: o registro da execução no GitHub é público.
    raise SystemExit(f"parei: {n} textos com CPF em {onde}. Nenhum arquivo público pode ter CPF; falta um texto_sem_cpf (cpf.py) na geração.")


def conferir_parquet(*arquivos: Path) -> None:
    """Para o programa se alguma coluna de texto tem um CPF válido."""
    con = duckdb.connect()
    for arq in arquivos:
        for coluna, tipo, *_ in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{arq}')").fetchall():
            if tipo != "VARCHAR":
                continue
            textos = con.execute(f"""SELECT DISTINCT "{coluna}" FROM read_parquet('{arq}') WHERE regexp_matches("{coluna}", ?)""", [_CANDIDATO]).fetchall()
            if n := sum(tem_cpf(t) for (t,) in textos):
                _parar(n, f"{Path(arq).name}, coluna {coluna}")


def conferir_json(dados, nome: str) -> None:
    """O mesmo para o que vai virar JSON: olha cada texto e cada chave (os números soltos são valores em reais)."""
    def textos(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield str(k)
                yield from textos(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                yield from textos(v)
        elif isinstance(x, str):
            yield x
    if n := sum(map(tem_cpf, textos(dados))):
        _parar(n, nome)
