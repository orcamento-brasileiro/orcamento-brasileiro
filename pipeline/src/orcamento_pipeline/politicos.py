"""A página de cada político eleito (/politicos): o que custa e para onde manda dinheiro. Deputados federais e
senadores (aqui) e, desde nov/2026, governadores, deputados estaduais e distritais eleitos em 2022
(politicos_estaduais.py, com a verba das Assembleias em assembleias.py). Cada seção sem fonte diz o que falta.

    uv run politicos                  # baixa a cota, o gabinete e as emendas do ano; o TSE vem da cópia de referência
    uv run politicos --tse            # refaz também a parte das eleições (TSE 2018 e 2022, uns 2 GB, à mão)
    uv run politicos --so-emendas     # refaz só as emendas da cópia de referência, com o arquivo público de pagamentos
    uv run politicos --sem-baixar     # só copia pipeline/referencia/politicos.json para o site

Fontes (levantamento em docs/levantamento-parlamentar.md):
- Câmara: a cota parlamentar (CEAP), um arquivo por ano (camara.leg.br/cotas/Ano-AAAA.csv.zip); a verba de gabinete,
  na página de cada deputado (camara.leg.br/deputados/{id}/verba-gabinete?ano=AAAA); os secretários parlamentares de
  hoje, no arquivo de funcionários dos dados abertos.
- Senado: a cota (CEAPS) na API de dados administrativos; a lista da legislatura (estado, partido, foto e os dias em
  que cada um exerceu o mandato); os servidores de cada gabinete e escritório de apoio. A cota só traz quem gastou:
  quem exerceu o mandato e nunca pediu reembolso (Jorge Kajuru) entra pela lista, com a cota em R$ 0.
- CGU: as emendas pagas, do Parquet do explorador de emendas (data/publico/emendas-pagamentos.parquet, ou a cópia
  pública no bucket).
- TSE: candidaturas, bens declarados, receitas de campanha e votos de 2022 (e de 2018, para os senadores eleitos
  naquele ano).
- Receita Federal: a natureza jurídica dos fornecedores, para separar o empresário individual e o MEI.

Dados pessoais:
- O CPF nunca é guardado. A cota da Câmara traz o do deputado; o TSE, o do candidato. Os dois são casados só na
  memória (uma tabela temporária, apagada em seguida) e o que sai é o par "id da Câmara ↔ candidatura no TSE".
- Fornecedor pessoa física, empresário individual e MEI (natureza 213-5, ou o CPF no nome), EIRELI, sociedade
  unipessoal de advocacia e as pessoas físicas com CNPJ do grupo 4 das naturezas (produtor rural, empresa
  individual imobiliária, candidato): só somados, sem nome.
- Doador de campanha pessoa física: só somado. Partido aparece com o nome.
- Bens: só o tipo e o valor, somados. A descrição de cada bem (texto livre, às vezes com endereço) não entra.
- Assessores: só a contagem por gabinete; nenhum nome.

Saída: site/public/data/politicos/politicos.json, com cópia em pipeline/referencia/politicos.json.
"""

from __future__ import annotations

import argparse
import calendar
import concurrent.futures as cf
import csv
import datetime as dt
import html
import io
import json
import re
import shutil
import statistics
import time
import unicodedata
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

from .cidades import RAIZ
from .divida_ativa import e_pessoa

PASTA = RAIZ / "data" / "raw" / "politicos"
PASTA_TSE = RAIZ / "data" / "raw" / "tse"
PASTA_RECEITA = RAIZ / "data" / "raw" / "receita-federal"
SAIDA = RAIZ / "site" / "public" / "data" / "politicos" / "politicos.json"
REFERENCIA = RAIZ / "pipeline" / "referencia" / "politicos.json"
EMENDAS_LOCAL = RAIZ / "data" / "publico" / "emendas-pagamentos.parquet"
EMENDAS_URL = "https://dados.orcamentobrasileiro.com.br/file/orcamento-brasileiro-dados/explorador/emendas-pagamentos.parquet"

PRIMEIRO_ANO = 2023          # a legislatura atual
UA = "Mozilla/5.0 (orcamento-brasileiro; dados abertos)"

URL_COTA_CAMARA = "https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip"
URL_COTA_SENADO = "https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/{ano}"
URL_SENADORES = "https://legis.senado.leg.br/dadosabertos/senador/lista/legislatura/57"
URL_FUNCIONARIOS_CAMARA = "https://dadosabertos.camara.leg.br/arquivos/funcionarios/csv/funcionarios.csv"
URL_DEPUTADOS = "https://dadosabertos.camara.leg.br/arquivos/deputados/csv/deputados.csv"
URL_SERVIDORES_SENADO = "https://adm.senado.gov.br/adm-dadosabertos/api/v1/servidores/servidores"
URL_VERBA = "https://www.camara.leg.br/deputados/{id}/verba-gabinete?ano={ano}"
URL_TSE = "https://cdn.tse.jus.br/estatistica/sead/odsele/{conjunto}/{conjunto}_{ano}.zip"
URL_TSE_CONTAS = "https://cdn.tse.jus.br/estatistica/sead/odsele/prestacao_contas/prestacao_de_contas_eleitorais_candidatos_{ano}.zip"

# Subsídio mensal de deputado federal e senador (Decreto Legislativo 172/2022): (desde, valor).
SUBSIDIO = [("2023-01", 39293.32), ("2023-04", 41650.92), ("2024-02", 44008.52), ("2025-02", 46366.19)]

# Teto mensal da cota da Câmara por estado: (desde, tabela). Ato da Mesa 270/2023 (anexo I) e Ato da Mesa 244/2026
# (IPCA de fev/2023 a dez/2025; tabela na página da Câmara para a imprensa).
TETO_CAMARA = [
    ("2023-02", {"AC": 50426.26, "AL": 46737.90, "AM": 49363.92, "AP": 49168.58, "BA": 44804.65, "CE": 48245.57,
                 "DF": 36582.46, "ES": 43217.71, "GO": 41300.86, "MA": 47945.49, "MG": 41886.51, "MS": 46336.64,
                 "MT": 45221.83, "PA": 48021.25, "PB": 47826.36, "PE": 47470.60, "PI": 46765.57, "PR": 44665.66,
                 "RJ": 41553.77, "RN": 48525.79, "RO": 49466.29, "RR": 51406.33, "RS": 46669.70, "SC": 45671.58,
                 "SE": 45933.06, "SP": 42837.33, "TO": 45297.41}),
    ("2026-02", {"AC": 57359.87, "AL": 53164.36, "AM": 56151.46, "AP": 55929.26, "BA": 50965.29, "CE": 54879.34,
                 "DF": 41612.55, "ES": 49160.15, "GO": 46979.73, "MA": 54537.99, "MG": 47645.91, "MS": 52707.93,
                 "MT": 51439.83, "PA": 54624.17, "PB": 54402.48, "PE": 53997.81, "PI": 53195.84, "PR": 50807.19,
                 "RJ": 47267.41, "RN": 55198.09, "RO": 56267.90, "RR": 58474.70, "RS": 53086.78, "SC": 51951.42,
                 "SE": 52248.86, "SP": 48727.46, "TO": 51525.80}),
]
MAX_SECRETARIOS = 25
SUFIXO_CASA = {"camara": "deputado", "senado": "senador", "assembleia": "deputado-estadual", "governo": "governador"}

UFS = {"AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará",
       "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais",
       "MS": "Mato Grosso do Sul", "MT": "Mato Grosso", "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco",
       "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RO": "Rondônia",
       "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo",
       "TO": "Tocantins"}

# As categorias da cota, em nomes curtos. A chave é o começo do texto da fonte, sem acento e em minúsculas.
CATEGORIAS_CAMARA = [
    ("divulgacao", "Divulgação do mandato"), ("locacao ou fretamento de veiculos", "Aluguel de carro"),
    ("locacao ou fretamento de aeronaves", "Aluguel de avião"), ("locacao ou fretamento de embarcacoes", "Aluguel de barco"),
    ("manutencao de escritorio", "Escritório"), ("passage", "Passagens"), ("combustiveis", "Combustível"),
    ("hospedagem", "Hospedagem"), ("telefonia", "Telefone"), ("fornecimento de alimentacao", "Alimentação"),
    ("servico de seguranca", "Segurança"), ("servico de taxi", "Táxi, pedágio e estacionamento"),
    ("consultorias", "Consultorias"), ("complementacao do auxilio-moradia", "Complemento do auxílio-moradia"),
]
CATEGORIAS_SENADO = [
    ("locomocao", "Locomoção, hospedagem e combustível"), ("divulgacao", "Divulgação do mandato"),
    ("contratacao de consultorias", "Consultorias e assessorias"), ("passagens", "Passagens"),
    ("aluguel de imoveis", "Aluguel do escritório"), ("aquisicao de material", "Material de escritório"),
    ("servicos de seguranca", "Segurança"),
]

EMPRESARIO_INDIVIDUAL = "2135"
# Naturezas jurídicas que são uma pessoa só, com o nome dela: empresário individual e MEI (213-5), EIRELI (230-5 e
# 231-3) e sociedade unipessoal de advocacia (232-1). Entram somadas, sem nome. A sociedade limitada de um sócio só
# (206-2) não se distingue das outras limitadas sem o quadro de sócios: aparece com o nome, como empresa.
# Além delas, o grupo 4 inteiro (pessoas físicas com CNPJ), pela mesma regra da dívida ativa (divida_ativa.e_pessoa).
EMPRESA_DE_UMA_PESSOA = {EMPRESARIO_INDIVIDUAL, "2305", "2313", "2321"}
CPF_NO_NOME = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")
MAX_FORNECEDORES = 8
MAX_LUGARES = 5
MAX_AREAS = 4
MESES_MINIMOS = 6     # para entrar na mediana do estado


# ---------------------------------------------------------------- utilidades

def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def slug(s: str) -> str:
    """O mesmo slug de fichas_emendas.slug (e da página das emendas): sem acento, minúsculas, hífens."""
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(s).lower()).strip("-") or "sem-nome"


