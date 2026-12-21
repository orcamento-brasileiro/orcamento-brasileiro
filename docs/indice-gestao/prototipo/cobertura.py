"""Quantas prefeituras dariam folha inteira e compras para o índice de gestão (cobertura, não nota).

    uv run --project pipeline python docs/indice-gestao/prototipo/cobertura.py [--rais <AC2017.txt>]

Junta, por prefeitura (as que têm DCA de 2025 em saida/fiscal.csv):
- o robô da folha municipal leu o portal? (pipeline/referencia/folha-municipal/notas.csv) e o portal mostra o vínculo?
  (formatos.csv, só nos robôs revisados);
- o que a prefeitura declarou ao PNTP 2026 e o tribunal validou: lista dos servidores (6.1), remuneração (6.2),
  diárias (7.1), licitações (8.1), dispensas (8.4), contratos (9.1), preço unitário (10.2), item "Disponibilidade";
- quantos contratos publicou no PNCP em 2025 (data/publico/contratos-2025.parquet) e em 2026
  (pipeline/referencia/contratos.json).

Com --rais, conta os tipos de vínculo das prefeituras num arquivo da RAIS (o do Acre de 2017 é pequeno), para ver se
a RAIS separa os comissionados (não separa: cada prefeitura preenche de um jeito).

Grava saida/cobertura.csv (uma linha por prefeitura, sem nada de pessoa) e imprime as tabelas por faixa de porte.
"""

from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import duckdb
import openpyxl

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
SAIDA = AQUI / "saida"
FOLHA = RAIZ / "pipeline" / "referencia" / "folha-municipal"
PNTP = RAIZ / "data" / "raw" / "pntp" / "dados_2026" / "respostas"
CRITERIOS = {"6.1": "servidores", "6.2": "remuneracao", "7.1": "diarias", "8.1": "licitacoes",
             "8.4": "dispensas", "9.1": "contratos", "10.2": "preco_unitario"}
FAIXA = """case when pop < 5000 then '1 até 5 mil' when pop < 20000 then '2 5-20 mil'
  when pop < 100000 then '3 20-100 mil' when pop < 500000 then '4 100-500 mil' else '5 500 mil+' end"""


def pntp_prefeituras() -> list[tuple[str, str, bool]]:
    """(entidade_id, critério, publica?) do Executivo municipal, item Disponibilidade."""
    linhas = []
    for arq in sorted(glob.glob(str(PNTP / "*.xlsx"))):
        ws = openpyxl.load_workbook(arq, read_only=True).worksheets[0]
        it = ws.iter_rows(values_only=True)
        ix = {h: i for i, h in enumerate(next(it))}
        for r in it:
            if r[ix["poder"]] != "Executivo" or r[ix["esfera"]] != "Municipal":
                continue
            if r[ix["item_avaliacao"]] != "Disponibilidade":
                continue
            cid = (r[ix["criterio_texto"]] or "").split(" ")[0]
            if cid in CRITERIOS:
                linhas.append((str(r[ix["entidade_id"]]), CRITERIOS[cid], r[ix["resposta_final"]] is True))
    return linhas


