"""Linha de comando do pipeline.

    uv run orcamento                 # 2014 até o ano corrente
    uv run orcamento --anos 2024 2025
    uv run orcamento --forcar        # baixa de novo mesmo se já existir
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

import duckdb

from .fontes import baixar_ipca, baixar_nomes_siop, baixar_orcamento_despesa, baixar_rp_siop
from .transformar import carregar, exportar_explorer, exportar_parquet, fatores_ipca

RAIZ = Path(__file__).resolve().parents[3]
PASTA_BRUTO = RAIZ / "data" / "raw" / "orcamento-despesa"
PASTA_IPCA = RAIZ / "data" / "raw" / "ipca"
PASTA_SIOP = RAIZ / "data" / "raw" / "siop"
PARQUET = RAIZ / "data" / "out" / "orcamento_despesa.parquet"
PASTA_EXPLORER = RAIZ / "site" / "public" / "data" / "explorer"

PRIMEIRO_ANO = 2014


def baixar_anos(anos: list[int], forcar: bool, hoje: date) -> dict[int, Path]:
    """O CSV de cada ano. O ano corrente muda todo dia, e o anterior ainda fecha nos primeiros meses: os dois são baixados de novo.

    Em janeiro, a CGU demora a publicar o arquivo do ano novo, e o endereço dele responde 403. Até lá, o site segue sem ele."""
    csvs = {}
    for ano in sorted(anos):
        de_novo = forcar or ano >= hoje.year - 1
        tem_copia = (PASTA_BRUTO / f"{ano}_OrcamentoDespesa.csv").exists()
        print(f"baixando {ano}{' (de novo)' if de_novo else ''}…", flush=True)
        try:
            csvs[ano] = baixar_orcamento_despesa(ano, PASTA_BRUTO, forcar=de_novo)
        except Exception as e:
            if ano == hoje.year and not tem_copia and isinstance(e, HTTPError) and e.code in (403, 404):
                print(f"  aviso: a CGU ainda não publicou o orçamento de {ano} ({e}); o site segue até {ano - 1}", flush=True)
            elif ano == hoje.year - 1 and tem_copia:
                print(f"  aviso: o orçamento de {ano} não baixou ({e}); usando a cópia baixada antes", flush=True)
                csvs[ano] = baixar_orcamento_despesa(ano, PASTA_BRUTO)
            else:
                raise
    return csvs


def main() -> None:
    hoje = date.today()
    p = argparse.ArgumentParser(prog="orcamento", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anos", type=int, nargs="+",
                   default=list(range(PRIMEIRO_ANO, hoje.year + 1)))
    p.add_argument("--forcar", action="store_true",
                   help="baixa de novo todos os anos (o corrente e o anterior são sempre baixados de novo)")
    args = p.parse_args()

    csvs = baixar_anos(args.anos, args.forcar, hoje)
    anos = sorted(csvs)   # só os que a CGU já publicou

    print("baixando nomes oficiais (SIOP)…", flush=True)
    nomes_siop = {}
    for ano in anos:
        try:
            nomes_siop[ano] = baixar_nomes_siop(ano, PASTA_SIOP, forcar=args.forcar or ano == hoje.year)
        except Exception as e:  # o site funciona com os nomes do Portal se o SIOP falhar
            print(f"  aviso: SIOP {ano} indisponível ({e}); usando nomes do Portal", flush=True)

    print("baixando o tipo de cada despesa (SIOP, resultado primário)…", flush=True)

    def rp_do_ano(ano: int):
        # O ano corrente muda todo dia; o anterior ainda fecha nos primeiros meses.
        forcar = args.forcar or ano >= hoje.year - 1
        try:
            return baixar_rp_siop(ano, PASTA_SIOP, forcar=forcar)
        except Exception as e:
            if forcar and (PASTA_SIOP / f"rp-{ano}.json").exists():
                print(f"  aviso: SIOP {ano} indisponível ({e}); usando a cópia baixada antes", flush=True)
                return baixar_rp_siop(ano, PASTA_SIOP)
            # Sem o SIOP o ano sai sem a divisão por tipo, como antes.
            print(f"  aviso: tipo de despesa do SIOP {ano} indisponível ({e}); o ano sai sem essa divisão", flush=True)
            return None

    with ThreadPoolExecutor(3) as fila:   # ~20 s por ano; três consultas de cada vez
        rp_siop = {a: d for a, d in zip(anos, fila.map(rp_do_ano, anos)) if d}

    print("baixando IPCA…", flush=True)
    ipca = fatores_ipca(baixar_ipca(PASTA_IPCA), anos)

    con = duckdb.connect()
    carregar(con, [csvs[a] for a in anos])
    exportar_parquet(con, PARQUET)
    resumo = exportar_explorer(con, PASTA_EXPLORER, ipca, nomes_siop, rp_siop)

    bi = 1e9
    print(f"\n{'ano':>4}  {'linhas':>7}  {'atualizado':>12}  {'empenhado':>12}  {'realizado':>12}  (R$ bi)  nomes SIOP  com tipo")
    for r in resumo:
        tipo = f"{r['com_tipo']:>8.1%}" if "com_tipo" in r else f"{'—':>8}"
        print(f"{r['ano']:>4}  {r['linhas']:>7}  {r['atualizado']/bi:>12.1f}  "
              f"{r['empenhado']/bi:>12.1f}  {r['realizado']/bi:>12.1f}  {r['nomes_oficiais']:>17.0%}  {tipo}")
    print(f"\nIPCA: reais de {ipca['base']} (até {ipca['ultimo_mes']}); "
          f"fator 2014 = {ipca['fatores'].get('2014', '—')}")
    print(f"parquet: {PARQUET.relative_to(RAIZ)}\nexplorer: {PASTA_EXPLORER.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