PEQUENAS = {"de", "da", "do", "das", "dos", "e", "em", "com", "para", "a", "o", "na", "no", "nas", "nos"}
# Siglas de tipo de empresa, como ficam no nome.
SIGLAS = {"S.A.": "S.A.", "S.A": "S.A.", "SA": "S.A.", "S/A": "S/A", "ME": "ME", "EPP": "EPP", "LTDA": "Ltda", "LTDA.": "Ltda.",
          "EIRELI": "Eireli", "CIA": "Cia", "CIA.": "Cia."}


def nome_proprio(s: str, pessoa: bool = False) -> str:
    """"PLÍNIO VALÉRIO" → "Plínio Valério"; nomes já em caixa mista ficam como estão. Um nome curto em maiúsculas é
    sigla de empresa ("TAM", "GOL"), a não ser que seja de pessoa (pessoa=True: "ZEMA" → "Zema")."""
    s = " ".join((s or "").split())
    if s != s.upper() or (len(s) <= 4 and not pessoa):
        return s
    def palavra(i: int, p: str) -> str:
        if p.upper() in SIGLAS and (i or len(s.split()) > 1):
            return SIGLAS[p.upper()]
        if i and p.lower() in PEQUENAS:
            return p.lower()
        return p.capitalize()
    return " ".join(palavra(i, p) for i, p in enumerate(s.split()))


def limpa_nome_empresa(s: str) -> str:
    """Tira do nome qualquer número que pareça CPF (o MEI costuma vir "FULANO DE TAL 12345678900")."""
    s = CPF_NO_NOME.sub("", s or "")
    s = re.sub(r"\d{11}", "", s)
    return " ".join(s.split()).strip(" -.,")


def em_ordem(contagem: Counter | dict) -> list[tuple[str, float]]:
    """Do maior para o menor valor e, no empate, pela chave: a mesma ordem a cada carga (o most_common desempata pela
    ordem em que as linhas chegaram, que muda de uma carga para outra)."""
    return sorted(contagem.items(), key=lambda kv: (-kv[1], str(kv[0])))


def mais_comum(contagem: Counter) -> str:
    return em_ordem(contagem)[0][0]


def categoria(texto: str, tabela: list[tuple[str, str]]) -> str:
    t = sem_acento(texto or "").lower().strip()
    for chave, nome in tabela:
        if t.startswith(chave):
            return nome
    return "Outros"


def tipo_fornecedor(doc: str, nome: str, natureza: dict[str, str]) -> str:
    """"empresa", "pessoa_empresa" (empresário individual, MEI, EIRELI e as pessoas com CNPJ do grupo 4) ou "pessoa"
    (CPF, ou documento mascarado)."""
    d = re.sub(r"\D", "", doc or "")
    if "*" in (doc or "") or len(d) == 11:
        return "pessoa"
    if len(d) != 14:
        return "outro"
    nat = natureza.get(d[:8], "")
    if nat in EMPRESA_DE_UMA_PESSOA or e_pessoa(nat) or CPF_NO_NOME.search(nome or "") or re.search(r"\d{11}", nome or ""):
        return "pessoa_empresa"
    return "empresa"


def formata_cnpj(d: str) -> str:
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else d


def subsidio(mes: str) -> float:
    return [v for desde, v in SUBSIDIO if desde <= mes][-1]


def teto_camara(uf: str, mes: str) -> float | None:
    tabelas = [t for desde, t in TETO_CAMARA if desde <= mes]
    return tabelas[-1].get(uf) if tabelas else TETO_CAMARA[0][1].get(uf)


def abrir(url: str, tentativas: int = 6, timeout: int = 120, json_: bool = False):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Accept": "application/json"} if json_ else {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:   # noqa: BLE001 — rede instável: tenta de novo e, no fim, levanta
            if i == tentativas - 1:
                raise
            print(f"  {url}: {e}; tentando de novo", flush=True)
            time.sleep(5 * (i + 1))


def baixar(url: str, destino: Path, refazer: bool = False) -> Path:
    """Baixa para destino, a menos que já exista (refazer=True baixa de novo, para o ano corrente)."""
    if destino.exists() and not refazer:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r, tmp.open("wb") as f:
                shutil.copyfileobj(r, f, 8 << 20)
            tmp.replace(destino)
            return destino
        except Exception as e:   # noqa: BLE001
            if i == 3:
                raise
            print(f"  {url}: {e}; tentando de novo", flush=True)
            time.sleep(10 * (i + 1))
    return destino


def ano_corrente() -> int:
    return dt.date.today().year


def anos() -> list[int]:
    return list(range(PRIMEIRO_ANO, ano_corrente() + 1))


# ---------------------------------------------------------------- 1. cota da Câmara e do Senado

def carregar_cota_camara(con: duckdb.DuckDBPyConnection) -> None:
    """Tabela cam (sem o CPF do deputado) e a temporária cam_cpf (id → CPF), que só serve ao casamento com o TSE."""
    partes = []
    for ano in anos():
        z = PASTA / "camara" / f"Ano-{ano}.csv.zip"
        try:
            baixar(URL_COTA_CAMARA.format(ano=ano), z, refazer=ano >= ano_corrente() - 1)
        except Exception as e:   # noqa: BLE001
            if not z.exists():
                raise
            print(f"  cota da Câmara {ano}: {e}; fica a cópia baixada antes", flush=True)
        pasta = PASTA / "camara" / f"Ano-{ano}"
        with zipfile.ZipFile(z) as zf:
            nome = next(n for n in zf.namelist() if n.endswith(".csv"))
            zf.extract(nome, pasta)
        partes.append(pasta / nome)
    arqs = ", ".join(f"'{p}'" for p in partes)
    con.execute(f"""CREATE OR REPLACE TABLE cam_bruto AS SELECT * FROM read_csv([{arqs}], delim=';', header=true,
                    all_varchar=true, union_by_name=true)""")
    # O complemento do auxílio-moradia vem negativo em vlrLiquido, com o valor pago em vlrDocumento: usamos este.
    con.execute("""CREATE OR REPLACE TABLE cam AS SELECT ideCadastro AS id, txNomeParlamentar AS nome, sgUF AS uf,
                     sgPartido AS partido, txtDescricao AS cat, txtFornecedor AS forn,
                     regexp_replace(coalesce(txtCNPJCPF, ''), '[^0-9]', '', 'g') AS doc,
                     CASE WHEN txtDescricao ILIKE 'COMPLEMENTA%' THEN abs(TRY_CAST(vlrDocumento AS DOUBLE))
                          ELSE TRY_CAST(vlrLiquido AS DOUBLE) END AS v,
                     TRY_CAST(numAno AS INTEGER) AS ano, TRY_CAST(numMes AS INTEGER) AS mes
                   FROM cam_bruto WHERE coalesce(ideCadastro, '') <> '' AND sgUF <> 'NA'""")
    con.execute("""CREATE OR REPLACE TEMP TABLE cam_cpf AS SELECT DISTINCT ideCadastro AS id,
                     regexp_replace(cpf, '[^0-9]', '', 'g') AS cpf FROM cam_bruto
                   WHERE coalesce(ideCadastro, '') <> '' AND length(regexp_replace(cpf, '[^0-9]', '', 'g')) = 11""")
    con.execute("DROP TABLE cam_bruto")
    for p in partes:
        p.unlink(missing_ok=True)
    n = con.execute("SELECT count(*), count(DISTINCT id), sum(v) FROM cam").fetchone()
    print(f"cota da Câmara: {n[0]:,} notas, {n[1]} deputados, R$ {n[2] / 1e6:,.1f} mi", flush=True)


def carregar_cota_senado(con: duckdb.DuckDBPyConnection) -> None:
    arqs = []
    for ano in anos():
        destino = PASTA / "senado" / f"ceaps-{ano}.json"
        if not destino.exists() or ano >= ano_corrente() - 1:
            destino.parent.mkdir(parents=True, exist_ok=True)
            try:
                bruto = abrir(URL_COTA_SENADO.format(ano=ano), json_=True, timeout=300)
                json.loads(bruto)   # a API às vezes corta a resposta: só grava se o JSON estiver inteiro
                destino.write_bytes(bruto)
            except Exception as e:   # noqa: BLE001
                if not destino.exists():
                    raise
                print(f"  cota do Senado {ano}: {e}; fica a cópia baixada antes", flush=True)
        arqs.append(f"'{destino}'")
    con.execute(f"""CREATE OR REPLACE TABLE sen AS SELECT codSenador::VARCHAR AS id, nomeSenador AS nome,
                     tipoDespesa AS cat, fornecedor AS forn, coalesce(cpfCnpj, '') AS doc_bruto,
                     regexp_replace(coalesce(cpfCnpj, ''), '[^0-9]', '', 'g') AS doc,
                     valorReembolsado::DOUBLE AS v, ano::INTEGER AS ano, mes::INTEGER AS mes
                   FROM read_json([{", ".join(arqs)}], format='array', union_by_name=true)""")
    n = con.execute("SELECT count(*), count(DISTINCT id), sum(v) FROM sen").fetchone()
    print(f"cota do Senado: {n[0]:,} notas, {n[1]} senadores, R$ {n[2] / 1e6:,.1f} mi", flush=True)


def _lista(x) -> list:
    """A API do Senado escreve um item só sem a lista em volta."""
    return x if isinstance(x, list) else [x] if x else []


def exercicios(mandatos: list[dict]) -> list[tuple[str, str | None]]:
    """(início, fim) de cada período em que exerceu o mandato; o fim é None para quem está no cargo. O suplente que
    nunca assumiu não tem nenhum."""
    return [(e["DataInicio"], e.get("DataFim")) for m in mandatos
            for e in _lista((m.get("Exercicios") or {}).get("Exercicio")) if e.get("DataInicio")]


