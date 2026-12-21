"""Cobertura vacinal infantil por município, 2015 a 2024, para o índice de desenvolvimento.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_vacinas.py
    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_vacinas.py --so-microdados 2023 2024   # só baixa
    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_vacinas.py --sem-baixar   # só o que já está em cache

Grava docs/indice-desenvolvimento/prototipo/saida/vacinas.csv: ibge, ano, vacina, cobertura (0 a 100 e
mais, como o Ministério publica), doses, populacao_alvo, fonte. E saida/vacinas_microdados.csv, com as
contagens dos microdados para conferir (pela residência e pelo local de aplicação, e os nascidos de dois anos).

As quatro vacinas do primeiro ano, as mesmas do indicador 4 do PQA-VS (Ministério da Saúde) e do IFDM:
- penta: pentavalente (DTP/Hib/HB), 3ª dose em menores de 1 ano;
- polio: poliomielite, 3ª dose em menores de 1 ano;
- pneumo: pneumocócica 10-valente, 2ª dose em menores de 1 ano (esquema de 2 doses e reforço desde 2016);
- triplice_d1: tríplice viral (sarampo, caxumba e rubéola), 1ª dose em crianças de 1 ano.

Duas fontes, porque o Ministério mudou o lugar e o método de publicar:

1. 2015 a 2022: TabNet do SI-PNI, "Imunizações - Cobertura - Brasil"
   (http://tabnet.datasus.gov.br/cgi/dhdat.exe?bd_pni/cpnibr.def). É a cobertura oficial, pelo município onde a
   vacina foi aplicada, com os nascidos vivos do SINASC como população-alvo. O TabNet só dá a razão já pronta
   (doses × 100 / população), sem o numerador e o denominador separados; por isso doses e populacao_alvo
   ficam vazias nesses anos. A base foi atualizada pela última vez em maio de 2023 e para em 2022.

2. 2023 e 2024: o Ministério só publica a cobertura municipal no painel de Cobertura Vacinal (Qlik, infoms.saude.gov.br),
   que não tem arquivo para baixar por programa. Então refazemos a conta com os microdados abertos de doses
   aplicadas (Rede Nacional de Dados em Saúde, OpenDataSUS: um .zip por mês, de 1,5 a 5 GB), pelo método antigo
   do Ministério, "por tipo de dose" (Nota Técnica nº 90/2025-DPNI/SVSA/MS, item 3): doses com o tipo de dose
   que fecha o esquema, aplicadas na idade certa, divididas pelos nascidos vivos. Diferenças em relação ao painel:
   - o painel conta pela residência; nós também (co_municipio_paciente), mas o TabNet de 2015 a 2022 conta pelo
     local de aplicação: há uma quebra de série entre 2022 e 2023, que vacinas_microdados.csv permite medir;
   - desde 2024 o Ministério conta crianças, não doses (método "por indivíduo", NT 90/2025, item 4), o que
     precisa juntar as doses de cada criança entre anos; não fazemos isso, para não mexer com o identificador
     da pessoa (co_paciente). Nossa conta de 2024 é a do método antigo.
   O microdado não é gravado (não cabe no disco): cada .zip é lido enquanto baixa, o deflate é descompactado na
   hora e só ficam as contagens de menores de 2 anos das vacinas que interessam, em
   data/raw/datasus/pni-microdados/AAAAMM.json. Ficam de fora os registros apagados (dt_deletado_rnds) e os que
   não estão na situação "final".

População-alvo nos anos refeitos: nascidos vivos do SINASC pela residência da mãe (os .zip que dados.py já
usa): do próprio ano para os menores de 1 ano e, para a tríplice viral (1 ano de idade), do ano anterior,
que são as crianças que fazem 1 ano no ano da conta (escolha conferida contra o número nacional publicado
para 2023; ver o fim de main()).
"""
import csv
import html
import json
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from dados import RAIZ_DADOS, SAIDA, municipios   # noqa: E402

ANOS_TABNET = range(2015, 2023)
ANOS_MICRODADOS = (2023, 2024)
UA = {"User-Agent": "orcamento-brasileiro/prototipo"}

