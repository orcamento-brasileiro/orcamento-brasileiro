"""Quem teve emendas nas duas esferas: o deputado federal ou senador que antes foi deputado estadual, e o governador ou
deputado estadual que antes esteve no Congresso. A página de cada um em /politicos mostra as duas contas, sem somar.

    uv run duas-esferas                  # refaz a soma das emendas federais de quem hoje está no estado
    uv run duas-esferas --sem-baixar     # só copia pipeline/referencia/duas-esferas.json para o site

Os dois lados:
- FOI_ESTADUAL: as emendas ao orçamento do estado saem na soma por deputado de emendas_estaduais.py, na chave da página
  do Congresso ("camara-…", "senado-…").
- FOI_FEDERAL: as emendas ao orçamento do país (CGU, todos os anos do explorador, desde 2014) são somadas aqui.

A lista é feita à mão, porque o nome sozinho engana: o "Tenente Coronel Zucco" dos dados do Rio Grande do Sul é o
deputado federal Zucco, e o deputado estadual Delegado Zucco é outra pessoa. Cada par foi conferido em 24/12/2026 pelo
nome completo e pela data de nascimento, iguais no cadastro da Câmara e no do TSE (eleições de 2018 e 2022); os
senadores, só pelo nome completo (o Senado não traz a data nessa lista). Quem se elegeu no estado em 2022 e tem página
nos dois cargos já é ligado por politicos.ligar_mesma_pessoa. Conferir de novo quando mudar a legislatura.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil

import duckdb

from .cidades import RAIZ
from .politicos import EMENDAS_LOCAL, EMENDAS_URL, MAX_AREAS, MAX_LUGARES

SAIDA = RAIZ / "site" / "public" / "data" / "politicos" / "duas-esferas.json"
REFERENCIA = RAIZ / "pipeline" / "referencia" / "duas-esferas.json"

# A página de hoje, no Congresso → (estado, nome nos dados de emendas do estado).
FOI_ESTADUAL: dict[str, tuple[str, str]] = {
    "camara-220591": ("AC", "Meire Serafim"),
    "camara-220588": ("AC", "Roberto Duarte"),
    "camara-220712": ("AM", "Fausto Júnior"),
    "camara-233592": ("AP", "Paulo Lemos"),
    "camara-220690": ("BA", "Capitão Alden"),
    "camara-220692": ("BA", "Dal"),
    "camara-220691": ("BA", "Diego Coronel"),
    "camara-80815": ("BA", "Leo Prates"),
    "camara-220565": ("GO", "Delegada Adriana Accorsi"),
    "camara-220566": ("GO", "Leda Borges"),
    "camara-236284": ("MG", "Glaycon Franco"),
    "camara-220620": ("MG", "Rosangela Reis"),
    "senado-6337": ("MG", "Cleitinho Azevedo"),
    "camara-220574": ("PB", "Cabo Gilberto Silva"),
    "camara-115200": ("PB", "Raniery Paulino"),
    "camara-220688": ("PI", "Dr. Francisco Costa"),
    "camara-66385": ("PI", "Júlio Arcoverde"),
    "camara-220549": ("RS", "Any Ortiz"),
    "camara-220551": ("RS", "Franciane Bayer"),
    "camara-235776": ("RS", "Sérgio Turra"),
    "camara-220552": ("RS", "Tenente Coronel Zucco"),
    "camara-229432": ("SC", "Luiz Fernando Vampiro"),
    "camara-229069": ("SE", "Capitão Samuel"),
    "camara-165470": ("SE", "Rodrigo Valadares"),
    "camara-220635": ("SP", "Bruno Ganem"),
    "camara-222142": ("SP", "Coronel Telhada"),
    "camara-228941": ("SP", "Daniel José"),
    "camara-220642": ("SP", "Delegado Bruno Lima"),
    "camara-220641": ("SP", "Rodrigo Gambale"),
}

# A página de hoje, no estado → (autor nas emendas federais, o cargo que tinha no Congresso).
FOI_FEDERAL: dict[str, tuple[str, str]] = {
    "tse-30001606516": ("Roberto Goes", "deputado federal"),
    "tse-70001728079": ("Paula Belmonte", "deputada federal"),
    "tse-120001652312": ("Zeca do Pt", "deputado federal"),
    "tse-150001619574": ("Wilson Filho", "deputado federal"),
    "tse-170001618737": ("Kaio Manicoba", "deputado federal"),
    "tse-160001716007": ("Ney Leprevost", "deputado federal"),
    "tse-210001610611": ("Pepe Vargas", "deputado federal"),
    "tse-250001611809": ("Ana Perugini", "deputada federal"),
    "tse-250001611444": ("Bruna Furlan", "deputada federal"),
    # Governadores eleitos em 2022.
    "tse-10001612476": ("Gladson Cameli", "deputado federal e senador"),
    "tse-90001646326": ("Ronaldo Caiado", "deputado federal e senador"),
    "tse-200001608810": ("Fatima Bezerra", "deputada federal e senadora"),
    "tse-240001611127": ("Jorginho Mello", "deputado federal e senador"),
    "tse-260001612779": ("Fábio Mitidieri", "deputado federal"),
}


def emendas_federais(con: duckdb.DuckDBPyConnection, fonte: str) -> dict[str, dict]:
    """chave da página → as emendas individuais pagas de quando a pessoa estava no Congresso, somadas em todos os anos."""
    con.execute("CREATE OR REPLACE TEMP TABLE quem (chave VARCHAR, autor VARCHAR)")
    con.executemany("INSERT INTO quem VALUES (?, ?)", [(k, a) for k, (a, _) in FOI_FEDERAL.items()])
    # O lugar é a cidade de quem recebeu; sem o código do IBGE, o nome que a CGU traz (o próprio estado, por exemplo).
    con.execute("""CREATE OR REPLACE TEMP TABLE em AS
        SELECT q.chave, e.autor, e.ano, e.tipo, e.municipio, e.uf, nullif(e.ibge, '') AS ibge,
               coalesce(nullif(e.ibge, ''), e.municipio || e.uf) AS lugar, coalesce(nullif(e.area, ''), 'Sem área') AS area, e.valor
        FROM read_parquet(?) e JOIN quem q ON strip_accents(lower(e.autor)) = strip_accents(lower(q.autor))""", [fonte])
    saida: dict[str, dict] = {}
    # O autor sai como está nos dados ("Fabio Mitidieri", sem acento): o link da busca de emendas procura esse nome.
    for chave, autor, de, ate, v, pix, lugares in con.execute("""
            SELECT chave, mode(autor), min(ano), max(ano), sum(valor), sum(CASE WHEN tipo = 'Pix' THEN valor ELSE 0 END), count(DISTINCT lugar)
            FROM em GROUP BY chave ORDER BY chave""").fetchall():
        saida[chave] = {"autor": autor, "cargo": FOI_FEDERAL[chave][1], "anos": [de, ate], "total": round(v), "pix": round(pix),
                        "lugares": lugares, "onde": [], "area": []}
    for chave, mun, uf, ibge, v in con.execute("""
            SELECT chave, min(municipio), min(uf), ibge, sum(valor) AS v FROM em GROUP BY chave, lugar, ibge
            QUALIFY row_number() OVER (PARTITION BY chave ORDER BY v DESC, min(municipio), min(uf)) <= ?
            ORDER BY chave, v DESC, min(municipio)""", [MAX_LUGARES]).fetchall():
        saida[chave]["onde"].append([mun or "Sem lugar", uf or "", ibge, round(v)])
    for chave, area, v in con.execute("""
            SELECT chave, area, sum(valor) AS v FROM em GROUP BY chave, area
            QUALIFY row_number() OVER (PARTITION BY chave ORDER BY v DESC, area) <= ? ORDER BY chave, v DESC, area""",
                                      [MAX_AREAS]).fetchall():
        saida[chave]["area"].append([area, round(v)])
    return saida


def main() -> None:
    p = argparse.ArgumentParser(prog="duas-esferas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    args = p.parse_args()
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    if args.sem_baixar:
        shutil.copyfile(REFERENCIA, SAIDA)
        print(f"copiado {REFERENCIA.relative_to(RAIZ)}")
        return
    con = duckdb.connect()
    if EMENDAS_LOCAL.exists():
        fonte = str(EMENDAS_LOCAL)
    else:
        con.execute("INSTALL httpfs; LOAD httpfs")
        fonte = EMENDAS_URL
    federal = emendas_federais(con, fonte)
    faltam = sorted(a for k, (a, _) in FOI_FEDERAL.items() if k not in federal)
    if faltam:
        raise SystemExit(f"sem emendas no explorador: {', '.join(faltam)} (o nome do autor mudou?)")
    texto = json.dumps({"gerado": dt.date.today().isoformat(), "federal": federal,
                        "estadual": {k: list(v) for k, v in FOI_ESTADUAL.items()}}, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.write_text(texto, encoding="utf-8")
    print(f"duas esferas: {len(federal)} páginas do estado com emendas federais, {len(FOI_ESTADUAL)} do Congresso com emendas estaduais")


if __name__ == "__main__":
    main()
