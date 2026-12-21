"""Moradia e infraestrutura por município, para o índice de desenvolvimento.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_infraestrutura.py

Grava em docs/indice-desenvolvimento/prototipo/saida/:

- infraestrutura.csv (uma linha por cidade, Censo 2022, proporção dos moradores):
  - agua: água canalizada até dentro de casa, vinda da rede geral, de poço (profundo ou raso), de nascente ou de
    cisterna de chuva (tabela 6909 do SIDRA). É a definição de atendimento adequado do Plano Nacional de
    Saneamento Básico (Plansab): no sítio, o poço com encanamento conta; carro-pipa, rio e balde, não;
  - esgoto: rede geral ou pluvial, ou fossa séptica ligada ou não à rede (tabela 7555);
  - lixo: coletado em casa ou em caçamba do serviço de limpeza (tabela 9541);
  - pavimento, calcada, bueiro, iluminacao: moradores em rua pavimentada, com calçada, com bueiro ou boca de
    lobo e com iluminação pública, sobre os que responderam (existe + não existe), na Pesquisa Urbanística do
    Entorno dos Domicílios (tabela 6591). O IBGE só percorreu os setores urbanos com ruas ordenadas: na
    cidade muito rural, isso fala da sede e dos povoados, não do sítio;
  - entorno_moradores: quantos moradores a pesquisa do entorno cobriu, para saber o peso dela na cidade.
- parto.csv (ibge, ano, nascidos, km_medio, longe_50km): distância em linha reta entre a cidade onde a mãe
  mora e a cidade onde o bebê nasceu (SINASC, CODMUNRES e CODMUNNASC), de sede municipal a sede municipal
  (Localidades 2022 do IBGE; o centro do polígono ficava longe da cidade nos municípios grandes). Mede o acesso: quem mora em cidade sem maternidade viaja para ter
  o filho. Dentro da mesma cidade a distância é 0, o que subestima o caminho nos municípios enormes da
  Amazônia.
- internacao.csv (ibge, ano, internacoes, km_medio, longe_50km, sem_cidade): a mesma distância para as
  internações pelo SUS (SIH, a cidade de cada hospital pelo CNES). Serve de conferência: a internação mistura
  o caso simples com a cirurgia do coração, que é certo ficar no polo; o parto não, toda cidade de bom tamanho
  deveria fazer. "sem_cidade" conta as internações em hospital que o CNES de hoje não acha mais.
- infraestrutura_2010.csv: os mesmos indicadores do Censo no Censo 2010, o mais perto possível da definição de
  2022 (ver CENSO_2010): água canalizada dentro de casa (por domicílio, amostra), esgoto, lixo, pavimento (áreas
  urbanas com ordenamento regular) e bueiro, iluminação e calçada (tabela 9587, que o IBGE fez para comparar
  2010 com 2022). calculo.py liga 2010 a 2022 em linha reta, ano a ano. A arborização (pelo menos uma árvore na
  face da quadra, tabela 6591) fica só com 2022 (ver ARBORIZACAO).
- internet.csv (ibge, ano, banda_larga, sinal_4g): acessos de banda larga fixa por domicílio (Anatel, "Meu
  Município", dezembro de cada ano; a Anatel dá por 100 moradores e aqui vira por domicílio com a média de
  moradores por casa do Censo 2022, tabela 4712; conta também as empresas, por isso passa de 1 em cidade de
  escritórios como Barueri) e a parte dos moradores com sinal 4G ou 5G de alguma operadora. O "Meu Município"
  começa em 2019 (banda larga) e em 2021 (sinal); a banda larga de 2015 a 2018 vem da tabela de densidade do
  arquivo histórico da Anatel (Densidade_Banda_Larga_Fixa.csv, dentro de acessos_banda_larga_fixa.zip, que tem
  1 GB: só essa tabela é lida, por pedaços). Antes de 2021 não há sinal 4G por cidade.

Os .json do SIDRA ficam em data/raw/ibge/censo2022-*.json e censo2010-*.json (a 9587, com 2010 e 2022, fica
com os de 2010); o SINASC é o mesmo de dados.py.
"""
import csv
import gzip
import io
import json
import math
import shutil
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from dados import RAIZ_DADOS, SAIDA   # noqa: E402