def senadores() -> dict[str, dict]:
    """Código do senador → nome, nome completo, estado, partido, sexo, foto e os períodos no cargo (legislatura 57, com
    os suplentes, inclusive os que nunca assumiram: esses ficam com "exercicio" vazio)."""
    lista = []
    for leg in ("56", "57"):   # a 56 só para quem saiu em janeiro de 2023; a 57 sobrescreve
        d = json.loads(abrir(URL_SENADORES.replace("/57", f"/{leg}"), json_=True))
        lista += d["ListaParlamentarLegislatura"]["Parlamentares"]["Parlamentar"]
    saida = {}
    for p in lista:
        i = p["IdentificacaoParlamentar"]
        mandatos = _lista((p.get("Mandatos") or {}).get("Mandato"))
        uf = i.get("UfParlamentar") or next((m.get("UfParlamentar") for m in mandatos if m.get("UfParlamentar")), None)
        saida[i["CodigoParlamentar"]] = {
            "nome": i.get("NomeParlamentar"), "completo": i.get("NomeCompletoParlamentar"), "uf": uf,
            "partido": i.get("SiglaPartidoParlamentar"), "sexo": i.get("SexoParlamentar"),
            "foto": (i.get("UrlFotoParlamentar") or "").replace("http://", "https://"),
            "titular": any(m.get("DescricaoParticipacao") == "Titular" for m in mandatos),
            # Quem se reelegeu tem o mandato anterior só na lista da legislatura 56.
            "exercicio": sorted({*exercicios(mandatos), *saida.get(i["CodigoParlamentar"], {}).get("exercicio", [])},
                                key=lambda e: (e[0], e[1] or "9999")),
        }
    return saida


def dias_por_mes(exercicio: list[tuple[str, str | None]], ano: int, ate: dt.date) -> list[int]:
    """Os dias no cargo em cada mês do ano, contando o primeiro e o último, até a data dada."""
    dias = set()
    for ini, fim in exercicio:
        d = max(dt.date.fromisoformat(ini), dt.date(ano, 1, 1))
        ultimo = min(dt.date.fromisoformat(fim) if fim else ate, ate, dt.date(ano, 12, 31))
        while d <= ultimo:
            dias.add(d)
            d += dt.timedelta(days=1)
    return [sum(1 for d in dias if d.month == m) for m in range(1, 13)]


def senadores_sem_cota(sens: dict[str, dict], com_cota: set[str], ate: dt.date) -> dict[str, dict[int, list[int]]]:
    """Quem exerceu o mandato desde PRIMEIRO_ANO e não aparece nas notas da cota: código → ano → dias no cargo em cada
    mês (só os anos com algum dia). O suplente que nunca assumiu, ou que só assumiu antes, não entra."""
    saida = {}
    for cod, s in sens.items():
        if cod in com_cota:
            continue
        por_ano = {ano: dias_por_mes(s["exercicio"], ano, ate) for ano in range(PRIMEIRO_ANO, ate.year + 1)}
        por_ano = {ano: dias for ano, dias in por_ano.items() if any(dias)}
        if por_ano:
            saida[cod] = por_ano
    return saida


# ---------------------------------------------------------------- 2. natureza jurídica dos fornecedores

def natureza_fornecedores(raizes: set[str], completa: bool) -> dict[str, str]:
    """Raiz do CNPJ → natureza jurídica. Cache em data/raw/receita-federal/natureza-politicos.csv. Com completa=True,
    as raízes que faltam são procuradas nos arquivos Empresas da Receita (~1,3 GB, um por vez, apagados depois); sem,
    a raiz que falta fica sem natureza (e o nome com CPF ainda a marca como pessoa)."""
    cache = PASTA_RECEITA / "natureza-politicos.csv"
    nat: dict[str, str] = {}
    if cache.exists():
        with cache.open(encoding="utf-8") as f:
            nat = {r[0]: r[1] for r in csv.reader(f, delimiter=";") if len(r) == 2}
    # Aproveita o cache de outros passos (benefícios fiscais, dívida ativa), que tem o mesmo formato.
    for outro in PASTA_RECEITA.glob("natureza-20*.csv"):
        with outro.open(encoding="utf-8") as f:
            for r in csv.reader(f, delimiter=";"):
                if len(r) == 2 and r[0] in raizes:
                    nat.setdefault(r[0], r[1])
    faltam = raizes - set(nat)
    print(f"natureza jurídica: {len(raizes) - len(faltam):,} de {len(raizes):,} fornecedores no cache", flush=True)
    if faltam and completa:
        from .divida_ativa import URL_RECEITA, _baixar, ultimo_mes_receita
        tmp = PASTA_RECEITA / "cnpj-tmp"
        try:
            mes = ultimo_mes_receita()
            for i in range(10):
                arq = _baixar(f"{URL_RECEITA}{mes}/Empresas{i}.zip", tmp / f"Empresas{i}.zip", receita=True)
                with zipfile.ZipFile(arq) as z:
                    for membro in z.namelist():
                        for r in csv.reader(io.TextIOWrapper(z.open(membro), encoding="latin-1", newline=""), delimiter=";"):
                            if r and r[0] in faltam:
                                nat[r[0]] = r[2]
                arq.unlink()
                print(f"  Empresas{i}: {len(nat):,} raízes com natureza", flush=True)
        except Exception as e:   # noqa: BLE001 — a Receita fora do ar não impede a carga: segue com o cache
            print(f"natureza jurídica: a Receita falhou ({e}); segue com o que já estava no cache", flush=True)
            shutil.rmtree(tmp, ignore_errors=True)
    PASTA_RECEITA.mkdir(parents=True, exist_ok=True)
    with cache.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";").writerows(sorted((k, v) for k, v in nat.items() if k in raizes))
    return nat


# ---------------------------------------------------------------- 3. gabinete

def verba_gabinete(ids: list[str]) -> dict[tuple[str, int], dict]:
    """(id, ano) → {"gasto", "disponivel", "meses"}, lido da página de cada deputado. Anos fechados ficam em cache."""
    pasta = PASTA / "verba-gabinete"
    pasta.mkdir(parents=True, exist_ok=True)

    def um(id_: str, ano: int):
        arq = pasta / f"{id_}-{ano}.json"
        if arq.exists() and ano < ano_corrente():
            return (id_, ano), json.loads(arq.read_text(encoding="utf-8"))
        try:
            t = abrir(URL_VERBA.format(id=id_, ano=ano), tentativas=3, timeout=60).decode("utf-8", "replace")
        except Exception as e:   # noqa: BLE001
            print(f"  verba de gabinete {id_}/{ano}: {e}", flush=True)
            return (id_, ano), None
        m = re.search(r"<table.*?</table>", t, re.S)
        meses = []
        for linha in re.findall(r"<tr.*?</tr>", m.group(0) if m else "", re.S):
            cel = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)]
            if len(cel) >= 3 and cel[0].isdigit():
                num = lambda s: float(s.replace(".", "").replace(",", ".")) if re.match(r"^[\d.]+,\d{2}$", s) else 0.0
                meses.append([int(cel[0]), num(cel[1]), num(cel[2])])
        r = {"meses": len([x for x in meses if x[2] > 0]), "disponivel": round(sum(x[1] for x in meses), 2),
             "gasto": round(sum(x[2] for x in meses), 2)}
        arq.write_text(json.dumps(r), encoding="utf-8")
        return (id_, ano), r

    pedidos = [(i, a) for i in ids for a in anos()]
    saida = {}
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        for k, r in ex.map(lambda p: um(*p), pedidos):
            if r and r["gasto"] > 0:
                saida[k] = r
    print(f"verba de gabinete: {len(saida):,} deputado-anos com gasto", flush=True)
    return saida


def assessores_camara(nomes: dict[str, str]) -> dict[str, int]:
    """id do deputado → secretários parlamentares hoje. A lotação é "GAB. 4/848 - TABATA AMARAL"; casa pelo slug do nome."""
    arq = baixar(URL_FUNCIONARIOS_CAMARA, PASTA / "camara" / "funcionarios.csv", refazer=True)
    conta: Counter[str] = Counter()
    with arq.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r.get("grupo") == "Secretário Parlamentar" and " - " in (r.get("lotacao") or ""):
                conta[slug(r["lotacao"].split(" - ", 1)[1])] += 1
    por_slug: dict[str, list[str]] = defaultdict(list)
    for id_, nome in nomes.items():
        por_slug[slug(nome)].append(id_)
    saida = {}
    for s, n in conta.items():
        if len(por_slug.get(s, [])) == 1:
            saida[por_slug[s][0]] = n
    arq.unlink(missing_ok=True)   # tem nomes de servidores: não fica no disco
    print(f"assessores da Câmara: {len(saida)} gabinetes casados de {len(conta)}", flush=True)
    return saida


def assessores_senado(sens: dict[str, dict]) -> dict[str, int]:
    """código do senador → servidores ativos no gabinete e nos escritórios de apoio dele."""
    lista = json.loads(abrir(URL_SERVIDORES_SENADO, json_=True, timeout=300))
    conta: Counter[str] = Counter()
    for s in lista:
        lot = ((s.get("lotacao") or {}).get("nome") or "").strip()
        if s.get("situacao") != "ATIVO" or s.get("vinculo") == "PARLAMENTAR":
            continue
        m = re.match(r"^(?:Gabinete|Escrit[óo]rio de Apoio.*?)\s+d[oa] Senador[a]?\s+(.+)$", lot)
        if m:
            conta[slug(m.group(1))] += 1
    por_slug: dict[str, list[str]] = defaultdict(list)
    for cod, s in sens.items():
        por_slug[slug(s["nome"] or "")].append(cod)
    saida = {por_slug[k][0]: n for k, n in conta.items() if len(por_slug.get(k, [])) == 1}
    print(f"assessores do Senado: {len(saida)} gabinetes casados de {len(conta)}", flush=True)
    return saida


# ---------------------------------------------------------------- 4. emendas

def fonte_das_emendas(con: duckdb.DuckDBPyConnection) -> str:
    """O Parquet dos pagamentos gravado aqui, ou o público."""
    if EMENDAS_LOCAL.exists():
        return str(EMENDAS_LOCAL)
    con.execute("INSTALL httpfs; LOAD httpfs")
    return EMENDAS_URL