TABNET_FORM = "http://tabnet.datasus.gov.br/cgi/dhdat.exe?bd_pni/cpnibr.def"
TABNET_POST = "http://tabnet.datasus.gov.br/cgi/webtabx.exe?bd_pni/cpnibr.def"
CACHE_TABNET = RAIZ_DADOS / "datasus" / "tabnet-pni"
# rótulo do TabNet -> nosso nome
VACINAS_TABNET = {"Penta": "penta", "Poliomielite": "polio", "Pneumocócica": "pneumo", "Tríplice Viral  D1": "triplice_d1"}
FILTROS_TABNET = ["SRegião", "SUnidade da Federação", "SMunicípio", "SCapital", "SRegião de Saúde (CIR)",
                  "SMacrorregião de Saúde", "SMicrorregião IBGE", "SRegião Metropolitana - RIDE",
                  "STerritório da Cidadania", "SMesorregião PNDR", "SAmazônia Legal", "SSemiárido",
                  "SMunicípios de Fronteira", "SCidades Gêmeas", "SMunicípio de extrema pobreza"]

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
URL_MICRODADOS = "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/PNI/csv/vacinacao_{mes}_{ano}_csv.zip"
CACHE_MICRODADOS = RAIZ_DADOS / "datasus" / "pni-microdados"
# co_vacina do RNDS (o nome curto é o sg_imunobiologico do próprio arquivo)
GUARDAR = {"42": "Penta", "43": "Hexa acelular", "29": "Penta acelular", "22": "VIP", "28": "VOPb",
           "26": "VPC10", "59": "VPC13", "106": "VPC15", "24": "SCR", "56": "SCRV", "39": "Tetra"}
# vacina -> (idade em anos, {co_vacina: co_dose que fecha o esquema})
REGRAS = {
    "penta": (0, {"42": "3", "43": "3"}),
    "polio": (0, {"22": "3", "43": "3", "29": "3"}),
    "pneumo": (0, {"26": "2"}),
    "triplice_d1": (1, {"24": "1"}),
}
TENTATIVAS = 30      # retomadas por arquivo
JANELA, VELOCIDADE_MINIMA = 180, 250_000      # segundos, bytes por segundo
DESLOCAMENTO_NASCIDOS = {"penta": 0, "polio": 0, "pneumo": 0, "triplice_d1": 1}   # ano dos nascidos = ano − isso


# ---------------------------------------------------------------- TabNet (2015–2022)

def _abrir(url: str, dados: bytes | None = None, tentativas: int = 3) -> bytes:
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, data=dados, headers=UA | (
                {"Content-Type": "application/x-www-form-urlencoded"} if dados else {}))
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.read()
        except OSError:
            if t == tentativas - 1:
                raise
            time.sleep(10 * (t + 1))
    raise AssertionError


def _opcoes(form: str, nome: str) -> dict[str, str]:
    """rótulo -> valor das opções de um <SELECT NAME=...> do formulário do TabNet."""
    sel = re.search(r'<SELECT[^>]*NAME="%s"[^>]*>(.*?)</SELECT>' % re.escape(nome), form, re.S | re.I)
    return {html.unescape(t).strip(): v for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<\n]*)', sel.group(1), re.I)}


def tabnet(ano: int) -> str:
    """HTML da tabela 'cobertura por município' de um ano, as quatro vacinas (cache em data/raw/datasus/tabnet-pni/)."""
    cache = CACHE_TABNET / f"cobertura-municipio-{ano}.html"
    if not cache.exists():
        form = _abrir(TABNET_FORM).decode("latin-1")
        linha = _opcoes(form, "Linha")["Município"]
        incr = _opcoes(form, "Incremento")
        anos = _opcoes(form, "PAno")
        campos = [("Linha", linha), ("Coluna", "--Não-Ativa--")]
        campos += [("Incremento", incr[v]) for v in VACINAS_TABNET]
        campos += [("PAno", anos[str(ano)])]
        campos += [(f, "TODAS_AS_CATEGORIAS__") for f in FILTROS_TABNET]
        campos += [("nomedef", "bd_pni/cpnibr.def"), ("grafico", "")]
        resposta = _abrir(TABNET_POST, urllib.parse.urlencode(campos, encoding="latin-1").encode())
        texto = resposta.decode("latin-1")
        if f"<b>Ano:</b> {ano}" not in texto or "data.addRows" not in texto:
            raise RuntimeError(f"TabNet {ano}: resposta inesperada")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(resposta)
    return cache.read_bytes().decode("latin-1")