MALHA = Path(__file__).resolve().parents[3] / "site" / "public" / "data" / "mapa" / "municipios.geojson"
SIDRA = "https://apisidra.ibge.gov.br/values"
UA = {"User-Agent": "orcamento-brasileiro/prototipo"}
ANOS_PARTO = range(2015, 2025)

# nome -> (tabela, caminho do pedido, {nossa categoria: [categorias do IBGE somadas]}, categoria do total)
CENSO = {
    "esgoto": (7555, "v/382/p/all/c11558/46292,46290,72112/c58/95253/c86/95251",
               {"esgoto": ["46290", "72112"]}, ["46292"]),
    "lixo": (9541, "v/382/p/all/c67/10972,2520/c58/95253/c86/95251", {"lixo": ["2520"]}, ["10972"]),
    # a casa (por domicílio): parede de alvenaria, com ou sem reboco, de taipa rebocada ou de madeira própria
    # para construção, contra taipa sem reboco, madeira aproveitada e sem parede. "Outro material" fica fora
    # da conta: em 2022 ele salta em cidades sem sinal de barraco (Barão de Antonina-SP: 35% dos domicílios,
    # quando em 2010 99% tinham parede boa), o que sugere casa pré-moldada.
    # E o aperto: mais de 3 moradores por dormitório (o corte do déficit habitacional da FJP)
    "paredes": (9928, "v/381/p/all/c137/73073,12194,73074,73075,73076,13226/c63/95826/c125/2932",
                {"parede": ["73073", "12194", "73075"]}, ["73073", "12194", "73074", "73075", "73076", "13226"]),
    "dormitorios": (9933, "v/381/p/all/c1975/73086,73090/c63/95826/c125/2932", {"aperto": ["73090"]}, ["73086"]),
    # adultos de 25 anos ou mais com superior completo (entra na educação, não aqui)
    "instrucao": (10153, "v/1643/p/all/c1568/120704,99713/c2/6794", {"superior": ["99713"]}, ["120704"]),
    # trabalhadores que levam mais de uma hora de casa até o trabalho (entre os que trabalham fora de casa e
    # voltam 3 dias ou mais na semana), pela cidade onde moram
    "deslocamento": (10330, "v/13376/p/all/c537/31609,19432,79191,79192/c2088/79488/c86/95251/c469/79176",
                     {"trajeto_longo": ["19432", "79191", "79192"]}, ["31609"]),
}
# arborização: parte dos moradores com pelo menos uma árvore na face da quadra (sem o "não declarado"). Só 2022:
# a de 2010 (tabela 3365) tem o mesmo total no país (67% e 66%), mas cidade a cidade não bate (correlação de
# postos 0,67; Brasília de 35% para 84%), e o IBGE a deixou fora da tabela 9587, que fez para comparar os dois
ARBORIZACAO = (6591, "v/9598/p/all/c2/6794/c58/95253/c14/72278,72279,72280,72281", "72278")
ENTORNO = (6591, "v/9598/p/all/c2/6794/c58/95253/c14/200,72246,72247,72250,72251,72254,72255,72266,72267",
           {"pavimento": ("72246", "72247"), "bueiro": ("72250", "72251"),
            "iluminacao": ("72254", "72255"), "calcada": ("72266", "72267")})


def sidra(nome: str, tabela: int, caminho: str, censo: int = 2022) -> list[dict]:
    cache = RAIZ_DADOS / "ibge" / f"censo{censo}-{nome}-{tabela}.json"
    if not cache.exists():
        url = f"{SIDRA}/t/{tabela}/n6/all/{caminho}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
            dados = r.read()
        json.loads(dados)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(dados)
    linhas = json.loads(cache.read_text())
    return linhas[1:]   # a primeira linha é o cabeçalho


def valor(x: str) -> float:
    try:
        return float(x)
    except ValueError:      # "-", "X", "..."
        return 0.0


AGUA = (6909, "v/382/p/all/c301/72053,31471,72054,72055,72088,72089/c1817/72125,72126/c58/95253/c86/95251",
        ["31471", "72054", "72055", "72088", "72089"])   # rede, poço profundo, poço raso, nascente, chuva


