"""Os dados guardados da análise emendas-impacto: baixa das fontes, soma por cidade e grava em analises/emendas-impacto/.

Roda com `uv run analise-emendas-impacto --baixar` (uns 10 minutos). O que ele precisa além da rede já é baixado por
outros comandos do projeto, e fica em data/raw:

- `uv run orcamento`: o orçamento federal por marcador (data/raw/siop/rp-{ano}.json);
- `uv run internacoes`: as internações pelo SUS somadas por cidade (data/raw/datasus/sih-agregado/);
- `uv run cidades` e `uv run receitas`: as contas das prefeituras no Siconfi (data/raw/siconfi/dca-ic/{ano}.json.gz);
- o explorador de emendas: cada emenda paga, com cidade, ano e área (o Parquet público do site).

Todo valor sai em reais de 2024, pela média do IPCA de cada ano. Só há somas por cidade: nenhum nome, CPF ou CNPJ.
"""

from __future__ import annotations

import gzip
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path

import duckdb

from . import cidades as c
from .analise_emendas_votos import baixar as baixar_arquivo
from .fontes import CONTEXTO_TLS, USER_AGENT, _consultar_siop

PASTA = c.RAIZ / "analises" / "emendas-impacto"
EMENDAS, CIDADES, PAIS = PASTA / "emendas.parquet", PASTA / "cidades.parquet", PASTA / "pais.json"
DATA_RAW = c.RAIZ / "data" / "raw"
RAW = DATA_RAW / "analise-emendas-impacto"
IDEB = c.RAIZ / "pipeline" / "referencia" / "ideb.json"
IPCA = c.RAIZ / "pipeline" / "referencia" / "ipca.json"

# --- baixar ----------------------------------------------------------------------------------------------------------

SIDRA = "https://apisidra.ibge.gov.br/values/t/"
PEDIDOS = {
    **{f"pib-{a}": f"5938/n6/all/v/37/p/{a}" for a in (2005, 2006, 2013, 2014, 2022, 2023)},
    **{f"ocupados-{a}": f"6449/n6/all/v/707/p/{a}/c12762/117897" for a in (2006, 2007, 2013, 2014, 2020, 2021)},
    "pop-2010": "1378/n6/all/v/93/p/2010", "pop-2014": "6579/n6/all/v/9324/p/2014", "pop-2022": "4709/n6/all/v/93/p/2022",
    # o entorno da casa: 0 é o total de moradores e 12147, os que vivem onde a rua é pavimentada
    "rua-2010": "3357/n6/all/v/599/p/2010/c61/0/c14/12139/c467/0,12147",
    "rua-2022": "6591/n6/all/v/9598/p/2022/c2/6794/c58/95253/c14/200,72246",
    "agua-2000": "1436/n6/all/v/96/p/2000/c1/0/c61/0,92853", "esgoto-2000": "1437/n6/all/v/96/p/2000/c1/0/c11558/0,92855,92856",
    "agua-2010": "3218/n6/all/v/96/p/2010/c61/0,92853/c299/0/c67/0/c309/0",
    "esgoto-2010": "3218/n6/all/v/96/p/2010/c61/0/c299/0,9678,9679/c67/0/c309/0",
    "agua-2022": "6803/n6/all/v/381/p/2022/c1821/72129,72144", "esgoto-2022": "6805/n6/all/v/381/p/2022/c11558/46292,46290,72112",
}
# {nome: (coluna com a categoria, o total, o que conta)}
CENSO = {"rua-2010": ("D6C", "0", ("12147",)), "rua-2022": ("D6C", "200", ("72246",)),
         "agua-2000": ("D5C", "0", ("92853",)), "agua-2010": ("D4C", "0", ("92853",)), "agua-2022": ("D4C", "72129", ("72144",)),
         "esgoto-2000": ("D5C", "0", ("92855", "92856")), "esgoto-2010": ("D5C", "0", ("9678", "9679")),
         "esgoto-2022": ("D4C", "46292", ("46290", "72112"))}