def por_emendas(con: duckdb.DuckDBPyConnection, politicos: list[dict], fonte: str) -> None:
    """Põe em cada página do Congresso as emendas individuais e Pix pagas da pessoa, ano a ano, no lugar das que houver.

    A conta é por pessoa, e não pelo nome que a CGU escreve (autores_emendas.py): quem aparece com mais de um nome é somado, e
    quem tem o mesmo nome de outro fica só com as suas. Roda depois de ligar_mesma_pessoa e dos endereços: só a página do
    cargo atual recebe as emendas. O ranking é entre as pessoas com emendas pagas no ano.

    Além de "emendas" em cada ano, a página ganha:
    - autor: o nome na CGU, como na busca (/emendas/buscar?autor=), ou None se nada foi pago desde PRIMEIRO_ANO. Com mais
      de um, o que é igual ao da página ou, sem nenhum igual, o que tem mais dinheiro;
    - emendas.nomes: [[nome na CGU, valor], …], só no ano em que não é apenas o autor;
    - nomes: todos os nomes na CGU, de qualquer ano, só se forem mais de um;
    - homonimos: quem mais usa um nome igual na CGU, ou igual ao da página: {nome, uf, pagina, anos (dos pagamentos),
      feitas ([primeiro, último] ano das emendas), junto (a busca pelo nome mistura os dois)};
    - feitas: o mesmo intervalo, da própria pessoa, só se houver homônimos."""
    from . import autores_emendas   # aqui dentro porque ele usa este módulo
    for p in politicos:
        p["autor"] = None
        for k in ("nomes", "homonimos", "feitas"):
            p.pop(k, None)
        p["anos"] = {a: y for a, x in p["anos"].items() if (y := {k: v for k, v in x.items() if k != "emendas"})}
    codigos = autores_emendas.separar_autores(con, f"read_parquet('{fonte}')", "em_autor")
    pessoas = autores_emendas.juntar(json.loads(autores_emendas.CADASTRO.read_text(encoding="utf-8")), politicos)
    dono, avisos = autores_emendas.atribuir(codigos, pessoas)
    for a in avisos:
        print(f"  aviso: {a}", flush=True)
    indice = {id(q): i for i, q in enumerate(pessoas)}
    con.execute("CREATE OR REPLACE TABLE em_dono (autor VARCHAR, cod VARCHAR, i INTEGER)")
    con.executemany("INSERT INTO em_dono VALUES (?, ?, ?)", [[a, k, indice[id(q)] if q else None] for (a, k), q in dono.items()])
    con.execute(f"""CREATE OR REPLACE TABLE em AS SELECT d.i, e.autor, e.ano, e.tipo, e.municipio, e.uf, e.ibge,
                      coalesce(nullif(e.area, ''), 'Sem área') AS area, e.valor
                    FROM em_autor e JOIN em_dono d ON e.autor = d.autor AND e.cod IS NOT DISTINCT FROM d.cod
                    WHERE e.ano >= {PRIMEIRO_ANO}""")
    por_pessoa: dict[int, dict[int, dict]] = defaultdict(dict)
    for i, ano, v, lugares, pix, posicao, de in con.execute("""SELECT i, ano, sum(valor) AS v,
                           count(DISTINCT coalesce(nullif(ibge, ''), municipio || uf))::INTEGER AS lugares,
                           sum(CASE WHEN tipo = 'Pix' THEN valor ELSE 0 END) AS pix,
                           rank() OVER (PARTITION BY ano ORDER BY sum(valor) DESC)::INTEGER AS posicao,
                           count(*) OVER (PARTITION BY ano)::INTEGER AS de
                         FROM em WHERE i IS NOT NULL GROUP BY i, ano""").fetchall():
        por_pessoa[i][ano] = {"total": round(v), "lugares": lugares, "pix": round(pix), "posicao": posicao, "de": de,
                              "onde": [], "area": []}
    for i, ano, mun, uf, ibge, v in con.execute(f"""
            SELECT i, ano, municipio, uf, ibge, v FROM (
              SELECT i, ano, min(municipio) AS municipio, min(uf) AS uf, nullif(ibge, '') AS ibge,
                     sum(valor) AS v, row_number() OVER (PARTITION BY i, ano ORDER BY sum(valor) DESC, min(municipio), min(uf)) AS n
              FROM em WHERE i IS NOT NULL GROUP BY i, ano, coalesce(nullif(ibge, ''), municipio || uf), nullif(ibge, ''))
            WHERE n <= {MAX_LUGARES} ORDER BY i, ano, n""").fetchall():
        por_pessoa[i][ano]["onde"].append([mun or "Sem lugar", uf or "", ibge, round(v)])
    for i, ano, area, v in con.execute(f"""
            SELECT i, ano, area, v FROM (
              SELECT i, ano, area, sum(valor) AS v, row_number() OVER (PARTITION BY i, ano ORDER BY sum(valor) DESC, area) AS n
              FROM em WHERE i IS NOT NULL GROUP BY i, ano, area) WHERE n <= {MAX_AREAS} ORDER BY i, ano, n""").fetchall():
        por_pessoa[i][ano]["area"].append([area, round(v)])
    nomes: dict[int, dict[int, list]] = defaultdict(lambda: defaultdict(list))   # pessoa → ano → [[nome na CGU, valor]]
    for i, ano, autor, v in con.execute("""SELECT i, ano, autor, sum(valor) AS v FROM em WHERE i IS NOT NULL
                                           GROUP BY i, ano, autor ORDER BY i, ano, v DESC, autor""").fetchall():
        nomes[i][ano].append([autor, round(v)])
    # De todos os anos, porque a busca pelo nome vai até o primeiro.
    todos: dict[int, list[str]] = defaultdict(list)                         # pessoa → nomes na CGU, do maior valor para o menor
    anos_pagos: dict[int, set[int]] = defaultdict(set)
    feitas: dict[int, list[int]] = {}
    quem_usa: dict[str, set[int]] = defaultdict(set)                        # nome comparável → pessoas
    for i, autor, anos_, de, ate in con.execute("""SELECT d.i, e.autor, list(DISTINCT e.ano), min(e.feita), max(e.feita)
            FROM em_autor e JOIN em_dono d ON e.autor = d.autor AND e.cod IS NOT DISTINCT FROM d.cod
            WHERE d.i IS NOT NULL GROUP BY d.i, e.autor ORDER BY d.i, sum(e.valor) DESC, e.autor""").fetchall():
        todos[i].append(autor)
        anos_pagos[i] |= set(anos_)
        quem_usa[autores_emendas.chave(autor)].add(i)
        if de:
            feitas[i] = [min(de, feitas.get(i, [de])[0]), max(ate, feitas.get(i, [0, ate])[1])]

    de_chave = {k: i for i, q in enumerate(pessoas) for k in q.ids}
    n = 0
    for p in politicos:
        if p["casa"] not in ("camara", "senado") or not p["atual"]:
            continue
        i = de_chave[p["chave"]]
        soma: Counter[str] = Counter()
        for lista in nomes[i].values():
            for autor, v in lista:
                soma[autor] += v
        if soma:
            p["autor"] = next((a for a in sorted(soma) if slug(a) == slug(p["nome"])), em_ordem(soma)[0][0])
            n += 1
        for ano, e in por_pessoa[i].items():
            if {a for a, _ in nomes[i][ano]} != {p["autor"]}:
                e = e | {"nomes": nomes[i][ano]}
            p["anos"].setdefault(str(ano), {})["emendas"] = e
        p["anos"] = dict(sorted(p["anos"].items()))
        if len(todos[i]) > 1:
            p["nomes"] = todos[i]
        meus = {autores_emendas.chave(x) for x in todos[i]}
        outros = {j for k in meus | {autores_emendas.chave(p["nome"])} for j in quem_usa.get(k, ())} - {i}
        if outros:
            p["homonimos"] = [{"nome": pessoas[j].nome, "uf": pessoas[j].uf, "pagina": pessoas[j].pagina, "anos": sorted(anos_pagos[j]), "feitas": feitas.get(j),
                               "junto": any(autores_emendas.chave(x) in meus for x in todos[j])} for j in sorted(outros)]
            p["feitas"] = feitas.get(i)
    print(f"emendas: {n:,} páginas com emendas pagas desde {PRIMEIRO_ANO}; {sum(1 for p in politicos if p.get('nomes'))} com mais de um nome na CGU, somados; "
          f"{sum(1 for p in politicos if p.get('homonimos'))} com o nome de outra pessoa", flush=True)


# ---------------------------------------------------------------- 5. TSE

def _tse_zip(conjunto: str, ano: int) -> Path:
    return baixar(URL_TSE.format(conjunto=conjunto, ano=ano), PASTA_TSE / f"{conjunto}_{ano}.zip")


def _csv_do_zip(z: Path, membro: str, destino: Path) -> Path:
    """Extrai um CSV do TSE já em UTF-8 (o DuckDB recusa alguns bytes do Latin-1 deles)."""
    destino.mkdir(parents=True, exist_ok=True)
    saida = destino / membro
    with zipfile.ZipFile(z) as zf, zf.open(membro) as ent, saida.open("w", encoding="utf-8", newline="") as sai:
        for linha in io.TextIOWrapper(ent, encoding="latin-1", newline=""):
            sai.write(linha)
    return saida


CARGOS_TSE = ("DEPUTADO FEDERAL", "SENADOR", "1º SUPLENTE", "2º SUPLENTE")
# Os cargos que só têm a página pelo TSE (por ora): eleitos de 2022 para o estado.
CARGOS_ESTADUAIS = ("GOVERNADOR", "DEPUTADO ESTADUAL", "DEPUTADO DISTRITAL")
CASA_DO_CARGO = {"GOVERNADOR": "governo", "DEPUTADO ESTADUAL": "assembleia", "DEPUTADO DISTRITAL": "assembleia"}
MAX_CIDADES_VOTOS = 5


