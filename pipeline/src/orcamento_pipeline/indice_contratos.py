"""Índice da busca de contratos (/contratos): o que o navegador baixa para achar uma palavra no Brasil inteiro.

    uv run indice-contratos --ano 2026                      # lê data/publico/contratos-2026.parquet
    uv run indice-contratos --arquivo x.parquet --saida y   # outro arquivo e outra pasta, para testar
    uv run indice-contratos --ano 2026 --ligar              # e escreve o endereço no resumo que o site lê

Sem ele, procurar uma palavra é baixar os textos de todos os contratos (64 MB em 30/12/2026). Com ele, são uns 7 MB,
que o navegador guarda, e mais o pedaço das palavras procuradas. Quem lê é site/public/explorador/indice-contratos.js.

O resultado é o mesmo de procurar o trecho dentro de cada texto. Cada texto (o objeto e o fornecedor, sem acento e em
minúsculas) é cortado nos espaços, em unidades. As palavras muito comuns (COLA) ficam presas à seguinte: "coleta de
lixo" são as unidades "coleta" e "de lixo". Assim ninguém precisa ler os 4,9 milhões de lugares em que há um "de".

Os contratos são numerados do maior valor para o menor, porque a página mostra primeiro os maiores. A pasta
contratos-{ano}-busca-{versão}/ tem:

- indice.bin: JSON com os lugares, os tipos, a COLA e o tamanho de cada bloco de textos.bin;
- contratos.bin: o valor em centavos (float64) de cada contrato e, depois, o número do lugar (uint16);
- tipos.bin (uint8) e fornecedores.bin (uint32): o tipo e o número do fornecedor de cada contrato;
- palavras.bin: as unidades, uma por linha; contagens.bin (uint32): quantas vezes cada uma aparece;
- ocorrencias.bin (uint32, sem compressão): onde cada unidade aparece, na ordem de palavras.bin, contrato × 512 + posição;
- textos.bin: blocos de 128 contratos em JSON, com o que falta para mostrar cada um.

Todos menos ocorrencias.bin são gzip (o textos.bin, bloco a bloco). A versão está no nome porque a página e o índice têm
de combinar, e a Cloudflare guarda cada arquivo por 30 dias. O índice sai do Parquet já limpo (explorador_contratos.py) e
repete os textos dele: se um texto for limpo de novo, refaça o índice e apague a pasta antiga do bucket.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np

from . import cidades as c
from . import contatos
from .cpf import conferir_parquet

PUBLICO = c.RAIZ / "data" / "publico"
RESUMOS = (c.RAIZ / "site" / "public" / "data" / "contratos" / "resumo.json", c.RAIZ / "pipeline" / "referencia" / "contratos-resumo.json")
ENDERECO = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador"
COLA = "de e para - do a da com em no o as nº na dos das ao os nas nos por pela pelo ou aos que".split()
POSICOES = 512   # contrato × 512 + posição cabe em 32 bits até 8,3 milhões de contratos
RARA = 8         # a unidade que aparece até 8 vezes fica no fim do arquivo
BLOCO = 128
JUNTO, CAMPO = "\x01", "\x02"   # o espaço de dentro de uma unidade, e a separação entre o objeto e o fornecedor


def _unidades(coluna: str) -> str:
    """O SQL que corta um texto em unidades. São duas passadas porque, numa só, "de a" gasta o espaço que o "a" precisava."""
    comum = r"(^|[ \x01])(" + "|".join(map(re.escape, COLA)) + ") "
    uma = lambda s: f"regexp_replace({s}, '{comum}', '\\1\\2{JUNTO}', 'g')"
    return f"string_split({uma(uma(f'strip_accents(lower({coluna}))'))}, ' ')"


def gerar(parquet: Path, ano: int, saida: Path = PUBLICO) -> Path:
    """Grava a pasta do índice de um Parquet de explorador_contratos.py e devolve o caminho dela."""
    for conferir in (conferir_parquet, contatos.conferir_parquet):
        conferir(parquet)
    saida.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saida, prefix=".indice-") as d:
        pasta = Path(d) / "pronto"
        pasta.mkdir()
        con = duckdb.connect(str(Path(d) / "t.duckdb"))
        con.execute("SET memory_limit = '4GB'")
        gravar = lambda nome, dados: (pasta / f"{nome}.bin").write_bytes(gzip.compress(dados, 9, mtime=0))

        con.execute(f"""CREATE TABLE t AS SELECT (row_number() OVER (ORDER BY valor DESC, file_row_number) - 1)::INTEGER AS linha,
            CASE WHEN esfera = 'Governo federal' THEN '' ELSE uf END AS uf_lugar, * FROM read_parquet('{parquet}', file_row_number = true)""")
        if con.execute(f"SELECT count(*) FROM t WHERE regexp_matches(objeto || fornecedor, '[{JUNTO}{CAMPO}]')").fetchone()[0]:
            raise SystemExit("parei: há textos com os caracteres que separam as unidades")
        con.execute("""CREATE TABLE lugares AS SELECT *, (row_number() OVER (ORDER BY uf_lugar, ente, quem) - 1)::INTEGER AS lugar
            FROM (SELECT DISTINCT uf_lugar, ente, quem, esfera FROM t)""")
        lugares = con.execute("SELECT ente, quem, uf_lugar, esfera FROM lugares ORDER BY lugar").fetchall()
        tipos = [x for x, in con.execute("SELECT DISTINCT tipo FROM t ORDER BY 1").fetchall()]
        # O fornecedor é numerado pela ordem em que aparece: números vizinhos comprimem melhor.
        con.execute("CREATE TABLE fornecedores AS SELECT fornecedor, (row_number() OVER (ORDER BY min(linha)) - 1)::INTEGER AS f FROM t GROUP BY 1")
        colunas = con.execute("""SELECT round(valor * 100)::DOUBLE AS centavos, lugar, f, list_position(?, tipo) - 1 AS tipo
            FROM t JOIN lugares USING (uf_lugar, ente, quem, esfera) JOIN fornecedores USING (fornecedor) ORDER BY linha""", [tipos]).fetchnumpy()
        n = len(colunas["centavos"])
        assert n * POSICOES < 2**32 and len(lugares) < 2**16 and len(tipos) < 2**8
        gravar("contratos", colunas["centavos"].astype("<f8").tobytes() + colunas["lugar"].astype("<u2").tobytes())
        gravar("tipos", colunas["tipo"].astype("u1").tobytes())
        gravar("fornecedores", colunas["f"].astype("<u4").tobytes())

        con.execute(f"""CREATE TABLE o AS SELECT linha, unnest(u) AS u, unnest(range(len(u)))::INTEGER AS posicao
            FROM (SELECT linha, {_unidades('objeto')} || ['{CAMPO}'] || {_unidades('fornecedor')} AS u FROM t)""")
        assert con.execute("SELECT max(posicao) FROM o").fetchone()[0] < POSICOES
        # Na ordem da última palavra, "merenda", "(merenda" e "da merenda" ficam juntas: um pedido traz as três. As raras
        # ("alimentacao/merenda") ficam numa área só delas, de 6 MB: no meio das outras, juntar os pedidos lia até 80 MB à toa.
        con.execute(rf"""CREATE TABLE p AS SELECT u, count(*)::INTEGER AS n,
              row_number() OVER (ORDER BY count(*) <= {RARA}, regexp_replace(regexp_extract(u, '[^{JUNTO}]*$'), '^[^a-z0-9]+', ''), u)::INTEGER AS i
            FROM o WHERE u <> '{CAMPO}' GROUP BY u""")
        palavras = con.execute("SELECT u, n FROM p ORDER BY i").fetchnumpy()
        gravar("palavras", "\n".join(palavras["u"]).replace(JUNTO, " ").encode())
        gravar("contagens", palavras["n"].astype("<u4").tobytes())
        onde = con.execute(f"SELECT (linha * {POSICOES}::UINTEGER + posicao)::UINTEGER AS x FROM o JOIN p USING (u) ORDER BY i, x").fetchnumpy()["x"]
        onde.astype("<u4").tofile(pasta / "ocorrencias.bin")

        tamanhos = []
        textos = con.execute("SELECT id, uf, objeto, fornecedor, pessoa, cnpj, strftime(data, '%Y-%m-%d'), teto::INTEGER FROM t ORDER BY linha")
        comprimir = lambda linhas: gzip.compress(json.dumps(linhas, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0)
        with (pasta / "textos.bin").open("wb") as arq, ThreadPoolExecutor() as filas:
            while linhas := textos.fetchmany(BLOCO * 256):
                for bloco in filas.map(comprimir, [linhas[i:i + BLOCO] for i in range(0, len(linhas), BLOCO)]):
                    tamanhos.append(arq.write(bloco))
        gravar("indice", json.dumps({"n": n, "lugares": lugares, "tipos": tipos, "cola": COLA, "posicoes": POSICOES, "bloco": BLOCO,
                                     "blocos": tamanhos}, ensure_ascii=False, separators=(",", ":")).encode())
        con.close()

        soma = hashlib.sha256()
        for arq in sorted(pasta.iterdir()):
            soma.update(arq.read_bytes())
        destino = saida / f"contratos-{ano}-busca-{soma.hexdigest()[:8]}"
        shutil.rmtree(destino, ignore_errors=True)   # a mesma versão: os mesmos arquivos
        shutil.move(pasta, destino)
    print(f"índice da busca: {n} contratos, {len(palavras['n'])} unidades, {len(onde)} ocorrências em {destino}")
    print("  " + "; ".join(f"{a.name} {a.stat().st_size / 1e6:.2f} MB" for a in sorted(destino.iterdir())))
    return destino


def endereco(pasta: Path) -> str:
    return f"{ENDERECO}/{pasta.name}/"


def ligar(pasta: Path, ano: int) -> None:
    """Escreve o endereço do índice no resumo que o site lê. O resumo só pode ir ao ar depois de a pasta estar no bucket."""
    for arq in RESUMOS:
        if not arq.exists():
            continue
        resumo = json.loads(arq.read_text(encoding="utf-8"))
        if resumo["ano"] != ano:
            raise SystemExit(f"{arq.name} é de {resumo['ano']}, não de {ano}")
        arq.write_text(json.dumps(resumo | {"busca": endereco(pasta)}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(prog="indice-contratos", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ano", type=int, default=dt.date.today().year - 1)
    p.add_argument("--arquivo", type=Path, help="o Parquet dos contratos (padrão: data/publico/contratos-{ano}.parquet)")
    p.add_argument("--saida", type=Path, default=PUBLICO)
    p.add_argument("--ligar", action="store_true", help="escreve o endereço no resumo; o site passa a usar o índice")
    args = p.parse_args()
    pasta = gerar(args.arquivo or PUBLICO / f"contratos-{args.ano}.parquet", args.ano, args.saida)
    if args.ligar:
        ligar(pasta, args.ano)


if __name__ == "__main__":
    main()
