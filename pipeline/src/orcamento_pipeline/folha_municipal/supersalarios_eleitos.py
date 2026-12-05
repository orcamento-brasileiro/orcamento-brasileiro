"""Prefeitos, vices e vereadores acima do limite da Constituição, e outros valores estranhos (só lê a folha publicada).

    uv run --project pipeline python -m orcamento_pipeline.folha_municipal.supersalarios_eleitos \
        --dados <pasta com politicos.csv> [--bruto <data/raw do checkout principal>] [--saida pipeline/referencia/folha-municipal]

Grava `supersalarios-eleitos.csv` (um caso por linha) e `supersalarios-eleitos-resumo.json` (contagens) na pasta de
saída. O relatório (`supersalarios-eleitos.md`) é escrito à mão a partir desses dois e da conferência nos portais.

O que a lei diz (texto conferido no Planalto em 05/12/2026):
- CF art. 37, XI: ninguém, nem quem tem mandato eletivo, ganha mais que o subsídio de ministro do STF; no município,
  o limite é o subsídio do prefeito. Lei 14.520/2023: R$ 41.650,92 (abr/2023), R$ 44.008,52 (fev/2024) e
  R$ 46.366,19 (fev/2025), sem nova lei até dez/2026.
- CF art. 29, VI: o vereador ganha no máximo 20% a 75% do subsídio do deputado estadual, conforme a população.
- CF art. 27, §2º: o deputado estadual ganha no máximo 75% do deputado federal (DL 172/2022, os mesmos valores do STF
  desde abr/2023). Aqui se usa esse máximo em todos os estados (R$ 34.774,64 desde fev/2025): onde a Assembleia paga
  menos, o limite real do vereador é menor e há mais casos do que os apontados.
- CF art. 29, VII: o total pago aos vereadores no ano não passa de 5% da receita do município (DCA do Siconfi).
- CF art. 37, §11: verba indenizatória prevista em lei não conta para o teto. A folha publicada não separa essas
  verbas, nem o 13º e as férias em todos os portais; por isso a conta usa o valor típico do mês (a mediana) e trata
  os picos isolados à parte.

Como a folha é lida:
- Só o mandato atual: competências de jan/2025 a nov/2026 (dez/2026 está em curso).
- Só o mandato do próprio órgão: vereador da Câmara, prefeito e vice da Prefeitura. A Betha põe os vereadores também
  na folha da Prefeitura (qualidade.md, caso 1); essas linhas ficam fora para não contar ninguém duas vezes.
- Folha principal do mês: as linhas da pessoa no mês, sem as marcadas como 13º, férias, complementar, rescisão (a
  Fiorilli e outros gravam essas folhas como linhas a mais); linhas idênticas repetidas contam uma vez. Os meses
  isolados acima do limite usam todas as folhas do mês.
- Valor típico = mediana dos meses da folha principal com valor positivo (pelo menos 3 meses). Um mês com 13º,
  férias ou atrasado não muda a mediana.
- O bruto não é o subsídio: muitos portais somam auxílios, diárias e verba indenizatória e lançam o abate-teto como
  desconto (ver supersalarios-eleitos.md). O valor típico é um limite superior do subsídio.

Nenhum dado pessoal além do nome e do cargo, que já estão no politicos.csv publicado.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from ..cidades import RAIZ
from .qualidade import brl, carregar_populacao, fmt_int, mes_seguinte, norm, num, pct_vereador

BRUTO = RAIZ / "data" / "raw"
SAIDA = RAIZ / "pipeline" / "referencia" / "folha-municipal"
DCA = "siconfi/dca-ic/{ano}.json.gz"
# Estimativas do IBGE (SIDRA, tabela 6579, variável 9324), anos 2021, 2024 e 2025:
# https://apisidra.ibge.gov.br/values/t/6579/n6/all/v/9324/p/2021,2024,2025
ESTIMATIVAS = "ibge/estimativas-populacao-6579.json"
ANOS_ESTIMATIVA = ("2024", "2025")

INICIO, FIM = "2025-01", "2026-11"   # mandato 2025–2028, só meses fechados
MIN_MESES = 3
FOLGA = 1.01                         # 1% de folga para arredondamento
FAIXAS = [10_000, 50_000, 100_000, 300_000, 500_000]   # CF art. 29, VI, alíneas a–f

# Subsídio de ministro do STF (Lei 14.520/2023, art. 1º) = deputado federal (DL 172/2022), a partir de cada mês.
STF = [("2023-01", 39293.32), ("2023-04", 41650.92), ("2024-02", 44008.52), ("2025-02", 46366.19)]

# Defeitos de coleta já conhecidos (qualidade.md): o caso continua na lista, com o aviso, e não entra no ranking.
AVISO_EMPRESA = {
    "interlegis": "robô Interlegis lê errado número de PDF com espaço no meio",
    "nucleogov": "Núcleo Gov: bruto é a soma dos proventos da Megasoft no mês; conferir o que entra",
}
AVISO_ORGAO = {
    ("5103403", "camara"): "Cuiabá: jan/2026 com R$ 85 mil é do próprio portal (folha MENSAL sem detalhe)",
    ("3513405", "prefeitura"): "Descalvado: líquido zerado desde abr/2026 no portal",
}
# Tipos do qualidade.csv que tornam o valor do órgão (ou da pessoa) suspeito de erro de coleta ou do portal.
QUALIDADE_ORGAO = {"mes_de_outra_cidade", "mesmos_nomes_em_outra_cidade", "vereadores_nao_batem_tse",
                   "cargo_no_orgao_errado", "so_mandato_anterior"}
QUALIDADE_PESSOA = {"fora_de_escala", "nome_com_lixo"}

# Conferência à mão no portal (05/12/2026), pelo mesmo endpoint do robô ou pelo detalhe do contracheque, sem captcha
# nem login. Veredito: "erro do robô" | "erro da análise" | "verba de outra natureza" | "portal igual: acima do
# limite" | "não deu para conferir". Por pessoa (ibge, órgão, nome publicado) ou pelo órgão inteiro (ibge, órgão),
# quando os colegas foram conferidos e têm o mesmo padrão.
CONFERIDOS: dict[tuple[str, ...], tuple[str, str]] = {
    ("1400100", "camara", "GENILSON COSTA E SILVA"): (
        "portal igual: acima do limite",
        "Folha Mensal de nov/2026 e jun/2026: proventos 47.229,56 = 26.364,78 dos colegas + 20.864,78; presidente da "
        "Câmara (notícias); o portal não publica as verbas"),
    ("1400100", "camara"): (
        "portal igual: acima do limite",
        "23 vereadores com 26.364,78 na Folha Mensal (20.864,78 + 5.500); sem verbas publicadas. Com mais de 500 mil "
        "hab. o limite seria 26.080,98"),
    ("5003256", "camara"): (
        "verba de outra natureza",
        "Folha Mensal = 10.432,39 (no limite); o resto é uma 'Folha Complementar c/ Encargos' com líquido zero, "
        "natureza não publicada. Fora da conta depois da conferência"),
    ("5103502", "camara"): (
        "verba de outra natureza",
        "detalhe: SUBSIDIO 10.432,39 (no limite) + 'Proventos' 2.500; R$ 9.300 do bruto sem verba listada no detalhe"),
    ("5100607", "camara"): (
        "verba de outra natureza",
        "SUBSIDIO 10.808,61 (3,6% acima do limite) + VERBA INDENIZATÓRIA 8.100 em out/2026; nov/2026 só o subsídio"),
    ("5101704", "camara", "ALEX COSTA AGUIAR"): (
        "verba de outra natureza",
        "SUBSIDIO 10.432,39 (no limite) + VERBA INDENIZATORIA 6.259,43 todo mês"),
    ("5107776", "prefeitura", "THIAGO CASTELLAN RIBEIRO"): (
        "portal igual: acima do limite",
        "duas matrículas: agente político 32.949,23 (subsídio 22.723,86 + verba indenizatória 10.225,37) e cargo "
        "efetivo 'afastamento p/ mandato' 20.791,17; só a soma passa do teto (CF art. 38, II: optar por uma)"),
    ("1200500", "camara"): (
        "verba de outra natureza",
        "SALARIO BASE 10.432,39 (no limite) + auxílio-alimentação 2.500 + auxílio-saúde 2.500 desde 2026, nos 13"),
    ("4211108", "camara"): (
        "verba de outra natureza",
        "diárias pagas e descontadas como adiantamento no mesmo mês; subsídio 6.227,79 (presidente 7.250,96, R$ 296 "
        "acima do limite)"),
    ("3138807", "prefeitura", "DÊIBER COSTA SILVA"): (
        "verba de outra natureza",
        "vice médico efetivo: 19.241,54 + quinquênio 1.924,15, menos ABATE TETO 3.275,79 (lançado como desconto) = "
        "17.889,90, o subsídio do prefeito"),
    ("4113502", "prefeitura", "ANTONIO FRANCISCO GIL"): (
        "verba de outra natureza",
        "vice médico efetivo: vencimento 20.927,68 + quinquênio 4.185,54, menos REDUTOR 3.691,34 = 21.421,88, o "
        "subsídio do prefeito"),
    ("4113734", "prefeitura"): (
        "não deu para conferir",
        "o prefeito aparece só com auxílio-alimentação de 220; o portal omite a verba principal (salário-base 19.300 "
        "e IRRF de 3.980); os 220 não são o salário"),
    ("4208203", "prefeitura", "Robison Jose Coelho"): (
        "portal igual: acima do limite",
        "subsídio publicado 52.560,47, mas o portal desconta 'Desc.Teto Remun.Art.37-CF' 6.194,28 e paga 46.366,19, "
        "o teto; dez/2025 é o 13º"),
    ("3141504", "camara", "(sem nome no portal, matrícula 66)"): (
        "erro da análise",
        "a matrícula 66 ganha 4.500/mês; a primeira versão desta conta juntava todos os 'sem nome' numa pessoa"),
    ("1100049", "prefeitura", "TONY PABLO DE CASTRO CHAVES"): (
        "portal igual: acima do limite",
        "qualidade.md, caso 11: folha MENSAL de 90.937,21 em fev/2026 e 82.699,10 em mar/2026, sem detalhe; assume "
        "como prefeito em abr/2026"),
    ("2804805", "camara"): (
        "portal igual: acima do limite",
        "salário 17.387,32 (no limite) e proventos 22.603,52 = 1,3× para os 21 vereadores, sem verba nomeada (o "
        "detalhe não lista verbas); abr/2026 30.138,03 = ×4/3, provável 1/3 de férias"),
    ("3203403", "camara"): (
        "verba de outra natureza",
        "Salário Base 7.800 + 'Outras Remunerações' 8.996,34 = VENCIMENTO 7.800 repetido + vale-alimentação "
        "1.196,34; IR e INSS calculados sobre um vencimento só: o portal parece contar o vencimento duas vezes"),
    ("2601201", "camara", "LUCIANO RODRIGUES PACHECO"): (
        "portal igual: acima do limite",
        "Subsídio 13.909 (no limite) + Verba de Representação 13.909 (presidente, segundo o site da Câmara; verba "
        "remuneratória, não indenizatória) + auxílio-alimentação 1.400 desde 2026"),
    ("2601201", "camara"): (
        "verba de outra natureza",
        "colegas: Subsídio 13.909 (no limite) + auxílio-alimentação 1.400 desde 2026 = 15.309"),
    ("2606002", "camara", "SENIVALDO RODRIGUES ALBINO"): (
        "portal igual: acima do limite",
        "só o total: VENC_BASE 0 + OUTRAS_VANT 35.774,64 (= 2× 17.387,32 + 1.000, provável presidente com "
        "representação); o detalhe pede login"),
    ("2606002", "camara"): (
        "portal igual: acima do limite",
        "só o total: OUTRAS_VANT 18.387,32 (= 17.387,32 + 1.000) para os 16 vereadores; o detalhe pede login"),
    ("5103403", "camara"): (
        "portal igual: acima do limite",
        "qualidade.md, caso 9: normal 38.339,04 (1,47× o limite); jan/2026 85.284,80 na folha MENSAL, sem detalhe"),
    ("5105903", "camara"): (
        "portal igual: acima do limite",
        "qualidade.md, caso 12: salarioBruto 19.688–20.488, salarioBase 10.430 (no limite); a API não diz o que é o resto"),
}


TIPOS_DE_VALOR = {"acima_limite_todo_mes", "muito_acima_do_porte", "vereador_acima_do_prefeito",
                  "vice_acima_do_prefeito"}   # onde o veredito do órgão inteiro vale para cada pessoa
CONFERIDOS_PESSOA = {}   # preenchido em analisar(), com a chave do nome normalizada


# ---------------------------------------------------------------- limites da lei

def subsidio_stf(comp: str) -> float:
    """Subsídio de ministro do STF no mês (CF art. 37, XI; Lei 14.520/2023)."""
    return [v for desde, v in STF if desde <= comp][-1] if comp >= STF[0][0] else STF[0][1]


def subsidio_dep_estadual_max(comp: str) -> float:
    """Máximo do deputado estadual: 75% do deputado federal (CF art. 27, §2º)."""
    return round(0.75 * subsidio_stf(comp), 2)


def limite_vereador(pop: int, comp: str) -> float:
    """CF art. 29, VI: % do subsídio do deputado estadual pela população."""
    return round(pct_vereador(pop) * subsidio_dep_estadual_max(comp), 2)


def limite(mandato: str, pop: int | None, comp: str) -> float | None:
    if mandato == "vereador":
        return limite_vereador(pop, comp) if pop else None
    return subsidio_stf(comp)


def base_legal(mandato: str, pop: int | None) -> str:
    if mandato == "vereador":
        return f"CF art. 29, VI: {pct_vereador(pop):.0%} do deputado estadual ({fmt_int(pop)} hab.)"
    return "CF art. 37, XI: subsídio de ministro do STF"


def faixa(pop: int) -> int:
    """Índice da alínea do art. 29, VI (0 = a, até 10 mil; 5 = f, mais de 500 mil)."""
    return sum(pop > f for f in FAIXAS)


def perto_da_fronteira(pop: int, margem: float = 0.05) -> bool:
    """População a menos de 5% de mudar de faixa: a Câmara pode ter usado outra estimativa que não o Censo 2022."""
    return any(abs(pop - f) <= f * margem for f in FAIXAS)


# ---------------------------------------------------------------- valores por pessoa

def totais_mensais(linhas: list[dict]) -> dict[str, float]:
    """Soma por mês das linhas de uma pessoa; linha idêntica repetida (mesmo bruto, líquido e situação) conta uma vez."""
    vistos = set()
    tot: dict[str, float] = defaultdict(float)
    for r in linhas:
        b = num(r["bruto"])
        if b is None or b != b:
            continue
        chave = (r["competencia"], r["bruto"], r["liquido"], r.get("situacao", ""), r.get("cargo", ""))
        if chave in vistos:
            continue
        vistos.add(chave)
        tot[r["competencia"]] += b
    return dict(tot)


# Situação que marca uma folha a mais no mês (13º, férias, complementar, rescisão, adiantamento).
OUTRA_FOLHA = re.compile(r"13|d[ée]cimo|f[ée]rias|complementar|rescis|adiantamento|outra folha|fora:", re.I)


def principal_mensal(linhas: list[dict]) -> dict[str, float]:
    """Só a folha principal do mês: tira as linhas marcadas como 13º, férias, complementar etc. quando o mês também
    tem uma linha sem essa marca. Mês só com folhas a mais fica de fora (ex.: Costa Rica/MS, mar/2026, só
    "Folha Complementar"). Nos portais que não marcam a folha, é igual a `totais_mensais`."""
    por_mes: dict[str, list[dict]] = defaultdict(list)
    for r in linhas:
        por_mes[r["competencia"]].append(r)
    out = {}
    for comp, rs in por_mes.items():
        normais = [r for r in rs if not OUTRA_FOLHA.search(r.get("situacao", ""))]
        if normais:
            out.update(totais_mensais(normais))
    return out


def chave_nome(nome: str) -> str:
    """Nome normalizado; quem vem sem nome (ex.: "(sem nome no portal, matrícula 66)") fica com a matrícula, para
    não juntar todos os sem nome da Câmara numa pessoa só."""
    n = norm(nome)
    digitos = re.findall(r"\d+", nome or "")
    return f"{n} {' '.join(d.lstrip('0') for d in digitos)}".strip() if n and digitos and "SEM NOME" in n else n


def tipico(totais: dict[str, float]) -> float | None:
    vals = [v for v in totais.values() if v > 0]
    return statistics.median(vals) if len(vals) >= MIN_MESES else None


def motivo_pico(valor: float, normal: float | None, comp: str) -> str:
    """Explicação provável de um mês isolado acima do limite (o portal não diz)."""
    if not normal:
        return "sem valor típico"
    x = valor / normal
    mes = comp[5:]
    if 1.6 <= x <= 2.6 and mes in ("12", "01", "11", "06", "07"):
        return "provável 13º no mês"
    if 1.2 <= x < 1.6:
        return "provável férias com 1/3 ou diferença"
    if x >= 2.6:
        return "acerto, retroativo, rescisão ou verba somada"
    return "pequena diferença ou verba indenizatória"


def eh_presidente(cargo: str) -> bool:
    c = norm(cargo)
    return "PRESID" in c and "VICE" not in c


def carregar_populacao_lei(bruto: Path) -> tuple[dict[str, int], dict[str, int]]:
    """(população usada, Censo 2022). A usada é a maior entre o Censo 2022 e as estimativas de 2024 e 2025: o
    subsídio de 2025–2028 foi fixado em 2024, e a Câmara pode ter usado qualquer uma; a maior dá o limite mais alto
    (a favor da Câmara)."""
    censo = carregar_populacao(bruto)
    usada = dict(censo)
    arq = bruto / ESTIMATIVAS
    if arq.exists():
        for x in json.loads(arq.read_text())[1:]:
            if x["D3N"] in ANOS_ESTIMATIVA and x["V"].isdigit():
                usada[x["D1C"]] = max(usada.get(x["D1C"], 0), int(x["V"]))
    return usada, censo


# ---------------------------------------------------------------- receita (art. 29, VII)

def carregar_receita(bruto: Path, ano: int) -> dict[str, dict[str, float]]:
    """ibge -> {"bruta": receitas brutas realizadas, "liquida": bruta menos deduções}, exceto intra-orçamentárias."""
    arq = bruto / DCA.format(ano=ano)
    if not arq.exists():
        return {}
    d = json.load(gzip.open(arq))
    out = {}
    for ibge, contas in d.items():
        bruta = ded = 0.0
        for x in contas:
            if x["cod_conta"] != "siconfi-cor_ReceitasExcetoIntraOrcamentarias":
                continue
            if x["coluna"] == "Receitas Brutas Realizadas":
                bruta += x["valor"] or 0
            elif x["coluna"].startswith("Deduções") or x["coluna"].startswith("Outras Deduções"):
                ded += abs(x["valor"] or 0)
        if bruta > 0:
            out[ibge] = {"bruta": bruta, "liquida": bruta - ded}
    return out


# ---------------------------------------------------------------- análise

def carregar_qualidade(arq: Path) -> tuple[dict, dict]:
    por_orgao: dict[tuple, set] = defaultdict(set)
    por_pessoa: dict[tuple, set] = defaultdict(set)
    if not arq.exists():
        return por_orgao, por_pessoa
    with arq.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["gravidade"] != "alta":
                continue
            if r["tipo"] in QUALIDADE_ORGAO:
                por_orgao[(r["ibge"], r["orgao"])].add(r["tipo"])
            if r["tipo"] in QUALIDADE_PESSOA:
                por_pessoa[(r["ibge"], r["orgao"], norm(r["nome"]))].add(r["tipo"])
    return por_orgao, por_pessoa


def analisar(dados: Path, bruto: Path = BRUTO, qualidade: Path = SAIDA / "qualidade.csv") -> tuple[list[dict], dict]:
    CONFERIDOS_PESSOA.clear()
    CONFERIDOS_PESSOA.update({(k[0], k[1], chave_nome(k[2])): v for k, v in CONFERIDOS.items() if len(k) == 3})
    pop, censo = carregar_populacao_lei(bruto)
    receita = carregar_receita(bruto, 2025)
    q_orgao, q_pessoa = carregar_qualidade(qualidade)
    with (dados / "politicos.csv").open(encoding="utf-8") as f:
        todas = list(csv.DictReader(f))

    fora = Counter()
    pessoas: dict[tuple, list[dict]] = defaultdict(list)
    for r in todas:
        if not (INICIO <= r["competencia"] <= FIM):
            fora["fora_do_mandato_atual"] += 1
            continue
        if not r["ibge"]:
            fora["sem_ibge"] += 1
            continue
        esperado = "camara" if r["mandato"] == "vereador" else "prefeitura"
        if r["orgao"] != esperado:
            fora["mandato_no_outro_orgao"] += 1
            continue
        pessoas[(r["ibge"], r["orgao"], chave_nome(r["nome"]), r["mandato"])].append(r)

    # uma ficha por pessoa
    fichas = []
    for (ibge, org, nome_n, mand), rs in pessoas.items():
        if not nome_n:
            fora["sem_nome"] += len(rs)
            continue
        tot = totais_mensais(rs)
        princ = principal_mensal(rs)
        p = pop.get(ibge)
        r0 = rs[-1]
        avisos = []
        if r0["empresa"] in AVISO_EMPRESA:
            avisos.append(AVISO_EMPRESA[r0["empresa"]])
        if (ibge, org) in AVISO_ORGAO:
            avisos.append(AVISO_ORGAO[(ibge, org)])
        avisos += [f"qualidade: {t}" for t in sorted(q_orgao.get((ibge, org), ()))]
        avisos += [f"qualidade: {t}" for t in sorted(q_pessoa.get((ibge, org, nome_n), ()))]
        fichas.append({
            "ibge": ibge, "uf": r0["uf"], "municipio": r0["municipio"], "orgao": org, "empresa": r0["empresa"],
            "mandato": mand, "nome": max((r["nome"] for r in rs), key=len), "nome_n": nome_n,
            "cargo": Counter(r["cargo"] for r in rs).most_common(1)[0][0],
            "presidente": any(eh_presidente(r["cargo"]) for r in rs),
            "pop": p, "totais": tot, "principal": princ, "tipico": tipico(princ), "fonte": r0["fonte"], "avisos": avisos,
        })

    casos: list[dict] = []

    def caso(fi: dict, tipo: str, gravidade: str, **kw) -> None:
        conf = ("", "")
        if tipo in TIPOS_DE_VALOR and fi["nome_n"]:
            conf = CONFERIDOS_PESSOA.get((fi["ibge"], fi["orgao"], fi["nome_n"])) or \
                CONFERIDOS.get((fi["ibge"], fi["orgao"]), ("", ""))
        c = {"tipo": tipo, "gravidade": gravidade, "ibge": fi["ibge"], "uf": fi["uf"], "municipio": fi["municipio"],
             "orgao": fi["orgao"], "empresa": fi["empresa"], "mandato": fi["mandato"], "nome": fi["nome"],
             "cargo": fi["cargo"], "populacao": fi["pop"] or "", "limite": "", "base_legal": "",
             "valor_tipico": round(fi["tipico"], 2) if fi["tipico"] else "", "razao": "", "meses": len(fi["totais"]),
             "meses_acima": "", "pior_mes": "", "pior_valor": "", "comparado_com": "", "detalhe": "", "padrao": "",
             "aviso": "; ".join(fi["avisos"]), "conferido": conf[0], "nota_conferencia": conf[1],
             "fonte": fi["fonte"]}
        c.update(kw)
        casos.append(c)

    # 1. acima do limite da Constituição: todo mês (valor típico da folha principal) ou em meses isolados (com
    # todas as folhas do mês: 13º, férias, complementar)
    for fi in fichas:
        if fi["mandato"] == "vereador" and not fi["pop"]:
            continue
        lim_mes = lambda m: limite(fi["mandato"], fi["pop"], m)  # noqa: E731
        razoes_p = {m: v / lim_mes(m) for m, v in fi["principal"].items() if v > 0}
        razoes_t = {m: v / lim_mes(m) for m, v in fi["totais"].items() if v > 0}
        meses = sorted(razoes_t)
        if not meses:
            continue
        lim = lim_mes(meses[-1])
        base = base_legal(fi["mandato"], fi["pop"])
        if fi["mandato"] == "vereador" and perto_da_fronteira(fi["pop"]):
            base += "; perto da fronteira da faixa"
        med_razao = statistics.median(razoes_p.values()) if razoes_p else 0
        if fi["tipico"] and med_razao > FOLGA and len(razoes_p) >= MIN_MESES:
            acima = sorted(m for m, x in razoes_p.items() if x > FOLGA)
            pior = max(acima, key=lambda m: razoes_p[m])
            extra = sum(1 for m in meses if fi["totais"][m] > fi["principal"].get(m, 0) + 0.01)
            caso(fi, "acima_limite_todo_mes", "alta" if not fi["avisos"] else "media", razao=round(med_razao, 3),
                 limite=lim, base_legal=base, meses_acima=len(acima), pior_mes=pior,
                 pior_valor=round(fi["principal"][pior], 2),
                 detalhe=f"valor típico {brl(fi['tipico'])} contra limite {brl(lim)} ({med_razao:.2f}×) em "
                         f"{len(acima)} de {len(razoes_p)} meses"
                         + (f"; {extra} mês(es) com folha a mais fora da conta" if extra else "")
                         + ("; presidente da Câmara" if fi["presidente"] else ""))
            continue
        acima = [m for m in meses if razoes_t[m] > FOLGA]
        if not acima:
            continue
        pior = max(acima, key=lambda m: razoes_t[m])
        caso(fi, "acima_limite_mes_isolado", "baixa", razao=round(razoes_t[pior], 3), limite=lim, base_legal=base,
             meses_acima=len(acima), pior_mes=pior, pior_valor=round(fi["totais"][pior], 2),
             detalhe=f"{len(acima)} mês(es) acima ({', '.join(acima[:6])}); pior {pior} "
                     f"{brl(fi['totais'][pior])}, normal {brl(fi['tipico'])}: "
                     f"{motivo_pico(fi['totais'][pior], fi['tipico'], pior)}")

    # padrão na Câmara: todos acima (subsídio fixado acima do limite), só o presidente/mesa, ou um caso isolado
    tipicos_camara: dict[str, list[float]] = defaultdict(list)
    for fi in fichas:
        if fi["mandato"] == "vereador" and fi["tipico"]:
            tipicos_camara[fi["ibge"]].append(fi["tipico"])
    acima_camara = Counter(c["ibge"] for c in casos if c["tipo"] == "acima_limite_todo_mes" and c["mandato"] == "vereador")
    for c in casos:
        if c["tipo"] != "acima_limite_todo_mes" or c["mandato"] != "vereador":
            continue
        todos = tipicos_camara[c["ibge"]]
        n = acima_camara[c["ibge"]]
        colegas = statistics.median(todos)
        if n >= max(3, len(todos) / 2):
            c["padrao"] = "câmara inteira"
        elif "presidente" in c["detalhe"] or (n <= 2 and c["valor_tipico"] >= 1.3 * colegas):
            c["padrao"] = "presidente ou mesa"
        else:
            c["padrao"] = "parte da câmara"
        c["detalhe"] += f"; {n} de {len(todos)} vereadores acima, mediana da Câmara {brl(colegas)}"

    # 2. vice ou vereador acima do prefeito (no município, o teto é o subsídio do prefeito: CF art. 37, XI)
    prefeitos: dict[str, dict] = {}
    for fi in fichas:
        if fi["mandato"] == "prefeito" and fi["tipico"]:
            atual = prefeitos.get(fi["ibge"])
            if not atual or len(fi["principal"]) > len(atual["principal"]):
                prefeitos[fi["ibge"]] = fi
    for fi in fichas:
        pf = prefeitos.get(fi["ibge"])
        if fi["mandato"] == "prefeito" or not pf or not fi["tipico"]:
            continue
        comuns = sorted(set(fi["principal"]) & set(pf["principal"]))
        if len(comuns) < MIN_MESES:
            continue
        a = statistics.median(fi["principal"][m] for m in comuns)
        b = statistics.median(pf["principal"][m] for m in comuns)
        if b <= 0 or a <= b * FOLGA:
            continue
        tipo = "vice_acima_do_prefeito" if fi["mandato"] == "vice-prefeito" else "vereador_acima_do_prefeito"
        caso(fi, tipo, "media", limite=round(b, 2), razao=round(a / b, 3),
             base_legal="CF art. 37, XI: no município, o limite é o subsídio do prefeito",
             comparado_com=f"prefeito {pf['nome']} ({pf['empresa']})",
             detalhe=f"mediana {brl(a)} contra {brl(b)} do prefeito nos {len(comuns)} meses em comum"
                     + ("; presidente da Câmara" if fi["presidente"] else ""))

    # 3. saltos de um mês para o seguinte (fora da virada do ano, quando entra o 13º)
    for fi in fichas:
        if not fi["tipico"]:
            continue
        ms = sorted(m for m, v in fi["principal"].items() if v > 0)
        saltos = []
        for a, b in zip(ms, ms[1:]):
            if b != mes_seguinte(a) or a[5:] == "12" or b[5:] == "12":
                continue
            x = fi["principal"][b] / fi["principal"][a]
            if x >= 2.5 and fi["principal"][b] >= 5000:
                saltos.append((a, b, x))
        if saltos:
            a, b, x = max(saltos, key=lambda t: t[2])
            caso(fi, "salto_mes_a_mes", "baixa", razao=round(x, 2), pior_mes=b, pior_valor=round(fi["principal"][b], 2),
                 detalhe=f"{len(saltos)} salto(s) ≥2,5×; maior {a} {brl(fi['totais'][a])} → {b} "
                         f"{brl(fi['totais'][b])}: "
                         + ("mês anterior parcial (posse, licença, desconto ou valor irrisório do portal)"
                            if fi["principal"][a] < 0.4 * fi["tipico"] else motivo_pico(fi["principal"][b], fi["tipico"], b)))

    # 4. o mesmo nome pago no mesmo mês em dois órgãos (na mesma cidade ou em outra)
    por_nome: dict[str, list[dict]] = defaultdict(list)
    for fi in fichas:
        if len(fi["nome_n"].split()) >= 3:
            por_nome[fi["nome_n"]].append(fi)
    for nome_n, fs in por_nome.items():
        if len({(f["ibge"], f["orgao"]) for f in fs}) < 2:
            continue
        for i, f1 in enumerate(fs):
            for f2 in fs[i + 1:]:
                if (f1["ibge"], f1["orgao"]) == (f2["ibge"], f2["orgao"]):
                    continue
                comuns = sorted(m for m in set(f1["totais"]) & set(f2["totais"])
                                if f1["totais"][m] > 0 and f2["totais"][m] > 0)
                if len(comuns) < 2:
                    continue
                mesma = f1["ibge"] == f2["ibge"]
                caso(f1, "mesmo_nome_dois_orgaos", "media" if mesma else "baixa", meses_acima=len(comuns),
                     comparado_com=f"{f2['municipio']}/{f2['uf']} {f2['orgao']} ({f2['mandato']}, {f2['empresa']})",
                     detalhe=f"{len(comuns)} meses pagos nos dois ({comuns[0]} a {comuns[-1]}); "
                             + ("mesma cidade: acúmulo ou folha juntada" if mesma else
                                "outra cidade: homônimo ou folha de outra cidade"))

    # 5. muito acima dos órgãos de mesmo porte no mesmo estado (mesmo mandato e mesma faixa do art. 29, VI)
    grupos: dict[tuple, list[float]] = defaultdict(list)
    for fi in fichas:
        if fi["tipico"] and fi["pop"] and not fi["avisos"]:
            grupos[(fi["uf"], fi["mandato"], faixa(fi["pop"]))].append(fi["tipico"])
    for fi in fichas:
        if not fi["tipico"] or not fi["pop"]:
            continue
        g = grupos.get((fi["uf"], fi["mandato"], faixa(fi["pop"])), [])
        if len(g) < 10:
            continue
        med = statistics.median(g)
        if fi["tipico"] >= 2 * med and fi["tipico"] - med >= 3000:
            caso(fi, "muito_acima_do_porte", "media", limite=round(med, 2), razao=round(fi["tipico"] / med, 2),
                 comparado_com=f"mediana de {len(g)} {fi['mandato']}s de {fi['uf']} na mesma faixa de população",
                 detalhe=f"valor típico {brl(fi['tipico'])}, {fi['tipico'] / med:.1f}× a mediana {brl(med)}"
                         + ("; presidente da Câmara" if fi["presidente"] else ""))

    # 6. total pago aos vereadores em 12 meses contra 5% da receita do município (CF art. 29, VII). A folha tem
    # poucos meses de 2025; a conta usa os 12 últimos meses fechados (dez/2025 a nov/2026) contra a receita de 2025
    # (a última DCA), só nas Câmaras com os 12 meses.
    janela = [m for m in sorted({m for f in fichas for m in f["totais"]}) if m <= FIM][-12:]
    art29 = []
    dca_incompleta: list[str] = []
    por_camara: dict[str, list[dict]] = defaultdict(list)
    for fi in fichas:
        if fi["mandato"] == "vereador":
            por_camara[fi["ibge"]].append(fi)
    for ibge, fs in por_camara.items():
        meses = {m for f in fs for m, v in f["totais"].items() if m in janela and v > 0}
        if len(meses) < 12 or ibge not in receita:
            continue
        if receita[ibge]["bruta"] < 1500 * (censo.get(ibge) or 0):
            dca_incompleta.append(ibge)   # menos de R$ 1.500 por habitante no ano: DCA entregue pela metade
            continue
        total = sum(v for f in fs for m, v in f["totais"].items() if m in janela and v > 0)
        rec = receita[ibge]
        x = total / rec["bruta"]
        art29.append((x, ibge))
        if total > 0.05 * rec["bruta"]:
            f0 = fs[0]
            caso({**f0, "nome": "", "nome_n": "", "cargo": "", "tipico": None, "totais": {}},
                 "gasto_vereadores_acima_5pct", "media", limite=round(0.05 * rec["bruta"], 2), razao=round(x / 0.05, 3),
                 base_legal="CF art. 29, VII: 5% da receita do município",
                 detalhe=f"vereadores de {janela[0]} a {janela[-1]}: {brl(total)} = {x:.1%} da receita bruta de 2025 "
                         f"({brl(rec['bruta'])}); {total / rec['liquida']:.1%} da receita sem as deduções")

    # população: onde a faixa do Censo 2022 e a usada (maior estimativa) dão porcentagens diferentes
    for c in casos:
        if c["mandato"] == "vereador" and c["ibge"] in censo and censo[c["ibge"]] != pop.get(c["ibge"]):
            if pct_vereador(censo[c["ibge"]]) != pct_vereador(pop[c["ibge"]]):
                c["base_legal"] += (f"; pelo Censo 2022 ({fmt_int(censo[c['ibge']])} hab.) seria "
                                    f"{pct_vereador(censo[c['ibge']]):.0%}")

    resumo = {
        "linhas": len(todas), "fora": dict(fora), "pessoas": len(fichas),
        "com_valor_tipico": sum(1 for f in fichas if f["tipico"]),
        "por_mandato": dict(Counter(f["mandato"] for f in fichas)),
        "orgaos": len({(f["ibge"], f["orgao"]) for f in fichas}),
        "casos": dict(Counter(c["tipo"] for c in casos)),
        "padrao_vereadores_acima": {g: dict(Counter(c["padrao"] for c in casos if c["tipo"] == "acima_limite_todo_mes"
                                                   and c["mandato"] == "vereador" and c["gravidade"] == g))
                                    for g in ("alta", "media")},
        "camaras_acima": {g: len({c["ibge"] for c in casos if c["tipo"] == "acima_limite_todo_mes"
                                  and c["mandato"] == "vereador" and c["gravidade"] == g}) for g in ("alta", "media")},
        "casos_por_gravidade": {t: dict(Counter(c["gravidade"] for c in casos if c["tipo"] == t))
                                for t in sorted({c["tipo"] for c in casos})},
        "art29_vii": {"janela": [janela[0], janela[-1]] if janela else None, "camaras_com_12_meses": len(art29),
                      "maior_parcela": round(max(art29)[0], 4) if art29 else None,
                      "maior_ibge": max(art29)[1] if art29 else None,
                      "mediana_parcela": round(statistics.median(x for x, _ in art29), 4) if art29 else None,
                      "acima_de_3pct": sum(1 for x, _ in art29 if x > 0.03),
                      "dca_incompleta": dca_incompleta},
    }
    return casos, resumo


ORDEM = {"alta": 0, "media": 1, "baixa": 2}
COLUNAS = ["tipo", "gravidade", "ibge", "uf", "municipio", "orgao", "empresa", "mandato", "nome", "cargo",
           "populacao", "limite", "base_legal", "valor_tipico", "razao", "meses", "meses_acima", "pior_mes",
           "pior_valor", "comparado_com", "padrao", "detalhe", "aviso", "conferido", "nota_conferencia", "fonte"]


def gravar(casos: list[dict], resumo: dict, saida: Path) -> None:
    casos.sort(key=lambda c: (c["tipo"], ORDEM[c["gravidade"]], -(c["razao"] or 0) if c["razao"] != "" else 0,
                              c["uf"], c["municipio"], c["nome"]))
    with (saida / "supersalarios-eleitos.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(casos)
    (saida / "supersalarios-eleitos-resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--bruto", type=Path, default=BRUTO)
    ap.add_argument("--saida", type=Path, default=SAIDA)
    a = ap.parse_args()
    casos, resumo = analisar(a.dados, a.bruto, a.saida / "qualidade.csv")
    gravar(casos, resumo, a.saida)
    print(json.dumps(resumo, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