def censo() -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = defaultdict(dict)
    tabela, caminho, fontes = AGUA
    total, dentro = defaultdict(float), defaultdict(float)
    for l in sidra("agua-canalizada", tabela, caminho):
        if l["D4C"] == "72053" and l["D5C"] == "72125":
            total[l["D1C"]] += valor(l["V"])
        elif l["D4C"] in fontes and l["D5C"] == "72126":
            dentro[l["D1C"]] += valor(l["V"])
    for ibge, t in total.items():
        out[ibge]["agua"] = dentro[ibge] / t if t else math.nan
    for nome, (tabela, caminho, partes, total) in CENSO.items():
        soma: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for l in sidra(nome, tabela, caminho):
            soma[l["D1C"]][l["D4C"]] += valor(l["V"])
        for ibge, s in soma.items():
            t = sum(s[c] for c in total)
            for k, cats in partes.items():
                out[ibge][k] = sum(s[c] for c in cats) / t if t else math.nan
    tabela, caminho, partes = ENTORNO
    soma = defaultdict(lambda: defaultdict(float))
    for l in sidra("entorno", tabela, caminho):
        soma[l["D1C"]][l["D6C"]] += valor(l["V"])
    for ibge, s in soma.items():
        out[ibge]["entorno_moradores"] = s["200"]
        for k, (sim, nao) in partes.items():
            d = s[sim] + s[nao]
            out[ibge][k] = s[sim] / d if d else math.nan
    tabela, caminho, sem_arvore = ARBORIZACAO
    soma = defaultdict(lambda: defaultdict(float))
    for l in sidra("arborizacao", tabela, caminho):
        soma[l["D1C"]][l["D6C"]] += valor(l["V"])
    for ibge, s in soma.items():
        t = sum(s.values())
        out[ibge]["arvore"] = 1 - s[sem_arvore] / t if t else math.nan
    return out


LOCALIDADES = RAIZ_DADOS / "ibge" / "localidades-2022" / "BR_localidades_2022.gpkg"
URL_LOCALIDADES = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/"
                   "Localidades_do_Brasil/2022/Localidades_Brasil_gpkg.zip")


def sedes() -> dict[str, tuple[float, float]]:
    """(longitude, latitude) da sede de cada município (Localidades 2022 do IBGE); o centroide onde faltar."""
    import sqlite3
    if not LOCALIDADES.exists():
        LOCALIDADES.parent.mkdir(parents=True, exist_ok=True)
        zipado = LOCALIDADES.parent / "Localidades_Brasil_gpkg.zip"
        with urllib.request.urlopen(urllib.request.Request(URL_LOCALIDADES, headers=UA), timeout=600) as r:
            zipado.write_bytes(r.read())
        with zipfile.ZipFile(zipado) as z:
            z.extractall(LOCALIDADES.parent)
    con = sqlite3.connect(LOCALIDADES)
    out = centroides()
    for mun, lat, lon in con.execute("select CD_MUN, LAT_LOCALIDADE, LONG_LOCALIDADE from BR_localidades_2022 "
                                     "where SCT_LOCALIDADE = 'Sede Municipal'"):
        out[mun] = (lon, lat)
    return out


