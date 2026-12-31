"""Quem a prefeitura pagou com o dinheiro das emendas: os resumos do site, a partir do painel do TCU.

    uv run emendas-fornecedores               # a partir dos Parquets de `painel-tcu-emendas --juntar`
    uv run emendas-fornecedores --sem-baixar  # só copia a referência para o site (publicação automática)

Lê data/publico/emendas-fornecedores/<UF>.parquet (emenda × conta × CNPJ; ver painel_tcu_emendas.py) e grava:

- pipeline/referencia/emendas-fornecedores.json, copiado para site/public/data/indicadores/: por cidade, o que
  saiu das contas das emendas (para empresas, para outras contas da própria prefeitura, para o resto), o que
  as empresas venderam (por tipo de atividade) e quem mais recebeu. É a seção "A prefeitura pagou a quem com
  esse dinheiro?" da página da cidade.
- data/publico/emendas-fornecedores-fichas/<carga>/<8 primeiros dígitos da emenda>.json: por emenda, o que foi
  comprado e, cidade por cidade, quanto entrou, quanto saiu e para quem. O site lê pela ficha da emenda
  (/emendas/buscar?emenda=…); vai para o bucket em explorador/emendas-fornecedores/fichas/<carga>/, uma pasta
  por carga (o nome muda a cada semana, então o cache da Cloudflare nunca serve a versão velha).
- …/fichas/<carga>/mun/<ibge>.json: por cidade, cada emenda e quem a prefeitura pagou com ela (os maiores).
  O mapa das emendas (/emendas/mapa) lê ao abrir a cidade.
- …/fichas/<carga>/cid/<ibge>.json: por cidade, todos os que a prefeitura pagou com dinheiro de emenda (a lista
  inteira, além dos maiores que vão na referência), cada um com as emendas que mais pagaram a ele. A página da
  cidade lê ao pedir "Ver a lista inteira"; o mapa, ao trocar para "Quem recebeu".

Dois valores, sempre separados:
- exato: a conta só recebeu dinheiro de emenda (ao menos 98% do que entrou), então o que ela pagou é dinheiro
  de emenda. Para uma emenda só, a conta é só dela.
- estimado: a conta misturava emenda com outros repasses; contamos a parte da emenda em cada pagamento
  (se R$ 10 de cada R$ 100 que entraram eram da emenda, R$ 10 de cada R$ 100 que saíram).

`pago_conta` se repete em cada emenda da mesma conta: só é somado sobre (conta, CNPJ) distintos.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from collections import defaultdict

import duckdb

from . import cidades as c
from .painel_tcu_emendas import PASTA as BRUTOS
from .painel_tcu_emendas import PUBLICO

REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "emendas-fornecedores.json"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "emendas-fornecedores.json"
FICHAS = c.RAIZ / "data" / "publico" / "emendas-fornecedores-fichas"
URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-fornecedores/fichas"
EXATO = 0.98      # a partir daqui, a conta é só de emenda (o resto é rendimento e arredondamento)
TOP_CIDADE = 8    # quem mais recebeu, na página da cidade
TOP_EMENDA = 10   # por cidade, na ficha da emenda
TOP_MAPA = 5      # por emenda, no painel da cidade do mapa
TOP_RECEBEU = 5   # por quem recebeu, as emendas que pagaram a ele (a chave "Quem recebeu" do mapa)

# O que a empresa vende, pela atividade principal no cadastro (CNAE). A primeira que casa vale; a ordem importa
# ("comércio de peças para veículos" é veículo, não comércio em geral).
TIPOS = [
    ("saude", "Saúde: remédios, material e gestão",
     r"medicament|farmac|hospitalar|m[ée]dic|odontol|laborat|sa[úu]de|ortop|[óo]ptic|enfermag|cl[íi]nic"),
    ("combustivel", "Combustível e gás", r"combust[íi]v|g[áa]s liq|lubrificant"),
    ("veiculos", "Carros, máquinas e peças", r"ve[íi]cul|autom[óo]v|caminh|[ôo]nibus|motocic|pneu|m[áa]quinas|tratores"),
    ("obras", "Obras e material de construção",
     r"constru|obras?\b|engenharia|terraplenagem|paviment|urbaniza|ferragens|ferramentas|cimento|asfalt|edif[íi]ci|"
     r"instala[çc][ãa]o|el[ée]tric|hidr[áa]ulic|madeira|esquadria|pedra|areia|tintas"),
    ("comida", "Comida e mercado",
     r"aliment|refei[çc]|supermerc|hipermerc|mercearia|hortifrut|padaria|latic[íi]n|carnes|a[çc]ougue|restaurante|"
     r"bebidas|cereais|frutas|merenda"),
    ("eventos", "Shows, eventos e publicidade",
     r"espet[áa]c|artes c[êe]nic|m[úu]sic|eventos|publicid|propaganda|sonoriza|festas|r[áa]dio|televis|filmes|"
     r"ilumina[çc][ãa]o c[êe]nica"),
    ("limpeza", "Limpeza e lixo", r"limpeza|res[íi]duos|conserva[çc][ãa]o|lixo|coleta|higiene"),
    ("transporte", "Transporte e aluguel de carros", r"transporte|fretamento|loca[çc][ãa]o de autom|t[áa]xi"),
    ("escritorio", "Escritório, informática e gráfica",
     r"inform[áa]tica|papelaria|escrit[óo]rio|software|impress[ãa]o|gr[áa]fic|livros|did[áa]tic|computador"),
]
OUTRAS = ("outras", "Outras compras")
ROTULOS = {k: r for k, r, _ in TIPOS} | {OUTRAS[0]: OUTRAS[1]}


def tipo_de(atividade: str | None) -> str:
    a = (atividade or "").lower()
    for chave, _, padrao in TIPOS:
        if re.search(padrao, a):
            return chave
    return OUTRAS[0]


def carga() -> dict:
    """A carga do TCU dos dados baixados: o versao.json mais novo de data/painel-tcu-emendas/<formas>/."""
    versoes = [json.loads(v.read_text(encoding="utf-8")) for v in sorted(BRUTOS.glob("*/versao.json"))]
    if not versoes:
        raise SystemExit("sem versao.json em data/painel-tcu-emendas/: rode painel-tcu-emendas de novo")
    return max(versoes, key=lambda v: v.get("carga") or "")


def conectar() -> duckdb.DuckDBPyConnection:
    if not any(PUBLICO.glob("*.parquet")):
        raise SystemExit("sem data/publico/emendas-fornecedores/: rode `painel-tcu-emendas --juntar` antes")
    con = duckdb.connect()
    con.execute(f"CREATE VIEW f AS SELECT * FROM read_parquet('{PUBLICO}/*.parquet') WHERE ibge <> ''")
    ativ = con.execute("SELECT DISTINCT atividade FROM f").fetchall()
    con.execute("CREATE TABLE tipos (atividade VARCHAR, tipo VARCHAR)")
    con.executemany("INSERT INTO tipos VALUES (?, ?)", [(a, tipo_de(a)) for (a,) in ativ])
    # grupo: e = empresa, p = outra conta da própria prefeitura (o painel não segue dali), o = o resto
    # (entidades sem fins lucrativos, consórcios, estado, União).
    con.execute(f"""
        -- Em centavos (DECIMAL): somas exatas, iguais em toda execução (com DOUBLE, a ordem da soma mexe no último real).
        CREATE VIEW b AS SELECT f.* REPLACE (f.pago_emenda::DECIMAL(18, 2) AS pago_emenda, f.pago_conta::DECIMAL(18, 2) AS pago_conta),
               coalesce(t.tipo, 'outras') AS tipo,
               CASE f.esfera WHEN 'Empresarial' THEN 'e' WHEN 'Municipal' THEN 'p' ELSE 'o' END AS grupo,
               f.parte_emendas_conta >= {EXATO} AS exato_cidade, f.parte_emenda >= {EXATO} AS exato_emenda
        FROM f LEFT JOIN tipos t USING (atividade)
    """)
    return con


def r0(x) -> int:
    return int(round(x or 0))


def por_cidade(con) -> dict:
    cid: dict[str, dict] = {}
    for ibge, t, e, p, o, x, ne, a0, a1 in con.execute("""
        SELECT ibge, sum(pago_emenda), sum(pago_emenda) FILTER (grupo = 'e'), sum(pago_emenda) FILTER (grupo = 'p'),
               sum(pago_emenda) FILTER (grupo = 'o'), sum(pago_emenda) FILTER (exato_cidade),
               count(DISTINCT cnpj) FILTER (grupo = 'e'), min(primeiro_ano), max(ultimo_ano)
        FROM b GROUP BY ibge ORDER BY ibge
    """).fetchall():
        if not t or t < 1:
            continue
        cid[ibge] = {"t": r0(t), "e": r0(e), "p": r0(p), "o": r0(o), "x": r0(x), "ne": ne, "anos": [a0, a1], "tipos": [], "top": []}
    for ibge, tipo, v in con.execute(
        "SELECT ibge, tipo, sum(pago_emenda) v FROM b WHERE grupo = 'e' GROUP BY ALL ORDER BY ibge, v DESC, tipo"
    ).fetchall():
        if ibge in cid and v >= 1:
            cid[ibge]["tipos"].append([tipo, r0(v)])
    # Quem mais recebeu, fora a própria prefeitura: o valor da emenda e tudo o que as contas pagaram a ele
    # (pago_conta uma vez por conta).
    for ibge, cnpj, nome, cpf, pessoa, atividade, grupo, v, pc, exato, a0, a1 in con.execute(f"""
        WITH porconta AS (
            SELECT ibge, cnpj, conta, any_value(pago_conta) AS pago_conta FROM b WHERE grupo <> 'p' GROUP BY ALL),
        pc AS (SELECT ibge, cnpj, sum(pago_conta) AS pago_conta FROM porconta GROUP BY ALL),
        v AS (
            SELECT ibge, cnpj, any_value(nome) AS nome, max(cpf_mascarado) AS cpf, bool_or(pessoa) AS pessoa,
                   any_value(atividade) AS atividade, any_value(grupo) AS grupo, sum(pago_emenda) AS v,
                   bool_and(exato_cidade) AS exato,
                   min(primeiro_ano) AS a0, max(ultimo_ano) AS a1
            FROM b WHERE grupo <> 'p' GROUP BY ALL),
        r AS (SELECT v.*, pc.pago_conta, row_number() OVER (PARTITION BY ibge ORDER BY v DESC, cnpj) AS n FROM v JOIN pc USING (ibge, cnpj))
        SELECT ibge, cnpj, nome, cpf, pessoa, atividade, grupo, v, pago_conta, exato, a0, a1 FROM r WHERE n <= {TOP_CIDADE}
        ORDER BY ibge, n
    """).fetchall():
        if ibge in cid:
            cid[ibge]["top"].append([nome or "", cnpj, atividade or "", r0(v), r0(pc), int(bool(exato)), a0, a1,
                                     int(bool(pessoa)), grupo, cpf or ""])
    return cid


def por_emenda(con) -> dict[str, dict]:
    """Por emenda: o total, a parte exata, o que foi comprado e, por cidade, entrou × saiu × quem recebeu."""
    em: dict[str, dict] = {}
    for emenda, forma, t, x in con.execute(
        "SELECT emenda, any_value(forma), sum(pago_emenda), sum(pago_emenda) FILTER (exato_emenda) FROM b GROUP BY emenda ORDER BY emenda"
    ).fetchall():
        em[emenda] = {"f": forma, "t": r0(t), "x": r0(x), "tipos": [], "cid": []}
    for emenda, tipo, v in con.execute("""
        SELECT emenda, CASE WHEN grupo = 'e' THEN tipo WHEN grupo = 'p' THEN 'prefeitura' ELSE 'governo' END, sum(pago_emenda) v
        FROM b GROUP BY ALL ORDER BY emenda, v DESC, 2
    """).fetchall():
        if v >= 1:
            em[emenda]["tipos"].append([tipo, r0(v)])
    # O que entrou, por cidade: das transferências do painel (as tabelas brutas de data/painel-tcu-emendas/).
    brutos = sorted(BRUTOS.glob("*/transferencias.parquet"))
    entrou: dict[tuple[str, str], float] = {}
    if brutos:
        lista = "[" + ", ".join(f"'{p}'" for p in brutos) + "]"
        entrou = {(e, i): v for e, i, v in con.execute(
            f"SELECT emenda, ibge, sum(valor) FROM read_parquet({lista}) WHERE ibge <> '' GROUP BY ALL").fetchall()}
    cidades: dict[tuple[str, str], list] = {}
    for emenda, ibge, v, n in con.execute(
        "SELECT emenda, ibge, sum(pago_emenda), count(DISTINCT cnpj) FILTER (grupo <> 'p') FROM b GROUP BY ALL"
    ).fetchall():
        cidades[(emenda, ibge)] = [ibge, r0(entrou.get((emenda, ibge))), r0(v), n, []]
    for emenda, ibge, cnpj, nome, cpf, pessoa, atividade, grupo, v, exato, a0, a1 in con.execute(f"""
        WITH v AS (
            SELECT emenda, ibge, cnpj, any_value(nome) AS nome, max(cpf_mascarado) AS cpf, bool_or(pessoa) AS pessoa,
                   any_value(atividade) AS atividade, any_value(grupo) AS grupo, sum(pago_emenda) AS v,
                   bool_and(exato_emenda) AS exato,
                   min(primeiro_ano) AS a0, max(ultimo_ano) AS a1
            FROM b GROUP BY emenda, ibge, cnpj),
        r AS (SELECT *, row_number() OVER (PARTITION BY emenda, ibge ORDER BY v DESC, cnpj) AS n FROM v)
        SELECT emenda, ibge, cnpj, nome, cpf, pessoa, atividade, grupo, v, exato, a0, a1 FROM r WHERE n <= {TOP_EMENDA}
        ORDER BY emenda, ibge, n
    """).fetchall():
        if v >= 1:
            cidades[(emenda, ibge)][4].append([nome or "", cnpj, atividade or "", r0(v), int(bool(exato)), a0, a1,
                                               int(bool(pessoa)), grupo, cpf or ""])
    for (emenda, _), linha in sorted(cidades.items(), key=lambda kv: (-kv[1][2], kv[0])):
        em[emenda]["cid"].append(linha)
    return em


def gravar_fichas(em: dict[str, dict], versao: str) -> int:
    pasta = FICHAS / versao
    if pasta.exists():
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    grupos: dict[str, dict] = defaultdict(dict)
    for emenda, d in em.items():
        grupos[emenda[:8]][emenda] = d
    for prefixo, conteudo in grupos.items():
        (pasta / f"{prefixo}.json").write_text(json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(grupos)


def gravar_mapa(con, versao: str) -> int:
    """Por cidade, para o mapa: {"f": [[nome, cpf mascarado, grupo], …], "e": {emenda: [total, empresas, n, [[i, valor], …]]},
    "n": quantos receberam (as linhas de cid/<ibge>.json, para a chave "Quem recebeu" mostrar o número sem baixá-lo)}.

    total é tudo o que saiu das contas da emenda na cidade; empresas, a parte que foi para empresas; n, quantos
    receberam fora a própria prefeitura; e a lista, os TOP_MAPA que mais receberam (índices em "f"). O MEI vai
    com o nome do dono e o CPF mascarado ("***.456.789-**"; vazio para as empresas).
    """
    pasta = FICHAS / versao / "mun"
    pasta.mkdir(parents=True, exist_ok=True)
    cid: dict[str, dict] = defaultdict(lambda: {"f": [], "e": {}, "_i": {}})
    for ibge, emenda, t, e, n in con.execute("""
        SELECT ibge, emenda, sum(pago_emenda), coalesce(sum(pago_emenda) FILTER (grupo = 'e'), 0),
               count(DISTINCT cnpj) FILTER (grupo <> 'p')
        FROM b GROUP BY ALL ORDER BY ibge, emenda
    """).fetchall():
        if t and t >= 1:
            cid[ibge]["e"][emenda] = [r0(t), r0(e), n, []]
    for ibge, emenda, cnpj, nome, cpf, grupo, v in con.execute(f"""
        WITH v AS (
            SELECT ibge, emenda, cnpj, any_value(nome) AS nome, max(cpf_mascarado) AS cpf, any_value(grupo) AS grupo,
                   sum(pago_emenda) AS v
            FROM b WHERE grupo <> 'p' GROUP BY ALL),
        r AS (SELECT *, row_number() OVER (PARTITION BY ibge, emenda ORDER BY v DESC, cnpj) AS n FROM v)
        SELECT ibge, emenda, cnpj, nome, cpf, grupo, v FROM r WHERE n <= {TOP_MAPA} ORDER BY ibge, emenda, n
    """).fetchall():
        d = cid[ibge]
        if emenda not in d["e"] or v < 1:
            continue
        if cnpj not in d["_i"]:
            d["_i"][cnpj] = len(d["f"])
            d["f"].append([nome or "", cpf or "", grupo])
        d["e"][emenda][3].append([d["_i"][cnpj], r0(v)])
    # Quantos receberam: o mesmo critério de gravar_cidades (fora a própria prefeitura, ao menos R$ 1).
    for ibge, n in con.execute("""
        SELECT ibge, count(*) FROM (SELECT ibge, cnpj FROM b WHERE grupo <> 'p' GROUP BY ALL HAVING sum(pago_emenda) >= 1)
        GROUP BY ibge
    """).fetchall():
        if ibge in cid:
            cid[ibge]["n"] = n
    for ibge, d in cid.items():
        if not d["e"]:
            continue
        (pasta / f"{ibge}.json").write_text(
            json.dumps({"f": d["f"], "e": d["e"], "n": d.get("n", 0)}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
    return len(cid)


def gravar_cidades(con, versao: str) -> int:
    """Por cidade, a lista inteira: {"a": [atividades], "e": [emendas], "l": [linha, …]}, cada linha como as de "top"
    na referência (nome, CNPJ, atividade como índice em "a", valor da emenda, tudo o que as contas pagaram, exato,
    anos, MEI, grupo, CPF mascarado do MEI), do maior para o menor, e mais duas: de quantas emendas veio o dinheiro
    e as TOP_RECEBEU que mais pagaram a ele, [[índice em "e", valor], …].

    Numa conta que juntava várias emendas, cada pagamento se reparte entre todas elas: em São Paulo são 786 mil
    pares empresa × emenda. Por isso só as maiores vão no arquivo; a quantidade vai inteira."""
    pasta = FICHAS / versao / "cid"
    pasta.mkdir(parents=True, exist_ok=True)
    cid: dict[str, dict] = defaultdict(lambda: {"a": [], "_a": {}, "e": [], "_e": {}, "l": [], "_l": {}})
    for ibge, cnpj, nome, cpf, pessoa, atividade, grupo, v, pc, exato, a0, a1 in con.execute("""
        WITH porconta AS (
            SELECT ibge, cnpj, conta, any_value(pago_conta) AS pago_conta FROM b WHERE grupo <> 'p' GROUP BY ALL),
        pc AS (SELECT ibge, cnpj, sum(pago_conta) AS pago_conta FROM porconta GROUP BY ALL),
        v AS (
            SELECT ibge, cnpj, any_value(nome) AS nome, max(cpf_mascarado) AS cpf, bool_or(pessoa) AS pessoa,
                   any_value(atividade) AS atividade, any_value(grupo) AS grupo, sum(pago_emenda) AS v,
                   bool_and(exato_cidade) AS exato, min(primeiro_ano) AS a0, max(ultimo_ano) AS a1
            FROM b WHERE grupo <> 'p' GROUP BY ALL)
        SELECT v.ibge, v.cnpj, nome, cpf, pessoa, atividade, grupo, v, pc.pago_conta, exato, a0, a1
        FROM v JOIN pc USING (ibge, cnpj) WHERE v >= 1 ORDER BY ibge, v DESC, cnpj
    """).fetchall():
        d = cid[ibge]
        a = atividade or ""
        if a not in d["_a"]:
            d["_a"][a] = len(d["a"])
            d["a"].append(a)
        d["_l"][cnpj] = len(d["l"])
        d["l"].append([nome or "", cnpj, d["_a"][a], r0(v), r0(pc), int(bool(exato)), a0, a1,
                       int(bool(pessoa)), grupo, cpf or "", 0, []])
    for ibge, cnpj, emenda, v, n, k in con.execute(f"""
        WITH v AS (
            SELECT ibge, cnpj, emenda, sum(pago_emenda) AS v FROM b WHERE grupo <> 'p' GROUP BY ALL HAVING sum(pago_emenda) >= 1),
        r AS (SELECT *, count(*) OVER (PARTITION BY ibge, cnpj) AS n,
                     row_number() OVER (PARTITION BY ibge, cnpj ORDER BY v DESC, emenda) AS k FROM v)
        SELECT ibge, cnpj, emenda, v, n, k FROM r WHERE k <= {TOP_RECEBEU} ORDER BY ibge, cnpj, k
    """).fetchall():
        d = cid.get(ibge)
        if d is None or cnpj not in d["_l"]:
            continue
        if emenda not in d["_e"]:
            d["_e"][emenda] = len(d["e"])
            d["e"].append(emenda)
        linha = d["l"][d["_l"][cnpj]]
        linha[11] = n
        linha[12].append([d["_e"][emenda], r0(v)])
    for ibge, d in cid.items():
        (pasta / f"{ibge}.json").write_text(
            json.dumps({"a": d["a"], "e": d["e"], "l": d["l"]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(cid)


def copiar() -> None:
    if not REFERENCIA.exists():
        print(f"sem {REFERENCIA.relative_to(c.RAIZ)}: a seção fica fora do site")
        return
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia da referência)")


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-fornecedores", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="só copia a referência para o site")
    args = p.parse_args()
    if args.sem_baixar:
        copiar()
        return
    v = carga()
    con = conectar()
    cid = por_cidade(con)
    em = por_emenda(con)
    n = gravar_fichas(em, v["carga"])
    nm = gravar_mapa(con, v["carga"])
    nc = gravar_cidades(con, v["carga"])
    # A atividade se repete muito entre cidades: vai numa lista só, e cada linha leva o índice nela.
    ativ: dict[str, int] = {}
    for d in cid.values():
        for linha in d["top"]:
            linha[2] = ativ.setdefault(linha[2], len(ativ))
    resumo = {
        "carga": v["carga"], "ultima_transferencia": v.get("ultima_transferencia"),
        "fichas": f"{URL}/{v['carga']}", "tipos": ROTULOS, "exato": EXATO, "atividades": list(ativ), "cidades": cid,
    }
    REFERENCIA.write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} ({len(cid)} cidades; {REFERENCIA.stat().st_size / 1e6:.1f} MB)")
    tam = sum(f.stat().st_size for f in (FICHAS / v["carga"]).rglob("*.json"))
    print(f"saída: {(FICHAS / v['carga']).relative_to(c.RAIZ)}/ ({len(em)} emendas em {n} arquivos e {nm} cidades"
          f" para o mapa; lista inteira de {nc} cidades; {tam / 1e6:.0f} MB)")
    copiar()


if __name__ == "__main__":
    main()
