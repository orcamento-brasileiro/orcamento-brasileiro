"""Análise: de cada R$ 100 da folha de cada ministério, quanto vai para quem já saiu do serviço (aposentados,
militares da reserva e pensionistas).

    uv run analise-folha-ministerios              # orçamento, relatório do Tesouro e folha do último dezembro
    uv run analise-folha-ministerios --sem-folha  # não baixa a folha (nove zips, ~200 MB): fica a que já foi somada
    uv run analise-folha-ministerios --so-cache   # não acessa a rede: orçamento do cache, o resto da última rodada

Fontes:
- Portal da Transparência, orçamento da despesa (o mesmo do Explorer): o que cada órgão do Poder Executivo pagou
  ("realizado") no grupo de despesa 1, pessoal e encargos sociais. O elemento 01 são aposentadorias, reserva e
  reformas; o 03, pensões; o resto fica como ativa.
- Tesouro Nacional, Relatório de Gestão Fiscal da União (Anexo 1, API do SICONFI), 3º quadrimestre: a despesa com
  pessoal de cada órgão do Legislativo, do Judiciário, do Ministério Público e da Defensoria, que o Portal não traz.
- Tesouro Nacional, Relatório Resumido da Execução Orçamentária (Anexo 4.2): contribuição e benefícios dos
  servidores civis (a mesma leitura de defesa.py).
- Portal da Transparência, download de dados dos servidores (nove zips do mês: servidores, aposentados e
  pensionistas do SIAPE, do Banco Central e das Forças Armadas). Trazem nome e CPF parcial: são lidos linha a linha
  de dentro do zip, somados, e o zip é apagado. Em data/raw/folha-federal/ ficam só as somas.

Três escolhas que mudam a conta (analises/folha-ministerios/README.md explica cada uma):
1. Sai a ação 09HB, a contribuição do governo como empregador ao regime dos servidores: é o governo pagando a si
   mesmo, e o dinheiro volta como aposentadoria.
2. Três unidades orçamentárias não são de nenhum ministério e viram linhas próprias: o Fundo Constitucional do
   Distrito Federal (dentro da Fazenda), os ex-territórios e a conta única de aposentados (as duas dentro da Gestão).
3. A classificação é pelo elemento de despesa, não pela ação: ações de "pessoal ativo" do fundo do DF pagam
   aposentadorias.

Saída: data/analises/folha-ministerios/resultados.json, com cópia em analises/folha-ministerios/resultados.json.
"""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
import time
import urllib.error
import urllib.parse
import zipfile
from collections import defaultdict
from datetime import date

import duckdb

from . import cidades as c
from .defesa import _normal, _rreo, ler_civis, nome_curto
from .fontes import baixar_orcamento_despesa
from .supersalarios import _get
from .supersalarios_federal import Bloqueado, _linhas, _num, _zip
from .transformar import carregar

SAIDA = c.RAIZ / "data" / "analises" / "folha-ministerios" / "resultados.json"
COPIA = c.RAIZ / "analises" / "folha-ministerios" / "resultados.json"
PASTA_ORCAMENTO = c.RAIZ / "data" / "raw" / "orcamento-despesa"
PASTA_RGF = c.RAIZ / "data" / "raw" / "siconfi" / "rgf-a01-uniao"
PASTA_FOLHA = c.RAIZ / "data" / "raw" / "folha-federal"
URL_RGF = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf"

PRIMEIRO_ANO = 2014
ELEMENTOS_FORA = {"apos": "01", "pens": "03"}   # aposentadorias, reserva e reformas; pensões
ACAO_PATRONAL = "09HB"   # contribuição da União ao regime próprio dos servidores (o governo paga a si mesmo)
# As unidades orçamentárias que ficam dentro de um ministério sem ser dele.
CONTAS = {
    "fcdf": ("73901",),                             # Fundo Constitucional do Distrito Federal (na Fazenda)
    "ex_territorios": ("73113",),                   # ex-territórios e antigo estado da Guanabara (na Gestão)
    "central": ("72146", "72225", "72140"),         # aposentados e pensionistas centralizados, desde 2025 (na Gestão)
}
# Os órgãos que foram o mesmo órgão de 2014 a 2025: só neles dá para comparar os anos.
ESTAVEIS = ("52000", "26000", "36000", "25201")
# Empresas públicas cujos empregados se aposentam pelo INSS: (órgão superior, unidade orçamentária, nome).
EMPRESAS = [("26000", "26443", "empresa dos hospitais universitários"), ("22000", "22202", "Embrapa")]
PEQUENO_BI = 0.1          # abaixo disso de pessoal, poucas pessoas mudam o resultado
SEM_APOSENTADOS = 0.005   # menos de R$ 0,50 de cada R$ 100: o órgão não tem aposentado no próprio orçamento
MUDOU = 0.5               # o órgão perdeu mais da metade dos aposentados de um ano para o outro…
MUDOU_MINIMO_BI = 0.3     # …e eles somavam pelo menos isto
ORIGEM_MINIMO_BI = 0.05   # unidade que tinha pelo menos isto de aposentados e pensões no ano anterior