def ler_tabnet(texto: str) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """({município de 6 dígitos: {vacina: cobertura}}, linha Total). Confere a ordem das colunas."""
    colunas = re.findall(r"data\.addColumn\('number','([^']*)'\)", texto)
    if [VACINAS_TABNET.get(html.unescape(c)) for c in colunas] != list(VACINAS_TABNET.values()):
        raise RuntimeError(f"colunas inesperadas no TabNet: {colunas}")
    nomes = list(VACINAS_TABNET.values())
    por_mun: dict[str, dict[str, float]] = {}
    total: dict[str, float] = {}
    for rotulo, resto in re.findall(r'\[\s*"([^"]*)"\s*((?:,\s*\{v:[^}]*\}\s*)+)\]', texto):
        valores = [float(x) for x in re.findall(r"\{v:\s*([-0-9.eE]+)", resto)]
        linha = dict(zip(nomes, valores))
        if rotulo.strip() == "Total":
            total = linha
        elif re.match(r"\d{6} ", rotulo):
            por_mun[rotulo[:6]] = linha
    return por_mun, total


# ---------------------------------------------------------------- microdados do SI-PNI (2022–2024)

class _Fluxo:
    """Leitura de um arquivo grande por HTTP que, se a conexão cai ou fica lenta, reabre do ponto onde parou
    (cabeçalho Range, com If-Range para garantir que é o mesmo arquivo). Assim o deflate segue sem recomeçar."""

    def __init__(self, url: str):
        self.url, self.pos, self.r, self.falhas = url, 0, None, 0
        self.versao = self.modificado = None
        self.tamanho = 0
        self.janela_t, self.janela_b = time.time(), 0

    def _abrir(self) -> None:
        cab = dict(UA)
        if self.pos:
            cab |= {"Range": f"bytes={self.pos}-", "If-Range": self.versao}
        self.r = urllib.request.urlopen(urllib.request.Request(self.url, headers=cab), timeout=120)
        if self.pos:
            if self.r.status != 206:
                raise RuntimeError(f"{self.url}: o arquivo mudou durante a leitura")
        else:
            self.versao = self.r.headers.get("ETag") or self.r.headers.get("Last-Modified")
            self.modificado = self.r.headers.get("Last-Modified")
            self.tamanho = int(self.r.headers.get("Content-Length", 0))
        self.janela_t, self.janela_b = time.time(), 0

    def read(self, n: int) -> bytes:
        while True:
            try:
                if self.r is None:
                    self._abrir()
                bloco = self.r.read1(min(n, 1 << 16))   # read1 devolve o que chegou: o vigia de lentidão roda sempre
                if not bloco and self.pos < self.tamanho:
                    raise ConnectionError("a conexão fechou antes do fim")
                self.pos += len(bloco)
                self.janela_b += len(bloco)
                dt = time.time() - self.janela_t
                if dt > JANELA:
                    if self.janela_b / dt < VELOCIDADE_MINIMA:
                        raise ConnectionError(f"conexão lenta ({self.janela_b / dt / 1e3:.0f} kB/s)")
                    self.janela_t, self.janela_b = time.time(), 0
                return bloco
            except (OSError, ConnectionError) as e:
                self.falhas += 1
                if self.falhas > TENTATIVAS:
                    raise
                print(f"{self.url.rsplit('/', 1)[-1]}: {e}; retomando do byte {self.pos:,}", flush=True)
                try:
                    if self.r is not None:
                        self.r.close()
                except OSError:
                    pass
                self.r = None
                time.sleep(10)

    def fechar(self) -> None:
        if self.r is not None:
            self.r.close()


