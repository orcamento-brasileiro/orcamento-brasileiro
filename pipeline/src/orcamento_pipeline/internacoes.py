"""Internações pelo SUS por cidade onde o paciente mora: diagnóstico, hospital, dias, mortes e valor.

    uv run internacoes                 # 2015 até o ano passado; lê o que falta
    uv run internacoes 2023 2024       # só esses anos

Fonte: SIH/SUS (Sistema de Informações Hospitalares), os arquivos RD do DATASUS, um por estado e mês
(ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{aa}{mm}.dbc). Cada linha é uma
ficha de internação (AIH) paga pelo SUS; não tem nome, CPF nem endereço do paciente.

Cada arquivo segue este caminho:
1. vem do espelho público, se já estiver lá (brutos/datasus/sih/; a lista do bucket é lida uma vez, para não
   pedir à Cloudflare um arquivo que não existe), ou do FTP do DATASUS;
2. o que veio do DATASUS sobe para o espelho, para a próxima leitura não depender do FTP, que é lento e cai;
3. é lido e somado por cidade onde o paciente mora;
4. a cópia local é apagada: este computador não tem espaço para os ~10 GB.

Só a primeira AIH de cada internação conta (IDENT = 1); as de continuação, não. Fica, por arquivo, em
data/raw/datasus/sih-agregado/RD{UF}{aa}{mm}.json:
    {ibge6: {"t": [internações, mortes no hospital, dias internado, valor pago, sensíveis à atenção primária],
             "cid": {CID com 3 caracteres: [internações, mortes]},
             "hosp": {CNES do hospital: internações}}}
"Sensíveis à atenção primária": a lista da Portaria SAS/MS 221/2008 (analise_emendas_saude.ICSAP).

Depois da leitura, o resumo para a página da cidade ("Quando um morador fica doente, para onde ele vai?"), do
último ano completo, vai para site/public/data/indicadores/internacoes.json e para a cópia
pipeline/referencia/internacoes.json (o CI só copia: `uv run internacoes --sem-baixar`). A cidade de cada
hospital vem do CSV do CNES (data/raw/datasus/cnes, baixado pelo unidades-saude). Números abaixo de 5 não
aparecem sozinhos (somam em "outras"), para ninguém ser identificado numa cidade pequena. O resumo guarda também o
outro lado ("rec"): quantas internações os hospitais de cada cidade fizeram e quantas eram de quem mora fora.
    uv run internacoes --so-resumo     # refaz só o resumo, com o que já foi lido
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import cidades as c
from . import espelho
from .analise_emendas_saude import sensivel_a_atencao_primaria

URL_DATASUS = "ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/{nome}"
PASTA_ESPELHO = "brutos/datasus/sih"
URL_ESPELHO = f"{espelho.URL}/{PASTA_ESPELHO}/{{nome}}"
# Direto no Backblaze, sem a Cloudflare: para o arquivo que acabou de subir e cuja ausência a Cloudflare guardou
# em cache (ela guarda o 404 por 30 dias). Por isso a lista do bucket é lida uma vez e só se pede o que existe.
URL_B2 = f"https://f005.backblazeb2.com/file/{espelho.BUCKET}/{PASTA_ESPELHO}/{{nome}}"
SAIDA = c.RAIZ / "data" / "raw" / "datasus" / "sih-agregado"
RESUMO = c.RAIZ / "site" / "public" / "data" / "indicadores" / "internacoes.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "internacoes.json"
CNES_CSV = c.RAIZ / "data" / "raw" / "datasus" / "cnes" / "cnes_estabelecimentos_csv.zip"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
PRIMEIRO_ANO = 2015
MINIMO = 5   # abaixo disso, o número não aparece sozinho

# Do que o morador foi internado: o diagnóstico principal (CID-10) em grupos que qualquer um entende.
# Vale o primeiro prefixo que bate; o que não bate fica em "Outras causas".
CAUSAS = [
    ("Gravidez e parto", ("O",)),
    ("Pulmão e respiração", ("J",)),
    ("Coração, AVC e circulação", ("I",)),
    ("Acidentes, quedas e violência", ("S", "T")),
    ("Estômago, intestino e vesícula", ("K",)),
    ("Rins e aparelho urinário", ("N",)),
    ("Câncer", ("C", "D0", "D1", "D2", "D3", "D4")),
    ("Infecções", ("A", "B", "U")),
    ("Saúde mental", ("F",)),
    ("Bebês recém-nascidos", ("P",)),
    ("Pele e feridas", ("L",)),
    ("Ossos e articulações", ("M",)),
    ("Diabetes e outras", ("E",)),
    ("Sistema nervoso", ("G",)),
    ("Olhos e ouvidos", ("H",)),
    ("Laqueadura e vasectomia", ("Z30",)),
]
# As internações evitáveis (lista da Portaria 221/2008) em grupos com nome do dia a dia.
EVITAVEIS = [
    ("AVC", ("I6",)), ("Insuficiência do coração", ("I50",)), ("Pressão alta", ("I1",)), ("Angina", ("I20",)),
    ("Bronquite e bronquiolite", ("J2",)), ("Asma e enfisema", ("J4",)), ("Pneumonia", ("J1",)),
    ("Garganta e ouvido", ("J0", "H66")), ("Infecção urinária", ("N",)), ("Diabetes", ("E1",)),
    ("Desnutrição e desidratação", ("E",)), ("Diarreia", ("A0",)), ("Epilepsia", ("G4",)),
    ("Infecção de pele", ("L",)), ("Úlcera do estômago", ("K",)), ("Infecção na gravidez", ("O",)),
    ("Outras infecções", ("A", "B", "D50", "G0", "P")),
]


def _grupo(cid: str, grupos: list[tuple[str, tuple[str, ...]]]) -> int:
    """O índice do grupo do CID em `grupos`; len(grupos) se nenhum bate ("outras")."""
    return next((i for i, (_, prefixos) in enumerate(grupos) if cid.startswith(prefixos)), len(grupos))
CAMPOS = ("IDENT", "MUNIC_RES", "CNES", "DIAG_PRINC", "DIAS_PERM", "MORTE", "VAL_TOT")


def _baixar(url: str, destino: str) -> bool:
    """Baixa para `destino`; False se o arquivo não existe lá (404/550)."""
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "orcamento-brasileiro"}),
                                        timeout=900) as resp, open(destino, "wb") as f:
                shutil.copyfileobj(resp, f)
            return True
        except urllib.error.HTTPError as erro:
            if erro.code == 404:
                return False
            if tentativa == 3:
                raise
        except Exception as erro:   # o FTP do DATASUS cai e volta
            if "550" in str(erro):
                return False
            if tentativa == 3:
                raise
        time.sleep(30 * (tentativa + 1))
    return False


def ler(dbc: str) -> dict:
    """Um .dbc do SIH → o agregado por cidade onde o paciente mora (ver o cabeçalho)."""
    import datasus_dbc
    import dbfread
    with tempfile.TemporaryDirectory() as d:
        dbf = os.path.join(d, "rd.dbf")
        datasus_dbc.decompress(dbc, dbf)
        tabela = dbfread.DBF(dbf, encoding="latin-1", load=False)
        pos, inicio = {}, 1   # o primeiro byte de cada registro é a marca de apagado
        for campo in tabela.fields:
            pos[campo.name] = (inicio, inicio + campo.length)
            inicio += campo.length
        faltam = [k for k in CAMPOS if k not in pos]
        if faltam:
            raise ValueError(f"{dbc}: faltam as colunas {faltam}")
        fatia = {k: slice(*pos[k]) for k in CAMPOS}
        por: dict = defaultdict(lambda: {"t": [0, 0, 0, 0.0, 0], "cid": defaultdict(lambda: [0, 0]), "hosp": defaultdict(int)})
        sensivel: dict[str, bool] = {}
        tam = tabela.header.recordlen
        with open(dbf, "rb") as f:
            f.seek(tabela.header.headerlen)
            while (reg := f.read(tam)) and len(reg) == tam:
                if reg[0:1] == b"*" or reg[fatia["IDENT"]].strip() != b"1":
                    continue
                txt = lambda k: reg[fatia[k]].decode("latin-1").strip()
                x = por[txt("MUNIC_RES")[:6]]
                cid = txt("DIAG_PRINC").upper()
                morte = txt("MORTE") == "1"
                if cid not in sensivel:
                    sensivel[cid] = sensivel_a_atencao_primaria(cid)
                t = x["t"]
                t[0] += 1
                t[1] += morte
                t[2] += int(txt("DIAS_PERM") or 0)
                t[3] += float(txt("VAL_TOT") or 0)
                t[4] += sensivel[cid]
                k = x["cid"][cid[:3]]
                k[0] += 1
                k[1] += morte
                x["hosp"][txt("CNES").zfill(7)] += 1
    return {m: {"t": [*v["t"][:3], round(v["t"][3], 2), v["t"][4]], "cid": dict(v["cid"]), "hosp": dict(v["hosp"])}
            for m, v in por.items()}


def no_espelho() -> set[str]:
    """Os .dbc que o bucket já tem (uma listagem só, no começo)."""
    saida = espelho.b2("ls", "-r", f"b2://{espelho.BUCKET}/{PASTA_ESPELHO}/", capturar=True) or ""
    return {linha.strip().rsplit("/", 1)[-1] for linha in saida.splitlines() if linha.strip().endswith(".dbc")}


def um_arquivo(uf: str, ano: int, mes: int, existentes: set[str] | None = None) -> str:
    nome = f"RD{uf}{ano % 100:02d}{mes:02d}.dbc"
    saida = SAIDA / nome.replace(".dbc", ".json")
    if saida.exists():
        return ""
    with tempfile.TemporaryDirectory() as d:
        dbc = os.path.join(d, nome)
        origem = "espelho"
        no_bucket = nome in (existentes if existentes is not None else no_espelho())
        agregado = None
        if no_bucket and (_baixar(URL_ESPELHO.format(nome=nome), dbc) or _baixar(URL_B2.format(nome=nome), dbc)):
            try:
                agregado = ler(dbc)
            except Exception:   # a cópia do espelho veio quebrada (o FTP caiu quando ela foi copiada): volta ao DATASUS
                agregado = None
        if agregado is None:
            origem = "DATASUS"
            if not _baixar(URL_DATASUS.format(nome=nome), dbc):
                return f"{nome}: não existe no DATASUS (mês ainda não publicado?)"
            agregado = ler(dbc)   # lê antes de subir: um arquivo cortado não vai para o espelho
            espelho.b2("file", "upload", "--no-progress", "--quiet", "--content-type", "application/octet-stream",
                       espelho.BUCKET, dbc, f"{PASTA_ESPELHO}/{nome}", capturar=True)
    SAIDA.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_suffix(".tmp")
    tmp.write_text(json.dumps(agregado, separators=(",", ":")))
    tmp.replace(saida)
    return f"{nome}: {sum(v['t'][0] for v in agregado.values()):,} internações ({origem})".replace(",", ".")


def _hospitais_do_cnes() -> tuple[dict[str, str], dict[str, str]]:
    """CNES → cidade (IBGE de 6 dígitos) e CNES → nome fantasia, do CSV do CNES."""
    import csv
    import io
    import zipfile
    cidade, nome = {}, {}
    with zipfile.ZipFile(CNES_CSV) as z, z.open(z.namelist()[0]) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
            k = r["CO_CNES"].strip().zfill(7)
            cidade[k] = r["CO_IBGE"].strip()[:6]
            nome[k] = (r["NO_FANTASIA"] or r["NO_RAZAO_SOCIAL"]).strip()
    return cidade, nome


def _ano(ano: int) -> dict:
    """Soma os 12 meses dos 27 estados de um ano: {ibge6: {"t", "cid", "hosp"}}."""
    por: dict = defaultdict(lambda: {"t": [0, 0, 0, 0.0, 0], "cid": defaultdict(int), "hosp": defaultdict(int)})
    for arq in sorted(SAIDA.glob(f"RD??{ano % 100:02d}??.json")):
        for m, v in json.loads(arq.read_text()).items():
            x = por[m]
            for i, n in enumerate(v["t"]):
                x["t"][i] += n
            for cid, (n, _) in v["cid"].items():
                x["cid"][cid] += n
            for h, n in v["hosp"].items():
                x["hosp"][h] += n
    return por


def recebidas(d: dict, cidade_do: dict[str, str]) -> dict[str, tuple[int, int, dict[str, int]]]:
    """O outro lado das internações: por cidade do hospital, quantas os hospitais dela fizeram, quantas eram de quem
    mora em outra cidade e de onde essas vieram ({cidade onde mora: internações}). O hospital sem cidade no CNES fica de
    fora. Conta internações, não pessoas."""
    por: dict = defaultdict(lambda: [0, 0, defaultdict(int)])
    for mora, x in d.items():
        for h, k in x["hosp"].items():
            onde = cidade_do.get(h)
            if not onde:
                continue
            r = por[onde]
            r[0] += k
            if onde != mora:
                r[1] += k
                r[2][mora] += k
    return {c_: (r[0], r[1], dict(r[2])) for c_, r in por.items()}


def resumir() -> dict:
    """O resumo por cidade do último ano completo (ver o cabeçalho)."""
    completos = [a for a in range(PRIMEIRO_ANO, date.today().year)
                 if len(list(SAIDA.glob(f"RD??{a % 100:02d}??.json"))) == 27 * 12]
    ano = completos[-1]
    cidades = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))["cidades"]
    # Brasília aparece no SIH como 530010; em municipios.json, como 53.
    chave = {str(x["ibge"]): ("530010" if str(x["ibge"]) == "53" else str(x["ibge"])[:6]) for x in cidades}
    nome_cidade = {chave[str(x["ibge"])]: ["Brasília" if x["uf"] == "DF" else x["nome"], x["uf"]] for x in cidades}
    pop = {chave[str(x["ibge"])]: x["pop"] for x in cidades}
    cidade_do, nome_do = _hospitais_do_cnes()
    series = {a: _ano(a) for a in completos}
    d = series[ano]

    br = [sum(v["t"][i] for v in d.values()) for i in range(5)]
    vem = recebidas(d, cidade_do)
    vem_todas, vem_fora = sum(r[0] for r in vem.values()), sum(r[1] for r in vem.values())
    causas_br = [0] * (len(CAUSAS) + 1)
    for v in d.values():
        for cid, n in v["cid"].items():
            causas_br[_grupo(cid, CAUSAS)] += n
    usadas_cidades, usados_hosp = set(), set()
    mun = {}
    for ibge, seis in chave.items():
        x = d.get(seis)
        if not x or not x["t"][0]:
            continue
        n = x["t"][0]
        causas = [0] * (len(CAUSAS) + 1)
        evit = [0] * (len(EVITAVEIS) + 1)
        for cid, k in x["cid"].items():
            causas[_grupo(cid, CAUSAS)] += k
            # O agregado guarda o CID com 3 caracteres; a lista desce a 4 em alguns. N39 é quase todo N39.0
            # (infecção urinária, que está na lista); J18 é quase todo J18.9 (que não está). O total "ev" é exato.
            if sensivel_a_atencao_primaria(cid) or cid == "N39":
                evit[_grupo(cid, EVITAVEIS)] += k
        # Por cidade do hospital; dentro dela, os hospitais.
        onde: dict = defaultdict(lambda: defaultdict(int))
        for h, k in x["hosp"].items():
            onde[cidade_do.get(h, "")][h] += k
        lugares = sorted(((c_, sum(hs.values()), hs) for c_, hs in onde.items()), key=lambda t: -t[1])
        mostrados, outras = [], 0
        for c_, k, hs in lugares:
            if c_ and c_ in nome_cidade and (k >= MINIMO or c_ == seis) and len(mostrados) < 6:
                hosp = [[h, kh] for h, kh in sorted(hs.items(), key=lambda t: -t[1]) if kh >= MINIMO and h in nome_do][:3]
                usados_hosp.update(h for h, _ in hosp)
                usadas_cidades.add(c_)
                mostrados.append([c_, k, hosp])
            else:
                outras += k
        # Quem vem de fora: as internações nos hospitais da cidade, as de moradores de outras cidades (menos de 5: −1),
        # de quantas cidades e as 4 de onde mais vêm (com 5 ou mais).
        rec = None
        if seis in vem and vem[seis][0]:
            todas, de_fora, origem = vem[seis]
            de = [[c_, k] for c_, k in sorted(origem.items(), key=lambda t: -t[1]) if k >= MINIMO and c_ in nome_cidade][:4]
            usadas_cidades.update(c_ for c_, _ in de)
            rec = {"n": todas, "fora": de_fora if de_fora >= MINIMO or de_fora == 0 else -1,
                   "cidades": sum(1 for c_ in origem if c_ in nome_cidade), "de": de}
        mun[ibge] = {
            "n": n, "valor": round(x["t"][3]), "ev": x["t"][4],
            "naCidade": sum(sum(hs.values()) for c_, hs in onde.items() if c_ == seis),
            # Uma causa com menos de 5 internações vira -1 ("menos de 5").
            "causas": [k if k >= MINIMO or k == 0 else -1 for k in causas],
            "evit": [[i, k] for i, k in sorted(enumerate(evit[:-1]), key=lambda t: -t[1]) if k >= MINIMO][:6],
            "onde": mostrados, "outras": outras,
            "serie": [[series[a].get(seis, {"t": [0] * 5})["t"][0], series[a].get(seis, {"t": [0] * 5})["t"][4]] for a in completos],
        }
        if rec:
            mun[ibge]["rec"] = rec
    return {
        "fonte": "Ministério da Saúde, SIH/SUS (Sistema de Informações Hospitalares), pelo DATASUS: fichas de internação "
                 "(AIH) pela cidade onde o paciente mora; CNES para a cidade de cada hospital",
        "ano": ano, "anos": completos,
        "causas": [g for g, _ in CAUSAS] + ["Outras causas"],
        "evitaveis": [g for g, _ in EVITAVEIS],
        "brasil": {"porMil": round(br[0] / sum(pop.values()) * 1000, 1), "valorMedio": round(br[3] / br[0]),
                   "evitaveis": round(br[4] / br[0] * 100, 1),
                   # das internações em hospital com cidade no CNES, a parte de quem mora em outra cidade
                   "deFora": round(vem_fora / vem_todas * 100, 1),
                   "causas": [round(k / br[0] * 100, 1) for k in causas_br],
                   "serie": [[sum(v["t"][0] for v in series[a].values()), sum(v["t"][4] for v in series[a].values())] for a in completos]},
        "cidades": {k: nome_cidade[k] for k in sorted(usadas_cidades)},
        "hospitais": {k: nome_do[k] for k in sorted(usados_hosp)},
        "mun": mun,
    }


def publicar(doc: dict) -> None:
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (RESUMO, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"resumo de {doc['ano']}: {len(doc['mun'])} cidades; {RESUMO.relative_to(c.RAIZ)} e "
          f"{REFERENCIA.relative_to(c.RAIZ)} ({len(texto) / 1e6:.1f} MB)")


def main() -> None:
    p = argparse.ArgumentParser(prog="internacoes", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("anos", type=int, nargs="*", default=list(range(PRIMEIRO_ANO, date.today().year)))
    p.add_argument("--paralelo", type=int, default=6)
    p.add_argument("--so-resumo", action="store_true", help="refaz só o resumo, com o que já foi lido")
    p.add_argument("--sem-baixar", action="store_true", help="só copia pipeline/referencia/internacoes.json para o site")
    a = p.parse_args()
    if a.sem_baixar:
        RESUMO.parent.mkdir(parents=True, exist_ok=True)
        RESUMO.write_text(REFERENCIA.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"cópia de referência: {RESUMO.relative_to(c.RAIZ)}")
        return
    if a.so_resumo:
        publicar(resumir())
        return
    pedidos = [(uf, ano, m) for ano in sorted(a.anos) for uf in sorted(c.SIGLAS.values()) for m in range(1, 13)]
    feitos = sum((SAIDA / f"RD{uf}{ano % 100:02d}{m:02d}.json").exists() for uf, ano, m in pedidos)
    print(f"{len(pedidos)} arquivos, {feitos} já lidos", flush=True)

    existentes = no_espelho()
    print(f"{len(existentes)} já no espelho", flush=True)

    def seguro(p_):
        try:
            return um_arquivo(*p_, existentes)
        except Exception as erro:
            return f"RD{p_[0]}{p_[1] % 100:02d}{p_[2]:02d}: falhou ({erro}); rode de novo para tentar só os que faltam"
    with ThreadPoolExecutor(a.paralelo) as ex:
        for linha in ex.map(seguro, pedidos):
            if linha:
                print(linha, flush=True)
    publicar(resumir())


if __name__ == "__main__":
    main()