PODERES = {"E": "Executivo", "L": "Legislativo", "J": "Judiciário", "M": "Ministério Público", "D": "Defensoria"}
CONTAS_RGF = {"pessoal ativo": "ativo", "obrigacoes patronais": "patronal", "aposentadorias, reserva e reformas": "apos",
              "pensoes": "pens"}
# Os ramos da Justiça com dezenas de tribunais entram somados: (trecho do nome, grupo).
RAMOS = [("eleitoral", "Justiça Eleitoral"), ("regional do trabalho", "Justiça do Trabalho"),
         ("superior do trabalho", "Justiça do Trabalho"), ("regional federal", "Justiça Federal"),
         ("justica federal", "Justiça Federal")]

ARQUIVOS_FOLHA = {"ativa": [("civis", "Servidores_SIAPE"), ("civis", "Servidores_BACEN"), ("militares", "Militares")],
                  "aposentados": [("civis", "Aposentados_SIAPE"), ("civis", "Aposentados_BACEN"),
                                  ("militares", "Reserva_Reforma_Militares")],
                  "pensionistas": [("civis", "Pensionistas_SIAPE"), ("civis", "Pensionistas_BACEN"),
                                   ("militares", "Pensionistas_DEFESA")]}
ORGAO_CENTRAL = "40806"                                  # a diretoria que paga os aposentados centralizados (SIAPE)
ORGAOS_EX_TERRITORIOS = ("40801", "40803", "40804", "40805")
EXEMPLOS = {"antigo": "26245", "novo": "26439"}          # UFRJ (1920) e Instituto Federal de São Paulo (2008)
QUANTOS_CARGOS = 12


def _bi(v: object) -> float:
    return round(float(v or 0) / 1e9, 3)


def _parte(v: float, total: float) -> float:
    return round(v / total, 4) if total > 0 else 0.0


# ---------------------------------------------------------------------------------------------------------------
# 1. O orçamento: cada órgão do Executivo


def _linha_sql() -> str:
    quando = " ".join(f"WHEN uo_cod IN ({', '.join(repr(u) for u in uos)}) THEN '{nome}'" for nome, uos in CONTAS.items())
    return f"CASE {quando} ELSE orgao_superior_cod END"


def nome_orgao(nome: str) -> str:
    """"Banco Central do Brasil - Orçamento Fiscal e Seguridade Social" → "Banco Central do Brasil"."""
    return nome_curto((nome or "").split(" - ")[0])


def grupo_do_orgao(total: float, fora: float, fora_antes: float) -> str:
    """Onde o órgão entra na página: "mudou" (os aposentados saíram do orçamento dele de um ano para o outro),
    "pequeno" (pouca folha, ou nenhum aposentado próprio) ou "comparavel". Valores em R$ bilhões."""
    if fora_antes >= MUDOU_MINIMO_BI and fora < MUDOU * fora_antes:
        return "mudou"
    if total < PEQUENO_BI or fora < SEM_APOSENTADOS * total:
        return "pequeno"
    return "comparavel"