# Censo 2010, para ligar ao de 2022 nas janelas antigas (calculo.py interpola ano a ano)
CENSO_2010 = {
    # água canalizada em pelo menos um cômodo, de qualquer fonte, sobre os domicílios (amostra; em 2010 a
    # canalização só foi perguntada na amostra e a tabela é por domicílio, não por morador)
    "agua": (2065, "v/96/p/2010/c471/0,12213", "D4C", ["12213"], ["0"]),
    # rede geral ou pluvial ou fossa séptica, com banheiro ou só sanitário, sobre os moradores
    "esgoto": (3216, "v/137/p/2010/c1/0/c125/0/c63/0/c299/0,2945,2946,2959,2960/c300/0", "D7C",
               ["2945", "2946", "2959", "2960"], ["0"]),
    "lixo": (3217, "v/137/p/2010/c1/0/c61/0/c67/0,2520/c309/0", "D6C", ["2520"], ["0"]),
    # amostra, por domicílio; em 2022 "alvenaria com revestimento" e "taipa com revestimento" viraram uma só
    # categoria, por isso a taipa revestida de 2010 conta como parede boa
    "parede": (1617, "v/96/p/2010/c137/12193,12194,2872,12195,2873,12196,2875/c65/0/c74/0", "D4C",
               ["12193", "12194", "2872", "12195"], ["12193", "12194", "2872", "12195", "2873", "12196", "2875"]),
    "aperto": (3508, "v/96/p/2010/c132/0,95825/c125/0/c63/0/c299/0/c471/0/c309/0", "D4C", ["95825"], ["0"]),
    # o total sem os de instrução "não determinada", que em 2022 não existem
    "superior": (3547, "v/1643/p/2010/c1568/9493,9494,9495,99713/c2/0", "D4C", ["99713"],
                 ["9493", "9494", "9495", "99713"]),
    # mais de uma hora até o trabalho; em 2010 o universo é quem volta para casa todo dia (em 2022, 3 dias ou mais
    # na semana). No país, 11,4% em 2010 e 11,0% em 2022; nas cidades com 20 mil trabalhadores ou mais, a ordem
    # das cidades bate (correlação de postos 0,89; 0,97 acima de 50 mil)
    "trajeto_longo": (3422, "v/1319/p/2010/c490/0,12829,12830", "D4C", ["12829", "12830"], ["0"]),
}
# bueiro, iluminação e calçada: a tabela 9587 do IBGE traz 2010 e 2022 lado a lado, no recorte da pesquisa de
# 2022; a pavimentação não está nela e vem da 3365 (áreas urbanas com ordenamento regular, 2010)
ENTORNO_2010 = (9587, "v/9598/p/2010,2022/c2/6794/c58/95253/c14/200,72250,72251,72254,72255,72266,72267",
                {"bueiro": ("72250", "72251"), "iluminacao": ("72254", "72255"), "calcada": ("72266", "72267")})
PAVIMENTO_2010 = (3365, "v/599/p/2010/c58/0/c14/12139/c467/12147,12148")


def censo2010() -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """({ibge: {indicador: proporção em 2010}}, {ibge: {bueiro, iluminacao, calcada: proporção em 2022 pela 9587}})."""
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for nome, (tabela, caminho, col, sim, total) in CENSO_2010.items():
        soma: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for l in sidra(nome, tabela, caminho, 2010):
            soma[l["D1C"]][l[col]] += valor(l["V"])
        for ibge, x in soma.items():
            t = sum(x[c] for c in total)
            out[ibge][nome] = sum(x[c] for c in sim) / t if t else math.nan
    tabela, caminho, partes = ENTORNO_2010
    soma = defaultdict(lambda: defaultdict(float))
    for l in sidra("entorno", tabela, caminho, 2010):
        soma[(l["D1C"], l["D3C"])][l["D6C"]] += valor(l["V"])
    conf: dict[str, dict[str, float]] = defaultdict(dict)
    for (ibge, ano), x in soma.items():
        for k, (s_, n_) in partes.items():
            d = x[s_] + x[n_]
            (out[ibge] if ano == "2010" else conf[ibge])[k] = x[s_] / d if d else math.nan
    tabela, caminho = PAVIMENTO_2010
    soma = defaultdict(lambda: defaultdict(float))
    for l in sidra("pavimento", tabela, caminho, 2010):
        soma[l["D1C"]][l["D6C"]] += valor(l["V"])
    for ibge, x in soma.items():
        d = x["12147"] + x["12148"]
        out[ibge]["pavimento"] = x["12147"] / d if d else math.nan
    return out, conf