TABNET = {  # nome: (tabela, coluna do ano, prefixo dos arquivos, o que somar, filtro)
    "mortes": ("sim/cnv/inf10br.def", "Ano_do_Óbito", "infbr", "Óbitos_p/Residênc", ()),
    "nascidos": ("sinasc/cnv/nvbr.def", "Ano_do_nascimento", "nvbr", "Nascim_p/resid.mãe", ()),
    "consultas7": ("sinasc/cnv/nvbr.def", "Ano_do_nascimento", "nvbr", "Nascim_p/resid.mãe", (("SConsult_pré-natal", "5"),)),
}
ANOS_SUS = range(1999, 2026)
LOCALIDADES = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios"
IDHM = "http://www.ipeadata.gov.br/api/odata4/Metadados('ADH_IDHM')/Valores"
PAGAMENTOS = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-pagamentos.parquet"


def _sidra(nome: str) -> list[dict]:
    return json.loads(baixar_arquivo(SIDRA + PEDIDOS[nome], RAW / f"{nome}.json").read_text(encoding="utf-8"))[1:]


def _tabnet(nome: str) -> dict[str, dict[int, int]]:
    """{ibge de 6 dígitos: {ano: total}} do Tabnet, o site de tabelas do DATASUS."""
    cache = RAW / f"{nome}.json"
    if not cache.exists():
        tabela, coluna, prefixo, soma, filtro = TABNET[nome]
        campos = [("Linha", "Município"), ("Coluna", coluna), ("Incremento", soma),
                  *(("Arquivos", f"{prefixo}{a % 100:02d}.dbf") for a in ANOS_SUS), *filtro, ("formato", "prn"), ("mostre", "Mostra")]
        pedido = urllib.request.Request(f"http://tabnet.datasus.gov.br/cgi/tabcgi.exe?{tabela}", headers={"User-Agent": USER_AGENT},
                                        data=urllib.parse.urlencode(campos, encoding="latin-1").encode())
        with urllib.request.urlopen(pedido, timeout=300) as r:
            pagina = r.read().decode("latin-1")
        linhas = {}
        for linha in re.search(r"<PRE>(.*?)</PRE>", pagina, re.S | re.I).group(1).splitlines():
            p = [x.strip('" \r') for x in linha.split(";")]
            if p[0][:6].isdigit():
                linhas[p[0][:6]] = [0 if v in ("-", "") else int(v.replace(".", "")) for v in p[1:-1]]
        if len(linhas) < 5000 or any(len(v) != len(ANOS_SUS) for v in linhas.values()):
            raise RuntimeError(f"o Tabnet respondeu {len(linhas)} cidades em {nome}: a tabela mudou?")
        cache.write_text(json.dumps(linhas), encoding="utf-8")
    return {k: dict(zip(ANOS_SUS, v, strict=True)) for k, v in json.loads(cache.read_text(encoding="utf-8")).items()}


# --- somar por cidade ------------------------------------------------------------------------------------------------

