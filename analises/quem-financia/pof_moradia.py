"""Em que faixa de renda de família mora quem tem cada renda (POF 2024-2025, microdados).

    python3 -I analises/quem-financia/pof_moradia.py Dados_20261127.zip

O zip são os microdados da POF 2024-2025 (144 MB), em
https://ftp.ibge.gov.br/Orcamentos_Familiares/Pesquisa_de_Orcamentos_Familiares_2024_2025/Microdados/

A Receita conta pessoas; a POF, famílias. Para levar o imposto de renda e o lucro de empresa de cada
faixa da Receita às faixas de família, olha cada pessoa com renda na POF: a renda dela (trabalho e
outros rendimentos, por mês) e a da família (RENDA_TOTAL, que já soma todos e a variação
patrimonial). Para cada faixa da Receita, em salários mínimos, diz que parte da renda dessas pessoas
está em famílias de cada uma das 7 faixas. Acima de 30 salários mínimos a POF tem poucas pessoas;
como a família ganha pelo menos o que a pessoa ganha e a faixa de cima começa em 25, tudo vai para
ela. Grava em pof-2024-2025.json, na chave "moradia".
"""
import collections
import io
import json
import pathlib
import sys
import zipfile

ZIP = sys.argv[1]
AQUI = pathlib.Path(__file__).resolve().parent
JSON = AQUI / "pof-2024-2025.json"
SM = 1518  # salário mínimo de 2025: as faixas da POF são 2, 3, 6, 10, 15 e 25 dele
LIMITES = [0, 2, 3, 6, 10, 15, 25]
CERTO_NO_TOPO = 30  # salários mínimos

pof = json.load(open(JSON))
receita = json.load(open(AQUI.parent / "imposto-topo" / "resultados.json"))["faixas"]


def linhas(z, nome):
    arq = next(n for n in z.namelist() if n.endswith(nome))
    return io.TextIOWrapper(z.open(arq), encoding="latin1")


def num(l, ini, tam):
    x = l[ini - 1:ini - 1 + tam].strip()
    return float(x) if x else None


z = zipfile.ZipFile(ZIP)
familia = {}  # unidade de consumo -> (peso, renda total por mês)
for l in linhas(z, "MORADOR.txt"):
    familia[(l[7:16], l[16:18], l[18])] = (num(l, 43, 14), num(l, 57, 10))

pessoa = collections.defaultdict(float)
for nome, valor, meses, fator in (("RENDIMENTO_TRABALHO.txt", 93, 79, 134), ("OUTROS_RENDIMENTOS.txt", 70, 56, 91)):
    for l in linhas(z, nome):
        v = num(l, valor, 10)
        if v is None or v >= 9999999:
            continue
        pessoa[(l[7:16], l[16:18], l[18], l[19:21])] += v * (num(l, fator, 2) or 1) * (num(l, meses, 2) or 1) / 12

faixa = lambda reais: max(i for i, x in enumerate(LIMITES) if reais > x * SM or i == 0)
contagem = [0.0] * 7
for peso, r in familia.values():
    contagem[faixa(r)] += peso
assert all(abs(a - b) < 1 for a, b in zip(contagem, pof["familias"])), "as famílias não batem com a tabela 1.1.1"

moradia = []
for f in receita:
    de, ate = f["de_sm"], f["ate_sm"]
    if de >= CERTO_NO_TOPO:
        moradia.append({"de_sm": de, "ate_sm": ate, "pessoas_na_pof": None, "partes": [0, 0, 0, 0, 0, 0, 1]})
        continue
    soma, n = [0.0] * 7, 0
    for k, v in pessoa.items():
        if k[:3] in familia and de * SM < v <= (ate or 1e18) * SM:
            peso, r = familia[k[:3]]
            soma[faixa(r)] += peso * v
            n += 1
    t = sum(soma)
    moradia.append({"de_sm": de, "ate_sm": ate, "pessoas_na_pof": n, "partes": [round(x / t, 4) for x in soma]})

pof["moradia"] = moradia
json.dump(pof, open(JSON, "w"), ensure_ascii=False, indent=1)
for m in moradia:
    print(m["de_sm"], m["ate_sm"], m["pessoas_na_pof"], [round(100 * x, 1) for x in m["partes"]])