def ler_orcamento(con: duckdb.DuckDBPyConnection, anos: list[int]) -> dict:
    """As contas do orçamento (tabela `despesa`, de transformar.carregar)."""
    ano, antes = anos[-1], anos[-2]
    pessoal = f"gnd_cod = '1' AND acao_cod <> '{ACAO_PATRONAL}'"
    apos, pens = (f"elemento_cod = '{ELEMENTOS_FORA[k]}'" for k in ("apos", "pens"))
    por: dict[tuple[int, str], tuple[str, float, float, float]] = {}
    for a, linha, nome, total, ap, pe in con.execute(f"""
            SELECT ano, {_linha_sql()} AS linha, any_value(orgao_superior), sum(realizado),
                   sum(realizado) FILTER (WHERE {apos}), sum(realizado) FILTER (WHERE {pens})
            FROM despesa WHERE {pessoal} GROUP BY ano, linha""").fetchall():
        por[(a, linha)] = (nome, float(total or 0), float(ap or 0), float(pe or 0))
    falta = [a for a in anos if not any(k[0] == a for k in por)]
    if falta:
        raise ValueError(f"orçamento: sem gasto de pessoal em {falta}")

    def soma(a: int) -> tuple[float, float, float]:
        linhas = [v for (x, _), v in por.items() if x == a]
        return sum(v[1] for v in linhas), sum(v[2] for v in linhas), sum(v[3] for v in linhas)

    total, ap, pe = soma(ano)
    patronal, sem_divida = (float(x or 0) for x in con.execute(f"""
        SELECT sum(realizado) FILTER (WHERE gnd_cod = '1' AND acao_cod = '{ACAO_PATRONAL}'),
               sum(realizado) FILTER (WHERE gnd_cod NOT IN ('2', '6'))
        FROM despesa WHERE ano = {ano}""").fetchall()[0])
    painel = {"pessoal_bi": _bi(total), "apos_bi": _bi(ap), "pens_bi": _bi(pe), "fora_bi": _bi(ap + pe),
              "ativa_bi": _bi(total - ap - pe), "apos": _parte(ap, total), "pens": _parte(pe, total),
              "fora": _parte(ap + pe, total), "patronal_bi": _bi(patronal),
              "fora_com_patronal": _parte(ap + pe, total + patronal),
              "uniao_sem_divida_bi": _bi(sem_divida), "peso": _parte(ap + pe, sem_divida),
              "peso_pessoal": _parte(total, sem_divida)}

    orgaos, contas = [], []
    for (a, linha), (nome, t, x, y) in por.items():
        if a != ano or t <= 0:
            continue
        item = {"total_bi": _bi(t), "apos": _parte(x, t), "pens": _parte(y, t), "fora": _parte(x + y, t)}
        if linha in CONTAS:
            contas.append({"id": linha, **item})
            continue
        _, t0, x0, y0 = por.get((antes, linha), ("", 0.0, 0.0, 0.0))
        grupo = grupo_do_orgao(t / 1e9, (x + y) / 1e9, (x0 + y0) / 1e9)
        item = {"cod": linha, "nome": nome_orgao(nome), "grupo": grupo, **item}
        if grupo == "mudou":
            item["antes"] = {"ano": antes, "total_bi": _bi(t0), "apos": _parte(x0, t0), "pens": _parte(y0, t0),
                             "fora": _parte(x0 + y0, t0)}
        orgaos.append(item)
    orgaos.sort(key=lambda o: (-o["fora"], -o["total_bi"]))
    contas.sort(key=lambda o: -o["fora"])

    # A conta única: de que unidades os aposentados saíram (as que tinham aposentados no ano anterior e deixaram de ter).
    especiais = ", ".join(repr(u) for uos in CONTAS.values() for u in uos)
    fora = f"elemento_cod IN ({', '.join(repr(e) for e in ELEMENTOS_FORA.values())})"
    origem = [{"uo": uo, "nome": (nome or "").strip(), "orgao": cod, "fora_antes_bi": _bi(v0), "fora_bi": _bi(v1)}
              for uo, nome, cod, v0, v1 in con.execute(f"""
                SELECT uo_cod, any_value(uo), any_value(orgao_superior_cod),
                       coalesce(sum(realizado) FILTER (WHERE ano = {antes}), 0) v0,
                       coalesce(sum(realizado) FILTER (WHERE ano = {ano}), 0) v1
                FROM despesa WHERE {pessoal} AND {fora} AND ano IN ({antes}, {ano}) AND uo_cod NOT IN ({especiais})
                GROUP BY uo_cod HAVING v0 >= {ORIGEM_MINIMO_BI * 1e9} AND v1 < {MUDOU} * v0 ORDER BY v0 DESC""").fetchall()]

    serie = []
    for a in anos:
        t, x, y = soma(a)
        serie.append({"ano": a, "pessoal_bi": _bi(t), "apos": _parte(x, t), "pens": _parte(y, t), "fora": _parte(x + y, t)})
    estaveis = []
    for cod in ESTAVEIS:
        pontos = [por.get((a, cod)) for a in (anos[0], ano)]
        if all(pontos):
            estaveis.append({"cod": cod, "nome": nome_orgao(pontos[1][0]),
                             "primeiro": _parte(pontos[0][2] + pontos[0][3], pontos[0][1]),
                             "ultimo": _parte(pontos[1][2] + pontos[1][3], pontos[1][1])})

    # De um ano para o outro: quanto cresceu a ativa e quanto cresceu a parte de quem saiu; e os salários (elementos
    # 11 e 12, vencimentos de civis e de militares), no total e na Educação.
    t0, x0, y0 = soma(antes)
    venc = {r[0]: (float(r[1] or 0), float(r[2] or 0)) for r in con.execute(f"""
        SELECT ano, sum(realizado), sum(realizado) FILTER (WHERE orgao_superior_cod = '26000')
        FROM despesa WHERE gnd_cod = '1' AND elemento_cod IN ('11', '12') AND ano IN ({antes}, {ano}) GROUP BY ano""").fetchall()}
    cresceu = {"antes": antes, "ativa": _parte(total - ap - pe, t0 - x0 - y0) - 1, "fora": _parte(ap + pe, x0 + y0) - 1}
    if antes in venc and ano in venc and venc[ano][0] > venc[antes][0]:
        cresceu["salarios_educacao"] = round(_parte(venc[ano][1], venc[antes][1]) - 1, 4)
        cresceu["parte_da_educacao"] = _parte(venc[ano][1] - venc[antes][1], venc[ano][0] - venc[antes][0])
    cresceu = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in cresceu.items()}

    empresas = []
    for cod, uo, nome in EMPRESAS:
        da_empresa = float(con.execute(
            f"SELECT sum(realizado) FROM despesa WHERE {pessoal} AND ano = {ano} AND uo_cod = '{uo}'").fetchall()[0][0] or 0)
        orgao = por.get((ano, cod))
        if orgao and da_empresa:
            empresas.append({"orgao": cod, "uo": uo, "nome": nome, "total_bi": _bi(da_empresa),
                             "fora_sem_ela": _parte(orgao[2] + orgao[3], orgao[1] - da_empresa)})
    return {"ano": ano, "anos": anos, "painel": painel, "orgaos": orgaos, "contas": contas, "origem_da_conta_unica": origem,
            "serie": serie, "estaveis": estaveis, "cresceu": cresceu, "empresas": empresas}


