"""Goiás: os dados abertos do estado (dadosabertos.go.gov.br). O sistema das emendas (SISLOG) pede reCAPTCHA e não é usado.

- 2023: o CSV próprio das emendas, com deputado, município, beneficiário, previsto e pago. Só existe para esse ano. As últimas
  linhas do arquivo são o total e o filtro do painel de onde ele saiu, e ficam de fora;
- de 2024 em diante: `transferencias-voluntarias`, os pagamentos do estado a prefeituras e entidades. As emendas são as linhas
  que citam uma emenda e saem dos impostos do próprio estado (fonte que começa com 15): as emendas de deputado federal e de
  senador saem de outra fonte. O deputado e a cidade estão no texto, num modelo que muda de secretaria para secretaria
  ("Emenda Parlamentar Impositiva número 837.10 Município GOIÂNIA Deputado DRA. ZELI Objeto da Emenda…").
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile

import openpyxl

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_da_coluna, cidade_no_texto
from ..politicos import sem_acento

BASE = "https://dadosabertos.go.gov.br"
EMENDAS_2023 = (BASE + "/dataset/74a44295-f948-4f71-a91c-cc7cd0eabc2c/resource/d0e4f464-934a-4c98-8e47-746c3afef145/download/"
                "emendasparlamentares_2023.csv")
PACOTE = BASE + "/api/3/action/package_show?id=transferencias-voluntarias"
META = {"nome": "Goiás", "fonte": "Governo de Goiás, dados abertos: emendas parlamentares (2023) e transferências voluntárias (2024 em diante)",
        "url": BASE + "/dataset/transferencias-voluntarias", "pago": True, "pix": True}
NOTA_FIXA = ("Goiás só publicou a lista própria das emendas de 2023. De 2024 em diante, os números vêm dos pagamentos do estado a "
             "prefeituras e entidades que citam uma emenda de deputado estadual: contam no ano em que o dinheiro saiu, mesmo quando a "
             "emenda é do ano anterior, e o que foi indicado e não foi pago não aparece. Por isso, nesses anos, o indicado é igual ao pago.")
NOTA = NOTA_FIXA            # ler() junta até que mês há pagamentos no ano em curso
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
APELIDOS: dict[str, str] = {"paulo-cezar": "Paulo Cezar Martins"}
CAMPOS = ("orgao", "modalidade", "credor", "texto", "data", "fonte", "valor")
# O nome de cada campo nos arquivos de 2024 (entre colchetes, no cabeçalho do Power BI) e de 2025 em diante.
COLUNAS = {"orgao": ("Nome Orgao", "Unidade Orçamentária"), "modalidade": ("Modalidade Aplicacao", "Modalidade de Aplicação"),
           "credor": ("Nome Credor", "Nome/Razão Social do Credor"), "texto": ("DESCRICAO",), "data": ("Data Completa", "Data do Repasse"),
           "fonte": ("Fonte de Recursos",), "valor": ("Valor Pagamento", "Valor do Pagamento (R$)"), "objetivo": ("Objetivo",)}
AREAS = [("SAUDE", "Saúde"), ("EDUCACAO", "Educação"), ("SEGURANCA", "Segurança Pública"), ("RETOMADA", "Desenvolvimento econômico"),
         ("CULTURA", "Cultura"), ("ESPORTE", "Esporte e lazer"), ("DESENVOLVIMENTO SOCIAL", "Assistência social"), ("AGRICULTURA", "Agricultura")]


def solto(palavra: str) -> str:
    """O texto vem quebrado em linhas de 80 letras, no meio das palavras ("De putado"): aceita um espaço entre as letras."""
    return r"\s?".join(palavra)


DEPUTADO = rf"(?:{solto('Deputad')}\s?[oa]\s*(?:\(\s?[ao]\s?\))?|\bDEP\.|{solto('Parlamentar')}\s?:)"
FIM_DO_NOME = (rf"(?=\s*(?:\.(?=\s|$|[A-Z])(?<!\bDR\.)(?<!\bDRA\.)|[,;|(/]|\s-\s|\b(?:{solto('Objeto')}|{solto('Beneficiario')}|{solto('Beneficiário')}|{solto('Munic')}|"
               rf"MUNC|{solto('Modalidade')}|N[uú]mero|PARA|PDF|OBJETIVO|DESTINA|Valor|no valor|Emenda|Processo|RD|DAOF|em conformidade|conforme)\b|$))")
NOME = re.compile(rf"{DEPUTADO}\s*:?\s*(?:{solto('Estadual')}\b\s*:?\s*)?(?:{DEPUTADO}\s*:?\s*)?((?:DRA?\.\s*)?[^\d.,;:|(/]{{3,60}}?){FIM_DO_NOME}", re.I)
MUNICIPIO = re.compile(rf"{solto('Munic')}\s?[ií]\s?{solto('pio')}\s*(?:de\s+)?:?\s*([^\d.,;:|]{{3,50}}?)\s*[.,;:|]?\s*(?=\b(?:{DEPUTADO}|{solto('Objeto')}|{solto('Benefici')}|{solto('Modalidade')})|[.,;])", re.I)


# O mesmo deputado vem com o nome de urna, com o nome completo, com erro de digitação ou quebrado no meio. Cada pista é o
# começo do nome só com as letras; à direita, o nome de urna. Lista conferida à mão com os nomes completos do TSE.
DEPUTADOS = {
    "ALESSANDROMOREIRA": "Alessandro Moreira", "AMAURI[RB]IBEIRO": "Amauri Ribeiro", "AMILTO[NM](?:FILHO|BATISTA)": "Amilton Filho",
    "ANDERSONTEODORO": "Anderson Teodoro", "ANDRE(?:DOPREMIUM|LUIZGOMES)": "Andre do Premium", "ANTONIO(?:GOMIDE|ROBERTO)": "Antônio Gomide",
    "BIA(?:DE)?LIMA|MARIAEUZEBIA": "Bia de Lima", "BRUNO(?:PEIXOTO|REGIANY)": "Bruno Peixoto", "CAIROSALIM": "Cairo Salim",
    "C(?:HA|AH|LA)RLESBENTO": "Charles Bento", "CLECIO(?:ALVES|ANTONIO|LAVES)": "Clecio Alves", "(?:CORONEL)?ADAILTON": "Coronel Adailton",
    "CRISTIANOGALINDO": "Cristiano Galindo", "CRISTOVAO": "Cristóvão", "(?:DELEGADO)?EDUARDO(?:PRADO|JOSEDOPRADO)": "Delegado Eduardo Prado",
    "GEOR?GEMORAIS": "Dr George Morais", "GUGUN[AE]DER|RUBENSAUGUSTO": "Gugu Nader", "GUSTAVO(?:SEBBA|KOPPAN)": "Gustavo Sebba",
    "HENRIQUECE[SZ]AR": "Henrique César", "ISSYQUINAN": "Issy Quinan", "JAMIL(?:CALIFE|SEBBA)": "Jamil Calife",
    "JOSEMACHADO": "Dr. José Machado", "JULIO(?:DE)?PINA": "Julio Pina", "KARLOS(?:CABRAL|MARCIO)": "Karlos Cabral",
    "LINCOLN(?:TEJOTA|GRAZIANI)": "Lincoln Tejota", "LINEUOLIMPI": "Lineu Olimpio", "LUCA[SL](?:CALIL|PINHEIRO)": "Lucas Calil",
    "LUCAS(?:DOVALE|MARTINS)": "Lucas do Vale", "MAJORARAUJO|JUNIOALVES": "Major Araújo", "MAURORUBE[MN]": "Mauro Rubem",
    "PAULOCE[SZ]AR": "Paulo Cezar Martins", "RENATODECASTRO": "Renato de Castro", "RICARDOQUIRINO": "Quirino",
    "ROSANGELA(?:DE)?REZENDE": "Rosangela Rezende", "TH?ALLES(?:ALVES)?BARRETO": "Talles Barreto", "VETERMARTINS": "Veter Martins",
    "VIRM[OA]NDES": "Virmondes Cruvinel", "VIVIAN(?:NAVES|CRISTINA)": "Vivian Naves", "WAGNER(?:NETO|CAMARGO)": "Wagner Neto",
    "WILDE(?:CAMBAO|LOPES)": "Wilde Cambão", "ZELI": "Zeli",
    # suplentes e deputados da legislatura anterior
    "FREDRODRIGUES": "Fred Rodrigues", "RUBENSMARQUES": "Rubens Marques", "LISSAUERVIEIRA": "Lissauer Vieira", "MAXMENEZES": "Max Menezes",
    "PAULOTRABALHO": "Paulo Trabalho", "THIAGOALBERNAZ": "Thiago Albernaz", "ALVAROGUIMARAES": "Alvaro Guimaraes",
    "(?:DELEGADA)?ADRIANAACCORSI": "Delegada Adriana Accorsi", "JEFERSONRODRIGUES": "Jeferson Rodrigues Lemos", "HELIODESOU[SZ]A": "Helio De Sousa",
    "CHICOKGL": "Chico Kgl", "HENRIQUEARANTES": "Henrique Arantes", "LEDABORGES": "Leda Borges", "SERGIOBRAVO": "Sergio Bravo",
}
CONHECIDO = re.compile(r"(?:DEPUTAD[OA]|DEP|PARLAMENTAR|ESTADUAL)(?:DO|[OA]{0,2})(?:ESTADUAL)?(?:DEPUTAD[OA]|DEP)?(?:ESTADUAL)?[OA]{0,2}(?:DRA?|DOUTORA?)?(?:"
                       + "|".join(f"(?P<d{i}>{p})" for i, p in enumerate(DEPUTADOS)) + ")")


def linha_de_emenda(r: dict) -> bool:
    return (r["fonte"] or "").startswith("15") and "EMENDA" in sem_acento(f"{r['texto']} {r.pop('objetivo', '') or ''}").upper()


def arruma(registros) -> list[dict]:
    """As linhas de emenda, só com os campos usados aqui (sem CPF nem CNPJ)."""
    saida, nomes = [], None
    for bruto in registros:
        if nomes is None:
            cab = {re.sub(r"^.*\[(.+)\]$", r"\1", (k or "").strip()): k for k in bruto}
            nomes = {campo: next((cab[n] for n in opcoes if n in cab), None) for campo, opcoes in COLUNAS.items()}
            if faltam := [c for c in CAMPOS if not nomes[c]]:
                raise ValueError(f"GO: o arquivo mudou, faltam as colunas {faltam}")
        r = {campo: str(bruto.get(k) or "") if k else "" for campo, k in nomes.items()}
        if linha_de_emenda(r):
            saida.append({c: re.sub(r"\s+", " ", r[c]).strip() for c in CAMPOS})
    return saida


def registros(b: bytes, nome: str):
    if nome.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            dentro = z.namelist()[0]
            yield from registros(z.read(dentro), dentro)
    elif nome.endswith(".xlsx"):
        aba = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True).worksheets[0]
        linhas = aba.iter_rows(values_only=True)
        cabecalho = next(linhas)
        for ln in linhas:
            yield dict(zip(cabecalho, ln))
    else:
        try:
            t = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            t = b.decode("cp1252")
        yield from csv.DictReader(io.StringIO(t), delimiter=";")


def nota(meses: dict[int, set[int]]) -> str:
    """A nota do site, com até que mês há dados e quais faltam no último ano que saiu mês a mês."""
    if not meses:
        return NOTA_FIXA
    ano = max(meses)
    ate = max(meses[ano])
    faltam = [MESES[m - 1] for m in range(1, ate) if m not in meses[ano]]
    if ate == 12 and not faltam:
        return NOTA_FIXA
    lista = " e ".join([", ".join(faltam[:-1]), faltam[-1]] if len(faltam) > 1 else faltam)
    falta = f", e {'faltam os meses' if len(faltam) > 1 else 'falta o mês'} de {lista}" if faltam else ""
    return f"{NOTA_FIXA} Em {ano}, há pagamentos publicados até {MESES[ate - 1]}{falta}."


def transferencias(forcar: bool) -> list[dict]:
    """Os pagamentos de emenda de 2024 em diante. Guarda só as linhas de emenda, por arquivo."""
    global NOTA
    meses: dict[int, set[int]] = {}
    hoje = ee.dt.date.today().year
    pacote = json.loads(ee.baixar(PACOTE, ee.PASTA / "GO" / "pacote.json", True))["result"]["resources"]
    saida = []
    for rec in pacote:
        m = re.search(r"transferencias-voluntarias-(\d{4})(\d{2})?\.(csv|zip|xlsx)$", rec["url"])
        if not m or int(m.group(1)) <= 2023:
            continue
        guardado = ee.PASTA / "GO" / f"transferencias-{m.group(1)}{m.group(2) or ''}.json"
        if forcar or int(m.group(1)) >= hoje - 1 or not guardado.exists():
            bruto = ee.PASTA / "GO" / "_bruto"
            try:
                b = ee.baixar(rec["url"], bruto, True)
            finally:
                bruto.unlink(missing_ok=True)
            try:
                ee.guardar_json(arruma(registros(b, m.group(0))), guardado)
            except ValueError as e:                 # março de 2026 saiu com outro arquivo no lugar
                print(f"  GO {m.group(1)}-{m.group(2) or ''}: {e}; fica de fora", flush=True)
                continue
        saida += json.loads(guardado.read_text(encoding="utf-8"))
        if m.group(2):
            meses.setdefault(int(m.group(1)), set()).add(int(m.group(2)))
    NOTA = nota(meses)
    return saida


def deputado(texto: str) -> str:
    m = CONHECIDO.search(re.sub(r"[^A-Z]", "", sem_acento(texto or "").upper()))
    if m:
        return list(DEPUTADOS.values())[int(m.lastgroup[1:])]
    m = NOME.search(texto or "")                    # um nome novo: fica como está no texto
    nome = re.sub(r"\s+", " ", m.group(1)).strip(" -") if m else ""
    # O campo do deputado às vezes vem vazio ou com a cidade: "Deputado: Estadual", "Deputado INVESTIMENTO NA AQUISIÇÃO…"
    solta = re.match(r"(?i)estadual$|investimento|custeio|aquisi", nome) or cidade_no_texto(f"município de {nome}", "GO")
    return "" if solta else nome


def cidade(r: dict, ibge_de) -> int | None:
    """No repasse a uma prefeitura ou fundo, a cidade que recebeu; senão, a que a emenda diz, a do nome da entidade ou a única
    citada no texto."""
    recebeu = cidade_no_texto(r["credor"], "GO")
    if recebeu and grupo(r["modalidade"]) == 0:
        return recebeu
    m = MUNICIPIO.search(r["texto"])
    if m:
        nome = re.sub(r"[\s/(-]+GO\W*$", "", m.group(1).strip(" -"), flags=re.I)
        nome = re.sub(r"(?<!\bDE)(?<!\bDO)[\s/(-]+GOI[AÁ]S\W*$", "", nome, flags=re.I)      # "Trindade Goiás"
        achada = None if re.fullmatch(r"\W*N\s?/?\s?A\W*", nome) else cidade_da_coluna(nome, "GO", ibge_de)
        if achada:
            return int(achada)
    return recebeu or cidade_no_texto(r["texto"], "GO")


def grupo(modalidade: str) -> int:
    m = sem_acento(modalidade).upper()
    return 0 if "MUNICIPIOS" in m else 1 if "PRIVADAS" in m else 2


def area_go(orgao: str) -> str:
    o = sem_acento(orgao).upper()
    return next((a for pista, a in AREAS if pista in o), "Administração")


def ano_do_pagamento(data: str) -> int:
    return int(re.search(r"20\d\d", data).group(0))


def ler_2023(forcar: bool, ibge_de) -> list[ee.Linha]:
    saida = []
    for r in ee.ler_csv(ee.baixar(EMENDAS_2023, ee.PASTA / "GO" / "emendas-2023.csv", forcar), ";"):
        if r.get("Ano Emenda") != "2023":           # as linhas do total e do filtro do painel
            continue
        municipio = r["Município"]
        ibge = cidade_da_coluna(municipio, "GO", ibge_de) if municipio else None
        saida.append(ee.Linha("GO", 2023, r["Autor da Emenda"], False, int(ibge) if ibge else None, ee.grupo_pelo_nome(r["Beneficiário"]),
                              ee.area(r["Função (Área)"]), False, ee.numero(r["Valor Previsto (R$)"]), ee.numero(r["Valor Pago (R$)"]),
                              "", ee.recebedor(r["Beneficiário"])))
    return saida


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    saida = ler_2023(forcar, ibge_de)
    for r in transferencias(forcar):
        valor = float(r["valor"].replace(".", "").replace(",", ".") if "," in r["valor"] else r["valor"] or 0)
        if not valor:
            continue
        pix = "TRANSFERENCIA ESPECIAL" in sem_acento(r["texto"]).upper()
        saida.append(ee.Linha("GO", ano_do_pagamento(r["data"]), deputado(r["texto"]), False, cidade(r, ibge_de), grupo(r["modalidade"]),
                              "Transferência especial" if pix else area_go(r["orgao"]), pix, valor, valor, "", ee.recebedor(r["credor"])))
    return saida