def _varrer_mes(ano: int, mes: int) -> str:
    """Lê um .zip mensal enquanto baixa e grava as contagens de menores de 2 anos. Roda num processo à parte."""
    cache = CACHE_MICRODADOS / f"{ano}{mes:02d}.json"
    if cache.exists():
        return f"{ano}-{mes:02d}: cache"
    url = URL_MICRODADOS.format(mes=MESES[mes - 1], ano=ano)
    t0 = time.time()
    r = _Fluxo(url)
    try:
        cab = r.read(30)
        while len(cab) < 30:
            cab += r.read(30 - len(cab))
        if cab[:4] != b"PK\x03\x04" or struct.unpack("<H", cab[8:10])[0] != 8:
            raise RuntimeError(f"{url}: não é um zip com deflate")
        nlen, xlen = struct.unpack("<HH", cab[26:30])
        falta = nlen + xlen
        while falta:
            falta -= len(r.read(falta))
        dec = zlib.decompressobj(-15)
        resto = b""
        cabecalho: list[str] | None = None
        cont: Counter = Counter()
        n = fora = apagados = nao_final = 0
        while resto or not dec.eof:
            if dec.eof:      # a última linha, se o arquivo não termina com quebra de linha
                linhas, resto = [resto], b""
            else:
                bloco = r.read(1 << 20)
                if not bloco:
                    raise RuntimeError("o arquivo acabou antes do fim do deflate")
                linhas = (resto + dec.decompress(bloco)).split(b"\n")
                resto = linhas.pop()
            for l in linhas:
                if not l.strip():
                    continue
                c = l.rstrip(b"\r").split(b";")
                if cabecalho is None:
                    cabecalho = [x.decode("latin-1").strip() for x in c]
                    ix = {k: i for i, k in enumerate(cabecalho)}
                    iV, iD, iI, iSt, iDel, iE, iR, iL = (ix[k] for k in (
                        "co_vacina", "co_dose_vacina", "nu_idade_paciente", "st_documento",
                        "dt_deletado_rnds", "co_estrategia_vacinacao", "co_municipio_paciente",
                        "co_municipio_estabelecimento"))
                    ncol = len(cabecalho)
                    continue
                n += 1
                if len(c) != ncol:
                    fora += 1
                    continue
                if c[iI] not in (b"0", b"1"):
                    continue
                v = c[iV].decode()
                if v not in GUARDAR:
                    continue
                if c[iDel].strip():
                    apagados += 1
                    continue
                if c[iSt] != b"final":
                    nao_final += 1
                    continue
                cont[(int(c[iI]), v, c[iD].decode(), c[iR].decode(), c[iL].decode(), c[iE].decode())] += 1
    finally:
        r.fechar()
    dados = {"url": url, "last_modified": r.modificado, "bytes": r.tamanho, "linhas": n,
             "fora_do_formato": fora, "apagados": apagados, "nao_final": nao_final, "retomadas": r.falhas,
             "colunas": ["idade", "co_vacina", "co_dose", "mun_residencia", "mun_estabelecimento", "estrategia", "doses"],
             "contagens": [list(k) + [q] for k, q in sorted(cont.items())]}
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados))
    tmp.rename(cache)
    return (f"{ano}-{mes:02d}: {n:,} linhas, {fora:,} fora do formato, {r.tamanho / 1e9:.1f} GB em "
            f"{(time.time() - t0) / 60:.0f} min, {r.falhas} retomadas")


def baixar_microdados(anos, processos: int = 8) -> None:
    pendentes = [(a, m) for a in anos for m in range(1, 13) if not (CACHE_MICRODADOS / f"{a}{m:02d}.json").exists()]
    if not pendentes:
        return
    print(f"microdados: {len(pendentes)} meses para ler ({processos} ao mesmo tempo)", flush=True)
    with ProcessPoolExecutor(processos) as ex:
        tarefas = {ex.submit(_varrer_mes, a, m): (a, m) for a, m in pendentes}
        for f in as_completed(tarefas):
            try:
                print(f.result(), flush=True)
            except Exception as e:     # um mês que falhou não derruba os outros; rodar de novo retoma
                print(f"{tarefas[f][0]}-{tarefas[f][1]:02d}: falhou ({e})", flush=True)