def tse(con: duckdb.DuckDBPyConnection, sens: dict[str, dict]) -> dict[str, dict]:
    """chave do político → a candidatura que o levou ao cargo, com votos, bens e receitas.
    - "camara-<id>": deputados federais, casados pelo CPF (só na memória);
    - "senado-<cod>": senadores, pelo nome completo e o estado;
    - "tse-<SQ_CANDIDATO>": governadores, deputados estaduais e distritais eleitos em 2022, que (por ora) só têm a
      página pelo TSE. A chave é o número da candidatura no TSE, nunca o CPF. Esses levam também o nome completo
      (para ligar à página da Câmara ou do Senado da mesma pessoa) e as cidades onde tiveram mais votos."""
    tmp = PASTA_TSE / "tmp"
    cand_partes = []
    for ano in (2018, 2022):
        z = _tse_zip("consulta_cand", ano)
        arq = _csv_do_zip(z, f"consulta_cand_{ano}_BRASIL.csv", tmp)
        cargos = CARGOS_TSE + (CARGOS_ESTADUAIS if ano == 2022 else ())
        cand_partes.append(f"""SELECT {ano} AS eleicao, SQ_CANDIDATO AS sq, SG_UF AS uf, DS_CARGO AS cargo,
              NM_CANDIDATO AS completo, NM_URNA_CANDIDATO AS urna, regexp_replace(NR_CPF_CANDIDATO, '[^0-9]', '', 'g') AS cpf,
              SG_PARTIDO AS partido, DS_GENERO AS genero, DS_SIT_TOT_TURNO AS situacao, TRY_CAST(NR_TURNO AS INTEGER) AS turno
            FROM read_csv('{arq}', delim=';', header=true, all_varchar=true)
            WHERE DS_CARGO IN {cargos}""")
    con.execute(f"CREATE OR REPLACE TEMP TABLE cand AS {' UNION ALL '.join(cand_partes)}")
    # Câmara: pelo CPF; o par sai sem ele.
    # Um CPF pode ter mais de uma linha (candidatura substituída, recurso): fica a que se elegeu, senão a mais votada
    # na totalização (a de situação final), senão a primeira.
    con.execute("""CREATE OR REPLACE TEMP TABLE par AS
                   SELECT 'camara-' || c.id AS chave,
                          arg_max(k.sq, (k.situacao ILIKE 'ELEITO%')::INTEGER * 2 + (k.situacao ILIKE 'SUPLENTE%')::INTEGER) AS sq,
                          2022 AS eleicao
                   FROM cam_cpf c JOIN cand k ON k.cpf = c.cpf AND k.cargo = 'DEPUTADO FEDERAL' AND k.eleicao = 2022
                   GROUP BY 1""")
    con.execute("DROP TABLE cam_cpf")
    con.execute("ALTER TABLE cand DROP COLUMN cpf")
    # Senado: nome completo e estado; senão, nome parlamentar e nome de urna.
    linhas = con.execute(f"""SELECT sq, eleicao, uf, cargo, completo, urna FROM cand
                            WHERE cargo <> 'DEPUTADO FEDERAL' AND cargo NOT IN {CARGOS_ESTADUAIS}
                              AND (situacao ILIKE 'ELEITO%' OR cargo LIKE '%SUPLENTE')""").fetchall()
    por_completo, por_urna = defaultdict(list), defaultdict(list)
    for sq, eleicao, uf, cargo, completo, urna in linhas:
        por_completo[(slug(completo), uf)].append((eleicao, sq))
        por_urna[(slug(urna), uf)].append((eleicao, sq))
    pares_sen = []
    for cod, s in sens.items():
        achados = por_completo.get((slug(s["completo"] or ""), s["uf"])) or por_urna.get((slug(s["nome"] or ""), s["uf"]))
        if achados:
            eleicao, sq = max(achados)
            pares_sen.append((f"senado-{cod}", sq, eleicao))
    if pares_sen:
        con.executemany("INSERT INTO par VALUES (?, ?, ?)", pares_sen)
    print(f"TSE: {con.execute('SELECT count(*) FROM par').fetchone()[0]} políticos casados com a candidatura", flush=True)
    # Governadores e deputados estaduais e distritais eleitos em 2022: a página é a candidatura.
    con.execute(f"""INSERT INTO par SELECT DISTINCT 'tse-' || sq, sq, 2022 FROM cand
                    WHERE eleicao = 2022 AND cargo IN {CARGOS_ESTADUAIS} AND situacao ILIKE 'ELEITO%'""")
    for cargo, n in con.execute("""SELECT k.cargo, count(DISTINCT p.sq) FROM par p JOIN cand k USING (sq)
                                   WHERE p.chave LIKE 'tse-%' GROUP BY 1 ORDER BY 1""").fetchall():
        print(f"TSE: {n} eleitos para {cargo.lower()} em 2022", flush=True)

    sqs = {sq for (sq,) in con.execute("SELECT sq FROM par").fetchall()}
    # Bens: só o tipo e o valor.
    bens: dict[str, dict] = defaultdict(lambda: {"total": 0.0, "tipos": Counter()})
    for ano in (2018, 2022):
        arq = _csv_do_zip(_tse_zip("bem_candidato", ano), f"bem_candidato_{ano}_BRASIL.csv", tmp)
        for sq, tipo_, v in con.execute(f"""SELECT SQ_CANDIDATO, DS_TIPO_BEM_CANDIDATO,
                    TRY_CAST(replace(VR_BEM_CANDIDATO, ',', '.') AS DOUBLE)
                FROM read_csv('{arq}', delim=';', header=true, all_varchar=true)""").fetchall():
            if sq in sqs and v:
                bens[sq]["total"] += v
                bens[sq]["tipos"][nome_bem(tipo_)] += v
    # Receitas: por origem; partidos pelo nome; pessoa física só somada.
    receitas: dict[str, dict] = defaultdict(lambda: {"total": 0.0, "origens": Counter(), "partidos": Counter(), "pf": [0, 0.0]})
    for ano in (2018, 2022):
        z = baixar(URL_TSE_CONTAS.format(ano=ano), PASTA_TSE / f"prestacao_de_contas_eleitorais_candidatos_{ano}.zip")
        arq = _csv_do_zip(z, f"receitas_candidatos_{ano}_BRASIL.csv", tmp)
        con.execute(f"CREATE OR REPLACE TEMP TABLE alvo AS SELECT unnest(?::VARCHAR[]) AS sq", [list(sqs)])
        for sq, fonte, origem, doc, doador, v in con.execute(f"""
                SELECT r.SQ_CANDIDATO, r.DS_FONTE_RECEITA, r.DS_ORIGEM_RECEITA,
                       regexp_replace(r.NR_CPF_CNPJ_DOADOR, '[^0-9]', '', 'g'),
                       CASE WHEN r.SG_PARTIDO_DOADOR NOT LIKE '#NULO%' AND r.DS_ESFERA_PARTIDARIA_DOADOR NOT LIKE '#NULO%'
                            THEN r.SG_PARTIDO_DOADOR || ', direção ' || CASE WHEN r.DS_ESFERA_PARTIDARIA_DOADOR ILIKE '%estadual%' THEN 'estadual' ELSE lower(r.DS_ESFERA_PARTIDARIA_DOADOR) END
                            ELSE r.NM_DOADOR END,
                       TRY_CAST(replace(r.VR_RECEITA, ',', '.') AS DOUBLE)
                FROM read_csv('{arq}', delim=';', header=true, all_varchar=true) r
                JOIN alvo a ON a.sq = r.SQ_CANDIDATO""").fetchall():
            if not v:
                continue
            g = grupo_receita(fonte, origem)
            rc = receitas[sq]
            rc["total"] += v
            rc["origens"][g] += v
            if g == "Pessoas físicas":
                rc["pf"][0] += 1
                rc["pf"][1] += v
            elif "partido" in (origem or "").lower() and len(doc) == 14:
                rc["partidos"][doador if "," in (doador or "") else nome_proprio(doador)] += v
        arq.unlink(missing_ok=True)
    # Votos: a soma das zonas, no primeiro turno (e no segundo, para governador). Para os cargos estaduais, também
    # as cidades com mais votos e a parte dos votos que veio de cada uma.
    votos: Counter[str] = Counter()
    votos2: Counter[str] = Counter()
    cidades: dict[str, Counter] = defaultdict(Counter)
    estaduais = {sq for (sq,) in con.execute("SELECT sq FROM par WHERE chave LIKE 'tse-%'").fetchall()}
    cargos_votos = ", ".join(f"'{c}'" for c in ("DEPUTADO FEDERAL", "SENADOR") + CARGOS_ESTADUAIS)
    for ano in (2018, 2022):
        z = _tse_zip("votacao_candidato_munzona", ano)
        with zipfile.ZipFile(z) as zf:
            # Um arquivo por estado. O _BRASIL.csv repete todos os estados juntos (somar os dois dobra os votos) e
            # o _BR.csv tem a votação para presidente: os dois ficam de fora.
            membros = arquivos_de_votos(zf.namelist())
        for membro in membros:
            arq = _csv_do_zip(z, membro, tmp)
            for sq, turno, cod, mun, uf, v in con.execute(f"""SELECT SQ_CANDIDATO, NR_TURNO, CD_MUNICIPIO, min(NM_MUNICIPIO),
                        min(SG_UF), sum(TRY_CAST(QT_VOTOS_NOMINAIS AS BIGINT))
                    FROM read_csv('{arq}', delim=';', header=true, all_varchar=true)
                    WHERE upper(DS_CARGO) IN ({cargos_votos})
                    GROUP BY 1, 2, 3""").fetchall():
                if sq not in sqs:
                    continue
                if turno == "1":
                    votos[sq] += int(v or 0)
                    if sq in estaduais:
                        cidades[sq][(cod, mun, uf)] += int(v or 0)
                else:
                    votos2[sq] += int(v or 0)
            arq.unlink(missing_ok=True)
    saida = {}
    for chave, sq, eleicao in con.execute("""SELECT p.chave, p.sq, p.eleicao FROM par p""").fetchall():
        k = con.execute("SELECT cargo, uf, partido, genero, situacao, urna, completo FROM cand WHERE sq = ? ORDER BY turno DESC LIMIT 1", [sq]).fetchone()
        b, r = bens.get(sq), receitas.get(sq)
        saida[chave] = {
            "eleicao": eleicao, "cargo": k[0].title().replace("º Suplente", "º suplente"), "uf": k[1], "partido": k[2],
            "genero": k[3], "situacao": situacao_tse(k[4]), "urna": nome_proprio(k[5], pessoa=True), "votos": votos.get(sq),
            "bens": {"total": round(b["total"]), "tipos": [[t, round(v)] for t, v in em_ordem(b["tipos"])[:5]]} if b else None,
            "receitas": {"total": round(r["total"]), "origens": [[o, round(v)] for o, v in em_ordem(r["origens"])],
                         "partidos": [[p, round(v)] for p, v in em_ordem(r["partidos"])[:3]],
                         "pf": [r["pf"][0], round(r["pf"][1])]} if r else None,
        }
        if chave.startswith("tse-"):
            e = saida[chave]
            e["sq"] = sq
            e["completo"] = k[6]   # o nome completo, que o TSE publica: liga à página da Câmara ou do Senado
            if votos2.get(sq):
                e["votos2"] = votos2[sq]
            tot = votos.get(sq) or 0
            e["cidades"] = [[nome_proprio(mun), uf, cod, v, round(v / tot, 4) if tot else 0]
                            for (cod, mun, uf), v in em_ordem(cidades[sq])[:MAX_CIDADES_VOTOS]]
            e["nCidades"] = sum(1 for v in cidades[sq].values() if v > 0)
    # A posição de cada eleito estadual entre os eleitos do mesmo cargo e estado, pelos votos do 1º turno.
    grupos: dict[tuple, list] = defaultdict(list)
    for chave, e in saida.items():
        if chave.startswith("tse-") and e["cargo"] != "Governador":
            grupos[(e["cargo"], e["uf"])].append(e)
    for lista in grupos.values():
        lista.sort(key=lambda e: (-(e["votos"] or 0), e["urna"]))
        for i, e in enumerate(lista):
            e["posicao"] = [i + 1, len(lista)]
    shutil.rmtree(tmp, ignore_errors=True)
    return saida


