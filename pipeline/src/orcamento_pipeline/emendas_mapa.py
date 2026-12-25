"""O mapa das emendas (/emendas/mapa): bolhas por município, retratos dos parlamentares e as emendas de
cada cidade, uma a uma.

    uv run emendas-mapa                # tudo, a partir dos Parquets do explorador (depois, uv run espelho)
    uv run emendas-mapa --sem-fotos    # idem, sem baixar fotos novas (usa as que já estão no cache)
    uv run emendas-mapa --sem-baixar   # só copia o resumo versionado (publicação automática)
    uv run emendas-mapa --versao       # só escreve a versão que os Parquets de agora dariam (o workflow semanal compara)

Lê data/publico/emendas-pagamentos.parquet e emendas-textos.parquet (gravados por `uv run
explorador-emendas`, à mão) e o cadastro de deputados e senadores das APIs abertas da Câmara e do
Senado (legislaturas 55 a 57), para casar cada autor com a foto oficial.

Saída em data/publico/emendas-mapa/<versão>/ (o espelho leva para explorador/emendas-mapa/ no bucket;
a versão vem do conteúdo dos Parquets e do FORMATO dos arquivos, e o cache nunca mistura duas cargas):
- municipios.json   {"anos", "mun": {ibge: {n, a, u, s: [R$ mil por ano], st: {tipo: [por ano]},
                     ar: [[área, R$ mil]×3], au: [[autor, R$ mil]×3], t: [[tipo, R$ mil]], ap: [[parlamentar, R$ mil]×3]}}}
                     n é o nome oficial (IBGE); a só vem quando a página da cidade no site usa outro ("Açu", no IBGE "Assú"):
                     é com ele que o mapa monta o link, e a busca acha pelos dois
- autores.json      {autor: {foto: "fotos/<slug>.jpg", casa, partido, uf}}, só quem casou com o cadastro
- por-autor.json    {"ibges": [...], "anos": [...], "autores": {autor: {tipo, t, p: [[i_mun, i_ano, R$ mil], ...]}}}
- mun/<ibge>.json   [[emenda, autor, tipo, ano_inicial, ano_final, R$ mil, favorecido, área, objeto, por_ano], ...],
                     uma linha para cada favorecido de cada emenda. O objeto é o do próprio favorecido: texto, null (sem objeto
                     informado) ou [[objeto ou null, R$ mil previstos], ...] quando nenhum vale para o total. O por_ano só
                     vem quando a emenda foi paga em mais de um ano: {ano: R$ mil}, para a lista de um ano não somar os outros
- fotos/<slug>.jpg  as fotos oficiais, copiadas (o site nunca aponta para a Câmara ou o Senado)
- mini/<slug>.jpg   as mesmas, quadradas e pequenas (MINI px), para os rostos do mapa e das listas
- rostos-uf.json e rostos-mun.json   quem mais mandou em cada ano para cada estado (os três maiores) e cada cidade (o maior):
                     {"autores": [...], "lugares": {lugar: {tipo: [[[i_autor, R$ mil], ...] por ano, e no fim a soma dos anos]}}};
                     tipo "" (Individual e Pix juntos), "Individual" ou "Pix". Só quem tem foto. O estado não conta Brasília, como o mapa
e um resumo pequeno em site/public/data/emendas-mapa/resumo.json (cópia em pipeline/referencia/), com o
endereço da versão no bucket, que a página lê no build. Localmente, um link simbólico em
site/public/data/emendas-mapa/<versão> aponta para a pasta gerada, para o servidor de desenvolvimento.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import unicodedata
import urllib.request
from collections import defaultdict
from decimal import Decimal
from itertools import groupby
from pathlib import Path

import duckdb
from PIL import Image

from . import cidades as c
from . import contatos
from .cpf import conferir_parquet
from .fichas_emendas import versao
from .nomes_ibge import nomes_ibge

PUBLICO = c.RAIZ / "data" / "publico"
PAGAMENTOS = PUBLICO / "emendas-pagamentos.parquet"
TEXTOS = PUBLICO / "emendas-textos.parquet"
SAIDA = PUBLICO / "emendas-mapa"
CACHE_FOTOS = c.RAIZ / "data" / "raw" / "parlamentares"
NOMES_SITE = c.RAIZ / "site" / "public" / "data" / "mapa" / "nomes.json"   # os nomes das páginas de cidade (mapa.py)
SAIDA_RESUMO = c.RAIZ / "site" / "public" / "data" / "emendas-mapa" / "resumo.json"
REFERENCIA_RESUMO = c.RAIZ / "pipeline" / "referencia" / "emendas-mapa-resumo.json"
URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-mapa"
LEGISLATURAS = (55, 56, 57)   # 2015–2019, 2019–2023, 2023–2027
PESSOA = ("Individual", "Pix")   # os tipos de emenda que têm um parlamentar por autor
DF = "5300108"
MINI = 128   # o lado da foto pequena, em pixels: o rosto aparece com 28 a 60 px, e a tela do celular tem 2 a 3 pixels por px
FORMATO = 5   # aumente quando mudar o que vai nos arquivos do mapa sem mudar os Parquets (5: o nome oficial das cidades)
SEM_NUMERO = "Sem informação"   # o "número" dos pagamentos que a CGU publica sem dizer a emenda
FOLGA = 1.05   # o pago pode passar um pouco do previsto (rendimento, arredondamento) sem que falte plano
# O campo do objeto preenchido sem objeto nenhum.
SEM_OBJETO = "(comparavel(objeto) IN ('', 'SEM INFORMACAO') OR comparavel(objeto) LIKE 'CONVENIO AGUARDANDO DETALHAMENTO%')"
UA = {"User-Agent": "orcamento-brasileiro (github.com/orcamento-brasileiro/orcamento-brasileiro)", "Accept": "application/json"}


def chave(nome: str) -> str:
    """Nome comparável: sem acento, sem pontuação, minúsculo, sem o "Dep."/"Sen." que o Portal às vezes põe."""
    n = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    n = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z ]", " ", n)).strip().lower()
    return re.sub(r"^(dep|sen|deputad[oa]|senador[a]?) ", "", n)


def slug(nome: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", chave(nome)).strip("-") or "sem-nome"


def baixar_json(url: str, nome: str) -> dict:
    CACHE_FOTOS.mkdir(parents=True, exist_ok=True)
    arq = CACHE_FOTOS / nome
    if not arq.exists():
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            arq.write_bytes(r.read())
    return json.loads(arq.read_text(encoding="utf-8"))


def uf_do_mandato(p: dict) -> str | None:
    """O estado do senador pelo mandato: o Senado só preenche o campo principal de parte deles."""
    m = (p.get("Mandatos") or {}).get("Mandato") or []
    return next((x["UfParlamentar"] for x in (m if isinstance(m, list) else [m]) if x.get("UfParlamentar")), None)


def cadastro() -> dict[str, dict]:
    """Deputados e senadores das legislaturas recentes, por nome comparável (nome de urna e nome civil).

    Se a Câmara ou o Senado não responde, vale o que o mapa no ar já sabe dos parlamentares daquela casa: em 23/12/2026 a
    Câmara não respondeu ao GitHub duas vezes seguidas, e a carga inteira parava por isso. Só o autor novo fica sem rosto."""
    pessoas: dict[str, dict] = {}
    for casa, ler in (("Câmara", da_camara), ("Senado", do_senado)):
        try:
            novas = ler()
        except OSError as e:
            print(f"::warning::Dados abertos ({casa}) sem resposta ({e}): fotos, partidos e estados vêm do mapa no ar")
            novas = do_mapa_no_ar(casa)
        for nome, reg in novas.items():
            pessoas.setdefault(nome, reg)
    return pessoas


def do_mapa_no_ar(casa: str) -> dict[str, dict]:
    base = json.loads(REFERENCIA_RESUMO.read_text(encoding="utf-8"))["base"]
    with urllib.request.urlopen(urllib.request.Request(f"{base}/autores.json", headers=UA), timeout=60) as r:
        no_ar = json.load(r)
    return {chave(autor): {"nome": autor, "foto": f"{base}/{d['foto']}", "partido": d["partido"], "uf": d["uf"], "casa": casa}
            for autor, d in no_ar.items() if d["casa"] == casa and d["foto"]}


def da_camara() -> dict[str, dict]:
    pessoas: dict[str, dict] = {}
    for leg in LEGISLATURAS:
        pag, url = 1, f"https://dadosabertos.camara.leg.br/api/v2/deputados?idLegislatura={leg}&itens=100"
        while url:
            doc = baixar_json(url, f"camara-{leg}-{pag}.json")
            for d in doc["dados"]:
                pessoas.setdefault(chave(d["nome"]), {"nome": d["nome"], "foto": d["urlFoto"], "partido": d.get("siglaPartido"),
                                                       "uf": d.get("siglaUf"), "casa": "Câmara"})
            url = next((l["href"] for l in doc["links"] if l["rel"] == "next"), None)
            pag += 1
    return pessoas


def do_senado() -> dict[str, dict]:
    pessoas: dict[str, dict] = {}
    for leg in LEGISLATURAS:
        doc = baixar_json(f"https://legis.senado.leg.br/dadosabertos/senador/lista/legislatura/{leg}.json", f"senado-{leg}.json")
        raiz = doc.get("ListaParlamentarLegislatura", doc).get("Parlamentares", {})
        lista = raiz.get("Parlamentar", []) if isinstance(raiz, dict) else raiz
        for p in lista if isinstance(lista, list) else [lista]:
            i = p.get("IdentificacaoParlamentar", {})
            if not i.get("NomeParlamentar"):
                continue
            reg = {"nome": i["NomeParlamentar"], "foto": (i.get("UrlFotoParlamentar") or "").replace("http://", "https://"),
                   "partido": i.get("SiglaPartidoParlamentar"), "uf": i.get("UfParlamentar") or uf_do_mandato(p), "casa": "Senado"}
            # O nome de urna e o nome civil entram os dois: a emenda ora traz um, ora o outro.
            for n in (i["NomeParlamentar"], i.get("NomeCompletoParlamentar") or ""):
                if n:
                    pessoas.setdefault(chave(n), reg)
    return pessoas


def baixar_foto(url: str, destino: Path) -> bool:
    """Copia a foto oficial para o cache (uma vez) e de lá para a saída. Falha vira "sem foto", não erro."""
    cache = CACHE_FOTOS / "fotos" / destino.name
    if not cache.exists():
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=60) as r:
                dados = r.read()
            if len(dados) < 1000:
                return False
            cache.write_bytes(dados)
        except Exception:
            return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cache, destino)
    return True


def titulo(s: str | None) -> str | None:
    """Favorecido e objeto vêm em CAIXA ALTA; baixa para título simples, sem pretensão de acerto total."""
    if not s:
        return s
    s = s.strip()
    if s != s.upper():
        return s
    pequenas = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "as", "os", "ao", "no", "na", "nos", "nas", "com", "por"}
    siglas = {"sus", "upa", "ubs", "mac", "ltda", "eireli", "me", "epp", "sa", "s/a", "caps", "samu", "esf"}
    out = []
    for i, w in enumerate(s.lower().split()):
        out.append(w if (w in pequenas and i) else (w.upper() if w in siglas else w.capitalize()))
    return " ".join(out)


def objeto_do_favorecido(planos: list[dict] | None, pago: float) -> str | list | None:
    """O que dizer do dinheiro que UM favorecido recebeu de UMA emenda, a partir dos planos dele nela.

    - None: não há plano dele, ou o plano dele não diz o objeto ("Sem objeto informado" na tela);
    - texto: um objeto só, que vale para tudo o que ele recebeu;
    - [[objeto ou None, R$ mil previstos], ...]: mais de um objeto, ou um só que não cobre o que foi pago. Nenhum
      deles vale sozinho para o total, então vão todos, cada um com o seu valor."""
    planos = sorted(planos or [], key=lambda p: -(p["previsto"] or 0))
    if not any(p["objeto"] for p in planos):
        return None
    previsto = sum(p["previsto"] or 0 for p in planos)
    if len(planos) == 1 and (not previsto or pago <= previsto * FOLGA):
        return titulo(planos[0]["objeto"])
    return [[titulo(p["objeto"]), round((p["previsto"] or 0) / 1e3)] for p in planos]


def linhas_das_cidades(con: duckdb.DuckDBPyConnection, pagamentos: Path, textos: Path) -> list[tuple]:
    """(ibge, emenda, autor, tipo, ano_inicial, ano_final, R$ mil, favorecido, área, objeto, por_ano), por cidade e da
    maior para a menor: uma linha para cada favorecido de cada emenda, com o valor e o objeto dele.

    Uma emenda pode ir para dezenas de favorecidos, cada um com o seu plano. O objeto é ligado por emenda E favorecido:
    - pelo CNPJ, nos planos das emendas Pix e nas parcerias;
    - pelo nome, nos convênios, que a CGU publica sem CNPJ. Nome repetido ("Fundo Municipal de Saúde", "Município de
      Bom Jesus") não basta: se dois favorecidos da emenda têm o mesmo nome, ou se o nome é de mais de um CNPJ no país
      e o pagamento passa do convênio, fica sem objeto. Melhor não dizer do que dizer o de outro."""
    con.execute("""CREATE OR REPLACE MACRO comparavel(s) AS
        trim(regexp_replace(upper(strip_accents(coalesce(s, ''))), '[^A-Z0-9]+', ' ', 'g'))""")
    # Valores em DECIMAL: a soma sai igual em toda execução, e com ela a ordem e o arredondamento das linhas.
    con.execute(f"""CREATE OR REPLACE TEMP TABLE pago AS
        SELECT * REPLACE (valor::DECIMAL(18, 2) AS valor), coalesce(nullif(codigo, ''), favorecido) AS quem, comparavel(favorecido) AS nome
        FROM read_parquet('{pagamentos}') WHERE valor > 0""")
    # Um objeto repetido em vários planos do mesmo beneficiário é um objeto só, com a soma dos valores. O plano de emenda Pix
    # que o governo não liberou fica de fora: o dinheiro que a cidade recebeu veio por outro (explorador_emendas.py).
    con.execute(f"""CREATE OR REPLACE TEMP TABLE plano AS
        SELECT emenda, codigo, comparavel(beneficiario) AS nome,
               CASE WHEN {SEM_OBJETO} THEN '' ELSE comparavel(objeto) END AS chave,
               CASE WHEN {SEM_OBJETO} THEN NULL ELSE arg_max(objeto, (valor, objeto)) END AS objeto, sum(valor) AS previsto
        FROM (SELECT * REPLACE (coalesce(codigo, '') AS codigo, coalesce(valor, 0)::DECIMAL(18, 2) AS valor) FROM read_parquet('{textos}') WHERE situacao = '')
        GROUP BY emenda, 2, 3, 4, {SEM_OBJETO}""")
    con.execute(f"""CREATE OR REPLACE TEMP TABLE ligado AS
        WITH quem AS (SELECT emenda, quem, codigo, sum(valor) AS total FROM pago WHERE emenda <> '{SEM_NUMERO}' GROUP BY ALL),
             nomes AS (SELECT DISTINCT emenda, quem, nome FROM pago WHERE emenda <> '{SEM_NUMERO}' AND nome <> ''),
             na_emenda AS (SELECT emenda, nome, count(DISTINCT quem) AS n FROM nomes GROUP BY ALL),
             no_pais AS (SELECT nome, count(DISTINCT left(codigo, 8)) AS n FROM pago WHERE codigo <> '' GROUP BY nome),
             convenio AS (SELECT emenda, nome, sum(previsto) AS total FROM plano WHERE codigo = '' GROUP BY ALL)
        SELECT q.emenda, q.quem, q.total, t.chave, t.objeto, t.previsto
          FROM quem q JOIN plano t ON t.emenda = q.emenda AND t.codigo = q.codigo WHERE q.codigo <> ''
        UNION ALL
        SELECT q.emenda, q.quem, q.total, t.chave, t.objeto, t.previsto
          FROM quem q JOIN nomes n USING (emenda, quem) JOIN na_emenda e USING (emenda, nome) JOIN convenio c USING (emenda, nome)
          JOIN plano t ON t.emenda = n.emenda AND t.nome = n.nome AND t.codigo = ''
          LEFT JOIN no_pais b ON b.nome = n.nome
          WHERE e.n = 1 AND (coalesce(b.n, 1) = 1 OR q.total <= c.total * {FOLGA})""")
    con.execute("""CREATE OR REPLACE TEMP TABLE objetos AS
        SELECT emenda, quem, any_value(total)::DOUBLE AS total, list({'objeto': objeto, 'previsto': previsto::DOUBLE} ORDER BY previsto DESC, objeto) AS planos
        FROM (SELECT emenda, quem, any_value(total) AS total, chave, max(objeto) AS objeto, sum(previsto) AS previsto
              FROM ligado GROUP BY emenda, quem, chave)
        GROUP BY emenda, quem""")
    # Pagamento sem número de emenda não é uma emenda: agrupa por autor e favorecido, e não ganha objeto.
    regs = con.execute(f"""
        SELECT ibge, emenda, autor, tipo, a0, a1, mil, favorecido, area, total, planos, pagos FROM (
          SELECT ibge, emenda, quem, arg_max(autor, (valor, autor)) AS autor, arg_max(tipo, (valor, tipo)) AS tipo, min(ano) AS a0, max(ano) AS a1,
                 round(sum(valor) / 1e3)::BIGINT AS mil, sum(valor) AS reais,
                 arg_max(favorecido, (valor, favorecido)) AS favorecido, arg_max(area, (valor, area)) AS area,
                 CASE WHEN min(ano) < max(ano) THEN list({{'ano': ano, 'valor': valor}}) END AS pagos
          FROM pago WHERE ibge IS NOT NULL AND ibge <> ''
          GROUP BY ibge, emenda, quem, CASE WHEN emenda = '{SEM_NUMERO}' THEN autor ELSE '' END)
        LEFT JOIN objetos USING (emenda, quem)
        ORDER BY ibge, reais DESC, emenda, favorecido, autor, quem""").fetchall()
    return [(*r[:6], int(r[6]), titulo(r[7]), r[8], objeto_do_favorecido(r[10], r[9] or 0), por_ano(r[11])) for r in regs]


def por_ano(pagos: list[dict] | None) -> dict[str, int] | None:
    """{ano: R$ mil} de uma emenda paga em mais de um ano; None quando foi num ano só (vale o total)."""
    if not pagos:
        return None
    soma: dict[int, Decimal] = defaultdict(Decimal)
    for p in pagos:
        soma[p["ano"]] += p["valor"]
    return {str(a): round(v / 1000) for a, v in sorted(soma.items())}


def rostos(con, nivel: str, com_foto: set[str], anos: list[int]) -> dict:
    """Quem mais mandou para cada estado (nivel "uf") ou cada cidade ("mun"), ano a ano (e na soma), entre os parlamentares com foto. O valor é o
    que aquela pessoa mandou para o lugar, nunca o total do lugar."""
    quando = {a: i for i, a in enumerate(anos)}
    con.execute("CREATE OR REPLACE TEMP TABLE com_foto (autor VARCHAR)")
    if com_foto:
        con.executemany("INSERT INTO com_foto VALUES (?)", [[a] for a in sorted(com_foto)])
    coluna, onde, n = {"uf": ("uf", f"AND ibge <> '{DF}'", 3), "mun": ("ibge", "", 1)}[nivel]
    autores: dict[str, int] = {}
    lugares: dict[str, dict] = {}
    # GROUPING SETS: o ano e a soma dos anos; cada tipo e os dois juntos. Empate: o nome, para a saída não variar.
    for lugar, tipo, ano, autor, val in con.sql(f"""
        SELECT lugar, tipo, ano, autor, v FROM (
          SELECT {coluna} AS lugar, tipo, ano, autor, sum(valor) AS v,
                 row_number() OVER (PARTITION BY {coluna}, grouping(tipo), tipo, grouping(ano), ano ORDER BY sum(valor) DESC, autor) AS r
          FROM p SEMI JOIN com_foto USING (autor)
          WHERE tipo IN {PESSOA} AND {coluna} IS NOT NULL {onde}
          GROUP BY GROUPING SETS (({coluna}, tipo, ano, autor), ({coluna}, tipo, autor), ({coluna}, ano, autor), ({coluna}, autor)))
        WHERE r <= {n} AND round(v / 1e3) > 0 ORDER BY lugar, tipo NULLS FIRST, ano NULLS LAST, r""").fetchall():
        linha = lugares.setdefault(lugar, {}).setdefault(tipo or "", [[] for _ in range(len(anos) + 1)])
        linha[len(anos) if ano is None else quando[ano]].append([autores.setdefault(autor, len(autores)), round(val / 1e3)])
    return {"autores": list(autores), "lugares": lugares}


def foto_pequena(origem: Path, destino: Path) -> None:
    """A foto oficial é um retrato em pé: o quadrado do alto pega o rosto."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(origem) as im:
        lado = min(im.size)
        x = (im.width - lado) // 2
        im.convert("RGB").crop((x, 0, x + lado, lado)).resize((MINI, MINI), Image.Resampling.LANCZOS).save(destino, quality=80, optimize=True)


def nomes_das_cidades(escritos: dict[str, tuple[str, str]], oficiais: dict[str, str], site: dict[str, str]) -> dict[str, dict]:
    """{ibge: {n: nome oficial, a: nome na página da cidade, se for outro, u: UF}}. `escritos` é {ibge: (nome da base, UF)}:
    o nome da base, muitas vezes sem acento, só vale para um código que o IBGE não tenha."""
    saida = {}
    for ibge, (escrito, uf) in escritos.items():
        n = oficiais.get(ibge) or escrito
        a = site.get(ibge)
        saida[ibge] = {"n": n, **({"a": a} if a and a != n else {}), "u": uf}
    return saida


def versao_do_mapa() -> str:
    """A pasta no bucket fica em cache para sempre: muda com os Parquets e também com o FORMATO dos arquivos daqui."""
    return hashlib.sha1(f"{versao(PAGAMENTOS, TEXTOS)}|{FORMATO}".encode()).hexdigest()[:10]


def gerar(sem_fotos: bool) -> dict:
    v = versao_do_mapa()
    pasta = SAIDA / v
    if pasta.exists():
        shutil.rmtree(pasta)
    (pasta / "mun").mkdir(parents=True)
    con = duckdb.connect()
    con.execute(f"CREATE VIEW p AS SELECT * FROM '{PAGAMENTOS}' WHERE ibge IS NOT NULL AND ibge <> '' AND valor > 0")
    anos = [a for (a,) in con.sql("SELECT DISTINCT ano FROM p ORDER BY 1").fetchall()]
    i_ano = {a: i for i, a in enumerate(anos)}

    # ---- municipios.json
    serie: dict[str, dict] = defaultdict(dict)
    for ibge, ano, val in con.sql("SELECT ibge, ano, sum(valor) FROM p GROUP BY 1, 2").fetchall():
        serie[ibge][ano] = round(val / 1e3)
    por_tipo: dict[str, dict] = defaultdict(lambda: defaultdict(dict))
    for ibge, tipo, ano, val in con.sql("SELECT ibge, tipo, ano, sum(valor) FROM p GROUP BY 1, 2, 3").fetchall():
        por_tipo[ibge][tipo][ano] = round(val / 1e3)
    nome = nomes_das_cidades({i: (n, u) for i, n, u in con.sql("SELECT ibge, mode(municipio), mode(uf) FROM p GROUP BY 1").fetchall()}, nomes_ibge(),
                             {i: n for i, (n, _) in json.loads(NOMES_SITE.read_text(encoding="utf-8"))["mun"].items()})

    def topn(coluna: str, n: int, onde: str = "") -> dict[str, list]:
        r: dict[str, list] = defaultdict(list)
        for ibge, k, val in con.sql(f"""
            SELECT ibge, {coluna}, valor FROM (
              SELECT ibge, {coluna}, sum(valor) AS valor,
                     row_number() OVER (PARTITION BY ibge ORDER BY sum(valor) DESC) AS r
              FROM p {onde} GROUP BY 1, 2) WHERE r <= {n}""").fetchall():
            r[ibge].append([k, round(val / 1e3)])
        return r

    areas, autores, tipos = topn("area", 3), topn("autor", 3), topn("tipo", 5)
    # O maior autor de um município quase nunca é gente (é o relator-geral, uma comissão, uma bancada):
    # os três maiores parlamentares vão à parte, para os retratos.
    pessoas = topn("autor", 3, f"WHERE tipo IN {PESSOA} AND autor <> 'Sem Informação'")
    mun = {}
    for ibge, por_ano in serie.items():
        mun[ibge] = {**nome[ibge], "s": [por_ano.get(a, 0) for a in anos],
                     "st": {t: [s.get(a, 0) for a in anos] for t, s in por_tipo[ibge].items()},
                     "ar": areas.get(ibge, []), "au": autores.get(ibge, []), "t": tipos.get(ibge, []), "ap": pessoas.get(ibge, [])}
    (pasta / "municipios.json").write_text(json.dumps({"anos": anos, "unidade": "R$ mil", "mun": mun}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---- autores.json: quem casou com o cadastro, com a foto copiada
    pessoas_cad = cadastro()
    autores_pessoa = con.sql(f"SELECT autor, sum(valor) FROM p WHERE tipo IN {PESSOA} AND autor <> 'Sem Informação' GROUP BY 1 ORDER BY 2 DESC").fetchall()
    casados, valor_ok, valor_total = {}, 0.0, 0.0
    for autor, val in autores_pessoa:
        valor_total += val
        reg = pessoas_cad.get(chave(autor))
        if not reg or not reg["foto"]:
            continue
        destino = pasta / "fotos" / f"{slug(autor)}.jpg"
        tem_foto = (not sem_fotos and baixar_foto(reg["foto"], destino)) or (sem_fotos and baixar_foto_do_cache(destino))
        casados[autor] = {"foto": f"fotos/{destino.name}" if tem_foto else None, "casa": reg["casa"], "partido": reg["partido"], "uf": reg["uf"]}
        if tem_foto:
            valor_ok += val
            foto_pequena(destino, pasta / "mini" / destino.name)
    (pasta / "autores.json").write_text(json.dumps(casados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---- rostos-uf.json e rostos-mun.json: o parlamentar que mais mandou para cada lugar, no ano escolhido
    com_retrato = {a for a, r in casados.items() if r["foto"]}
    for nivel in ("uf", "mun"):
        (pasta / f"rostos-{nivel}.json").write_text(json.dumps(rostos(con, nivel, com_retrato, anos), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---- por-autor.json: onde cada autor pagou, por ano (o filtro "só este parlamentar")
    ibges = sorted(serie)
    i_mun = {k: i for i, k in enumerate(ibges)}
    por_autor: dict[str, dict] = {}
    for autor, ibge, ano, val in con.sql("SELECT autor, ibge, ano, sum(valor) FROM p GROUP BY 1, 2, 3").fetchall():
        por_autor.setdefault(autor, {"p": []})["p"].append([i_mun[ibge], i_ano[ano], round(val / 1e3)])
    for autor, tipo, total in con.sql("""
            SELECT autor, arg_max(tipo, v), sum(v) FROM (SELECT autor, tipo, sum(valor) AS v FROM p GROUP BY 1, 2) GROUP BY autor""").fetchall():
        por_autor[autor]["tipo"] = tipo
        por_autor[autor]["t"] = round(total / 1e3)
    for a in por_autor.values():
        a["p"].sort(key=lambda x: -x[2])
    (pasta / "por-autor.json").write_text(json.dumps({"ibges": ibges, "anos": anos, "unidade": "R$ mil", "autores": por_autor},
                                                     ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # ---- mun/<ibge>.json: as emendas de cada município, uma linha para cada um que recebeu
    n_emendas = 0
    for ibge, grupo in groupby(linhas_das_cidades(con, PAGAMENTOS, TEXTOS), key=lambda l: l[0]):
        linhas = [list(l[1:]) for l in grupo]
        (pasta / "mun" / f"{ibge}.json").write_text(json.dumps(linhas, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # A mesma emenda pode ter várias linhas (um favorecido em cada); o pagamento sem número conta um a um.
        n_emendas += len({l[0] for l in linhas if l[0] != SEM_NUMERO}) + sum(1 for l in linhas if l[0] == SEM_NUMERO)

    total = round(sum(v for s in serie.values() for v in s.values()))
    com_foto = sum(1 for a in casados.values() if a["foto"])
    resumo = {"versao": v, "base": f"{URL}/{v}", "anos": anos, "unidade": "R$ mil",
              "municipios": len(mun), "emendas": n_emendas, "total_mil": total,
              "brasilia_mil": sum(serie.get(DF, {}).values()),
              "parlamentares": {"autores": len(autores_pessoa), "com_foto": com_foto, "valor_com_foto": round(valor_ok / valor_total, 3) if valor_total else 0},
              "fonte": "Controladoria-Geral da União, Portal da Transparência: emendas parlamentares, pagamentos por favorecido; "
                       "Ministério da Saúde, Fundo Nacional de Saúde: destino da saúde paga pelo Banco do Brasil até 2024; "
                       "fotos e dados dos parlamentares: Câmara dos Deputados e Senado Federal (dados abertos)"}
    tam = sum(f.stat().st_size for f in pasta.rglob("*") if f.is_file())
    print(f"versão {v}: {len(mun)} municípios · {n_emendas} emendas · {len(autores_pessoa)} parlamentares, {com_foto} com foto "
          f"({resumo['parlamentares']['valor_com_foto']:.1%} do valor) · {tam / 1e6:.0f} MB em {pasta.relative_to(c.RAIZ)}")
    return resumo


def baixar_foto_do_cache(destino: Path) -> bool:
    cache = CACHE_FOTOS / "fotos" / destino.name
    if not cache.exists():
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cache, destino)
    return True


def ligar_para_desenvolvimento(v: str) -> None:
    """site/public/data/emendas-mapa/<versão> → data/publico/emendas-mapa/<versão>: o servidor de desenvolvimento
    serve a pasta gerada no mesmo caminho que o site usa quando não há bucket. A pasta é ignorada pelo git."""
    alvo = SAIDA_RESUMO.parent / v
    if alvo.is_symlink() or alvo.exists():
        return
    alvo.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(os.path.relpath(SAIDA / v, alvo.parent), alvo)


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-mapa", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="só copia o resumo da referência (publicação automática)")
    p.add_argument("--sem-fotos", action="store_true", help="não baixa fotos novas; usa só as do cache")
    p.add_argument("--versao", action="store_true", help="só escreve a versão que sairia, sem gerar nada")
    args = p.parse_args()
    if args.sem_baixar:
        if REFERENCIA_RESUMO.exists():
            SAIDA_RESUMO.parent.mkdir(parents=True, exist_ok=True)
            SAIDA_RESUMO.write_text(REFERENCIA_RESUMO.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"saída: {SAIDA_RESUMO.relative_to(c.RAIZ)} (cópia da referência)")
        return
    if not PAGAMENTOS.exists() or not TEXTOS.exists():
        raise SystemExit("faltam data/publico/emendas-pagamentos.parquet e emendas-textos.parquet: rode `uv run explorador-emendas` antes")
    if args.versao:
        print(versao_do_mapa())
        return
    if not NOMES_SITE.exists():
        raise SystemExit("falta site/public/data/mapa/nomes.json: rode `uv run mapa` ou baixe de orcamentobrasileiro.com.br/data/mapa/nomes.json")
    for conferir in (conferir_parquet, contatos.conferir_parquet):
        conferir(PAGAMENTOS, TEXTOS)   # o mapa repete os nomes e os objetos deles
    resumo = gerar(args.sem_fotos)
    for alvo in (SAIDA_RESUMO, REFERENCIA_RESUMO):
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text(json.dumps(resumo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ligar_para_desenvolvimento(resumo["versao"])
    print(f"saída: {REFERENCIA_RESUMO.relative_to(c.RAIZ)} · depois, `uv run espelho` leva a pasta para o bucket")


if __name__ == "__main__":
    main()
