"""Transferências voluntárias da União a cada prefeitura num ano, no sentido em que a LRF manda
suspendê-las (art. 23, § 3º, I; LC 178, art. 15, § 1º).

    uv run --no-project --with duckdb python -I voluntarias.py RAIZ PASTA_DOS_ZIPS ANO saida.json

O que entra: repasses do tipo "Legais, Voluntárias e Específicas" do Portal da Transparência
(arquivos {ANO}{MM}_Transferencias.zip) com favorecido "Administração Pública Municipal". O que sai,
porque a lei não deixa suspender:
- saúde, educação e assistência social (LRF, art. 25, § 3º) e as cotas do salário-educação
  (função "Encargos especiais"), que são repasse obrigatório;
- defesa civil e calamidade (Lei 12.340/2010: repasse obrigatório), pelo plano orçamentário
  (CP…, MP…) ou pela subfunção "Defesa civil";
- obras do PAC, quando o plano orçamentário diz "PAC" (Lei 11.578/2007: transferência obrigatória,
  que não depende de adimplência, Decreto 11.855/2023, art. 1º, § 1º), e as ações que no ano pagam
  90% ou mais como RP 3 (PAC) ou RP 1 fora das emendas (mapa do SIOP em data/raw/siop/rp-{ANO}.json).
  Ação mista (parte PAC, parte discricionária) fica dentro e pede conferência caso a caso;
- emendas individuais, de bancada e "Pix" (Constituição, art. 166, § 16: "independerá da
  adimplência"), pagas à prefeitura no ano, fora de saúde, educação e assistência
  (data/publico/emendas-pagamentos.parquet). A conta é por diferença, então pode errar para
  os dois lados quando o Portal e a base de emendas registram o mesmo pagamento em meses
  diferentes.
Saída: {ibge: [candidatas, emendas que não podem ser suspensas, sobra]} em reais.
"""
import csv
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import duckdb

RAIZ, PASTA, ANO, SAIDA = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
siafi = {}
for linha in (RAIZ / "data/raw/tesouro/tabmun.csv").read_text(encoding="latin-1").splitlines():
    p = linha.split(";")
    if len(p) >= 5:
        siafi[p[0].strip().zfill(4)] = p[4].strip()

# A regra vem do Lean (Legislacao/Repasses.lean): para cada origem e área, se a prefeitura acima do
# limite de pessoal pode receber. Gerar com `lake env lean --run tabela_repasses.lean > repasses-pessoal.json`.
PODE = json.loads((Path(__file__).parent / "repasses-pessoal.json").read_text())
AREA = {"Saúde": "saude", "Educação": "educacao", "Assistência social": "assistencia"}


def area(l):
    return AREA.get(l["NOME FUNÇÃO"], "outra")


def origem(l):
    """Classifica a linha do Portal numa origem do modelo em Lean."""
    if l["NOME FUNÇÃO"] == "Encargos especiais":
        return "constitucional"  # cotas do salário-educação e afins: repasse por lei
    if l["CÓDIGO PLANO ORÇAMENTÁRIO"].startswith(("CP", "MP")) or l["NOME SUBFUNÇÃO"] == "Defesa civil":
        return "defesaCivil"  # Lei 12.340/2010, art. 4º
    po = l["NOME PLANO ORÇAMENTÁRIO"]
    if l["AÇÃO"] in OBRIGATORIA or "PAC" in po.split() or "PAC " in po:
        return "pac"  # Lei 11.578/2007, art. 1º; Decreto 11.855/2023, art. 1º, § 1º
    return "voluntaria"

# Resultado primário de cada ação no ano (data/raw/siop/rp-{ANO}.json, de `uv run rp`). Fora das emendas
# (RP 6 a 9), a ação que paga 90% ou mais como RP 3 (PAC) ou RP 1 (obrigatória) sai da conta: PAC é
# transferência obrigatória (Lei 11.578/2007). Ação mista fica dentro.
rp = json.loads((RAIZ / f"data/raw/siop/rp-{ANO}.json").read_text())
por_acao = defaultdict(lambda: defaultdict(float))
for linha in rp["linhas"]:
    x = dict(zip(rp["colunas"], linha))
    if x["rp"] in ("1", "2", "3"):
        por_acao[x["acao"]][x["rp"]] += x["pago"]
OBRIGATORIA = {a for a, v in por_acao.items() if sum(v.values()) > 0 and (v["1"] + v["3"]) / sum(v.values()) >= .9}
cand = defaultdict(float)
for z in sorted(PASTA.glob(f"{ANO}??.zip")):
    with zipfile.ZipFile(z) as zf:
        nome = zf.namelist()[0]
        with zf.open(nome) as fb:
            r = csv.DictReader(io.TextIOWrapper(fb, encoding="latin-1"), delimiter=";")
            for l in r:
                if not l["TIPO FAVORECIDO"].startswith("Administração Pública Municipal"):
                    continue
                if "Volunt" not in l["TIPO TRANSFERÊNCIA"]:
                    continue
                if PODE[f"{origem(l)}/{area(l)}"]:
                    continue  # a regra em Lean diz que quem passou do limite pode receber
                ibge = siafi.get(l["CÓDIGO MUNICÍPIO SIAFI"].strip().zfill(4))
                if ibge:
                    cand[ibge] += float(l["VALOR TRANSFERIDO"].replace(",", "."))

emendas = dict(duckdb.sql(f"""
    select ibge, sum(valor) from '{RAIZ / "data/publico/emendas-pagamentos.parquet"}'
    where ano = {ANO} and grupo = 'Prefeitura' and tipo in ('Individual', 'Pix', 'Bancada')
      and area not in ('Saúde', 'Educação', 'Assistência social')
    group by ibge""").fetchall())
saida = {k: [round(v), round(emendas.get(k, 0)), round(max(0.0, v - emendas.get(k, 0)))] for k, v in cand.items()}
SAIDA.write_text(json.dumps(saida))
print(f"{len(saida)} prefeituras; candidatas R$ {sum(v[0] for v in saida.values()) / 1e9:.2f} bi; "
      f"emendas livres R$ {sum(v[1] for v in saida.values()) / 1e9:.2f} bi; sobra R$ {sum(v[2] for v in saida.values()) / 1e9:.2f} bi")