def contagens_ano(ano: int) -> list[tuple]:
    linhas = []
    for m in range(1, 13):
        linhas += [tuple(l) for l in json.loads((CACHE_MICRODADOS / f"{ano}{m:02d}.json").read_text())["contagens"]]
    return linhas


def numeradores(ano: int, regras=REGRAS) -> dict[tuple[str, str], dict[str, int]]:
    """{(vacina, 'residencia' ou 'ocorrencia'): {município de 6 dígitos: doses}}."""
    num: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for idade, v, dose, res, estab, _estr, q in contagens_ano(ano):
        for vacina, (idade_alvo, doses) in regras.items():
            if idade == idade_alvo and doses.get(v) == dose:
                num[(vacina, "residencia")][res[:6]] += q
                num[(vacina, "ocorrencia")][estab[:6]] += q
    return num


def nascidos(ano: int) -> dict[str, int]:
    """Nascidos vivos pela residência da mãe (SINASC, os .zip que dados.py usa), município de 6 dígitos."""
    cache = RAIZ_DADOS / "datasus" / "pni-microdados" / f"nascidos-{ano}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    cont: Counter = Counter()
    with zipfile.ZipFile(RAIZ_DADOS / "datasus" / f"SINASC_{ano}_csv.zip") as z, z.open(z.namelist()[0]) as f:
        import io
        leitor = csv.reader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")
        cab = [x.strip().upper() for x in next(leitor)]
        i = cab.index("CODMUNRES")
        for l in leitor:
            cont[l[i].strip()[:6]] += 1
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(cont))
    return dict(cont)


# ---------------------------------------------------------------- saída e conferência

# Cobertura nacional publicada pelo Ministério, para conferir. Tabela "Imunizações - Coberturas vacinais - Brasil,
# 2022/2023" (https://www.gov.br/saude/pt-br/vacinacao/publicacoes/cobertura-vacinal-2022-2023): 2022 tirado do
# TabNet; 2023 do painel de cobertura por residência, extraído em 22/04/2024 (método por tipo de dose).
OFICIAL = {
    2022: {"penta": 77.2, "polio": 77.2, "pneumo": 81.5, "triplice_d1": 80.7},
    2023: {"penta": 83.7, "polio": 84.7, "pneumo": 86.9, "triplice_d1": 86.9},
}