def baixar_orcamento(anos: list[int]) -> dict:
    csvs = [baixar_orcamento_despesa(a, PASTA_ORCAMENTO) for a in anos]   # do cache, se o Explorer já baixou
    con = duckdb.connect()
    carregar(con, csvs)
    return ler_orcamento(con, anos)


# ---------------------------------------------------------------------------------------------------------------
# 2. O relatório do Tesouro: os outros Poderes


def _rgf(ano: int, poder: str) -> list[dict]:
    """As linhas do Anexo 1 de um Poder, só com o total dos 12 meses (o Judiciário vem em várias páginas)."""
    itens, offset = [], 0
    while True:
        consulta = urllib.parse.urlencode({"an_exercicio": ano, "in_periodicidade": "Q", "nr_periodo": 3,
                                           "co_tipo_demonstrativo": "RGF", "no_anexo": "RGF-Anexo 01", "co_esfera": "U",
                                           "co_poder": poder, "id_ente": 1, "offset": offset})
        pagina = json.loads(_get(f"{URL_RGF}?{consulta}", timeout=180))
        itens += pagina["items"]
        if not pagina.get("hasMore") or not pagina["items"]:
            break
        offset += len(pagina["items"])
        time.sleep(1)
    return [{k: i.get(k) for k in ("instituicao", "rotulo", "conta", "coluna", "valor")}
            for i in itens if str(i.get("coluna") or "").upper().startswith("TOTAL (ÚLTIMOS")]


def baixar_rgf(ano: int, so_cache: bool = False) -> dict[str, list[dict]]:
    arq = PASTA_RGF / f"{ano}.json.gz"
    if arq.exists():
        return json.loads(gzip.decompress(arq.read_bytes()))
    if so_cache:
        raise FileNotFoundError(arq)
    doc = {}
    for poder in PODERES:
        doc[poder] = _rgf(ano, poder)
        time.sleep(1)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(gzip.compress(json.dumps(doc, ensure_ascii=False).encode()))
    return doc