def arquivos_de_votos(nomes: list[str]) -> list[str]:
    """Os CSVs de votação por estado (votacao_candidato_munzona_AAAA_SP.csv), sem o _BR e o _BRASIL."""
    return [n for n in nomes if re.search(r"_[A-Z]{2}\.csv$", n) and not n.endswith("_BR.csv")]


def nome_bem(t: str) -> str:
    t = (t or "").strip()
    s = sem_acento(t).lower()
    if "quota" in s or "participac" in s or re.search(r"\bacoes\b", s):
        return "Participação em empresas"
    if s.startswith(("casa", "apartamento", "terreno", "predio", "sala", "loja", "outros bens imoveis", "galpao", "construcao",
                     "terra nua", "benfeitoria")) or "imovel" in s or "rural" in s:
        return "Imóveis"
    if "veiculo" in s or "aeronave" in s or "embarcac" in s:
        return "Veículos"
    if ("deposito" in s or "poupanca" in s or "aplicac" in s or "fundo" in s or "dinheiro" in s or "titulo" in s
            or "renda fixa" in s or "previdencia" in s or "vgbl" in s or "pgbl" in s or "investimento" in s
            or s.startswith("ouro") or "cripto" in s):
        return "Dinheiro e aplicações"
    if "credito" in s or "emprestimo" in s:
        return "Créditos a receber"
    return "Outros bens"


def grupo_receita(fonte: str | None, origem: str | None) -> str:
    f, o = sem_acento(fonte or "").lower(), sem_acento(origem or "").lower()
    if "fundo especial" in f:
        return "Fundo eleitoral"
    if "fundo partidario" in f:
        return "Fundo partidário"
    if "pessoas fisicas" in o or "financiamento coletivo" in o:
        return "Pessoas físicas"
    if "proprios" in o:
        return "Recursos próprios"
    if "partido" in o:
        return "Partido (outros recursos)"
    if "outros candidatos" in o:
        return "Outros candidatos"
    return "Outras origens"


# Os partidos que o TSE escreve por extenso, em maiúsculas: como aparecem na página.
NOME_PARTIDO = {"REPUBLICANOS": "Republicanos", "SOLIDARIEDADE": "Solidariedade", "UNIÃO": "União", "CIDADANIA": "Cidadania",
                "AVANTE": "Avante", "NOVO": "Novo", "PATRIOTA": "Patriota", "PODE": "Podemos", "REDE": "Rede", "AGIR": "Agir",
                "PC do B": "PCdoB", "MOBILIZA": "Mobiliza", "PROS": "Pros"}


def partido_nome(s: str | None) -> str | None:
    return NOME_PARTIDO.get((s or "").strip(), s)


def arruma_tse(t: dict | None) -> dict | None:
    """O partido da candidatura e os partidos que doaram, com o nome como a página mostra (vale também para a cópia
    do TSE já guardada)."""
    if not t:
        return t
    t["partido"] = partido_nome(t.get("partido"))
    r = t.get("receitas")
    if r:
        r["partidos"] = [[(lambda a, _, b: f"{partido_nome(a)},{b}")(*n.partition(",")) if "," in n else n, v] for n, v in r["partidos"]]
    return t


def situacao_tse(s: str) -> str:
    return {"ELEITO": "eleito", "ELEITO POR QP": "eleito por QP", "ELEITO POR MÉDIA": "eleito por média",
            "SUPLENTE": "suplente", "NÃO ELEITO": "não eleito"}.get((s or "").upper(), (s or "").lower())


# ---------------------------------------------------------------- 6. montagem

def resumo_cota(con, tabela: str, id_: str, ano: int, cats: list[tuple[str, str]], nat: dict[str, str]) -> dict | None:
    linhas = con.execute(f"SELECT cat, forn, doc{', doc_bruto' if tabela == 'sen' else ''}, v, mes FROM {tabela} WHERE id = ? AND ano = ?", [id_, ano]).fetchall()
    # (categoria curta, fornecedor, documento como a fonte traz, valor, mês)
    return resumo_linhas([(categoria(l[0], cats), l[1], l[3] if tabela == "sen" else l[2], l[-2], l[-1]) for l in linhas], nat)


# Palavras que só aparecem em nome de empresa. Um fornecedor com CNPJ, sem natureza jurídica no cache e sem nenhuma
# delas, com até 5 palavras ("RACHEL SCHEIN"), é tratado como empresa de uma pessoa: entra somado, sem nome.
MARCAS_DE_EMPRESA = re.compile(r"\b(LTDA|S\.?\s?A|S/A|ME|EPP|EIRELI|CIA|COMPANHIA|LIMITADA|SOCIEDADE|ASSOCIACAO|INSTITUTO|"
                               r"FUNDACAO|COOPERATIVA|BANCO|CONDOMINIO|SINDICATO|IGREJA|PREFEITURA|MUNICIPIO|SECRETARIA|"
                               r"SERVICOS?|TELECOM|PARTIDO|POSTO|HOTEL|COMERCIO|INDUSTRIA|EDITORA|JORNAL|RADIO|TV|GRAFICA|"
                               r"COMUNICACAO|TECNOLOGIA|CONSULTORIA|ASSESSORIA|PUBLICIDADE|MARKETING|DISTRIBUIDORA|"
                               r"LOCADORA|TRANSPORTES?|VIAGENS|TURISMO|EVENTOS|PRODUCOES|SOLUCOES|SISTEMAS|ADVOGADOS|"
                               r"CONTABIL|ENGENHARIA|IMOVEIS|EMPREENDIMENTOS|PARTICIPACOES|HOLDING|GRUPO|BRASIL)\b")


def uma_pessoa_pelo_nome(nome: str) -> bool:
    """O nome diz que a empresa é de uma pessoa só: "35.596.258 FULANO DE TAL" (a razão social do MEI começa pela
    raiz do CNPJ), EIRELI, sociedade individual ou unipessoal."""
    n = sem_acento(nome or "").upper()
    return bool(re.match(r"^\d{2}\.?\d{3}\.?\d{3}\s", n) or re.search(r"\b(EIRELI|SOCIEDADE INDIVIDUAL|UNIPESSOAL|MEI)\b", n))


def parece_pessoa(nome: str) -> bool:
    n = sem_acento(nome or "").upper()
    if uma_pessoa_pelo_nome(n):
        return True
    return bool(n) and not MARCAS_DE_EMPRESA.search(n) and len(n.split()) <= 5 and not re.search(r"\d", n)


def resumo_linhas(linhas: list[tuple], nat: dict[str, str]) -> dict | None:
    """O resumo de um ano de cota ou verba. Cada linha: (categoria, fornecedor, documento, valor, mês). O documento é o
    da fonte (CNPJ, CPF mascarado) ou "PF" (pessoa física já marcada na leitura, sem o CPF)."""
    if not linhas:
        return None
    por_cat: Counter[str] = Counter()
    por_mes = [0.0] * 12
    empresas: dict[str, list] = {}
    nomes_emp: dict[str, Counter] = defaultdict(Counter)
    cat_emp: dict[str, Counter] = defaultdict(Counter)
    grupos = {"pessoa_empresa": [set(), 0.0], "pessoa": [0, 0.0], "outro": [0, 0.0]}
    for c, forn, bruto, v, mes in linhas:
        if v is None:
            continue
        doc = re.sub(r"\D", "", bruto or "")
        por_cat[c] += v
        if mes and 1 <= mes <= 12:
            por_mes[mes - 1] += v
        if bruto == "PF":
            tipo_ = "pessoa"
        else:
            tipo_ = tipo_fornecedor(bruto, forn, nat)
            if tipo_ == "empresa" and (uma_pessoa_pelo_nome(forn) or (doc[:8] not in nat and parece_pessoa(forn))):
                tipo_ = "pessoa_empresa"
        if tipo_ == "empresa":
            empresas[doc] = empresas.get(doc, 0.0) + v
            nomes_emp[doc][limpa_nome_empresa(forn)] += 1
            cat_emp[doc][c] += v
        elif tipo_ == "pessoa_empresa":
            grupos["pessoa_empresa"][0].add(doc)
            grupos["pessoa_empresa"][1] += v
        else:
            grupos[tipo_][0] += 1
            grupos[tipo_][1] += v
    total = sum(por_cat.values())
    meses = sum(1 for x in por_mes if abs(x) > 0.005)
    maiores = em_ordem(empresas)[:MAX_FORNECEDORES]
    return {
        "total": round(total), "meses": meses, "porMes": round(total / meses) if meses else 0,
        "categorias": [[c, round(v)] for c, v in em_ordem(por_cat) if round(v)],
        "mes": [round(x) for x in por_mes],
        "fornecedores": [[nome_proprio(mais_comum(nomes_emp[d])), formata_cnpj(d),
                          mais_comum(cat_emp[d]), round(v)] for d, v in maiores],
        "pessoaEmpresa": [len(grupos["pessoa_empresa"][0]), round(grupos["pessoa_empresa"][1])],
        "pessoas": [grupos["pessoa"][0], round(grupos["pessoa"][1])],
        "semDocumento": round(grupos["outro"][1]),
    }