def _mediana(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else float("nan")


def main() -> None:
    if "--so-microdados" in sys.argv:
        baixar_microdados([int(a) for a in sys.argv[sys.argv.index("--so-microdados") + 1:]])
        return
    mun = municipios()
    seis = {i[:6]: i for i in mun}
    linhas = []

    print("TabNet (oficial, pelo local de aplicação), linha Total do Brasil:")
    tab: dict[int, dict[str, dict[str, float]]] = {}
    for ano in ANOS_TABNET:
        por_mun, total = ler_tabnet(tabnet(ano))
        tab[ano] = por_mun
        fora = sorted(m for m in por_mun if m not in seis)
        for m6, cob in por_mun.items():
            if m6 in seis:
                for vacina, valor in cob.items():
                    linhas.append([seis[m6], ano, vacina, round(valor, 2), "", "", "tabnet"])
        ofi = OFICIAL.get(ano, {})
        print(f"  {ano}: {len(por_mun) - len(fora):,} municípios"
              + (f" ({len(fora)} códigos fora da lista do IBGE: {', '.join(fora)})" if fora else "") + "; "
              + ", ".join(f"{v} {x:.1f}" + (f" (publicado {ofi[v]})" if v in ofi else "") for v, x in total.items()))

    if "--sem-baixar" not in sys.argv:
        baixar_microdados(ANOS_MICRODADOS)
    completos = [a for a in (2022, *ANOS_MICRODADOS)
                 if all((CACHE_MICRODADOS / f"{a}{m:02d}.json").exists() for m in range(1, 13))]
    for a in ANOS_MICRODADOS:
        if a not in completos:
            print(f"  {a}: faltam meses dos microdados; ano fora de vacinas.csv (rode sem --sem-baixar)")
    print("Microdados do RNDS (refeito pelo método por tipo de dose), Brasil:")
    conferencia = []
    for ano in completos:
        num = numeradores(ano)
        nv = {d: nascidos(ano - d) for d in (0, 1)}
        for vacina in REGRAS:
            desloc = DESLOCAMENTO_NASCIDOS[vacina]
            res, oco = num[(vacina, "residencia")], num[(vacina, "ocorrencia")]
            for m6, ibge in seis.items():
                conferencia.append([ibge, ano, vacina, res.get(m6, 0), oco.get(m6, 0), nv[0].get(m6, 0), nv[1].get(m6, 0)])
                if ano in ANOS_MICRODADOS:
                    pop = nv[desloc].get(m6, 0)
                    d = res.get(m6, 0)
                    linhas.append([ibge, ano, vacina, round(100 * d / pop, 2) if pop else "", d, pop, "microdados-rnds"])
            d_tot = sum(v for k, v in res.items() if k in seis)
            sem = sum(v for k, v in res.items() if k not in seis)
            p = {k: sum(v for m, v in nv[k].items() if m in seis) for k in (0, 1)}
            ofi = OFICIAL.get(ano, {}).get(vacina)
            extra = f"; com os nascidos de {ano - 1 + desloc}: {100 * d_tot / p[1 - desloc]:.1f}" if vacina == "triplice_d1" else ""
            print(f"  {ano} {vacina}: {100 * d_tot / p[desloc]:.1f}" + (f" (publicado {ofi})" if ofi else "")
                  + f"; {d_tot:,} doses / {p[desloc]:,} nascidos de {ano - desloc}; {sem:,} doses sem município de residência" + extra)

    # Quebra de série: residência × local de aplicação, e (se 2022 foi lido) TabNet × microdados no mesmo ano.
    por_chave = {(l[0], l[1], l[2]): l for l in conferencia}
    for ano in completos:
        for vacina, desloc in DESLOCAMENTO_NASCIDOS.items():
            dif, dif_tab_oco, dif_tab_res = [], [], []
            for ibge in mun:
                l = por_chave.get((ibge, ano, vacina))
                pop = l[5 + desloc] if l else 0
                if not pop:
                    continue
                c_res, c_oco = 100 * l[3] / pop, 100 * l[4] / pop
                dif.append(c_oco - c_res)
                t = tab.get(ano, {}).get(ibge[:6], {}).get(vacina)
                if t is not None:
                    dif_tab_oco.append(t - c_oco)
                    dif_tab_res.append(t - c_res)
            txt = (f"  {ano} {vacina}: local de aplicação − residência: mediana {_mediana(dif):+.1f} pontos, "
                   f"{sum(abs(x) > 10 for x in dif) / len(dif):.0%} das cidades com mais de 10 pontos de diferença")
            if dif_tab_oco:
                txt += (f"; TabNet − nosso (local de aplicação): mediana {_mediana(dif_tab_oco):+.1f}, "
                        f"{sum(abs(x) > 10 for x in dif_tab_oco) / len(dif_tab_oco):.0%} acima de 10 pontos; "
                        f"TabNet − nosso (residência): mediana {_mediana(dif_tab_res):+.1f}, "
                        f"{sum(abs(x) > 10 for x in dif_tab_res) / len(dif_tab_res):.0%} acima de 10 pontos")
            print(txt)

    with (SAIDA / "vacinas.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "vacina", "cobertura", "doses", "populacao_alvo", "fonte"])
        w.writerows(sorted(linhas, key=lambda l: (l[0], l[1], l[2])))
    with (SAIDA / "vacinas_microdados.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", "vacina", "doses_residencia", "doses_ocorrencia", "nascidos_ano", "nascidos_ano_anterior"])
        w.writerows(sorted(conferencia))

    por_ano: dict[int, set] = defaultdict(set)
    acima = Counter()
    for l in linhas:
        if l[3] != "":
            por_ano[l[1]].add(l[0])
            acima[l[1]] += l[3] > 100
    print("municípios com cobertura: " + ", ".join(f"{a} {len(s):,}" for a, s in sorted(por_ano.items())))
    print("valores acima de 100% (das 4 vacinas): " + ", ".join(f"{a} {acima[a]:,}" for a in sorted(por_ano)))


if __name__ == "__main__":
    main()
