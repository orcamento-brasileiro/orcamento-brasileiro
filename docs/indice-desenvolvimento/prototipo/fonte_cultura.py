"""Cultura ao alcance, por município e ano, para o índice de desenvolvimento.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_cultura.py

Grava saida/cultura.csv, uma linha por cidade e ano (2015 a 2024):

- biblioteca, museu, teatro, centro_cultural: 1 se a prefeitura diz que o município tem (de quem for o
  equipamento), 0 se diz que não, vazio se não respondeu. Vêm da Munic do IBGE, que só perguntou sobre cultura em
  2014 (suplemento de cultura), 2018 e 2021. Cada ano usa a última edição publicada até ele: 2015 a 2017 a de 2014,
  2018 a 2020 a de 2018, 2021 em diante a de 2021. As de 2023, 2024 e 2025 não perguntaram sobre cultura.
- cinema: 1 se havia pelo menos uma sala de cinema funcionando em 31 de dezembro, pelo cadastro de salas de
  exibição da Ancine, que guarda a data em que cada sala começou a funcionar e, se fechou, a data em que fechou.
  Salas itinerantes ficam fora. A Munic também pergunta sobre cinema, mas só nas edições de cultura; a Ancine dá
  todo ano.
- perto_biblioteca, perto_museu, perto_teatro, perto_centro_cultural, perto_cinema: 1 se o tipo existe na cidade
  ou em outra cuja sede fica a até 30 km da sede dela, em linha reta (sedes de fonte_infraestrutura.sedes); a
  cidade vizinha que não respondeu à Munic conta como sem o equipamento. A página da cidade mostra quais são.
- alcance: quantos dos cinco tipos estão perto, de 0 a 5; é o que entra no índice. Se a prefeitura da própria
  cidade não respondeu à Munic, o tipo sem resposta conta quando uma vizinha o tem; se nenhuma tem, não dá para
  saber, e o alcance fica vazio naquele ano.

Por que "existe a até 30 km" e não "quantos por morador": a conta por morador põe a cidade pequena na frente só por
ser pequena e depende de como cada prefeitura conta (Brasília declara 3.518 instalações esportivas, São Paulo 49).
"Existe ou não" quase não depende do tamanho da cidade, e as respostas de 2018 e 2021 batem em 83% a 96% das
cidades, conforme o tipo. Clube (68% de respostas iguais entre 2018 e 2021) e ginásio (existe em quase toda cidade)
ficaram de fora. Praças e parques não entram: não há dado confiável para todas as cidades (ver a metodologia).
"""
import csv
import io
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import openpyxl

sys.path.insert(0, str(Path(__file__).parent))
from dados import RAIZ_DADOS, SAIDA, municipios   # noqa: E402
from fonte_infraestrutura import UA, sedes   # noqa: E402

ANOS = range(2015, 2025)
KM = 30
TIPOS = ["biblioteca", "museu", "teatro", "centro_cultural", "cinema"]
MUNIC = RAIZ_DADOS / "ibge" / "munic"
FTP = "https://ftp.ibge.gov.br/Perfil_Municipios/"
# edição -> (arquivo, endereço, aba, coluna do código do município, colunas de biblioteca, museu, teatro, centro cultural)
EDICOES = {
    2014: (MUNIC / "cultura2014" / "base_cultura_MUNIC_ods_2014.zip",
           FTP + "Cultura_2014/base_cultura_MUNIC_ods_2014.zip", "Equipamentos", "A1", ["A413", "A415", "A417", "A419"]),
    2018: (MUNIC / "Base_MUNIC_2018_xlsx_20201103.zip", FTP + "2018/Base_de_Dados/Base_MUNIC_2018_xlsx_20201103.zip",
           "Cultura", "CODMUN", ["MCUL3901", "MCUL3902", "MCUL3903", "MCUL3904"]),
    2021: (MUNIC / "Base_MUNIC_2021_20240425.xlsx", FTP + "2021/Base_de_Dados/Base_MUNIC_2021_20240425.xlsx",
           "Cultura", "CODMUN", ["MCUL3901", "MCUL3902", "MCUL3903", "MCUL3904"]),
}
ANCINE = RAIZ_DADOS / "cultura" / "ancine" / "salas-de-exibicao-e-complexos.csv"
URL_ANCINE = "https://dados.ancine.gov.br/dados-abertos/salas-de-exibicao-e-complexos.csv"


def baixar(destino: Path, url: str) -> Path:
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
            destino.write_bytes(r.read())
    return destino


def linhas_ods(dados: bytes, aba: str):
    """As linhas de uma aba de planilha .ods, como listas de textos (sem biblioteca além da padrão)."""
    t = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    o = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
    with zipfile.ZipFile(io.BytesIO(dados)) as z, z.open("content.xml") as f:
        dentro = False
        for ev, el in ET.iterparse(f, events=("start", "end")):
            if el.tag == t + "table":
                dentro = ev == "start" and el.get(t + "name") == aba
            elif ev == "end" and el.tag == t + "table-row":
                if dentro:
                    linha = []
                    for c in el:
                        v = c.get(o + "value") or "".join(c.itertext())
                        linha += [v] * min(int(c.get(t + "number-columns-repeated", 1)), 64)
                    yield linha
                el.clear()


