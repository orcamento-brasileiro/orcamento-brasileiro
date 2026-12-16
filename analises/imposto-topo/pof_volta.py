"""O que volta para cada faixa de renda de família (POF 2024-2025, microdados).

    uv run --script analises/imposto-topo/pof_volta.py Dados_20261127.zip

O zip são os microdados da POF 2024-2025 (144 MB), em
https://ftp.ibge.gov.br/Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_2024_2025/Microdados/
Os códigos vêm dos tradutores do IBGE (Tradutores_das_Tabelas.zip, na mesma pasta).

Para cada uma das 7 faixas de renda da família, soma (em R$ por ano, com o peso de cada família):

- o que as pessoas dizem receber de cada benefício (registro OUTROS_RENDIMENTOS e RENDIMENTO_TRABALHO);
- quantas pessoas dizem ter recebido do governo sem pagar (forma de aquisição 7, "doado ou fornecido
  pelo governo", registros DESPESA_INDIVIDUAL e DESPESA_COLETIVA) a escola pública de cada nível, e
  quantas usaram atendimento de saúde dado pelo governo. Conta pessoas, não o valor: o valor desses
  serviços na POF é o que a família acha que custariam, e cresce com a renda (no SUS, a faixa de 15 a
  25 salários mínimos daria quase o dobro, por pessoa, da média), o que não é o custo para o governo.
- quantas pessoas moram em cada faixa.

Só a divisão entre as faixas é usada: os totais de 2025 vêm das contas dos governos. Grava em
pof-2024-2025.json, na chave "volta".
"""
# /// script
# requires-python = ">=3.11"
# ///
import collections
import io
import json
import pathlib
import sys
import zipfile

ZIP = sys.argv[1]
AQUI = pathlib.Path(__file__).resolve().parent
JSON = AQUI / "pof-2024-2025.json"
SM = 1518
LIMITES = [0, 2, 3, 6, 10, 15, 25]

# Benefícios em dinheiro: os 6 primeiros dígitos do código do rendimento (V9001).
BENEFICIOS = {
    "inss": ["506001", "506002", "508001", "508002",  # aposentadoria e pensão do INSS, e o 13º
             "506009", "506010", "506011", "508010"],  # auxílio-doença, salário-maternidade, acidente
    "servidores": ["506003", "506004", "508003", "508004"],  # aposentadoria e pensão da previdência pública
    "bpc": ["505002"],
    "bolsa_familia": ["505001", "508008"],
    "trabalho": ["506006", "506008", "504015", "504021"],  # seguro-desemprego, seguro-defeso, abono
}
# Serviços dados pelo governo: os 6 primeiros dígitos do código da despesa (V9001).
ESCOLA = {
    "infantil": ["430001", "430002"],  # creche e pré-escola
    "fundamental": ["430003", "430004", "430048"],  # regular, jovens e adultos, a distância
    "medio": ["430005", "430006", "430049"],
    "superior": ["430008", "430009", "430050", "430012", "430013", "430014"],  # graduação e pós
}
PLANO = {"423001", "423002", "423005"}  # plano de saúde dado pelo governo a quem trabalha nele: fica fora

z = zipfile.ZipFile(ZIP)


def linhas(nome):
    arq = next(n for n in z.namelist() if n.endswith(nome))
    return io.TextIOWrapper(z.open(arq), encoding="latin1")


def num(l, ini, tam):
    x = l[ini - 1:ini - 1 + tam].strip()
    return float(x) if x else None


def faixa(reais):
    return max(i for i, x in enumerate(LIMITES) if reais > x * SM or i == 0)


familia, pessoas = {}, collections.Counter()
for l in linhas("MORADOR.txt"):
    k = (l[7:16], l[16:18], l[18])
    familia[k] = (num(l, 43, 14), num(l, 57, 10))
    pessoas[k] += 1

soma = collections.defaultdict(lambda: [0.0] * 7)
vistos = collections.defaultdict(set)
do_codigo = {c: item for item, cs in {**BENEFICIOS, **ESCOLA}.items() for c in cs}

# Benefícios: valor deflacionado × fator × meses = o ano (como no IBGE).
for nome, cod, valor, meses, fator in (("RENDIMENTO_TRABALHO.txt", 27, 93, 79, 134),
                                       ("OUTROS_RENDIMENTOS.txt", 26, 70, 56, 91)):
    for l in linhas(nome):
        item = do_codigo.get(l[cod - 1:cod + 5])
        v = num(l, valor, 10)
        if item not in BENEFICIOS or v is None or v >= 9999999:
            continue
        peso, renda = familia[(l[7:16], l[16:18], l[18])]
        soma[item][faixa(renda)] += peso * v * (num(l, fator, 2) or 1) * (num(l, meses, 2) or 1)

# Serviços: só a forma de aquisição 7 (dado pelo governo).
# Os códigos de "Assistência à saúde" (grupo 1106 do Tradutor_Despesa_Geral.xls do IBGE), já tirados do
# tradutor para pof_saude_codigos.json.
saude_codigos = set(json.load(open(AQUI / "pof_saude_codigos.json")))
for nome, cod, forma, valor, fator, meses in (("DESPESA_INDIVIDUAL.txt", 26, 34, 62, 73, 48),
                                              ("DESPESA_COLETIVA.txt", 24, 32, 70, 91, 46)):
    for l in linhas(nome):
        if l[forma - 1:forma + 1].strip() != "7":
            continue
        c = l[cod - 1:cod + 5]
        item = do_codigo.get(c) or ("sus" if c in saude_codigos and c not in PLANO else None)
        if item is None:
            continue
        # Uma pessoa por item: quem tem dois registros do mesmo nível (matrícula e mensalidade, por
        # exemplo) conta uma vez. No registro coletivo, a pessoa é a família inteira.
        k = (l[7:16], l[16:18], l[18])
        quem = l[19:21] if nome == "DESPESA_INDIVIDUAL.txt" else "uc"
        vistos[item].add((k, quem))
for item, quem in vistos.items():
    for k, q in quem:
        peso, renda = familia[k]
        soma[item][faixa(renda)] += peso * (pessoas[k] if q == "uc" else 1)

for k, (peso, renda) in familia.items():
    soma["pessoas"][faixa(renda)] += peso * pessoas[k]

pof = json.load(open(JSON))
contagem = [0.0] * 7
for peso, renda in familia.values():
    contagem[faixa(renda)] += peso
assert all(abs(a - b) < 1 for a, b in zip(contagem, pof["familias"])), "as famílias não batem com a tabela 1.1.1"
ordem = ["pessoas", *BENEFICIOS, "sus", *ESCOLA]
pof["volta"] = {
    "nota": ("por faixa de renda da família; benefícios em R$ milhões por ano, o resto em milhares de pessoas"
             " (sus: quem usou saúde dada pelo governo no período da pesquisa); só a divisão é usada"),
    **{k: [round(x / (1e6 if k in BENEFICIOS else 1e3), 1) for x in soma[k]] for k in ordem},
}
json.dump(pof, open(JSON, "w"), ensure_ascii=False, indent=1)
for k in ordem:
    t = sum(soma[k])
    print(f"{k:14s} {t / (1e9 if k in BENEFICIOS else 1e6):10.1f}", [round(100 * x / t, 1) for x in soma[k]])