def rais(arquivo: str, con: duckdb.DuckDBPyConnection) -> None:
    """Tipos de vínculo ativos em 31/12 nos órgãos do Executivo municipal (natureza jurídica 1031 e 1244)."""
    con.execute(f"""create table r as select "Município" mun, "Tipo Vínculo" tv
      from read_csv('{arquivo}', delim=';', header=true, encoding='latin-1', all_varchar=true, ignore_errors=true)
      where "Vínculo Ativo 31/12" = '1' and "Natureza Jurídica" in ('1031', '1244')""")
    por = con.execute("""select mun, count(*) n,
        avg((tv = '35')::int) nao_efetivo, avg((tv in ('10','15','20','25','60','65','70','75'))::int) clt
      from r group by 1""").fetchall()
    zero = sum(1 for _, _, ne, _ in por if ne < 0.005)
    clt = sum(1 for _, _, _, c in por if c > 0.85)
    print(f"\nRAIS ({Path(arquivo).name}): {len(por)} prefeituras; {zero} com menos de 0,5% de não efetivos "
          f"(o código dos comissionados); {clt} com mais de 85% declarados como CLT")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rais", help="arquivo .txt da RAIS de um estado (opcional)")
    a = ap.parse_args()
    con = duckdb.connect()
    con.execute(f"""create table f as select ibge::varchar ibge, pop
      from read_csv_auto('{SAIDA / "fiscal.csv"}') where ano = 2025""")
    con.execute(f"""create table n as select n.ibge, n.situacao, n.empresa, fm.vinculo
      from read_csv_auto('{FOLHA / "notas.csv"}', all_varchar=true) n
      left join read_csv_auto('{FOLHA / "formatos.csv"}', all_varchar=true) fm using (robo)
      where n.orgao = 'prefeitura'""")
    con.execute(f"""create table o as select entidade_pntp, ibge
      from read_csv_auto('{FOLHA / "orgaos.csv"}', all_varchar=true) where orgao = 'prefeitura'""")
    con.execute("create table p (entidade varchar, criterio varchar, publica boolean)")
    con.executemany("insert into p values (?, ?, ?)", pntp_prefeituras())
    cols = ", ".join(f"bool_or(publica) filter (where criterio = '{c}') {c}" for c in CRITERIOS.values())
    con.execute(f"create table w as select o.ibge, {cols} from p join o on o.entidade_pntp = p.entidade group by 1")
    con.execute(f"""create table c25 as select ente ibge, count(*) n25
      from '{RAIZ / "data" / "publico" / "contratos-2025.parquet"}' where esfera = 'Prefeitura' group by 1""")
    mun = json.loads((RAIZ / "pipeline" / "referencia" / "contratos.json").read_text())["mun"]
    con.execute("create table c26 (ibge varchar, n26 integer)")
    con.executemany("insert into c26 values (?, ?)", [(k, v["n"]) for k, v in mun.items()])
    con.execute(f"""create table cob as select f.ibge, f.pop, {FAIXA} faixa,
        coalesce(n.situacao = 'coletado', false) robo, n.empresa, n.vinculo,
        w.* exclude (ibge), coalesce(c25.n25, 0) n25, coalesce(c26.n26, 0) n26
      from f left join n using (ibge) left join w using (ibge)
      left join c25 using (ibge) left join c26 using (ibge)""")
    SAIDA.mkdir(exist_ok=True)
    con.execute(f"copy cob to '{SAIDA / 'cobertura.csv'}'")

    pct = lambda e: f"round(100 * avg(coalesce({e}, false)::int))"  # noqa: E731
    print("Folha, por faixa (% das prefeituras com DCA de 2025):")
    print("faixa | prefeituras | robô lê o portal | PNTP: lista de servidores | robô e lista | PNTP: diárias")
    for r in con.execute(f"""select faixa, count(*), {pct('robo')}, {pct('servidores')},
        {pct('robo and servidores')}, {pct('diarias')} from cob group by rollup(1) order by 1 nulls last""").fetchall():
        print(" | ".join(str(x) for x in r))
    print("\nVínculo no portal (robôs revisados), prefeituras com o robô lendo:")
    print(con.execute("""select coalesce(vinculo, 'não sabemos'), count(*) from cob where robo
      group by 1 order by 2 desc""").fetchall())
    print("Maiores empresas:", con.execute("""select empresa, count(*), any_value(vinculo) from cob where robo
      group by 1 order by 2 desc limit 6""").fetchall())
    print("\nCompras, por faixa (%):")
    print("faixa | PNCP 2025 >=1 | PNCP 2026 >=1 | PNCP 2026 >=20 | PNTP: licitações | só no portal | PNCP ou portal"
          " | PNTP: preço unitário")
    for r in con.execute(f"""select faixa, {pct('n25 > 0')}, {pct('n26 > 0')}, {pct('n26 >= 20')},
        {pct('licitacoes')}, {pct('licitacoes and n26 < 20')}, {pct('licitacoes or n26 >= 20')},
        {pct('preco_unitario')} from cob group by rollup(1) order by 1 nulls last""").fetchall():
        print(" | ".join(str(x) for x in r))
    print("\nMenor e maior cobertura do PNCP (>=20 contratos em 2026), por UF (código IBGE):")
    uf = con.execute(f"select substr(ibge, 1, 2), {pct('n26 >= 20')} p from cob group by 1 order by 2").fetchall()
    print(uf[:6], uf[-4:])
    if a.rais:
        rais(a.rais, con)


if __name__ == "__main__":
    main()