def edicao(ano: int) -> dict[str, list[int | None]]:
    """{código de 7 dígitos: [biblioteca, museu, teatro, centro cultural]}, 1 sim, 0 não, None sem resposta."""
    arq, url, aba, col_cod, cols = EDICOES[ano]
    baixar(arq, url)
    if arq.suffix == ".zip":
        with zipfile.ZipFile(arq) as z:
            nome = next(n for n in z.namelist() if n.endswith((".ods", ".xlsx")))
            dados = z.read(nome)
    else:
        nome, dados = arq.name, arq.read_bytes()
    if nome.endswith(".ods"):
        linhas = linhas_ods(dados, aba)
    else:
        linhas = openpyxl.load_workbook(io.BytesIO(dados), read_only=True)[aba].iter_rows(values_only=True)
    cab = [str(c).strip().upper() for c in next(linhas)]
    i_cod, i_cols = cab.index(col_cod), [cab.index(c) for c in cols]
    out = {}
    for r in linhas:
        if len(r) <= max(i_cols) or not str(r[i_cod] or "").strip():
            continue
        cod = str(int(float(r[i_cod])))
        out[cod] = [1 if r[i] == "Sim" else 0 if r[i] == "Não" else None for i in i_cols]
    return out


def sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().upper()
    return " ".join(s.replace("'", "").replace("-", " ").split())


# nomes do cadastro da Ancine que não batem com o do IBGE depois de tirar acentos
NOMES_ANCINE = {("CAMPOS DOS GOITACAZES", "RJ"): "CAMPOS DOS GOYTACAZES"}


def cinemas() -> dict[int, set[str]]:
    """{ano: códigos das cidades com pelo menos uma sala funcionando em 31 de dezembro}."""
    bruto = baixar(ANCINE, URL_ANCINE).read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("latin-1")
    por_nome = {(sem_acento(m["nome"]), m["uf"]): cod for cod, m in municipios().items()}

    def dia(s: str) -> date | None:
        s = (s or "").strip()
        return date(int(s[6:10]), int(s[3:5]), int(s[:2])) if len(s) >= 10 else None

    salas, faltam = [], set()
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        if r["COMPLEXO_ITINERANTE"].strip().upper() == "SIM":
            continue
        chave = (sem_acento(r["MUNICIPIO_COMPLEXO"]), r["UF_COMPLEXO"].strip().upper())
        cod = por_nome.get((NOMES_ANCINE.get(chave, chave[0]), chave[1]))
        if cod is None:
            faltam.add(chave)
            continue
        fechou = dia(r["DATA_SITUACAO_SALA"]) if r["SITUACAO_SALA"].strip().upper() != "EM FUNCIONAMENTO" else None
        salas.append((cod, dia(r["DATA_INICIO_FUNCIONAMENTO_SALA"]), fechou))
    if faltam:
        print(f"Ancine: {len(faltam)} municípios sem código do IBGE, fora da conta:", sorted(faltam)[:20])
    out = {}
    for ano in ANOS:
        fim = date(ano, 12, 31)
        out[ano] = {cod for cod, abriu, fechou in salas
                    if (abriu is None or abriu <= fim) and (fechou is None or fechou > fim)}
    return out


def tabela() -> list[list]:
    mun = municipios()
    cods = sorted(mun)
    s = sedes()
    lon = np.radians([s[c][0] for c in cods])
    lat = np.radians([s[c][1] for c in cods])
    perto = []   # para cada cidade, os índices das cidades com sede a até KM km (ela inclusive)
    for i in range(len(cods)):
        h = np.sin((lat - lat[i]) / 2) ** 2 + np.cos(lat[i]) * np.cos(lat) * np.sin((lon - lon[i]) / 2) ** 2
        perto.append(np.flatnonzero(2 * 6371 * np.arcsin(np.sqrt(h)) <= KM))
    munic = {ed: edicao(ed) for ed in EDICOES}
    cine = cinemas()
    linhas = []
    for ano in ANOS:
        ed = max(e for e in EDICOES if e <= ano)
        tem = np.array([[v if v is not None else -1 for v in munic[ed].get(c, [None] * 4)] + [int(c in cine[ano])]
                        for c in cods])   # -1: sem resposta
        for i, c in enumerate(cods):
            proprio, ao_alcance = tem[i], (tem[perto[i]] == 1).any(axis=0)
            alcance = "" if ((proprio < 0) & ~ao_alcance).any() else int(ao_alcance.sum())
            linhas.append([c, ano, *["" if v < 0 else int(v) for v in proprio], *ao_alcance.astype(int), alcance])
    return linhas


def main() -> None:
    linhas = tabela()
    with (SAIDA / "cultura.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "ano", *TIPOS, *[f"perto_{t}" for t in TIPOS], "alcance"])
        w.writerows(linhas)
    for ano in (2015, 2018, 2021, 2024):
        a = [l[-1] for l in linhas if l[1] == ano and l[-1] != ""]
        print(f"{ano}: {len(a)} cidades com alcance; mediana {int(np.median(a))} de 5; "
              f"todos os 5: {sum(x == 5 for x in a)}; nenhum: {sum(x == 0 for x in a)}; "
              f"com cinema: {sum(l[6] == 1 for l in linhas if l[1] == ano)}")


if __name__ == "__main__":
    main()