def ramo(instituicao: str) -> str:
    """"Tribunal Regional do Trabalho - 7ª Região" → "Justiça do Trabalho"; os outros órgãos ficam com o próprio nome."""
    nome = _normal(instituicao)
    return next((grupo for trecho, grupo in RAMOS if trecho in nome), instituicao.strip())


def ler_rgf(doc: dict[str, list[dict]]) -> dict:
    """De cada órgão dos outros Poderes: a folha sem a contribuição do órgão como empregador e a parte de quem saiu.
    O Executivo sai pela mesma conta, para comparar com a do orçamento."""
    soma: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for poder, itens in doc.items():
        for i in itens:
            chave = CONTAS_RGF.get(_normal(i.get("conta")))
            if not chave:
                continue
            # No Executivo o relatório traz também o Distrito Federal, o Amapá e Roraima: fica a linha da União.
            if poder == "E" and (i.get("rotulo") or "União") != "União":
                continue
            nome = "Poder Executivo" if poder == "E" else ramo(i.get("instituicao") or "")
            soma[(poder, nome)][chave] += float(i.get("valor") or 0)

    def linha(poder: str, nome: str, v: dict[str, float]) -> dict:
        base = v["ativo"] - v["patronal"] + v["apos"] + v["pens"]
        return {"poder": PODERES[poder], "nome": nome, "total_bi": _bi(base), "apos": _parte(v["apos"], base),
                "pens": _parte(v["pens"], base), "fora": _parte(v["apos"] + v["pens"], base)}

    orgaos = [linha(p, nome, v) for (p, nome), v in soma.items() if p != "E"]
    orgaos.sort(key=lambda o: (-o["fora"], -o["total_bi"]))
    poderes = []
    for p in PODERES:
        do_poder = [v for (x, _), v in soma.items() if x == p]
        if do_poder:
            poderes.append(linha(p, PODERES[p], {k: sum(v[k] for v in do_poder) for k in CONTAS_RGF.values()}))
    return {"orgaos": orgaos, "poderes": poderes}


# ---------------------------------------------------------------------------------------------------------------
# 3. A folha: quantas pessoas


def _coluna(campos: list[str], comeco: str) -> str | None:
    """A coluna pelo começo do nome: nos pensionistas ela termina em _INSTITUIDOR_PENSAO."""
    return next((k for k in campos if k.startswith(comeco)), None)


def somar_zip(zf: zipfile.ZipFile) -> dict:
    """As somas de um zip do mês: quantas pessoas estão no cadastro e quantas tiveram pagamento, no total e por
    órgão de lotação; e os cargos de quem está na diretoria de centralização. Nenhum nome é guardado."""
    cadastro: dict[str, tuple[str, str, bool]] = {}
    colunas: tuple[str | None, str | None] | None = None
    for r in _linhas(zf, "_Cadastro.csv"):
        if colunas is None:
            campos = list(r.keys())
            colunas = (_coluna(campos, "COD_ORG_LOTACAO"), _coluna(campos, "DESCRICAO_CARGO"))
        # Quem tem cargo e função aparece duas vezes: fica a primeira linha.
        cadastro.setdefault(r.get("Id_SERVIDOR_PORTAL") or "", (
            (r.get(colunas[0]) or "").strip() if colunas[0] else "", (r.get(colunas[1]) or "").strip() if colunas[1] else "",
            (r.get("SITUACAO_VINCULO") or "").upper().startswith("RESIDENCIA")))
    bruto: dict[str, float] = defaultdict(float)
    for r in _linhas(zf, "_Remuneracao.csv"):
        bruto[r.get("Id_SERVIDOR_PORTAL") or ""] += _num(r.get("REMUNERAÇÃO BÁSICA BRUTA (R$)"))
    res = {"cadastro": 0, "pagos": 0, "bruto": 0.0, "residentes": 0, "orgaos": defaultdict(lambda: [0, 0.0]),
           "cargos": defaultdict(lambda: [0, 0.0])}
    for i, (orgao, cargo, residente) in cadastro.items():
        if residente:   # médicos residentes e do Mais Médicos recebem bolsa, não salário
            res["residentes"] += 1
            continue
        res["cadastro"] += 1
        v = bruto.get(i, 0.0)
        if v <= 0:
            continue
        res["pagos"] += 1
        res["bruto"] += v
        res["orgaos"][orgao][0] += 1
        res["orgaos"][orgao][1] += v
        if orgao == ORGAO_CENTRAL:
            res["cargos"][cargo][0] += 1
            res["cargos"][cargo][1] += v
    return res