def centroides() -> dict[str, tuple[float, float]]:
    """Centro de cada município (centroide da maior parte do polígono), em graus."""
    g = json.loads(MALHA.read_text())
    out = {}
    for f in g["features"]:
        geo = f["geometry"]
        poligonos = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
        melhor = (0.0, 0.0, 0.0)
        for poly in poligonos:
            anel = poly[0]
            a = cx = cy = 0.0
            for (x0, y0), (x1, y1) in zip(anel, anel[1:] + anel[:1]):
                cruz = x0 * y1 - x1 * y0
                a += cruz
                cx += (x0 + x1) * cruz
                cy += (y0 + y1) * cruz
            if abs(a) > abs(melhor[0]):
                melhor = (a, cx / (3 * a), cy / (3 * a))
        out[f["properties"]["id"]] = (melhor[1], melhor[2])
    return out


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (lon1, lat1), (lon2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def parto() -> list[list]:
    c = sedes()
    seis = {i[:6]: i for i in c}
    linhas = []
    for ano in ANOS_PARTO:
        n, soma, longe = defaultdict(int), defaultdict(float), defaultdict(int)
        with zipfile.ZipFile(RAIZ_DADOS / "datasus" / f"SINASC_{ano}_csv.zip") as z, z.open(z.namelist()[0]) as f:
            leitor = csv.reader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")
            cab = [x.strip().upper() for x in next(leitor)]
            iR, iN = cab.index("CODMUNRES"), cab.index("CODMUNNASC")
            for l in leitor:
                r, o = seis.get(l[iR].strip()[:6]), seis.get(l[iN].strip()[:6])
                if not r or not o:
                    continue
                d = 0.0 if r == o else km(c[r], c[o])
                n[r] += 1
                soma[r] += d
                longe[r] += d >= 50
        for r in sorted(n):
            linhas.append([r, ano, n[r], round(soma[r] / n[r], 1), longe[r]])
        print(f"parto {ano}: {sum(n.values()):,} nascidos; média {sum(soma.values()) / sum(n.values()):.1f} km; "
              f"{100 * sum(longe.values()) / sum(n.values()):.1f}% a 50 km ou mais", flush=True)
    return linhas


def internacao() -> list[list]:
    """Distância até o hospital das internações, dos agregados do SIH de internacoes.py."""
    c = sedes()
    seis = {i[:6]: i for i in c}
    cnes = {}
    with zipfile.ZipFile(RAIZ_DADOS / "datasus" / "cnes" / "cnes_estabelecimentos_csv.zip") as z, \
            z.open(z.namelist()[0]) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
            cnes[r["CO_CNES"].strip().zfill(7)] = seis.get(r["CO_IBGE"].strip()[:6])
    linhas = []
    for ano in ANOS_PARTO:
        n, soma, longe, sem = defaultdict(int), defaultdict(float), defaultdict(int), defaultdict(int)
        for arq in sorted((RAIZ_DADOS / "datasus" / "sih-agregado").glob(f"RD??{ano % 100:02d}??.json")):
            for m, v in json.loads(arq.read_text()).items():
                r = seis.get(m)
                if not r:
                    continue
                for h, q in v["hosp"].items():
                    o = cnes.get(h)
                    if not o:
                        sem[r] += q
                        continue
                    d = 0.0 if r == o else km(c[r], c[o])
                    n[r] += q
                    soma[r] += d * q
                    longe[r] += q * (d >= 50)
        for r in sorted(n):
            linhas.append([r, ano, n[r], round(soma[r] / n[r], 1), longe[r], sem[r]])
        tot = sum(n.values())
        print(f"internação {ano}: {tot:,} com hospital achado ({100 * tot / (tot + sum(sem.values())):.1f}%); "
              f"média {sum(soma.values()) / tot:.1f} km; {100 * sum(longe.values()) / tot:.1f}% a 50 km ou mais",
              flush=True)
    return linhas


class _ZipRemoto(io.RawIOBase):
    """Arquivo remoto lido por pedaços (HTTP Range): o zipfile só pede o índice e o membro que interessa."""
    def __init__(self, url: str):
        self.url, self.pos = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=UA), timeout=60) as r:
            self.tam = int(r.headers["Content-Length"])

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = {0: off, 1: self.pos + off, 2: self.tam + off}[whence]
        return self.pos

    def readinto(self, b) -> int:
        if self.pos >= self.tam:
            return 0
        fim = min(self.pos + len(b), self.tam) - 1
        req = urllib.request.Request(self.url, headers={**UA, "Range": f"bytes={self.pos}-{fim}"})
        with urllib.request.urlopen(req, timeout=300) as r:
            dados = r.read()
        b[:len(dados)] = dados
        self.pos += len(dados)
        return len(dados)


def baixar_densidade(destino: Path) -> None:
    url = "https://www.anatel.gov.br/dadosabertos/paineis_de_dados/acessos/acessos_banda_larga_fixa.zip"
    z = zipfile.ZipFile(io.BufferedReader(_ZipRemoto(url), buffer_size=1 << 22))
    destino.parent.mkdir(parents=True, exist_ok=True)
    with z.open("Densidade_Banda_Larga_Fixa.csv") as f, gzip.open(destino, "wb") as g:
        shutil.copyfileobj(f, g)