def _num(v) -> float | None:
    """Os sinais do IBGE: "-" é zero de verdade; "..", "..." e "X" são falta de dado."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0 if v == "-" else None


def para_2024() -> dict[int, float]:
    """{ano: por quanto multiplicar para virar reais de 2024}; 2026 usa a média dos meses que já saíram."""
    meses = defaultdict(list)
    for mes, v in json.loads(IPCA.read_text(encoding="utf-8"))["indice"].items():
        meses[int(mes[:4])].append(v)
    media = {a: sum(v) / len(v) for a, v in meses.items()}
    return {a: media[2024] / m for a, m in media.items()}


def _valor(nome: str) -> dict[int, float]:
    return {int(r["D1C"]): v for r in _sidra(nome) if (v := _num(r["V"])) is not None}


def _parte(nome: str) -> tuple[dict[int, float], dict[int, float]]:
    """De cada 100 moradores (ou casas), quantos têm; e o total, por cidade."""
    coluna, total, conta = CENSO[nome]
    por = defaultdict(dict)
    for r in _sidra(nome):
        if r[coluna] == total or r[coluna] in conta:
            por[int(r["D1C"])][r[coluna]] = _num(r["V"])
    ok = {i: m for i, m in por.items() if m.get(total)}
    return {i: 100 * sum(m.get(k) or 0 for k in conta) / m[total] for i, m in ok.items()}, {i: m[total] for i, m in ok.items()}


def _media(*anos: dict[int, float]) -> dict[int, float]:
    """A média dos anos, só de quem tem dado em todos."""
    return {i: sum(a[i] for a in anos) / len(anos) for i in set.intersection(*(set(a) for a in anos))}


AREAS = {"Saúde": "saude", "Educação": "educacao", "Urbanismo": "obra", "Encargos especiais": "obra", "Desenvolvimento regional": "obra",
         "Saneamento": "obra", "Habitação": "obra", "Transporte": "obra", "Infraestrutura": "obra"}  # a emenda Pix é "Encargos especiais"


def _emendas(indice: dict[int, float]) -> tuple[list[tuple], dict[int, int]]:
    """O que cada prefeitura recebeu de emenda por ano e área, e quantas cidades receberam alguma emenda em cada ano."""
    arq = baixar_arquivo(PAGAMENTOS, RAW / "emendas-pagamentos.parquet")
    con = duckdb.connect()
    somas = defaultdict(float)
    for ibge, ano, area, sem_codigo, v in con.execute(
            f"""select ibge::int, ano::int, area, emenda = 'Sem informação', sum(valor) from '{arq}'
                where length(ibge::varchar) = 7 and ano >= 2016 and grupo = 'Prefeitura' and ibge::int // 100000 <> 53 group by all""").fetchall():
        # no pagamento sem código, o Portal não diz qual é a emenda nem a área
        somas[ibge, ano, "sem código" if sem_codigo else AREAS.get(area, "outras")] += v * indice[ano]
    quantas = dict(con.execute(f"""select ano, count(*) from (select ano::int ano, ibge, sum(valor) v from '{arq}'
                                   where length(ibge::varchar) = 7 and ano >= 2016 group by all) where v > 0 group by 1 order by 1""").fetchall())
    return [(*k, round(v)) for k, v in sorted(somas.items()) if round(v)], quantas


CONTAS = {"corrente": r"^1\.0\.0\.0\.00\.00?\.00? - Receitas Correntes", "impostos": r"^1\.1\.0\.0\.00\.00?\.00? ",
          "fpm": r"^1\.7\.(2\.1\.01\.02\.00|1\.8\.01\.2\.0)\b", "icms": r"^1\.7\.2\.(2\.01\.01\.00|8\.01\.1\.0)\b",
          "royalties": r"^1\.7\.(2\.1\.22\.00\.00|1\.8\.02\.0\.0)\b", "capital": r"^2\.0\.0\.0\.00\.00?\.00? ",
          "emprestimos": r"^2\.1\.0\.0\.00\.00?\.00? ", "convenios_estado": r"^2\.4\.(7\.2\.00\.00\.00|2\.8\.10\.0\.0)\b",
          "convenios_uniao": r"^2\.4\.(7\.1\.00\.00\.00|1\.8\.10\.0\.0)\b"}


def _receitas(ano: int) -> tuple[int, dict[int, dict[str, float]]]:
    """O que cada prefeitura declarou receber no ano, nas contas que entram no desconto do teste das ruas."""
    exprs, saida = {k: re.compile(v) for k, v in CONTAS.items()}, {}
    with gzip.open(DATA_RAW / "siconfi" / "dca-ic" / f"{ano}.json.gz") as f:
        for ente, linhas in json.load(f).items():
            if len(ente) != 7:
                continue
            o = defaultdict(float)
            for x in linhas:
                if x["coluna"] == "Receitas Brutas Realizadas":
                    for k, r in exprs.items():
                        if r.match(x["conta"]):
                            o[k] += x["valor"] or 0
            saida[int(ente)] = dict(o)
    return ano, saida


