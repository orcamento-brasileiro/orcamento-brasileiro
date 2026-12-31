"""Bahia: o anexo da lei do orçamento com as emendas individuais por município (um PDF por ano).

É a única fonte do estado que diz a cidade: município, número da emenda, deputado, órgão, objeto e valor. O valor é o
indicado na lei, não o pago.
Os dados abertos do estado (dados.ba.gov.br, "emendas parlamentares") dizem quanto foi empenhado e pago por deputado, mas
não a cidade. Pelo nome de quem recebeu só se chega à cidade de 6% (2023) a 38% (2026) do dinheiro pago, porque a maior
parte são compras do próprio estado, em que quem recebe é o fornecedor. Por isso o pago não entra aqui: misturar as duas
contas faria quase toda cidade parecer não ter recebido nada.
Os painéis da Seplan (ba.gov.br/seplan/emendas-parlamentares) também não ligam o pago à cidade: a execução vai até o deputado e a
região, e a coluna de empenhado por emenda está vazia (conferido em 24/12/2026). Eles confirmam esta leitura em 2023 e 2024 e
mostram as trocas feitas depois da lei: em 2026, R$ 297 milhões mudaram de emenda. Essas trocas não estão aqui.

O PDF é lido pela posição das palavras na página. Até 2025 o município vem em cada linha; em 2026 vem uma vez só, em
negrito, com a soma dele. A leitura só vale se as somas baterem com o total e com os subtotais impressos no próprio PDF.
"""

from __future__ import annotations

import io
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import pdfplumber

from .. import emendas_estaduais as ee
from ..cidade_no_texto import cidade_da_coluna

SITE = "https://www.ba.gov.br/seplan/sites/site-seplan/files/"
ANTIGOS = SITE + "migracao_2024/arquivos/wp-content/uploads/"
ANEXO = "LOA-{}-Anexo-III-Emendas-Parlamentares-Individuais-por-Municipio{}-Demonstrativo-Complementar.pdf"
# O endereço muda de um ano para o outro: um ano novo entra aqui à mão.
PDFS = {2023: ANTIGOS + ANEXO.format(2023, "-e-Autor"), 2024: ANTIGOS + ANEXO.format(2024, "-e-Autor"),
        2025: SITE + "2025-02/" + ANEXO.format(2025, "-e-Autor"), 2026: SITE + "2026-01/" + ANEXO.format(2026, "")}
META = {"nome": "Bahia", "fonte": "Secretaria do Planejamento da Bahia: emendas individuais por município, anexo da lei do orçamento",
        "url": "https://www.ba.gov.br/seplan/orcamento/orcamento-anual", "pago": False, "pix": False}
NOTA = ("Na Bahia, o valor é o que o deputado indicou na lei do orçamento de cada ano, não o que foi pago. O estado publica quanto pagou "
        "das emendas de cada deputado, mas sem dizer a cidade. Durante o ano o deputado pode trocar a cidade ou o destino do dinheiro, e essas "
        "trocas não aparecem aqui.")
# "Rogério Andrade Filho" (2023 e 2024) fica sem ligação: é o filho, e quem se elegeu em 2022 foi o pai, Rogério Andrade.
APELIDOS = {"antonio-henrique-junior": "Antônio Henrique Jr.", "penalva": "Emerson Penalva", "hassan": "Hassan de Zé Cocá",
            "matheus-ferreira": "Matheus de Geraldo Júnior", "ze-raimundo": "Zé Raimundo Fontes",
            "angelo-cel-junior": "Angelo Coronel Filho", "marcelo-veiga": "Marcelinho Veiga"}

AREAS = {"SESAB": "Saúde", "SEC": "Educação", "SDR": "Agricultura", "SEAGRI": "Agricultura", "SETUR": "Turismo",
         "SETRE": "Trabalho e esporte", "SECULT": "Cultura", "SSP": "Segurança pública", "SPM": "Políticas para as mulheres",
         "SIHS": "Saneamento", "SEDUR": "Urbanismo", "SEADES": "Assistência social", "SECTI": "Ciência e tecnologia",
         "SJDH": "Direitos da cidadania", "SJDHDS": "Direitos da cidadania", "SEPROMI": "Igualdade racial", "MPE": "Justiça", "DPE": "Justiça",
         "SEMA": "Meio ambiente", "SDE": "Desenvolvimento econômico", "SEAP": "Administração penitenciária", "SAEB": "Administração",
         "SEPLAN": "Administração", "CASA": "Administração"}

VALOR = re.compile(r"^\d{1,3}(?:\.\d{3})*$")
# Onde cada coluna fica na página, em pontos. O número da emenda separa o município (à esquerda) do deputado (à direita).
NUMERO_DE, NUMERO_ATE = 105, 175
DEPUTADO_ATE = 250
VALOR_FIM = 795


def palavras(b: bytes, inicio: int, fim: int) -> list[list[tuple]]:
    """As palavras de cada página: (texto, x do começo, x do fim, y, negrito)."""
    with pdfplumber.open(io.BytesIO(b), pages=list(range(inicio + 1, fim + 1))) as pdf:
        return [[(w["text"], w["x0"], w["x1"], w["top"], "Bold" in w["fontname"]) for w in p.extract_words(extra_attrs=["fontname"])]
                for p in pdf.pages]