def resumir_folha(mes: str, somas: dict[str, list[tuple[str, dict]]]) -> dict:
    """{"ativa" | "aposentados" | "pensionistas": [(civis | militares, somas do zip)]} → o que a página usa."""
    def total(grupo: str, quem: str, campo: str = "pagos") -> int:
        return sum(s[campo] for q, s in somas[grupo] if q == quem)

    def no_orgao(grupo: str, orgaos: tuple[str, ...]) -> tuple[int, float]:
        pares = [s["orgaos"].get(o, [0, 0.0]) for _, s in somas[grupo] for o in orgaos]
        return sum(p[0] for p in pares), sum(p[1] for p in pares)

    doc: dict = {"mes": mes}
    for grupo in ARQUIVOS_FOLHA:
        doc[grupo] = {"civis": total(grupo, "civis"), "militares": total(grupo, "militares")}
    doc["ativa"]["sem_pagamento"] = sum(s["cadastro"] - s["pagos"] for _, s in somas["ativa"])
    apos_n, apos_v = no_orgao("aposentados", (ORGAO_CENTRAL,))
    pens_n, _ = no_orgao("pensionistas", (ORGAO_CENTRAL,))
    cargos: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
    for _, s in somas["aposentados"]:
        for cargo, (n, v) in s["cargos"].items():
            cargos[cargo][0] += n
            cargos[cargo][1] += v
    doc["central"] = {"aposentados": apos_n, "pensionistas": pens_n,
                      "cargos": [{"cargo": cargo, "n": int(n), "parte": _parte(v, apos_v)}
                                 for cargo, (n, v) in sorted(cargos.items(), key=lambda x: -x[1][1])[:QUANTOS_CARGOS]]}
    doc["ex_territorios"] = {"ativa": no_orgao("ativa", ORGAOS_EX_TERRITORIOS)[0]}
    doc["exemplos"] = {k: {"orgao": o, "ativa": no_orgao("ativa", (o,))[0], "aposentados": no_orgao("aposentados", (o,))[0]}
                       for k, o in EXEMPLOS.items()}
    return doc


