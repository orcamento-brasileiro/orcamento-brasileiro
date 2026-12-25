"""Contratos das prefeituras publicados no Portal Nacional de Contratações Públicas (PNCP).

    uv run contratos                 # contratos assinados no último ano fechado
    uv run contratos --ano 2025 --max-dias 60
    uv run contratos --sem-baixar    # só copia pipeline/referencia/contratos.json para o site (CI)
    uv run contratos --todos         # todas as esferas, para o explorador (também aceita --max-dias)

O workflow contratos.yml roda os dois downloads toda segunda de janeiro a abril, partindo dos dias que já estão
no bucket público (brutos/pncp/), e abre um pull request com as cópias de referência.

Fonte: a API de consulta do PNCP (/api/consulta/v1/contratos), que lista tudo o que foi publicado
num dia, de todas as esferas (cerca de 5 mil registros por dia, em páginas de 500). Baixa dia a dia,
pela data de publicação, do começo do ano até o fim de março do ano seguinte (contratos assinados
no fim do ano costumam ser publicados semanas depois), e guarda cada dia em
data/raw/pncp/contratos/{aaaammdd}.json.gz, só com prefeituras e câmaras (esfera M) e órgãos estaduais
(esfera E: governo, Assembleia, Justiça, Ministério Público… e o Distrito Federal, esfera D).

Por cidade e por estado (somando os órgãos estaduais, não as cidades), no ano da assinatura: quantos contratos, o valor somado, o valor por tipo (compras,
serviços, saúde, obras…), os 3 maiores contratos (o objeto e a empresa) e as 3 empresas que mais
receberam. O texto que fala de quem está doente, foi acolhido ou recebe ajuda vira um neutro, e dos outros saem CPF,
telefone, conta de banco e processo na Justiça (textos_contratos.py). Pessoas físicas e microempreendedores individuais (o nome do MEI é o da pessoa) não têm
o nome guardado: entram só nos totais. Vendas e cessões de bens da prefeitura ficam de fora: nelas o dinheiro entra, não sai.

Valores que não podem estar certos ficam fora da soma, contados e listados à parte (o registro bruto não muda):
  - "gasto": o contrato vale mais que metade de todo o gasto da prefeitura (ou do governo estadual) no ano
    (há compras de livros de R$ 4,9 bilhões);
  - "licitacao": o contrato vale, por ano de vigência, mais de 50 vezes a licitação de onde saiu (a soma dos
    itens que o próprio órgão publicou nela). São vírgulas no lugar errado: 15 mil granadas de R$ 178 bilhões
    numa licitação de R$ 166 milhões, e muitos contratos que valem exatamente 100 vezes a licitação
    (centavos digitados como reais). Às vezes o contrato aponta para a licitação errada (100 ônibus elétricos
    ligados a uma compra de água mineral): só vale se a licitação fala da mesma coisa (uma palavra em comum
    com os itens) ou se a diferença é exata, 100 ou 1.000 vezes. Licitação de menos de R$ 10 mil costuma
    trazer o preço de uma unidade, uma taxa ou um desconto (R$ 27,17 por estagiário, R$ 0,01): aí só vale a
    diferença exata;
  - "mao": conferido à mão (VALOR_ERRADO), quando a licitação traz o mesmo erro e a comparação não pega.
Para isso, os contratos grandes (R$ 100 milhões ou mais, ou 5% do gasto do ente no ano) e os 5 maiores que
sobram na conta de cada ente são conferidos no portal: o valor de hoje (o órgão pode ter corrigido), a vigência
e os itens da licitação. A conferência fica em pipeline/referencia/contratos-conferidos.json, e cada execução
só consulta os contratos novos.

Saída em site/public/data/indicadores/contratos.json, com cópia em pipeline/referencia/contratos.json
(a primeira carga leva horas; nas seguintes, só os dias que faltam):
    {"fonte", "ano", "tipos": [...],
     "mun": {ibge: {"n", "total", "tipos": [valor por tipo, na ordem de "tipos"],
                    "maiores": [[objeto, valor, empresa ou null, raiz do CNPJ ou ""], ...],
                    "empresas": [[nome, valor, contratos, raiz do CNPJ], ...],
                    "pessoas": valor para pessoas físicas e MEI, "fora": [contratos, valor publicado],
                    "foraPor": {motivo: contratos}, "foraMaiores": [[objeto, valor publicado, valor da
                    licitação ou null, motivo, explicação (só nos conferidos à mão)], ...]}},
     "uf": {código: {... o mesmo, para os órgãos estaduais}}}
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import cidades as c
from . import contatos
from .cpf import campo_sem_cpf, conferir_json, limpar_json_gz, texto_sem_cpf
from .fontes import CONTEXTO_TLS, USER_AGENT
from .textos_contratos import Limpador, nome_limpo, pessoas_dos_contratos

URL = "https://pncp.gov.br/api/consulta/v1/contratos"
PASTA = c.RAIZ / "data" / "raw" / "pncp" / "contratos"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "contratos.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "contratos.json"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
FONTE = "Portal Nacional de Contratações Públicas (PNCP), contratos publicados"
ESTADOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "estados.json"
UF_CODIGO = {s: str(k) for k, s in c.SIGLAS.items()}

# Tipos do PNCP (categoriaProcesso) agrupados como aparecem na página.
TIPOS = ["Compras", "Serviços", "Serviços de saúde", "Obras e engenharia", "Aluguel de imóveis", "Outros"]
TIPO_DA_CATEGORIA = {2: 0, 4: 0, 8: 1, 6: 1, 3: 1, 10: 2, 7: 3, 9: 3, 5: 4}
# Cessão (1) e alienação de bens (11): a prefeitura cede ou vende um bem e quem paga é o outro lado.
NAO_E_GASTO = {1, 11}
# Um contrato só não passa de metade de tudo o que o ente gasta no ano: acima disso é erro de digitação
# (compras de alimentos de 84% do orçamento de uma cidade, livros de R$ 4,9 bilhões).
FATIA_MAXIMA = 0.5
# Conferência com a licitação (ver o começo do arquivo).
API_ORGAOS = "https://pncp.gov.br/api/pncp/v1/orgaos"
CONFERIDOS = c.RAIZ / "pipeline" / "referencia" / "contratos-conferidos.json"
CONFERIR_VALOR = 100e6
CONFERIR_FATIA = 0.05
CONFERIR_MINIMO = 1e6
CONFERIR_MAIORES = 5
VEZES_LICITACAO = 50
LICITACAO_MINIMA = 10_000
# Palavras que não dizem o que se compra, ignoradas ao ver se contrato e licitação falam da mesma coisa.
GENERICAS = set("""contratacao contratar contrato empresa empresas especializada especializado especializadas aquisicao
aquisicoes servico servicos prestacao para futura futuras eventual eventuais registro precos preco municipio municipal
municipais secretaria atender atendimento necessidades necessidade fornecimento objeto presente pessoa juridica fisica
forma demanda estado estadual unidade unidades diversas conforme termo referencia item itens lote lotes edital processo
destinado destinados destinada destinadas visando visa atraves sobre quantidade quantidades material materiais publica
publico publicas publicos novo novos nova novas tipo tipos incluindo inclusive geral gerais""".split())
# Conferidos à mão: a licitação traz o mesmo erro do contrato. A explicação vai para a página.
VALOR_ERRADO = {
    "62823257000109-2-000102/2026": "a licitação conta 347 milhões de inscrições no Vestibulinho, a R$ 50 cada; "
                                    "o estado tem 46 milhões de moradores",
    "00368105000106-2-000049/2026": "a manutenção dos carros da Polícia Civil por três anos sairia R$ 9,4 bilhões, quase um "
                                    "quinto de tudo o que o governo do Pará gastou no ano; a licitação traz só o preço de "
                                    "uma unidade (R$ 103)",
}
PAUSA = 1.0   # segundos entre um pedido e outro de cada linha de download, para não passar do limite do portal
MEI = re.compile(r"^\d{2}\.?\d{3}\.?\d{3}\s")   # "53.796.566 FRANCISCO …": a razão social do MEI leva o nome da pessoa


def baixar_pagina(dia: str, pagina: int) -> dict:
    q = urllib.parse.urlencode({"dataInicial": dia, "dataFinal": dia, "pagina": pagina, "tamanhoPagina": 500})
    for tentativa in range(8):
        try:
            req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120, context=CONTEXTO_TLS) as resp:
                time.sleep(PAUSA)
                if resp.status == 204:
                    return {"data": [], "totalPaginas": 0}
                return json.loads(resp.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as erro:
            if isinstance(erro, urllib.error.HTTPError) and erro.code == 404:
                return {"data": [], "totalPaginas": 0}
            # 429: o portal limita os pedidos (sem dizer quanto); espera cada vez mais.
            muitos = isinstance(erro, urllib.error.HTTPError) and erro.code == 429
            time.sleep((30 if muitos else 5) * (tentativa + 1))
    raise RuntimeError(f"{dia} p{pagina}: sem resposta")


def cnpj_do_fornecedor(x: dict) -> str:
    """Nunca o CPF: nem o de pessoa física, nem o de quem está no portal como empresa com 11 dígitos no lugar do CNPJ."""
    ni = x.get("niFornecedor") or ""
    return ni if x.get("tipoPessoa") == "PJ" and len(ni) == 14 else ""


# O pedaço de CPF que o corte dos downloads antigos deixou no fim do objeto ("…, CPF 123.456.7").
CPF_CORTADO = re.compile(r"(?i)[\s,;:(-]*\bcpf\W*(?:n[\Wºo]*)?\d[\d.\s-]*$")


def nome_guardado(s: str) -> str:
    """O nome sem o CPF, para data/raw (que vai para o bucket público); há quem ponha só o CPF no lugar do nome."""
    return campo_sem_cpf(s) or ("Nome não informado" if s else "")


def objeto_guardado(s: str | None, tamanho: int) -> str:
    """Sem CPF antes do corte e depois dele, que pode deixar 11 dígitos de um número maior."""
    return texto_sem_cpf(texto_sem_cpf(re.sub(r"\s+", " ", s or ""))[:tamanho])


def resumir_registro(x: dict) -> list | None:
    org, uni = x.get("orgaoEntidade") or {}, x.get("unidadeOrgao") or {}
    esfera = org.get("esferaId")
    if x.get("receita") or esfera not in ("M", "E", "D"):
        return None
    # Prefeitura: o código da cidade. Órgão estadual (ou do DF): o código do estado.
    chave = uni.get("codigoIbge") if esfera == "M" else UF_CODIGO.get(uni.get("ufSigla") or "", "53" if esfera == "D" else None)
    if not chave:
        return None
    cat = (x.get("categoriaProcesso") or {}).get("id")
    return [x.get("numeroControlePNCP"), chave, (x.get("dataAssinatura") or "")[:4], cat,
            x.get("tipoPessoa"), cnpj_do_fornecedor(x)[:8],
            nome_guardado((x.get("nomeRazaoSocialFornecedor") or "").strip()), objeto_guardado(x.get("objetoContrato"), 220), x.get("valorGlobal") or 0]


# Download completo (--todos): todas as esferas, inclusive a federal, com os campos do explorador de
# contratos. Um registro por contrato, em data/raw/pncp/contratos-todos/{aaaammdd}.json.gz:
# [id, esfera, poder, ibge da unidade, UF, CNPJ do órgão, órgão, unidade, assinatura, categoria,
#  tipo de pessoa, CNPJ do fornecedor (vazio para pessoa física: o CPF não é guardado), fornecedor,
#  objeto, valor global, publicação]
PASTA_TODOS = c.RAIZ / "data" / "raw" / "pncp" / "contratos-todos"


def registro_completo(x: dict) -> list | None:
    org, uni = x.get("orgaoEntidade") or {}, x.get("unidadeOrgao") or {}
    if x.get("receita"):
        return None
    pessoa = x.get("tipoPessoa")
    return [x.get("numeroControlePNCP"), org.get("esferaId"), org.get("poderId"), uni.get("codigoIbge") or "",
            uni.get("ufSigla") or "", org.get("cnpj") or "", " ".join((org.get("razaoSocial") or "").split()),
            " ".join((uni.get("nomeUnidade") or "").split()), (x.get("dataAssinatura") or "")[:10],
            (x.get("categoriaProcesso") or {}).get("id"), pessoa, cnpj_do_fornecedor(x),
            nome_guardado(" ".join((x.get("nomeRazaoSocialFornecedor") or "").split())), objeto_guardado(x.get("objetoContrato"), 600), x.get("valorGlobal") or 0,
            (x.get("dataPublicacaoPncp") or "")[:10]]


def baixar_dia_todos(dia: dt.date) -> int:
    arquivo = PASTA_TODOS / f"{dia:%Y%m%d}.json.gz"
    if arquivo.exists():
        return -1
    d = dia.strftime("%Y%m%d")
    primeira = baixar_pagina(d, 1)
    registros = list(primeira.get("data") or [])
    for p in range(2, (primeira.get("totalPaginas") or 1) + 1):
        registros += baixar_pagina(d, p).get("data") or []
    linhas = [r for r in map(registro_completo, registros) if r]
    tmp = arquivo.with_name(arquivo.name + ".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(linhas, ensure_ascii=False, separators=(",", ":")).encode()))
    tmp.rename(arquivo)
    return len(linhas)


def baixar_dia(dia: dt.date) -> int:
    """Baixa um dia inteiro e guarda; devolve quantos registros de prefeituras e câmaras ele tem."""
    arquivo = PASTA / f"{dia:%Y%m%d}.json.gz"
    if arquivo.exists():
        return -1
    d = dia.strftime("%Y%m%d")
    primeira = baixar_pagina(d, 1)
    registros = list(primeira.get("data") or [])
    for p in range(2, (primeira.get("totalPaginas") or 1) + 1):
        registros += baixar_pagina(d, p).get("data") or []
    linhas = [r for r in map(resumir_registro, registros) if r]
    arquivo.write_bytes(gzip.compress(json.dumps(linhas, ensure_ascii=False, separators=(",", ":")).encode()))
    return len(linhas)


def nome_empresa(s: str) -> str:
    """O nome num espaço só, com os acentos inteiros e sem o CPF que o microempreendedor antigo tem no fim."""
    return nome_limpo(s) or "Nome não informado"


def baixar_json(url: str):
    """O JSON do portal; None se não existe (404, 204); levanta erro se o portal não responde."""
    for tentativa in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60, context=CONTEXTO_TLS) as resp:
                return None if resp.status == 204 else json.loads(resp.read())
        except urllib.error.HTTPError as erro:
            if erro.code in (400, 404):
                return None
            time.sleep((20 if erro.code == 429 else 3) * (tentativa + 1))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(3 * (tentativa + 1))
    raise RuntimeError(f"{url}: sem resposta")


def valor_licitacao(itens: list[dict]) -> float | None:
    """A soma dos itens da licitação; None se algum item não tem valor (orçamento sigiloso)."""
    if not itens or any(i.get("orcamentoSigiloso") or i.get("valorTotal") is None for i in itens):
        return None
    return round(sum(i["valorTotal"] for i in itens), 2)


def palavras(texto: str | None) -> set[str]:
    """As 4 primeiras letras de cada palavra que diz o que se compra ("granadas" e "granada" dão "gran")."""
    s = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return {p[:4] for p in re.findall(r"[a-z]{4,}", s) if p not in GENERICAS}


def conferir_contrato(ident: str) -> list | None:
    """[valor do contrato hoje no portal, anos de vigência, valor da licitação ou None, se a licitação fala da
    mesma coisa (uma palavra em comum entre o objeto do contrato e os itens)]; None se o portal não tem mais o
    contrato."""
    m = re.fullmatch(r"(\d{14})-2-(\d+)/(\d{4})", ident)
    d = m and baixar_json(f"{API_ORGAOS}/{m[1]}/contratos/{m[3]}/{int(m[2])}")
    if not d:
        return None
    try:
        inicio, fim = (dt.date.fromisoformat((d.get(k) or "")[:10]) for k in ("dataVigenciaInicio", "dataVigenciaFim"))
        anos = round(max((fim - inicio).days, 0) / 365.25, 2)
    except ValueError:
        anos = None
    lic, parecida = None, False
    if m := re.fullmatch(r"(\d{14})-1-(\d+)/(\d{4})", d.get("numeroControlePncpCompra") or ""):
        itens, pagina = [], 1
        while True:
            parte = baixar_json(f"{API_ORGAOS}/{m[1]}/compras/{m[3]}/{int(m[2])}/itens?pagina={pagina}&tamanhoPagina=500") or []
            itens += parte
            if len(parte) < 500:
                break
            pagina += 1
        lic = valor_licitacao(itens)
        parecida = bool(palavras(d.get("objetoContrato")) & set().union(*(palavras(i.get("descricao")) for i in itens)))
    return [d.get("valorGlobal"), anos, lic, parecida]


def motivo_fora(ident: str, valor: float, gasto: float | None, conferido: list | None) -> str | None:
    """Por que o valor não entra na soma (ver o começo do arquivo), ou None se entra."""
    if ident in VALOR_ERRADO:
        return "mao"
    if conferido and conferido[2] and valor / max(1.0, conferido[1] or 0) > VEZES_LICITACAO * conferido[2]:
        vezes = valor / conferido[2]
        exata = any(abs(vezes / 10 ** k - 1) < 0.01 for k in range(2, 13))
        if exata or (conferido[3] and conferido[2] >= LICITACAO_MINIMA):
            return "licitacao"
    if gasto and valor > gasto * FATIA_MAXIMA:
        return "gasto"
    return None


def salvar_conferidos(conferidos: dict) -> None:
    # um contrato por linha, para o diff do pull request mostrar só os novos
    CONFERIDOS.write_text(json.dumps(dict(sorted(conferidos.items())), ensure_ascii=False, separators=(",", ":"))
                          .replace("],", "],\n"), encoding="utf-8")


def conferir(faltam: set[str], conferidos: dict, paralelo: int) -> int:
    """Consulta no portal os contratos que faltam e guarda em `conferidos` (e no arquivo, de 500 em 500, para
    uma execução interrompida não perder o que já fez); devolve quantos conseguiu."""
    feitos = 0
    with ThreadPoolExecutor(paralelo) as ex:
        for i, (ident, f) in enumerate({k: ex.submit(conferir_contrato, k) for k in sorted(faltam)}.items(), 1):
            try:
                conferidos[ident] = f.result()
                feitos += 1
            except Exception as erro:   # fica para a próxima execução
                print(f"  {ident}: {erro}", flush=True)
            if i % 500 == 0:
                print(f"  {i} de {len(faltam)} contratos conferidos", flush=True)
                salvar_conferidos(conferidos)
    salvar_conferidos(conferidos)
    return feitos


def agregar(ano: int, consultar: bool = True, paralelo: int = 6) -> dict:
    gasto = {str(x["ibge"]): x["total"][0] for arq in (MUNICIPIOS, ESTADOS) if arq.exists()
             for x in json.loads(arq.read_text(encoding="utf-8"))["cidades"] if x.get("total")}
    vistos: set[str] = set()
    por_ente: dict[str, list] = defaultdict(list)
    for arquivo in sorted(PASTA.glob("*.json.gz")):
        for r in json.loads(gzip.decompress(arquivo.read_bytes())):
            ident, _, ano_ass, cat, *_, valor = r
            if ano_ass != str(ano) or not valor or valor <= 0 or ident in vistos or cat in NAO_E_GASTO:
                continue
            vistos.add(ident)
            por_ente[r[1]].append(r)

    conferidos: dict = json.loads(CONFERIDOS.read_text(encoding="utf-8")) if CONFERIDOS.exists() else {}

    def valor(r: list) -> float:
        hoje = (conferidos.get(r[0]) or [None])[0]
        return hoje if hoje and hoje > 0 else r[8]

    def motivo(r: list) -> str | None:
        return motivo_fora(r[0], valor(r), gasto.get(r[1]), conferidos.get(r[0]))

    # Os grandes e, em cada ente, os maiores que sobram na conta. Ao tirar um, outro sobe: de novo, até parar.
    while True:
        faltam = set()
        for ibge, lista in por_ente.items():
            g = gasto.get(ibge)
            faltam |= {r[0] for r in lista if r[0] not in conferidos
                       and (r[8] >= CONFERIR_VALOR or (g and r[8] >= g * CONFERIR_FATIA and r[8] >= CONFERIR_MINIMO))}
            ficam = sorted((r for r in lista if not motivo(r)), key=lambda r: -valor(r))[:CONFERIR_MAIORES]
            faltam |= {r[0] for r in ficam if r[0] not in conferidos}
        if not faltam or not consultar:
            break
        print(f"{len(faltam)} contratos para conferir no portal", flush=True)
        if not conferir(faltam, conferidos, paralelo):
            break

    # Vai para a página da cidade o texto dos maiores: sem quem é atendido e sem dado de pessoa (textos_contratos.py).
    cidades = [x["nome"] for x in json.loads(MUNICIPIOS.read_text(encoding="utf-8"))["cidades"]] if MUNICIPIOS.exists() else []
    limpador = Limpador(pessoas_dos_contratos(((r[4], r[6], r[7]) for lista in por_ente.values() for r in lista), cidades))

    def texto(r: list) -> str:
        return limpador.texto(r[7], r[6], r[4] == "PF")[0]

    saida = {}
    for ibge, lista in por_ente.items():
        m = {"n": 0, "total": 0.0, "tipos": [0.0] * len(TIPOS), "contratos": [], "pessoas": 0.0, "fora": [0, 0.0],
             "foraPor": Counter(), "foraLista": [], "empresas": defaultdict(lambda: [Counter(), 0.0, 0])}
        for r in lista:
            ident, _, _, cat, pessoa, cnpj, fornecedor, _, _ = r
            v, porque = valor(r), motivo(r)
            if porque:
                m["fora"][0] += 1
                m["fora"][1] += v
                m["foraPor"][porque] += 1
                lic = (conferidos.get(ident) or [None] * 3)[2] if porque == "licitacao" else None
                m["foraLista"].append((v, r, lic, porque, VALOR_ERRADO.get(ident)))
                continue
            m["n"] += 1
            m["total"] += v
            m["tipos"][TIPO_DA_CATEGORIA.get(cat, 5)] += v
            # Sem CNPJ: o portal traz a pessoa como empresa, com o CPF no lugar dele (cnpj_do_fornecedor).
            empresa = pessoa == "PJ" and cnpj and fornecedor and not MEI.match(fornecedor)
            if empresa:
                e = m["empresas"][cnpj]
                e[0][nome_empresa(fornecedor)] += 1
                e[1] += v
                e[2] += 1
            else:
                m["pessoas"] += v
            m["contratos"].append((v, r, nome_empresa(fornecedor) if empresa else None, cnpj[:8] if empresa else ""))
        if not m["n"]:
            continue
        maiores = sorted(m["contratos"], key=lambda x: -x[0])[:3]
        empresas = sorted(m["empresas"].items(), key=lambda x: -x[1][1])[:3]
        saida[ibge] = {"n": m["n"], "total": round(m["total"]), "tipos": [round(v) for v in m["tipos"]],
                       # o último campo é a raiz do CNPJ (8 dígitos), para o link aos contratos da empresa em
                       # todo o país (/contratos?empresa=); vazio para pessoa física e MEI
                       "maiores": [[texto(r), round(v), f, raiz] for v, r, f, raiz in maiores],
                       "empresas": [[e[0].most_common(1)[0][0], round(e[1]), e[2], k[:8]] for k, e in empresas],
                       "pessoas": round(m["pessoas"]), "fora": [m["fora"][0], round(m["fora"][1])]}
        if m["fora"][0]:
            saida[ibge]["foraPor"] = dict(sorted(m["foraPor"].items()))
            saida[ibge]["foraMaiores"] = [[texto(r), round(v), lic and round(lic), p, x]
                                          for v, r, lic, p, x in sorted(m["foraLista"], key=lambda x: -x[0])[:3]]
    return {"fonte": FONTE, "ano": ano, "tipos": TIPOS,
            "mun": {k: v for k, v in sorted(saida.items()) if len(k) == 7},
            "uf": {k: v for k, v in sorted(saida.items()) if len(k) == 2}}


def limpar_cpf() -> None:
    """Tira o CPF dos dias que os downloads antigos guardaram (data/raw/pncp): o do nome e o do objeto, e o que estava
    no lugar do CNPJ. Roda sempre, e de novo antes do espelho (espelho.py).

    Em contratos/ esse campo tem só 8 dígitos, e não dá para saber se vieram de um CNPJ: quem diz é o mesmo contrato
    em contratos-todos/, que tem o número inteiro (ou o campo vazio, depois de limpo)."""
    def limpador(campo: int, sem_cnpj: set[str]):
        # documento, fornecedor e objeto são três campos seguidos, logo depois do tipo de pessoa
        def limpar(r: list) -> list:
            tipo, doc, nome, objeto = r[campo - 1:campo + 3]
            cnpj = doc if tipo == "PJ" and len(doc) in (8, 14) and r[0] not in sem_cnpj else ""
            return [*r[:campo], cnpj, nome_guardado(nome), CPF_CORTADO.sub("", campo_sem_cpf(objeto)), *r[campo + 3:]]
        return limpar

    limpos = 0
    for pasta, campo in ((PASTA_TODOS, 11), (PASTA, 5)):
        for arquivo in sorted(pasta.glob("*.json.gz")):
            inteiro = PASTA_TODOS / arquivo.name
            sem_cnpj = set()
            if pasta == PASTA and inteiro.exists():
                sem_cnpj = {r[0] for r in json.loads(gzip.decompress(inteiro.read_bytes())) if len(r[11]) != 14}
            limpos += limpar_json_gz(arquivo, limpador(campo, sem_cnpj))
    if limpos:
        print(f"{limpos} dias do PNCP sem CPF em {PASTA.parent.relative_to(c.RAIZ)}", flush=True)


def main() -> None:
    hoje = dt.date.today()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ano", type=int, default=hoje.year - 1, help="ano de assinatura (padrão: o último fechado)")
    p.add_argument("--max-dias", type=int, default=0, help="baixar no máximo este número de dias novos (0: todos)")
    p.add_argument("--paralelo", type=int, default=2, help="dias baixados ao mesmo tempo")
    p.add_argument("--sem-baixar", action="store_true", help="só copiar a referência versionada para o site (publicação automática)")
    p.add_argument("--sem-conferir", action="store_true", help="não consultar no portal os contratos grandes ainda não conferidos")
    p.add_argument("--todos", action="store_true", help="baixar todas as esferas, inclusive a federal, para o explorador (data/raw/pncp/contratos-todos)")
    args = p.parse_args()
    limpar_cpf()
    if args.sem_baixar:
        if REFERENCIA.exists():
            SAIDA.parent.mkdir(parents=True, exist_ok=True)
            SAIDA.write_text(REFERENCIA.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")
        return

    if args.todos:
        PASTA_TODOS.mkdir(parents=True, exist_ok=True)
        fim = min(dt.date(args.ano + 1, 3, 31), hoje - dt.timedelta(days=1))
        dias = [dt.date(args.ano, 1, 1) + dt.timedelta(days=i) for i in range((fim - dt.date(args.ano, 1, 1)).days + 1)]
        faltam = [d for d in dias if not (PASTA_TODOS / f"{d:%Y%m%d}.json.gz").exists()]
        print(f"todas as esferas: {len(dias)} dias; faltam {len(faltam)}", flush=True)
        if args.max_dias:
            faltam = faltam[: args.max_dias]
        with ThreadPoolExecutor(args.paralelo) as ex:
            for i, (d, f) in enumerate({d: ex.submit(baixar_dia_todos, d) for d in faltam}.items(), 1):
                try:
                    f.result()
                except Exception as erro:
                    print(f"  {d}: {erro}", flush=True)
                if i % 25 == 0:
                    print(f"  {i} de {len(faltam)} dias", flush=True)
        print(f"pronto: {sum((PASTA_TODOS / f'{d:%Y%m%d}.json.gz').exists() for d in dias)} de {len(dias)} dias", flush=True)
        return
    PASTA.mkdir(parents=True, exist_ok=True)
    fim = min(dt.date(args.ano + 1, 3, 31), hoje - dt.timedelta(days=1))
    dias = [dt.date(args.ano, 1, 1) + dt.timedelta(days=i) for i in range((fim - dt.date(args.ano, 1, 1)).days + 1)]
    faltam = [d for d in dias if not (PASTA / f"{d:%Y%m%d}.json.gz").exists()]
    if args.max_dias:
        faltam = faltam[: args.max_dias]
    print(f"{len(dias)} dias de publicação; faltam {len(faltam)}", flush=True)
    feitos = falhas = 0
    with ThreadPoolExecutor(args.paralelo) as ex:
        futuros = {ex.submit(baixar_dia, d): d for d in faltam}
        for f, d in futuros.items():
            try:
                f.result()
                feitos += 1
            except Exception as erro:   # fica para a próxima execução
                falhas += 1
                print(f"  {d}: {erro}", flush=True)
            if (feitos + falhas) % 20 == 0:
                print(f"  {feitos + falhas} de {len(faltam)} dias", flush=True)

    completos = sum((PASTA / f"{d:%Y%m%d}.json.gz").exists() for d in dias)
    if completos < len(dias) and REFERENCIA.exists():
        # Sem todos os dias aqui (no CI, por exemplo), vale a cópia versionada.
        texto = REFERENCIA.read_text(encoding="utf-8")
        print(f"só {completos} de {len(dias)} dias baixados: usando {REFERENCIA.relative_to(c.RAIZ)}", flush=True)
    else:
        doc = agregar(args.ano, consultar=not args.sem_conferir, paralelo=max(args.paralelo, 6))
        conferir_json(doc, REFERENCIA.name)
        contatos.conferir_json(doc, REFERENCIA.name)
        texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if completos == len(dias):
            REFERENCIA.write_text(texto, encoding="utf-8")
        todos = [*doc["mun"].values(), *doc["uf"].values()]
        total = sum(x["total"] for x in todos)
        fora = sum(x["fora"][0] for x in todos)
        print(f"{args.ano}: {len(doc['mun'])} cidades ({sum(x['n'] for x in doc['mun'].values())} contratos) e {len(doc['uf'])} estados "
              f"({sum(x['n'] for x in doc['uf'].values())} contratos), R$ {total / 1e9:.1f} bi; "
              f"{fora} contratos com valor impossível deixados de fora "
              f"({dict(sum((Counter(x.get('foraPor', {})) for x in todos), Counter()))})", flush=True)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(texto, encoding="utf-8")
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} ({len(texto) / 1e6:.1f} MB)" + (f"; {falhas} dias falharam" if falhas else ""))


if __name__ == "__main__":
    main()