def salario_do_ano(ano: int, meses: int) -> int:
    """Aproximado: os meses com despesa na cota como meses no cargo, o subsídio de cada mês, mais 13º e 1/3 de férias
    proporcionais."""
    if not meses:
        return 0
    ate = 12 if ano < ano_corrente() else dt.date.today().month
    valores = [subsidio(f"{ano}-{m:02d}") for m in range(1, ate + 1)][-meses:]
    base = sum(valores)
    return round(base + (valores[-1] * (1 + 1 / 3)) * meses / 12)


def salario_por_dias(ano: int, dias: list[int]) -> int:
    """O mesmo cálculo de salario_do_ano para quem não tem gasto na cota: cada mês vale a parte dele em que a pessoa
    esteve no cargo. Um ano inteiro dá o mesmo valor dos dois jeitos."""
    partes = [d / calendar.monthrange(ano, m)[1] for m, d in enumerate(dias, 1)]
    if not any(partes):
        return 0
    valores = [subsidio(f"{ano}-{m:02d}") for m in range(1, 13)]
    ultimo = [v for v, x in zip(valores, partes) if x][-1]
    return round(sum(v * x for v, x in zip(valores, partes)) + ultimo * (1 + 1 / 3) * sum(partes) / 12)


def ano_sem_cota(ano: int, dias: list[int], ate: dt.date) -> dict:
    """O ano de quem estava no cargo e não usou a cota: tudo em zero, com os dias no cargo ao lado, para a página dizer
    que é R$ 0 de verdade, e não dado que falta. "ate" é o último mês contado."""
    return {"cota": {"total": 0, "meses": 0, "porMes": 0, "categorias": [], "mes": [0] * 12, "fornecedores": [],
                     "pessoaEmpresa": [0, 0], "pessoas": [0, 0], "semDocumento": 0},
            "salario": salario_por_dias(ano, dias),
            "noCargo": {"dias": sum(dias), "meses": sum(1 for d in dias if d >= 15),
                        "ate": ate.month if ano == ate.year else 12}}


def nomes_civis_camara() -> dict[str, str]:
    """id do deputado → nome civil (o arquivo de deputados dos dados abertos; a coluna de CPF vem vazia e não é lida)."""
    arq = baixar(URL_DEPUTADOS, PASTA / "camara" / "deputados.csv", refazer=True)
    saida = {}
    with arq.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            id_ = (r.get("uri") or "").rstrip("/").rsplit("/", 1)[-1]
            if id_ and r.get("nomeCivil"):
                saida[id_] = r["nomeCivil"]
    return saida


def periodo(p: dict) -> tuple[int, int] | None:
    """(primeiro, último) mês com despesa na cota (ou na verba da Assembleia), como AAAAMM. Para quem só tem a página
    pelo TSE (o eleito estadual sem verba aberta), o mandato desde a posse até dois meses atrás: perde para quem tem
    gasto no último mês publicado em outra Casa, e ganha de quem saiu antes."""
    meses = [int(a) * 100 + i + 1 for a, x in p["anos"].items()
             for i, v in enumerate((x.get("cota") or x.get("verba") or {}).get("mes", [])) if abs(v) > 0]
    # Quem não usou a cota: os meses em que esteve no cargo.
    for ini, fim in p.get("exercicio") or []:
        fim = fim or dt.date.today().isoformat()
        meses += [max(PRIMEIRO_ANO * 100 + 1, int(ini[:4]) * 100 + int(ini[5:7])), int(fim[:4]) * 100 + int(fim[5:7])]
    if meses:
        return (min(meses), max(meses))
    if p.get("casa") in ("assembleia", "governo"):
        h = dt.date.today().replace(day=1) - dt.timedelta(days=32)
        return (202301 if p["casa"] == "governo" else 202302, h.year * 100 + h.month)
    return None


MES_CURTO = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def rotulo_periodo(per: tuple[int, int] | None) -> str | None:
    """"jan/2023", "fev/2023 a out/2026"."""
    if not per:
        return None
    f = lambda m: f"{MES_CURTO[m % 100 - 1]}/{m // 100}"
    return f(per[0]) if per[0] == per[1] else f"{f(per[0])} a {f(per[1])}"


def ligar_mesma_pessoa(politicos: list[dict], completos: dict[str, str]) -> None:
    """Quem passou pelas duas Casas (deputado até janeiro de 2023 e senador depois, ou o contrário) tem uma página
    por cargo. Aqui as páginas da mesma pessoa se ligam: mesmo estado e mesmo nome completo (o nome civil na Câmara,
    o nome completo no Senado). Dois deputados com o mesmo nome parlamentar (pai e filho, por exemplo) não se juntam:
    só pessoas de Casas diferentes. Cada página ganha "outros" (os outros cargos) e "atual" (se é o cargo mais
    recente); a lista mostra só a atual."""
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for p in politicos:
        p["atual"] = True
        p["outros"] = []
        completo = completos.get(p["chave"])
        if completo:
            grupos[(p["uf"], slug(completo))].append(p)
    for membros in grupos.values():
        if len({m["casa"] for m in membros}) < 2:
            continue
        membros.sort(key=lambda m: (periodo(m) or (0, 0))[1])
        atual = membros[-1]
        if any(m["feminino"] for m in membros):   # o gênero vem do TSE ou do Senado; a página antiga pode não ter
            for m in membros:
                m["feminino"] = True
                m["cargo"] = {"Deputado federal": "Deputada federal", "Senador": "Senadora", "Deputado estadual": "Deputada estadual",
                              "Deputado distrital": "Deputada distrital", "Governador": "Governadora"}.get(m["cargo"], m["cargo"])
        for m in membros:
            m["atual"] = m is atual
            if m is not atual:
                # A página do cargo antigo fica com os anos desse cargo e sem as emendas, que são da pessoa e já
                # estão na página atual (o autor é o mesmo nas duas).
                m["anos"] = {a: {k: v for k, v in x.items() if k != "emendas"} for a, x in m["anos"].items()
                             if x.get("cota") or x.get("verba") or (m["casa"] in ("assembleia", "governo") and x.get("salario"))}
                m["autor"] = None
            m["outros"] = [{"chave": o["chave"], "cargo": o["cargo"], "periodo": rotulo_periodo(periodo(o)), "atual": o is atual}
                           for o in membros if o is not m]
    n = sum(1 for p in politicos if not p["atual"])
    print(f"mesma pessoa em duas Casas: {n} páginas de cargo antigo ligadas à atual", flush=True)