def baixar_folha(ano: int, mes: int = 12) -> dict:
    """A folha de um mês, somada. Guarda o resultado em data/raw/folha-federal/{AAAA-MM}.json e apaga os zips."""
    arq = PASTA_FOLHA / f"{ano}-{mes:02d}.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    tmp = PASTA_FOLHA / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    somas: dict[str, list[tuple[str, dict]]] = {g: [] for g in ARQUIVOS_FOLHA}
    try:
        for grupo, arquivos in ARQUIVOS_FOLHA.items():
            for quem, nome in arquivos:
                zf = _zip(f"{ano}{mes:02d}_{nome}.zip", tmp)
                if zf is None:
                    raise FileNotFoundError(f"folha: {ano}{mes:02d}_{nome}.zip ainda não foi publicado")
                with zf:
                    somas[grupo].append((quem, somar_zip(zf)))
                print(f"  folha: {nome} somado", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # os zips têm nome e CPF parcial: não ficam no disco
    doc = resumir_folha(f"{ano}-{mes:02d}", somas)
    arq.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


# ---------------------------------------------------------------------------------------------------------------
# 4. A conferência e a saída


def conferir(doc: dict) -> list[str]:
    """O que não fecha no arquivo de saída (lista vazia = tudo certo)."""
    erros = []
    p = doc["painel"]
    if abs(p["ativa_bi"] + p["fora_bi"] - p["pessoal_bi"]) > 0.01:
        erros.append("painel: ativa + quem saiu não dá o total")
    linhas = doc["orgaos"] + doc["contas"]
    if abs(sum(o["total_bi"] for o in linhas) - p["pessoal_bi"]) > 0.05:
        erros.append("os órgãos e as três contas não somam o total do Executivo")
    for o in linhas:
        if abs(o["apos"] + o["pens"] - o["fora"]) > 0.0002 or not 0 <= o["fora"] <= 1:
            erros.append(f"{o.get('nome') or o.get('id')}: as partes não fecham")
    if {x["id"] for x in doc["contas"]} != set(CONTAS):
        erros.append("faltou uma das três contas que não são de ministério")
    if not 0.3 < p["fora"] < 0.7:
        erros.append(f"painel: {p['fora']:.0%} para quem saiu está fora do esperado")
    executivo = next((x for x in (doc.get("poderes") or {}).get("poderes", []) if x["poder"] == "Executivo"), None)
    if executivo and abs(executivo["fora"] - p["fora"]) > 0.03:
        erros.append("o Executivo pelo relatório do Tesouro ficou longe da conta pelo orçamento")
    return erros


def de_cada_cem(parte: float) -> str:
    return f"R$ {parte * 100:.2f}".replace(".", ",")


def resumo(doc: dict) -> str:
    p = doc["painel"]
    linhas = [f"{doc['ano']}: de cada R$ 100 de pessoal do Executivo, {de_cada_cem(p['fora'])} para quem já saiu "
              f"(R$ {p['fora_bi']:.1f} bi de R$ {p['pessoal_bi']:.1f} bi); com a contribuição patronal, {de_cada_cem(p['fora_com_patronal'])}"]
    for grupo in ("comparavel", "mudou", "pequeno"):
        do_grupo = [o for o in doc["orgaos"] if o["grupo"] == grupo]
        linhas.append(f"  {grupo} ({len(do_grupo)}): " + "; ".join(f"{o['nome']} {de_cada_cem(o['fora'])}" for o in do_grupo[:6]))
    linhas.append("  contas: " + "; ".join(f"{x['id']} R$ {x['total_bi']:.1f} bi, {de_cada_cem(x['fora'])}" for x in doc["contas"]))
    if doc.get("poderes"):
        linhas.append("  outros Poderes: " + "; ".join(f"{x['nome']} {de_cada_cem(x['fora'])}" for x in doc["poderes"]["poderes"]))
    if doc.get("pessoas"):
        f = doc["pessoas"]
        linhas.append(f"  pessoas ({f['mes']}): ativa {f['ativa']['civis'] + f['ativa']['militares']:,}, aposentados "
                      f"{f['aposentados']['civis'] + f['aposentados']['militares']:,}, pensionistas "
                      f"{f['pensionistas']['civis'] + f['pensionistas']['militares']:,}".replace(",", "."))
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(prog="analise-folha-ministerios", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ano", type=int, default=date.today().year - 1, help="o último ano fechado")
    p.add_argument("--sem-folha", action="store_true", help="não baixa a folha: usa a já somada, ou a da última rodada")
    p.add_argument("--so-cache", action="store_true", help="não acessa a rede")
    args = p.parse_args()

    anterior = json.loads(COPIA.read_text(encoding="utf-8")) if COPIA.exists() else {}
    doc = baixar_orcamento(list(range(PRIMEIRO_ANO, args.ano + 1)))
    falhas = (urllib.error.URLError, OSError, ValueError, KeyError, Bloqueado, zipfile.BadZipFile)

    def ou_anterior(chave: str, buscar) -> None:
        """Uma parte que vem da rede: se falhar, fica a da última rodada, com um aviso."""
        try:
            doc[chave] = buscar()
        except falhas as erro:
            if chave not in anterior:
                raise
            print(f"aviso: {chave} ficou com o valor da última rodada ({erro})", flush=True)
            doc[chave] = anterior[chave]

    ou_anterior("poderes", lambda: ler_rgf(baixar_rgf(args.ano, args.so_cache)))
    if args.so_cache:
        doc["tesouro"] = anterior.get("tesouro")
    else:
        ou_anterior("tesouro", lambda: {"ano": args.ano, **ler_civis(_rreo(args.ano, "RREO-Anexo 04.2"), args.ano)})
    arq_folha = PASTA_FOLHA / f"{args.ano}-12.json"
    if (args.sem_folha or args.so_cache) and not arq_folha.exists():
        doc["pessoas"] = anterior.get("pessoas")
    else:
        ou_anterior("pessoas", lambda: baixar_folha(args.ano))
    doc["fontes"] = ("Controladoria-Geral da União, Portal da Transparência (orçamento da despesa e folha dos servidores); "
                     "Tesouro Nacional, Relatório de Gestão Fiscal e Relatório Resumido da Execução Orçamentária da União")

    erros = conferir(doc)
    if erros:
        raise SystemExit("não gravei: " + "; ".join(erros))
    texto = json.dumps(doc, ensure_ascii=False, indent=1)
    for destino in (SAIDA, COPIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto + "\n", encoding="utf-8")
    print(resumo(doc), flush=True)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}", flush=True)


if __name__ == "__main__":
    main()