def em_linhas(pagina: list[tuple]) -> list[list[tuple]]:
    """Junta as palavras que estão na mesma altura, da esquerda para a direita."""
    linhas: list[list[tuple]] = []
    for w in sorted(pagina, key=lambda w: (w[3], w[1])):
        if linhas and abs(linhas[-1][0][3] - w[3]) < 4:
            linhas[-1].append(w)
        else:
            linhas.append([w])
    return [sorted(l, key=lambda w: w[1]) for l in linhas]


def reais(w: tuple) -> int:
    return int(w[0].replace(".", ""))


def emendas(paginas: list[list[tuple]]) -> tuple[list[dict], int | None, dict[str, int]]:
    """As emendas do PDF, o total impresso no fim dele e, em 2026, a soma impressa de cada município."""
    saida: list[dict] = []
    subtotais: dict[str, int] = {}
    atual, municipio, total = None, "", None
    for pagina in paginas:
        corpo = False
        for linha in em_linhas(pagina):
            t = " ".join(w[0] for w in linha)
            if t.startswith("Emenda Orçament") or "R$1,00" in t:
                corpo = True
                continue
            if not corpo:
                continue
            if t.startswith("(1)"):               # a nota de rodapé
                break
            valor = linha[-1] if VALOR.match(linha[-1][0]) and linha[-1][2] > VALOR_FIM else None
            if t.startswith("TOTAL"):
                total, atual = reais(valor) if valor else None, None
                continue
            numeros = [w for w in linha[:7] if NUMERO_DE <= w[1] < NUMERO_ATE and w[0].isdigit() and w is not valor]
            numero = numeros[-1] if numeros else None
            if valor and not numero and linha[0][4]:       # 2026: "Adustina 1.037.080", em negrito
                municipio, atual = " ".join(w[0] for w in linha if w is not valor), None
                subtotais[municipio] = reais(valor)
                continue
            esquerda = " ".join(w[0] for w in linha if (w[2] <= numero[1] if numero else w[2] < 140))
            if numero and valor:
                resto = [w for w in linha if w[1] > numero[1] and w is not valor]
                orgao = next((i for i, w in enumerate(resto) if w[1] >= DEPUTADO_ATE and w[0].isupper() and len(w[0]) >= 3), None)
                atual = {"municipio": esquerda or municipio, "numero": numero[0], "deputado": " ".join(w[0] for w in resto[:orgao]),
                         "orgao": resto[orgao][0] if orgao is not None else "", "valor": reais(valor)}
                saida.append(atual)
            elif atual:                                # a continuação da emenda: o objeto e, às vezes, um nome comprido
                nome = " ".join(w[0] for w in linha if 160 <= w[1] < DEPUTADO_ATE and w[2] < 272)
                atual["municipio"] = f"{atual['municipio']} {esquerda}".strip()
                atual["deputado"] = f"{atual['deputado']} {nome}".strip()
    return saida, total, subtotais


def conferir(ano: int, lidas: list[dict], total: int | None, subtotais: dict[str, int]) -> None:
    soma = sum(e["valor"] for e in lidas)
    if soma != total:
        raise ValueError(f"BA {ano}: a soma das emendas ({soma}) não bate com o total do PDF ({total})")
    por_municipio: Counter = Counter()
    for e in lidas:
        por_municipio[e["municipio"]] += e["valor"]
    if subtotais and por_municipio != Counter(subtotais):
        erradas = sorted(m for m in {*por_municipio, *subtotais} if por_municipio[m] != subtotais.get(m, 0))
        raise ValueError(f"BA {ano}: a soma não bate com o subtotal do PDF em {', '.join(erradas[:5])}")


def ler_ano(ano: int, forcar: bool) -> list[dict]:
    destino = ee.PASTA / "BA" / f"{ano}.json"
    if destino.exists() and not forcar:
        return json.loads(destino.read_text(encoding="utf-8"))
    b = ee.baixar(PDFS[ano], ee.PASTA / "BA" / f"{ano}.pdf", forcar)
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        n = len(pdf.pages)
    partes = range(0, n, 40)
    with ProcessPoolExecutor(6) as fila:
        paginas = [p for parte in fila.map(palavras, [b] * len(partes), partes, [min(i + 40, n) for i in partes]) for p in parte]
    lidas, total, subtotais = emendas(paginas)
    conferir(ano, lidas, total, subtotais)
    ee.guardar_json(lidas, destino)
    return lidas


def ler(forcar: bool, ibge_de) -> list[ee.Linha]:
    saida = []
    cidade: dict[str, int | None] = {}
    for ano in PDFS:
        for e in ler_ano(ano, forcar):
            nome = e["municipio"]
            if nome not in cidade:
                cidade[nome] = cidade_da_coluna(nome, "BA", ibge_de)
            saida.append(ee.Linha("BA", ano, e["deputado"], False, cidade[nome], None, AREAS.get(e["orgao"], "Não informado"), False,
                                  float(e["valor"]), None, e["numero"]))
    return saida