def internet() -> list[list]:
    """Banda larga fixa por domicílio e sinal 4G, por cidade e ano (Anatel, Meu Município)."""
    casa = {l["D1C"]: valor(l["V"]) for l in sidra("moradores-por-domicilio", 4712, "v/5930/p/2022")}
    zipado = RAIZ_DADOS / "anatel" / "meu_municipio.zip"
    if not zipado.exists():
        zipado.parent.mkdir(parents=True, exist_ok=True)
        url = "https://www.anatel.gov.br/dadosabertos/paineis_de_dados/meu_municipio/meu_municipio.zip"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
            zipado.write_bytes(r.read())
    banda, sinal = {}, {}
    dens = RAIZ_DADOS / "anatel" / "Densidade_Banda_Larga_Fixa.csv.gz"
    if not dens.exists():
        baixar_densidade(dens)
    with gzip.open(dens, "rt", encoding="utf-8-sig") as f:
        for l in csv.DictReader(f, delimiter=";"):
            if (l["Nível Geográfico Densidade"] == "Municipio" and l["Mês"] == "12" and casa.get(l["Código IBGE"])
                    and int(l["Ano"]) < 2019):
                banda[(l["Código IBGE"], int(l["Ano"]))] = valor(l["Densidade"].replace(",", ".")) / 100 * casa[
                    l["Código IBGE"]]
    with zipfile.ZipFile(zipado) as z:
        with z.open("Meu_Municipio_Acessos.csv") as f:
            for l in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"), delimiter=";"):
                if l["Serviço"] == "Banda Larga Fixa" and casa.get(l["Código IBGE"]):
                    dens = valor(l["Densidade"].replace(",", "."))
                    banda[(l["Código IBGE"], int(l["Ano"]))] = dens / 100 * casa[l["Código IBGE"]]
        with z.open("Meu_Municipio_Cobertura.csv") as f:
            for l in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"), delimiter=";"):
                # "Todas" as operadoras; 4G, ou 4G e 5G juntos onde a Anatel já soma os dois
                if l["Operadora"].upper() == "TODAS" and l["Tecnologia"] in ("4G", "4G5G"):
                    k = (l["Código IBGE"], int(l["Ano"]))
                    v = valor(l["% moradores cobertos"].replace(",", ".")) / 100
                    sinal[k] = max(sinal.get(k, 0.0), v)
    linhas = []
    for k in sorted(k for k in set(banda) | set(sinal) if k[0]):
        linhas.append([k[0], k[1], round(banda[k], 4) if k in banda else "",
                       round(sinal[k], 4) if k in sinal else ""])
    return linhas


def escrever_censo() -> None:
    """infraestrutura.csv (2022) e infraestrutura_2010.csv; a arborização só existe na de 2022."""
    SAIDA.mkdir(exist_ok=True)
    c = censo()
    campos = ["agua", "esgoto", "lixo", "pavimento", "calcada", "bueiro", "iluminacao", "arvore", "parede", "aperto",
              "trajeto_longo", "superior", "entorno_moradores"]
    with (SAIDA / "infraestrutura.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge"] + campos)
        for ibge in sorted(c):
            w.writerow([ibge] + ["" if not math.isfinite(c[ibge].get(k, math.nan)) else round(c[ibge][k], 4)
                                 for k in campos])
    for k in campos[:-1]:
        v = sorted(x[k] for x in c.values() if math.isfinite(x.get(k, math.nan)))
        print(f"{k}: {len(v)} cidades; mediana {v[len(v) // 2]:.2f}; 10% piores abaixo de {v[len(v) // 10]:.2f}")
    c10, _ = censo2010()
    with (SAIDA / "infraestrutura_2010.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge"] + campos[:-1])
        for ibge in sorted(c10):
            w.writerow([ibge] + ["" if not math.isfinite(c10[ibge].get(k, math.nan)) else round(c10[ibge][k], 4)
                                 for k in campos[:-1]])


def main() -> None:
    escrever_censo()
    with (SAIDA / "internet.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "banda_larga", "sinal_4g"])
        w.writerows(internet())
    with (SAIDA / "parto.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "nascidos", "km_medio", "longe_50km"])
        w.writerows(parto())
    with (SAIDA / "internacao.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "internacoes", "km_medio", "longe_50km", "sem_cidade"])
        w.writerows(internacao())


if __name__ == "__main__":
    main()
