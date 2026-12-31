"""As emendas por político para o MCP (mcp/README.md): quem mandou, quanto, por ano e tipo, para onde e para quem.

    uv run mcp-emendas              # grava mcp/dados/emendas/ (o `npm run gerar` do MCP chama)
    uv run mcp-emendas --cadastro   # refaz a lista de deputados e senadores (Câmara e Senado); a cada legislatura nova

Lê o Parquet dos pagamentos que o explorador de emendas usa (explorador_emendas.py), direto do endereço público, para o
MCP e o site darem o mesmo número. Nenhum plano de trabalho entra aqui: só dinheiro pago. Por isso um plano de emenda Pix
que o governo não liberou nunca aparece como destino.

O que conta para uma pessoa são só as emendas Individual e Pix. As de bancada, comissão e relator são de um grupo: ficam
nos arquivos dos lugares, com o nome do grupo, e nunca num político.

Quem é quem está em autores_emendas.py, o mesmo que a página de cada político usa: soma quem aparece na CGU com mais de um nome
e separa quem tem o mesmo nome. O arquivo guarda os nomes da CGU.

Saída em mcp/dados/emendas/ (o Worker lê; i é a posição do político em politicos.json):
- meta.json            anos, ano fechado, até que mês vai cada ano, data da carga
- politicos.json       [[id, nome, uf, casa, partido, página, [nomes na CGU], nomes para a busca, total pago]]
                       casa é "C", "S" ou [[ano, "C"], [ano, "S"]] para quem mudou de Casa: vale a de cada ano
- politico/<id>.json   {ano ou "todos": {t: [individual, pix], l: [[ibge ou nome, ind, pix]], u: [[uf, …]],
                       a: [[área, …]], g: [[tipo de quem recebeu, …]], r: [[nome, CNPJ, ibge, …]]}}
- ano/<ano>.json       [[i, individual, pix]]: o ranking do país
- lugar/<4 primeiros dígitos do código do IBGE>.json   {ibge: {ano: {p: [[i, individual, pix]], g: [[grupo, tipo, valor]],
                       s: sem autor informado, q: [[tipo de quem recebeu, valor]], b: pago ao Banco do Brasil}}}: umas 15 cidades por arquivo, porque o
                       Worker aceita até 20 mil arquivos e o wrangler dev não abre com mais de 10 mil no Mac. O estado
                       usa o código de 2 dígitos, sozinho no arquivo, e o DF, o 53
- estaduais.json       [[nome, uf, cargo, página]]: para explicar que as emendas do deputado estadual não estão aqui

O que o Portal registra como pago ao Banco do Brasil, em Brasília, não foi para Brasília: o banco é quem repassa à cidade.
O explorador já troca o destino de quase toda a saúde pelo do Fundo Nacional de Saúde; o que sobra (assistência social,
sobretudo) fica aqui com a chave "BB", fora da lista de cidades e fora do DF.

Nada de pessoa física sai daqui: quem recebeu sem CNPJ entra somado, e o nome só aparece quando é claramente o de um
órgão, uma entidade ou uma empresa (a firma individual e o MEI levam o nome do dono).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

from . import cidades as c
from . import contatos
from .autores_emendas import CADASTRO, SEM_NOME, UA, atribuir, baixar_cadastro, juntar, separar_autores
from .cpf import conferir_json, nome_sem_cpf
from .emendas_estaduais import sem_dono
from .fichas_emendas import UF_CODIGO, slug
from .fns import BANCO_DO_BRASIL
from .politicos import nome_proprio

REFERENCIA = c.RAIZ / "pipeline" / "referencia"
POLITICOS = REFERENCIA / "politicos.json"
RESUMO = REFERENCIA / "emendas-explorador-resumo.json"
SAIDA = c.RAIZ / "mcp" / "dados" / "emendas"
SEM_AREA = "Sem área"
SEM_LUGAR = "Sem lugar informado"
PESSOAS_FISICAS = "Pessoas físicas"
BB = "BB"                           # pago ao Banco do Brasil, sem o destino final
MAIORES = 30                        # quantos recebedores guardar por ano
FOLGA = 0.05                        # quanto um ano fechado pode mudar entre a carga do site e a do Parquet

# Cidades que a CGU ainda escreve com o nome antigo. O explorador já as reconhece (APELIDOS, em rfb.py), mas o arquivo público
# de antes dessa correção traz o pagamento sem o código do IBGE. Pode sair quando a carga nova estiver no ar.
NOME_ANTIGO = {("RN", "Presidente Juscelino"): "2410306", ("RN", "Augusto Severo"): "2401305", ("RN", "Januário Cicco"): "2405306", ("PB", "Seridó"): "2515401"}


# ---------------------------------------------------------------- quem recebeu

# A empresa só entra com nome se ele diz que é uma sociedade. "FULANA DE TAL COMERCIO" é firma individual, com o nome da
# dona, e "SA" sem ponto nem barra também é sobrenome ("FULANO FREIRE DE SA").
SOCIEDADE_ANONIMA = re.compile(r"\w S[./] ?A\b|\w S A$|\bSOCIEDADE ANONIMA\b")
SOCIEDADE = re.compile(r"LTDA\b|\bLIMITADA\b|\bCOOPERATIVA\b|^(COMPANHIA|CIA|CONSORCIO|EMPRESA)\b")
RAIZ_NO_NOME = re.compile(r"^\d{2}\.?\d{3}\.?\d{3}\s")     # "12.345.678 FULANO DE TAL", o microempreendedor


def quem(nome: str, codigo: str, grupo: str) -> str:
    """O nome de quem recebeu, ou vazio se é, ou pode ser, o de uma pessoa. A prefeitura e o governo têm natureza jurídica
    pública; o resto passa pela mesma peneira das emendas estaduais (sem_dono), e a empresa ainda tem de ser uma sociedade."""
    limpo = contatos.sem_contato(nome_sem_cpf(" ".join(nome.split())))
    if len(codigo) != 14 or RAIZ_NO_NOME.match(limpo):
        return ""
    if grupo in ("Prefeitura", "Governo estadual"):
        return limpo
    anonima = bool(SOCIEDADE_ANONIMA.search(limpo.upper()))
    if grupo == "Empresa" and not anonima and not SOCIEDADE.search(limpo.upper()):
        return ""
    return sem_dono(limpo, cnpj=True) or (limpo if anonima else "")


# ---------------------------------------------------------------- os arquivos

def baixar_parquet(url: str, destino: Path) -> str | None:
    """Baixa os pagamentos e devolve o dia da carga (o do envio ao bucket)."""
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, destino.open("wb") as f:
                while bloco := r.read(1 << 20):
                    f.write(bloco)
                enviado, tamanho = r.headers.get("x-bz-upload-timestamp"), r.headers.get("Content-Length")
            if tamanho and int(tamanho) != destino.stat().st_size:
                raise OSError(f"baixou {destino.stat().st_size} de {tamanho} bytes")
            break
        except OSError:
            if tentativa == 2:
                raise
            time.sleep(5 * (tentativa + 1))
    return dt.datetime.fromtimestamp(int(enviado) / 1000, dt.timezone.utc).date().isoformat() if enviado else None


def conferir_com_o_site(con: duckdb.DuckDBPyConnection, resumo: dict) -> bool:
    """O Parquet muda no bucket antes de o resumo novo entrar no site. A diferença normal é pequena; um ano fechado que
    muda muito é arquivo quebrado, e aí é melhor o MCP ficar com a versão anterior. Devolve se são a mesma carga."""
    agora = {(a, t): v for a, t, v in con.execute("SELECT ano, tipo, CAST(round(sum(valor)) AS BIGINT) FROM p GROUP BY ALL").fetchall()}
    iguais = True
    for s in resumo["panorama"]["serie"]:
        for tipo in ("Individual", "Pix", "Bancada", "Comissão", "Relator"):
            antes, depois = s[tipo], agora.get((s["ano"], tipo), 0)
            iguais &= abs(antes - depois) <= 2     # a ordem da soma muda o último real
            if not s["parcial"] and s["ano"] <= resumo["ano"] and abs(depois - antes) > max(antes * FOLGA, 1e6):
                raise SystemExit(f"parei: emendas do tipo {tipo} em {s['ano']}: R$ {antes / 1e6:.1f} mi no site e R$ {depois / 1e6:.1f} mi no arquivo")
    return iguais


def gerar(parquet: Path, resumo: dict, cadastro: dict, politicos: list[dict], carga: str | None = None) -> tuple[dict[str, object], list[str]]:
    con = duckdb.connect()
    con.execute("CREATE TABLE antigo (uf VARCHAR, municipio VARCHAR, codigo_atual VARCHAR)")
    con.executemany("INSERT INTO antigo VALUES (?, ?, ?)", [[*k, v] for k, v in NOME_ANTIGO.items()])
    # Em centavos exatos, e com desempate em toda ordem: a mesma carga dá sempre os mesmos arquivos.
    con.execute(f"""CREATE VIEW p AS SELECT x.* REPLACE (coalesce(nullif(x.ibge, ''), a.codigo_atual, '') AS ibge, CAST(x.valor AS DECIMAL(18, 2)) AS valor)
        FROM read_parquet('{parquet}') x LEFT JOIN antigo a ON x.uf = a.uf AND x.municipio = a.municipio""")
    mesma = conferir_com_o_site(con, resumo)
    codigos = separar_autores(con, "p", "x")
    anos = [a for (a,) in con.execute("SELECT DISTINCT ano FROM p ORDER BY 1").fetchall()]

    pessoas = juntar(cadastro, politicos)
    dono, avisos = atribuir(codigos, pessoas)

    # A ordem de politicos.json: do maior total para o menor; no fim, quem tem página no site e nenhuma emenda paga.
    valores = {(a, k): v for a, k, v in con.execute("SELECT autor, cod, sum(valor) FROM x GROUP BY ALL").fetchall()}
    total, nomes_cgu = Counter(), defaultdict(Counter)
    for k, p in dono.items():
        if p:
            total[id(p)] += valores[k]
            nomes_cgu[id(p)][k[0]] += valores[k]
    entram = sorted((p for p in pessoas if id(p) in total or p.pagina), key=lambda p: (id(p) not in total, -total[id(p)], p.nome))
    indice = {id(p): i for i, p in enumerate(entram)}
    con.execute("CREATE TABLE dono (autor VARCHAR, cod VARCHAR, i INTEGER)")
    con.executemany("INSERT INTO dono VALUES (?, ?, ?)", [[a, k, indice[id(p)] if p else None] for (a, k), p in dono.items()])
    con.execute(f"""CREATE TABLE y AS SELECT x.* EXCLUDE (cod, feita), dono.i,
            CASE WHEN codigo = '{BANCO_DO_BRASIL}' THEN '{BB}' WHEN ibge <> '' THEN ibge WHEN municipio IN ('', 'Sem Informação', 'Inválido') THEN '{SEM_LUGAR}'
                 ELSE municipio || '/' || uf END AS onde
        FROM x JOIN dono ON x.autor = dono.autor AND x.cod IS NOT DISTINCT FROM dono.cod""")

    repetidos = Counter(slug(p.nome) for p in entram)
    ids: list[str] = []
    for p in entram:
        s = slug(p.nome)
        if repetidos[s] > 1:
            s = f"{s}-{(p.uf or 'sem-estado').lower()}"
        while s in ids:     # pai e filho, no mesmo estado
            s += "-2"
        ids.append(s)

    PARTES = "CAST(round(coalesce(sum(valor) FILTER (tipo = 'Individual'), 0)) AS BIGINT), CAST(round(coalesce(sum(valor) FILTER (tipo = 'Pix'), 0)) AS BIGINT)"
    fichas: list[dict] = [{} for _ in entram]

    def por_ano(chave_sql: str, letra: str, limite: str = "") -> None:
        """[[chave, individual, pix]] de cada político em cada ano e na soma dos anos, do maior para o menor."""
        for i, ano, k, ind, pix in con.execute(f"""SELECT i, ano, {chave_sql} AS k, {PARTES} FROM y WHERE i IS NOT NULL
                GROUP BY GROUPING SETS ((i, ano, k), (i, k)) ORDER BY i, ano, sum(valor) DESC, k""").fetchall():
            if ind or pix:
                fichas[i].setdefault(str(ano or "todos"), {}).setdefault(letra, []).append([k, ind, pix])

    for i, ano, ind, pix in con.execute(f"""SELECT i, ano, {PARTES} FROM y WHERE i IS NOT NULL
            GROUP BY GROUPING SETS ((i, ano), (i)) ORDER BY i, ano NULLS FIRST""").fetchall():
        fichas[i][str(ano or "todos")] = {"t": [ind, pix]}
    por_ano("onde", "l")
    por_ano(f"CASE WHEN onde IN ('{BB}', '{SEM_LUGAR}') THEN onde WHEN uf IN ('', '-1') THEN '{SEM_LUGAR}' ELSE uf END", "u")
    por_ano(f"coalesce(nullif(area, ''), '{SEM_AREA}')", "a")
    por_ano(f"CASE WHEN onde = '{BB}' THEN onde WHEN codigo = '' THEN '{PESSOAS_FISICAS}' ELSE grupo END", "g")
    RECENTE = "ano DESC, mes DESC, favorecido, grupo, onde"
    # Quem recebeu, pelo CNPJ, com o nome mais recente: os maiores no total, só na individual e só no Pix, para o filtro por tipo não perder ninguém.
    recebedores = con.execute(f"""SELECT * FROM (SELECT i, ano, codigo, first(favorecido ORDER BY {RECENTE}) AS nome, first(grupo ORDER BY {RECENTE}) AS grupo, first(onde ORDER BY {RECENTE}) AS onde, {PARTES.replace(', CAST', ' AS ind, CAST', 1)} AS pix
          FROM y WHERE i IS NOT NULL AND length(codigo) = 14 AND onde <> '{BB}' GROUP BY GROUPING SETS ((i, ano, codigo), (i, codigo)))
        QUALIFY least(row_number() OVER (PARTITION BY i, ano ORDER BY ind + pix DESC, codigo), row_number() OVER (PARTITION BY i, ano ORDER BY ind DESC, codigo),
                      row_number() OVER (PARTITION BY i, ano ORDER BY pix DESC, codigo)) <= {MAIORES}
        ORDER BY i, ano, ind + pix DESC, codigo""").fetchall()
    limpos: dict[tuple, str] = {}
    for i, ano, codigo, nome, grupo, onde, ind, pix in recebedores:
        k = (nome, codigo, grupo)
        if k not in limpos:
            limpos[k] = quem(nome, codigo, grupo)
        if limpos[k] and (ind or pix):
            fichas[i][str(ano or "todos")].setdefault("r", []).append([limpos[k], codigo, onde, ind, pix])

    saida: dict[str, object] = {f"politico/{ids[i]}.json": f for i, f in enumerate(fichas) if f}
    saida["politicos.json"] = [
        [ids[i], p.nome if p.nome != p.nome.upper() else nome_proprio(p.nome, pessoa=True), p.uf, p.casa(anos), p.partido, p.pagina,
         [n for n, _ in nomes_cgu[id(p)].most_common()], "|".join(sorted({slug(n).replace("-", " ") for n in {p.nome, *p.nomes, *p.busca, *nomes_cgu[id(p)]}})),
         round(total[id(p)])] for i, p in enumerate(entram)]
    ranking = defaultdict(list)
    for i, ano, ind, pix in con.execute(f"SELECT i, ano, {PARTES} FROM y WHERE i IS NOT NULL GROUP BY i, ano ORDER BY ano, sum(valor) DESC, i").fetchall():
        ranking[ano].append([i, ind, pix])
    saida |= {f"ano/{a}.json": ranking.get(a, []) for a in anos}

    # ---- os lugares: cada cidade, pelo código do IBGE, e cada estado, pela sigla. O DF é um só, com o código 53.
    lugares: dict[str, dict] = defaultdict(dict)
    con.execute("CREATE TABLE uf_codigo (uf VARCHAR, codigo_uf VARCHAR)")
    con.executemany("INSERT INTO uf_codigo VALUES (?, ?)", [list(x) for x in UF_CODIGO.items()])
    def nos_lugares(tabela: str) -> str:
        return (f"(SELECT ibge AS lugar, * FROM {tabela} WHERE ibge NOT IN ('', '5300108') AND codigo <> '{BANCO_DO_BRASIL}' "
                f"UNION ALL SELECT codigo_uf AS lugar, t.* FROM {tabela} t JOIN uf_codigo USING (uf) WHERE codigo <> '{BANCO_DO_BRASIL}')")
    for lugar, ano, i, ind, pix in con.execute(f"SELECT lugar, ano, i, {PARTES} FROM {nos_lugares('y')} GROUP BY ALL ORDER BY lugar, ano, sum(valor) DESC, i").fetchall():
        d = lugares[lugar].setdefault(str(ano), {})
        if i is None:
            d["s"] = [ind, pix]
        elif ind or pix:
            d.setdefault("p", []).append([i, ind, pix])
    for lugar, ano, autor, tipo, v in con.execute(f"""SELECT lugar, ano, CASE WHEN autor = '{SEM_NOME}' THEN 'Autor não informado' ELSE autor END, tipo, CAST(round(sum(valor)) AS BIGINT) AS v
            FROM {nos_lugares('p')} WHERE tipo NOT IN ('Individual', 'Pix') GROUP BY ALL ORDER BY lugar, ano, v DESC, 3, tipo""").fetchall():
        if v:
            lugares[lugar].setdefault(str(ano), {}).setdefault("g", []).append([autor, tipo, v])
    for lugar, ano, grupo, v in con.execute(f"""SELECT lugar, ano, CASE WHEN codigo = '' THEN '{PESSOAS_FISICAS}' ELSE grupo END, CAST(round(sum(valor)) AS BIGINT) AS v
            FROM {nos_lugares('p')} GROUP BY ALL ORDER BY lugar, ano, v DESC, 3""").fetchall():
        if v:
            lugares[lugar].setdefault(str(ano), {}).setdefault("q", []).append([grupo, v])
    for ano, v in con.execute(f"SELECT ano, CAST(round(sum(valor)) AS BIGINT) FROM p WHERE codigo = '{BANCO_DO_BRASIL}' GROUP BY ano").fetchall():
        lugares["53"].setdefault(str(ano), {})["b"] = v
    juntos: dict[str, dict] = defaultdict(dict)
    for k, v in lugares.items():
        juntos[k[:4]][k] = v
    saida |= {f"lugar/{k}.json": v for k, v in juntos.items()}

    saida["estaduais.json"] = [[p["nome"], p["uf"], p["cargo"], f"/politicos/{p['uf'].lower()}/{p['slug']}"] for p in politicos
                               if p["casa"] in ("assembleia", "governo") and p["atual"]]
    grupos = {str(a): {t: v for t, v in x} for a, x in _grupos(con).items()}
    sem = {str(a): v for a, v in con.execute("SELECT ano, CAST(round(sum(valor)) AS BIGINT) FROM y WHERE i IS NULL GROUP BY ano").fetchall()}
    saida["meta.json"] = {"anos": anos, "ano_fechado": resumo["ano"], "ate_o_mes": {str(a): m for a, m in con.execute("SELECT ano, max(mes) FROM p GROUP BY ano ORDER BY ano").fetchall()},
                          "carga": carga, "mesma_carga_do_site": mesma, "de_grupo": grupos, "sem_autor": sem}
    return saida, avisos


def _grupos(con: duckdb.DuckDBPyConnection) -> dict[int, list]:
    d = defaultdict(list)
    for a, t, v in con.execute("SELECT ano, tipo, CAST(round(sum(valor)) AS BIGINT) FROM p WHERE tipo NOT IN ('Individual', 'Pix') GROUP BY ALL ORDER BY ano, tipo").fetchall():
        d[a].append((t, v))
    return d


def gravar(arquivos: dict[str, object], pasta: Path) -> int:
    """Confere que não há CPF nem contato de ninguém e grava; os arquivos de uma geração anterior saem."""
    for nome, dados in arquivos.items():
        conferir_json(dados, nome)
        contatos.conferir_json(dados, nome)
    for velho in pasta.rglob("*.json"):
        if str(velho.relative_to(pasta)) not in arquivos:
            velho.unlink()
    n = 0
    for nome, dados in arquivos.items():
        destino = pasta / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
        destino.write_text(texto, encoding="utf-8")
        n += len(texto.encode())
    return n


def main() -> None:
    p = argparse.ArgumentParser(prog="mcp-emendas", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cadastro", action="store_true", help="só refaz a lista de deputados e senadores, em pipeline/referencia")
    p.add_argument("--parquet", type=Path, help="usa este arquivo de pagamentos em vez de baixar o público")
    p.add_argument("--saida", type=Path, default=SAIDA)
    args = p.parse_args()
    if args.cadastro:
        doc = baixar_cadastro()
        conferir_json(doc, CADASTRO.name)
        CADASTRO.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"') + "\n", encoding="utf-8")
        print(f"saída: {CADASTRO.relative_to(c.RAIZ)} ({len(doc['pessoas'])} pessoas)")
        return
    ler = lambda arq: json.loads(arq.read_text(encoding="utf-8"))
    resumo = ler(RESUMO)
    with tempfile.TemporaryDirectory() as d:
        parquet, carga = args.parquet, None
        if not parquet:
            parquet = Path(d) / "pagamentos.parquet"
            carga = baixar_parquet(resumo["pagamentos"], parquet)
        arquivos, avisos = gerar(parquet, resumo, ler(CADASTRO), ler(POLITICOS)["politicos"], carga)
    bytes_ = gravar(arquivos, args.saida)
    for a in avisos:
        print(f"aviso: {a}")
    n = Counter(k.split("/")[0] if "/" in k else "outros" for k in arquivos)
    print(f"emendas por político: {', '.join(f'{v} de {k}' for k, v in n.items())}; {bytes_ / 1e6:.1f} MB; "
          f"{'mesma carga' if arquivos['meta.json']['mesma_carga_do_site'] else 'carga diferente da'} do site")


if __name__ == "__main__":
    main()