def montar(con, tse_dados: dict, com_verba: bool, completa: bool, com_assembleias: bool = True) -> dict:
    sens = senadores()
    tse_dados = {k: arruma_tse(v) for k, v in tse_dados.items()}
    # Nome, estado e partido mais recentes de cada deputado.
    deps = {id_: {"nome": n, "uf": uf, "partido": p} for id_, n, uf, p in con.execute("""
        SELECT id, arg_max(nome, ano * 100 + mes), arg_max(uf, ano * 100 + mes), arg_max(partido, ano * 100 + mes)
        FROM cam GROUP BY id""").fetchall()}
    # A cota só traz quem gastou. Quem exerceu o mandato e não gastou nada entra pela lista oficial, até o último mês com
    # notas no Senado (antes disso, "R$ 0" ainda pode ser nota que não chegou).
    sen_ids = [r[0] for r in con.execute("SELECT DISTINCT id FROM sen").fetchall()]
    ultimo = con.execute("SELECT max(ano * 100 + mes) FROM sen").fetchone()[0]
    ate = min(dt.date.today(), dt.date(ultimo // 100, ultimo % 100, calendar.monthrange(ultimo // 100, ultimo % 100)[1]))
    sem_cota = senadores_sem_cota(sens, set(sen_ids), ate)
    sen_ids += sem_cota
    print(f"senadores no cargo desde {PRIMEIRO_ANO} sem nenhum gasto na cota: {len(sem_cota)} "
          f"({', '.join(sorted(sens[c]['nome'] for c in sem_cota))})", flush=True)

    raizes = {d[:8] for (d,) in con.execute("SELECT DISTINCT doc FROM cam WHERE length(doc) = 14 UNION SELECT DISTINCT doc FROM sen WHERE length(doc) = 14").fetchall()}
    # A verba das Assembleias (assembleias.py): os CNPJs entram na mesma busca de natureza jurídica.
    from . import assembleias, politicos_estaduais
    carregado = assembleias.carregar(baixar=com_assembleias)
    raizes |= {l[7][:8] for l in carregado[0] if len(l[7]) == 14}
    nat = natureza_fornecedores(raizes, completa)
    verba = verba_gabinete(sorted(deps)) if com_verba else {}
    ass_cam = assessores_camara({i: d["nome"] for i, d in deps.items()})
    ass_sen = assessores_senado(sens)

    politicos = []
    for casa, ids in (("camara", sorted(deps)), ("senado", sorted(sen_ids))):
        for id_ in ids:
            chave = f"{casa}-{id_}"
            t = tse_dados.get(chave)
            if casa == "camara":
                d = deps[id_]
                nome, uf, partido = d["nome"], d["uf"], d["partido"]
                foto = f"https://www.camara.leg.br/internet/deputado/bandep/{id_}.jpg"
                feminino = (t or {}).get("genero") == "FEMININO"
                cargo = "Deputada federal" if feminino else "Deputado federal"
            else:
                s = sens.get(id_) or {}
                nome_cota = con.execute("SELECT min(nome) FROM sen WHERE id = ?", [id_]).fetchone()[0]
                nome = s.get("nome") or nome_proprio(nome_cota)
                uf, partido, foto = s.get("uf") or (t or {}).get("uf"), s.get("partido"), s.get("foto")
                feminino = s.get("sexo") == "Feminino"
                cargo = "Senadora" if feminino else "Senador"
            if not uf:
                print(f"  sem estado: {casa} {id_} {nome}; fica fora", flush=True)
                continue
            por_ano = {}
            for ano in anos():
                cota = resumo_cota(con, "cam" if casa == "camara" else "sen", id_, ano,
                                   CATEGORIAS_CAMARA if casa == "camara" else CATEGORIAS_SENADO, nat)
                dias = sem_cota.get(id_, {}).get(ano) if casa == "senado" else None
                if not cota and not dias:
                    continue
                item: dict = ano_sem_cota(ano, dias, ate) if dias else {"cota": cota, "salario": salario_do_ano(ano, cota["meses"])}
                if casa == "camara":
                    tetos = [teto_camara(uf, f"{ano}-{m + 1:02d}") for m, x in enumerate(cota["mes"]) if abs(x) > 0.005]
                    item["cota"]["teto"] = round(sum(t_ for t_ in tetos if t_))
                if (id_, ano) in verba:
                    item["gabinete"] = verba[(id_, ano)]
                por_ano[str(ano)] = item
            if not por_ano:
                continue
            politicos.append({
                "chave": chave, "casa": casa, "id": id_, "nome": nome, "uf": uf, "partido": partido, "cargo": cargo,
                "feminino": feminino, "foto": foto, "autor": None, "tse": t,
                "assessores": (ass_cam if casa == "camara" else ass_sen).get(id_),
                "anos": por_ano,
                **({"exercicio": [e for e in sens[id_]["exercicio"] if (e[1] or "9999") >= f"{PRIMEIRO_ANO}-01-01"]}
                   if casa == "senado" and id_ in sem_cota else {}),
            })

    # Governadores, deputados estaduais e distritais eleitos em 2022 (politicos_estaduais.py).
    estaduais, extras = politicos_estaduais.montar(tse_dados, carregado, subsidio, resumo_linhas, nat)
    politicos += estaduais

    completos = {f"camara-{i}": n for i, n in nomes_civis_camara().items()}
    completos.update({f"senado-{c}": s["completo"] for c, s in sens.items() if s.get("completo")})
    completos.update({p["chave"]: p["tse"].get("completo") for p in estaduais if p["tse"].get("completo")})
    # O nome completo dos eleitos estaduais fica no JSON (o TSE o publica): a carga mensal, sem o cache do TSE, liga
    # as páginas da mesma pessoa a partir da cópia de referência.
    ligar_mesma_pessoa(politicos, completos)

    # Endereço: /politicos/<uf>/<nome>. Se o nome repete no estado, o cargo atual de quem passou pelas duas Casas
    # fica com o endereço limpo e o antigo ganha o cargo no fim; se ainda repetir (dois deputados com o mesmo nome),
    # o id.
    usados: Counter[str] = Counter((p["uf"], slug(p["nome"])) for p in politicos)
    limpos: Counter[str] = Counter((p["uf"], slug(p["nome"])) for p in politicos if p["atual"] and p["outros"])
    for p in politicos:
        s = slug(p["nome"])
        if usados[(p["uf"], s)] > 1 and not (p["atual"] and p["outros"] and limpos[(p["uf"], s)] == 1):
            s = f"{s}-{SUFIXO_CASA[p['casa']]}"
        p["slug"] = s
    repetidos = Counter((p["uf"], p["slug"]) for p in politicos)
    for p in politicos:
        if repetidos[(p["uf"], p["slug"])] > 1:
            p["slug"] = f"{p['slug']}-{p['id']}"
    por_chave = {p["chave"]: p for p in politicos}
    for p in politicos:
        for o in p["outros"]:
            o["slug"] = por_chave[o["chave"]]["slug"]
    # Endereços que já foram ao ar e mudaram: a página nova responde também pelo antigo (redirecionamento).
    anteriores = {}
    if REFERENCIA.exists():
        for q in json.loads(REFERENCIA.read_text(encoding="utf-8")).get("politicos", []):
            anteriores[q["chave"]] = [q.get("slug")] + q.get("slugsAntigos", [])
    for p in politicos:
        antigos = [s_ for s_ in anteriores.get(p["chave"], []) if s_ and s_ != p["slug"]]
        p["slugsAntigos"] = sorted(set(antigos) - {q["slug"] for q in politicos if q["uf"] == p["uf"]})

    por_emendas(con, politicos, fonte_das_emendas(con))

    # Comparação: mediana do gasto por mês dos colegas da mesma Casa e do mesmo estado (com 6 meses ou mais).
    for ano in anos():
        grupos: dict[tuple, list] = defaultdict(list)
        for p in politicos:
            c = p["anos"].get(str(ano), {}).get("cota") if p["casa"] in ("camara", "senado") else None
            if c and c["meses"] >= MESES_MINIMOS:
                grupos[(p["casa"], p["uf"])].append((p, c["porMes"], c["total"]))
        for (casa, uf), lista in grupos.items():
            valores = sorted(v for _, v, _ in lista)
            mediana = statistics.median(valores)
            for p, v, total in lista:
                c = p["anos"][str(ano)]["cota"]
                c["comparacao"] = {"mediana": round(mediana), "n": len(lista), "colegas": valores if casa == "camara" else None}
                if casa == "senado":
                    c["comparacao"]["pares"] = sorted(([q["nome"], q["slug"], t_] for q, _, t_ in lista), key=lambda x: (-x[2], sem_acento(x[0]).lower()))
        # O senador que não usou a cota se compara com os colegas que usaram; a página deles não muda.
        for p in politicos:
            a = p["anos"].get(str(ano), {})
            lista = grupos.get((p["casa"], p["uf"]))
            if lista and a.get("noCargo", {}).get("meses", 0) >= MESES_MINIMOS:
                pares = [[q["nome"], q["slug"], t_] for q, _, t_ in lista] + [[p["nome"], p["slug"], 0]]
                a["cota"]["comparacao"] = {"mediana": round(statistics.median([v for _, v, _ in lista] + [0])), "n": len(pares), "colegas": None,
                                           "pares": sorted(pares, key=lambda x: (-x[2], sem_acento(x[0]).lower()))}
    politicos.sort(key=lambda p: (p["uf"], sem_acento(p["nome"]).lower()))
    return {
        "gerado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": [str(a) for a in anos()],
        "subsidio": SUBSIDIO,
        "maxSecretarios": MAX_SECRETARIOS,
        "ufs": UFS,
        "fontes": {
            "camara": "Câmara dos Deputados: cota parlamentar (CEAP), verba de gabinete e funcionários (dados abertos)",
            "senado": "Senado Federal: cota parlamentar (CEAPS), senadores e servidores (dados abertos)",
            "emendas": "Controladoria-Geral da União, Portal da Transparência: emendas parlamentares pagas",
            "tse": "Tribunal Superior Eleitoral: candidaturas, bens, receitas de campanha e votos (dados abertos)",
            "assembleia": "Assembleia Legislativa: verba dos deputados, deputados e lotações (dados abertos)",
            "subsidioEstadual": "Constituição, art. 27, §2º: o deputado estadual ganha até 75% do deputado federal",
            "governador": "Leis estaduais do salário do governador (levantamento de 23/11/2026)",
        },
        **extras,
        "politicos": politicos,
    }


def main() -> None:
    p = argparse.ArgumentParser(prog="politicos", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    p.add_argument("--so-emendas", action="store_true", help="refaz só as emendas da cópia de referência, com o arquivo público de pagamentos")
    p.add_argument("--tse", action="store_true", help="refaz a parte das eleições (TSE, uns 2 GB de download)")
    p.add_argument("--sem-verba", action="store_true", help="não lê a verba de gabinete da Câmara (513 páginas por ano)")
    p.add_argument("--sem-assembleias", action="store_true", help="não baixa a verba das Assembleias (usa só o cache)")
    p.add_argument("--natureza", action="store_true", help="procura na Receita a natureza jurídica dos fornecedores novos (~1,3 GB)")
    args = p.parse_args()

    if args.sem_baixar:
        if not REFERENCIA.exists():
            raise SystemExit(f"falta {REFERENCIA}")
        SAIDA.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REFERENCIA, SAIDA)
        print(f"copiado {REFERENCIA.relative_to(RAIZ)}")
        return

    con = duckdb.connect()
    if args.so_emendas:
        dados = json.loads(REFERENCIA.read_text(encoding="utf-8"))
        con.execute("INSTALL httpfs; LOAD httpfs")
        por_emendas(con, dados["politicos"], EMENDAS_URL)
        gravar(dados)
        return
    carregar_cota_camara(con)
    carregar_cota_senado(con)
    cache_tse = PASTA / "tse.json"   # a parte do TSE já montada (sem CPF), para não refazer a cada execução
    if args.tse:
        tse_dados = tse(con, senadores())
        cache_tse.write_text(json.dumps(tse_dados, ensure_ascii=False), encoding="utf-8")
    else:
        if cache_tse.exists():
            tse_dados = json.loads(cache_tse.read_text(encoding="utf-8"))
        else:
            anterior = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else {"politicos": []}
            tse_dados = {q["chave"]: q.get("tse") for q in anterior["politicos"] if q.get("tse")}
        con.execute("DROP TABLE IF EXISTS cam_cpf")
    dados = montar(con, tse_dados, com_verba=not args.sem_verba, completa=args.natureza, com_assembleias=not args.sem_assembleias)
    gravar(dados)


def gravar(dados: dict) -> None:
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"gravado em {SAIDA.relative_to(RAIZ)} e {REFERENCIA.relative_to(RAIZ)}: {len(dados['politicos'])} políticos, "
          f"{len(texto) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