def _internacoes(anos) -> dict[str, list[int]]:
    """{ibge de 6 dígitos: [internações, as que o posto de saúde costuma evitar]} nos anos pedidos."""
    o: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for a in anos:
        for f in sorted((DATA_RAW / "datasus" / "sih-agregado").glob(f"RD??{a % 100:02d}??.json")):
            for m, v in json.loads(f.read_text(encoding="utf-8")).items():
                o[m][0] += v["t"][0]
                o[m][1] += v["t"][4]
    return o


def _cidades(indice: dict[int, float]) -> tuple[list[str], list[tuple], dict]:
    regiao = {m["id"]: (m["regiao-imediata"] or {}).get("id") for m in json.loads(baixar_arquivo(LOCALIDADES, RAW / "localidades.json").read_text(encoding="utf-8"))}
    idhm = {int(v["TERCODIGO"]): v["VALVALOR"] for v in json.loads(baixar_arquivo(IDHM, RAW / "idhm.json").read_text(encoding="utf-8"))["value"]
            if v["VALDATA"].startswith("2010") and v["NIVNOME"] == "Municípios"}
    pib = {a: {i: v * 1000 * indice[a] for i, v in _valor(f"pib-{a}").items()} for a in (2005, 2006, 2013, 2014, 2022, 2023)}
    ocupados = {a: _valor(f"ocupados-{a}") for a in (2006, 2007, 2013, 2014, 2020, 2021)}
    pop = {a: _valor(f"pop-{a}") for a in (2010, 2014, 2022)}
    censo = {k: _parte(k) for k in CENSO}
    sus = {k: _tabnet(k) for k in TABNET}
    ideb = json.loads(IDEB.read_text(encoding="utf-8"))
    nota = {(k, a): {int(m): v[k][j] for m, v in ideb["mun"].items() if k in v and v[k][j] is not None}
            for k in ("mi", "mf") for j, a in enumerate(ideb["anos"])}
    with ProcessPoolExecutor(3) as ex:
        receitas = dict(ex.map(_receitas, range(2013, 2022)))

    def sus_por(numerador: str, vezes: int, anos) -> dict[int, float]:
        def conta(m: str) -> float | None:
            n = sum(sus["nascidos"].get(m, {}).get(a, 0) for a in anos)
            return vezes * sum(sus[numerador].get(m, {}).get(a, 0) for a in anos) / n if n else None
        return {i: v for i in regiao if (v := conta(str(i)[:6])) is not None}

    def evitaveis(anos) -> dict[int, float]:
        t = _internacoes(anos)
        return {i: 100 * t[str(i)[:6]][1] / t[str(i)[:6]][0] for i in regiao if str(i)[:6] in t and t[str(i)[:6]][0]}

    def receita(conta: str, anos) -> dict[int, float]:
        """A média por ano, só dos anos que a prefeitura declarou."""
        o = {}
        for i in regiao:
            v = [receitas[a][i].get(conta) for a in anos if i in receitas[a]]
            v = [x * indice[a] for a, x in zip([a for a in anos if i in receitas[a]], v, strict=True) if x is not None]
            if v:
                o[i] = sum(v) / len(v)
        return o

    col = {
        "regiao": regiao, "pop_2010": pop[2010], "pop_2014": pop[2014], "pop_2022": pop[2022], "idhm": idhm,
        "nascidos_ano": {i: sum(sus["nascidos"].get(str(i)[:6], {}).get(a, 0) for a in range(2010, 2025)) / 15 for i in regiao},
        "pib_antes": _media(pib[2013], pib[2014]), "pib_depois": _media(pib[2022], pib[2023]), "pib_bem_antes": _media(pib[2005], pib[2006]),
        "ocupados_antes": _media(ocupados[2013], ocupados[2014]), "ocupados_depois": _media(ocupados[2020], ocupados[2021]),
        "ocupados_bem_antes": _media(ocupados[2006], ocupados[2007]),
        **{f"{n}_{q}": sus_por(k, v, anos) for n, k, v in (("mortalidade", "mortes", 1000), ("consultas", "consultas7", 100))
           for q, anos in (("depois", range(2022, 2026)), ("antes", range(2011, 2015)), ("bem_antes", range(2005, 2009)))},
        "evitaveis_depois": evitaveis((2023, 2024, 2025)), "evitaveis_antes": evitaveis((2015, 2016)),
        **{f"{n}_{q}": _media(*(nota[k, a] for a in anos)) for n, k in (("nota_1a5", "mi"), ("nota_6a9", "mf"))
           for q, anos in (("depois", (2023, 2025)), ("antes", (2011, 2013)), ("bem_antes", (2005, 2007)))},
        "nota_1a5_2009_2011": _media(nota["mi", 2009], nota["mi", 2011]), "nota_1a5_2013": nota["mi", 2013], "nota_1a5_2015": nota["mi", 2015],
        "rua_depois": censo["rua-2022"][0], "rua_antes": censo["rua-2010"][0], "rua_moradores_2010": censo["rua-2010"][1], "rua_moradores_2022": censo["rua-2022"][1],
        **{f"{n}_{q}": censo[f"{n}-{a}"][0] for n in ("agua", "esgoto") for q, a in (("depois", 2022), ("antes", 2010), ("bem_antes", 2000))},
        **{f"receita_{k}": receita(k, range(2016, 2022)) for k in ("corrente", "fpm", "icms", "royalties", "emprestimos", "convenios_estado", "impostos")},
        "receita_convenios_uniao_2013_2015": receita("convenios_uniao", range(2013, 2016)), "receita_capital_2013_2015": receita("capital", range(2013, 2016)),
    }
    soma = lambda k, a: sum(v.get(a, 0) for v in sus[k].values())
    peso = {i: sum(sus["nascidos"].get(str(i)[:6], {}).get(a, 0) for a in range(2005, 2015)) for i in regiao}

    def nota_do_pais(a: int) -> float:
        n = nota["mi", a]
        return round(sum(v * peso.get(i, 0) for i, v in n.items()) / sum(peso.get(i, 0) for i in n), 2)

    serie = {"mortalidade": {a: round(1000 * soma("mortes", a) / soma("nascidos", a), 2) for a in (2004, 2014, 2024)},
             "consultas": {a: round(100 * soma("consultas7", a) / soma("nascidos", a), 2) for a in (2004, 2014, 2024)},
             "nota_1a5": {a: nota_do_pais(a) for a in (2005, 2015, 2025)}}
    linhas = [(i, *(d.get(i) for d in col.values())) for i in sorted(regiao) if i // 100000 != 53]
    return ["ibge", *col], linhas, serie


# --- o orçamento federal ---------------------------------------------------------------------------------------------

# O gasto que aconteceu uma vez só sai da conta do que dá para escolher: Petrobras em 2019; auxílio, socorro aos estados,
# pandemia e crédito em 2020 e 2021; Campo de Marte em 2022.
UMA_VEZ = {2019: ("00RY",), 2020: ("00S4", "00SF", "21C0", "00EE", "00ED"), 2021: ("00SI", "21C0", "21C2", "00EE", "00S4"), 2022: ("00U9",)}
ANOS = range(2014, 2026)
PREFEITURA = ("40", "41", "42", "45", "46")       # as modalidades de repasse a municípios


def _orcamento(indice: dict[int, float]) -> list[dict]:
    """Por ano, em R$ bi de 2024: o que foi reservado (empenhado) em emendas e no que o governo escolhe (RP 2 e 3)."""
    saida = []
    for ano in ANOS:
        s = defaultdict(float)
        for uo, funcao, subf, prog, acao, gnd, rp, inicial, atual, emp, pago in json.loads((DATA_RAW / "siop" / f"rp-{ano}.json").read_text(encoding="utf-8"))["linhas"]:
            if rp in ("6", "7", "8", "9"):
                s["emendas"] += emp or 0
                if rp == "6":
                    s["individuais"] += emp or 0
                    s["individuais_autorizado"] += atual or 0
                    s["individuais_pago_no_ano"] += pago or 0
                    s["individuais_obra"] += (emp or 0) if gnd == "4" else 0
            elif rp in ("2", "3") and acao not in UMA_VEZ.get(ano, ()):
                s["governo"] += emp or 0
        saida.append({"ano": ano, **{k: round(v * indice[ano] / 1e9, 3) for k, v in sorted(s.items())}})
    return saida


def _repasses(indice: dict[int, float]) -> list[dict]:
    """O que a União reservou por escolha para prefeituras, por ano: escolhido pelo governo (RP 2 e 3) e por emenda (RP 6 a 9)."""
    saida = []
    for ano in range(2017, 2026):          # só em 2017 a emenda de bancada ganhou marca própria
        cache = RAW / f"modalidade-{ano}.json"
        if not cache.exists():
            b = f"http://orcamento.dados.gov.br/id/{ano}/"
            r = _consultar_siop("PREFIX loa: <http://vocab.e.gov.br/2013/09/loa#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
                                f"SELECT ?m ?rp (SUM(xsd:decimal(?e)) AS ?v) WHERE {{ ?x loa:temExercicio <{b}Exercicio/{ano}> ; "
                                "loa:temModalidadeAplicacao ?m ; loa:temResultadoPrimario ?rp ; loa:valorEmpenhado ?e }} GROUP BY ?m ?rp".replace("}}", "}"))
            cache.write_text(json.dumps([[x["m"]["value"].rsplit("/", 1)[1], x["rp"]["value"].rsplit("/", 1)[1], float(x["v"]["value"])] for x in r]), encoding="utf-8")
        linhas = json.loads(cache.read_text(encoding="utf-8"))
        bi = lambda rps: round(sum(v for m, rp, v in linhas if m in PREFEITURA and rp in rps) * indice[ano] / 1e9, 2)
        saida.append({"ano": ano, "governo": bi(("2", "3")), "pac": bi(("3",)), "emendas": bi(("6", "7", "8", "9"))})
    return saida


# --- gravar ----------------------------------------------------------------------------------------------------------

def _parquet(destino: Path, nomes: list[str], tipos: list[str], linhas: list[tuple]) -> None:
    tmp = RAW / f".{destino.stem}.json"
    tmp.write_text("\n".join(json.dumps(dict(zip(nomes, l, strict=True))) for l in linhas), encoding="utf-8")
    cols = "{" + ", ".join(f"{n}: '{t}'" for n, t in zip(nomes, tipos, strict=True)) + "}"
    duckdb.connect().execute(f"copy (select * from read_json('{tmp}', format='newline_delimited', columns={cols}) order by all) "
                             f"to '{destino}' (format parquet, compression zstd, compression_level 19)")
    tmp.unlink()


def baixar() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    PASTA.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(_sidra, PEDIDOS))
    indice = para_2024()
    emendas, quantas = _emendas(indice)
    nomes, linhas, serie = _cidades(indice)
    _parquet(EMENDAS, ["ibge", "ano", "area", "valor"], ["INTEGER", "SMALLINT", "VARCHAR", "BIGINT"], emendas)
    _parquet(CIDADES, nomes, ["INTEGER", "INTEGER", *["FLOAT"] * (len(nomes) - 2)], linhas)
    doc = {"reais_de": 2024, "orcamento": _orcamento(indice), "repasses_a_prefeituras": _repasses(indice),
           "cidades_com_emenda": quantas, "pais": serie}
    PAIS.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(linhas)} cidades, {len(emendas)} somas de emenda; {EMENDAS.stat().st_size // 1024} KB e {CIDADES.stat().st_size // 1024} KB")
