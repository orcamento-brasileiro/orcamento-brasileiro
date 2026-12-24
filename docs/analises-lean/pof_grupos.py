"""Gasto, renda e impostos diretos das famílias por grupo, nos microdados da POF 2017-2018 (IBGE).

Segue os programas do próprio IBGE ("Tabela de Despesa Geral.R", "Tabela de Alimentação.R" e
"Tabela de Rendimento.R", do arquivo Memoria_de_Calculo) família por família, em vez de só para o
país. Os 132 tipos de gasto são os mesmos de Analises/Familias.lean (tabelas 6715 e 6972), na
mesma ordem: as categorias dos microdados batem uma a uma com as do SIDRA.

Uso (os microdados ficam fora do git, ~1,2 GB descompactados):

    uv run --no-project --with pandas,xlrd python -I pof_grupos.py PASTA_DADOS PASTA_DOC \
        sidra_6715.json sidra_6972.json Analises/Familias.lean > pof-grupos.json

PASTA_DADOS: os .txt de Dados_20230713.zip. PASTA_DOC: o conteúdo de Documentacao, Tradutores,
Memoria_de_Calculo e Programas_de_Leitura. Os dois .json são as categorias das tabelas 6715 e 6972
do SIDRA (só os nomes e a ordem).
"""

import json
import re
import sys

import pandas as pd

DADOS, DOC, J6715, J6972, FAMILIAS = sys.argv[1:6]
UC = ["UF", "ESTRATO_POF", "TIPO_SITUACAO_REG", "COD_UPA", "NUM_DOM", "NUM_UC"]


# ---- layouts: tirados do programa de leitura do IBGE --------------------------------------------
def layouts():
    s = open(f"{DOC}/R/Leitura dos Microdados - R.R", encoding="latin1").read()
    out = {}
    for bloco in s.split("read.fwf(")[1:]:
        nome = re.match(r'"(\w+)\.txt"', bloco).group(1)
        corpo = bloco.split("saveRDS")[0]
        w = re.search(r"widths\s*=\s*c\((.*?)\)", corpo, re.S).group(1)
        c = re.search(r"col\.names\s*=\s*c\((.*?)\)", corpo, re.S).group(1)
        out[nome] = ([int(x) for x in re.findall(r"\d+", w)], re.findall(r'"(\w+)"', c))
    return out


LAY = layouts()


def ler(nome, cols):
    w, c = LAY[nome]
    pos, p = [], 0
    for x in w:
        pos.append((p, p + x))
        p += x
    idx = [c.index(k) for k in cols]
    df = pd.read_fwf(f"{DADOS}/{nome}.txt", colspecs=[pos[i] for i in idx], names=cols,
                     header=None, dtype=str)
    return df


def num(df, cols):
    for k in cols:
        df[k] = pd.to_numeric(df[k].str.strip(), errors="coerce")
    return df


def chave(df):
    return df[UC].astype(str).agg("|".join, axis=1)


# ---- famílias (UC) e a pessoa de referência ------------------------------------------------------
mor = ler("MORADOR", UC + ["V0306", "V0403", "V0404", "V0405", "PESO_FINAL", "RENDA_TOTAL"])
mor = num(mor, ["V0306", "V0403", "V0404", "V0405", "PESO_FINAL", "RENDA_TOTAL"])
mor["uc"] = chave(mor)
ref = mor[mor.V0306 == 1].drop_duplicates("uc").set_index("uc")
fam = ref[["UF", "TIPO_SITUACAO_REG", "V0403", "V0404", "V0405", "PESO_FINAL", "RENDA_TOTAL"]].copy()
fam["UF"] = fam.UF.astype(int)

# ---- despesa geral -------------------------------------------------------------------------------
trad = pd.read_excel(f"{DOC}/Tradutor_Despesa_Geral.xls")
trad.columns = [c.lower() for c in trad.columns]
niveis = ["nivel_0", "nivel_1", "nivel_2", "nivel_3", "nivel_4", "nivel_5"]


def registros(nome, valor, meses_quadros, extra=()):
    tem = "V9011" in LAY[nome][1]
    base = ["QUADRO", "V9001"] + (["V9011"] if tem else []) + ["FATOR_ANUALIZACAO", valor] + list(extra)
    df = num(ler(nome, UC + base), base)
    if not tem:
        df["V9011"] = 1
    df["uc"] = chave(df)
    usa_meses = df.QUADRO.isin(meses_quadros)
    df["mensal"] = df[valor] * df.FATOR_ANUALIZACAO * df.V9011.where(usa_meses, 1) / 12
    df["codigo"] = (df.V9001 // 100).astype("Int64")
    return df


partes = []
dc = registros("DESPESA_COLETIVA", "V8000_DEFLA", [10, 19], ["V1904_DEFLA"])
dc["V1904_DEFLA"] = dc.V1904_DEFLA * dc.FATOR_ANUALIZACAO * dc.V9011 / 12
partes.append(dc.assign(variavel="V8000_DEFLA")[["uc", "codigo", "variavel", "mensal"]])
partes.append(dc.assign(variavel="V1904_DEFLA", mensal=dc.V1904_DEFLA)[["uc", "codigo", "variavel", "mensal"]])
cc = registros("CADERNETA_COLETIVA", "V8000_DEFLA", [])
partes.append(cc.assign(variavel="V8000_DEFLA")[["uc", "codigo", "variavel", "mensal"]])
di = registros("DESPESA_INDIVIDUAL", "V8000_DEFLA", [44, 47, 48, 49, 50])
partes.append(di.assign(variavel="V8000_DEFLA")[["uc", "codigo", "variavel", "mensal"]])
al = ler("ALUGUEL_ESTIMADO", UC + ["V9001", "V9011", "FATOR_ANUALIZACAO", "V8000_DEFLA"])
al = num(al, ["V9001", "V9011", "FATOR_ANUALIZACAO", "V8000_DEFLA"])
al["uc"] = chave(al)
al["mensal"] = al.V8000_DEFLA * al.V9011 * al.FATOR_ANUALIZACAO / 12
al["codigo"] = (al.V9001 // 100).astype("Int64")
partes.append(al.assign(variavel="V8000_DEFLA")[["uc", "codigo", "variavel", "mensal"]])

rt = ler("RENDIMENTO_TRABALHO", UC + ["V9001", "V9011", "FATOR_ANUALIZACAO", "V5302", "V5303", "V5304",
                                      "V8500_DEFLA", "V531112_DEFLA", "V531122_DEFLA", "V531132_DEFLA"])
rt = num(rt, ["V9001", "V9011", "FATOR_ANUALIZACAO", "V5302", "V5303", "V5304", "V8500_DEFLA",
              "V531112_DEFLA", "V531122_DEFLA", "V531132_DEFLA"])
rt["uc"] = chave(rt)
rt["codigo"] = (rt.V9001 // 100).astype("Int64")
f = rt.V9011 * rt.FATOR_ANUALIZACAO / 12
for v in ["V531112_DEFLA", "V531122_DEFLA", "V531132_DEFLA"]:
    partes.append(rt.assign(variavel=v, mensal=rt[v] * f)[["uc", "codigo", "variavel", "mensal"]])
orr = ler("OUTROS_RENDIMENTOS", UC + ["QUADRO", "V9001", "V9011", "FATOR_ANUALIZACAO", "V8500_DEFLA", "V8501_DEFLA"])
orr = num(orr, ["QUADRO", "V9001", "V9011", "FATOR_ANUALIZACAO", "V8500_DEFLA", "V8501_DEFLA"])
orr["uc"] = chave(orr)
orr["codigo"] = (orr.V9001 // 100).astype("Int64")
fo = orr.FATOR_ANUALIZACAO * orr.V9011.where(orr.QUADRO == 54, 1) / 12
partes.append(orr.assign(variavel="V8501_DEFLA", mensal=orr.V8501_DEFLA * fo)[["uc", "codigo", "variavel", "mensal"]])

desp = pd.concat(partes, ignore_index=True)
desp = desp[desp.mensal.notna() & (desp.mensal != 0)]
desp = desp.merge(trad[["codigo", "variavel"] + niveis], on=["codigo", "variavel"], how="inner")

# ---- alimentação em detalhe ----------------------------------------------------------------------
tali = pd.read_excel(f"{DOC}/Tradutor_Alimentacao.xls")
tali.columns = [c.lower() for c in tali.columns]
ca = cc[(cc.codigo < 86001) | (cc.codigo > 89999)][["uc", "codigo", "mensal"]]
dsel = di[(di.QUADRO == 24) | di.codigo.isin([41001, 48018, 49075, 49089])].copy()
dsel["mensal"] = dsel.V8000_DEFLA * dsel.FATOR_ANUALIZACAO * dsel.V9011.where(~dsel.QUADRO.isin([24, 41]), 1) / 12
ali = pd.concat([ca, dsel[["uc", "codigo", "mensal"]]], ignore_index=True)
ali = ali[ali.mensal.notna() & (ali.mensal != 0)]
ali = ali.merge(tali[["codigo", "nivel_0", "nivel_1", "nivel_2", "nivel_3"]], on="codigo", how="inner")

# ---- os 132 tipos de gasto de Familias.lean ------------------------------------------------------
def cats(f):
    d = json.load(open(f))
    out = []
    for r in d[0]["resultados"]:
        cl = {c["id"]: list(c["categoria"].items())[0] for c in r["classificacoes"]}
        n = cl["12190"][1]
        if n not in out:
            out.append(n)
    return out


sid_g, sid_a = cats(J6715), cats(J6972)
ind_g = pd.read_excel(f"{DOC}/Indice_Despesa.xls")
ind_a = pd.read_excel(f"{DOC}/Indice_Alimentacao.xls")
assert len(sid_g) == len(ind_g) and len(sid_a) == len(ind_a)
nomes = re.findall(r'⟨"([^"]+)"', open(FAMILIAS, encoding="utf-8").read())

colunas = {}
for n in nomes:
    if n not in sid_g:
        nv = int(ind_a.iloc[sid_a.index(n)]["nivel"])
        sub = ali[(ali[["nivel_0", "nivel_1", "nivel_2", "nivel_3"]] == nv).any(axis=1)]
    else:
        nv = int(ind_g.iloc[sid_g.index(n)]["NIVEL"])
        sub = desp[(desp[niveis] == nv).any(axis=1)]
    colunas[n] = sub.groupby("uc").mensal.sum()

gasto = pd.DataFrame(colunas).reindex(fam.index).fillna(0)
for nome, nv in [("diretos", 1201), ("contribuicoes", 1202), ("consumoIBGE", 11)]:
    fam[nome] = desp[(desp[niveis] == nv).any(axis=1)].groupby("uc").mensal.sum().reindex(fam.index).fillna(0)

# ---- de onde vem a renda: a maior fonte da família -----------------------------------------------
trend = pd.read_excel(f"{DOC}/Tradutor_Rendimento.xls")
trend = trend[pd.to_numeric(trend.Codigo, errors="coerce").notna()]
trend["codigo"] = trend.Codigo.astype(int)
rt["valor"] = rt.V8500_DEFLA * f
rt["fonte"] = rt.codigo.map(dict(zip(trend.codigo, trend.Nivel_3)))
# empregado: separa carteira, servidor e doméstico (V5302 e V5304)
emp = rt.fonte == 111
rt.loc[emp & (rt.V5303 == 1), "fonte"] = 1111   # servidor estatutário
rt.loc[emp & (rt.V5302 == 1), "fonte"] = 1112   # doméstico
rt.loc[emp & (rt.fonte == 111) & (rt.V5304 == 1), "fonte"] = 1113  # carteira assinada
rt.loc[emp & (rt.fonte == 111), "fonte"] = 1114  # sem carteira
orr["valor"] = orr.V8500_DEFLA * fo
mp = dict(zip(trend.codigo, trend.Nivel_3.fillna(trend.Nivel_2)))
orr["fonte"] = orr.codigo.map(mp)
fontes = pd.concat([rt[["uc", "fonte", "valor"]], orr[["uc", "fonte", "valor"]]])
fontes = fontes[fontes.valor.notna() & fontes.fonte.notna()]
porfonte = fontes.groupby(["uc", "fonte"]).valor.sum().unstack(fill_value=0).reindex(fam.index).fillna(0)
NOMEF = {1113: "carteira", 1111: "servidor", 1112: "doméstico", 1114: "sem carteira",
         112: "empregador", 113: "conta própria", 121: "aposentadoria", 122: "aposentadoria",
         123: "aposentadoria", 124: "programas sociais", 125: "outras transferências",
         126: "outras transferências", 13: "aluguel", 14: "outras rendas"}
porf = porfonte.T.groupby(porfonte.columns.map(lambda c: NOMEF.get(int(c), "outras rendas"))).sum().T
fam["fonte"] = porf.idxmax(axis=1).where(porf.max(axis=1) > 0, "sem renda")

# ---- grupos --------------------------------------------------------------------------------------
REG = {1: "Norte", 2: "Nordeste", 3: "Sudeste", 4: "Sul", 5: "Centro-Oeste"}
COR = {1: "branca", 2: "preta", 3: "amarela", 4: "parda", 5: "indígena"}
fam["regiao"] = (fam.UF // 10).map(REG)
fam["cor"] = fam.V0405.map(COR).fillna("sem declaração")
fam["cor2"] = fam.V0405.map({1: "branca", 2: "preta ou parda", 4: "preta ou parda"}).fillna("outras")
fam["sexo"] = fam.V0404.map({1: "homem", 2: "mulher"})
fam["situacao"] = fam.TIPO_SITUACAO_REG.astype(int).map({1: "cidade", 2: "campo"})
LIM = [1908, 2862, 5724, 9540, 14310, 23850]
fam["faixa"] = pd.cut(fam.RENDA_TOTAL, [-1] + LIM + [1e12], labels=list(range(7))).astype(int)
fam["cor_faixa"] = fam.cor2 + " " + fam.faixa.astype(str)
PRINC = ["carteira", "conta própria", "empregador", "aposentadoria"]
fam["fonte_faixa"] = (fam.fonte + " " + fam.faixa.astype(str)).where(fam.fonte.isin(PRINC))


def resumo(col):
    out = []
    for g, d in fam.groupby(col):
        w = d.PESO_FINAL
        W = w.sum()
        gm = gasto.loc[d.index].mul(w, axis=0).sum() / W
        out.append({
            "grupo": str(g), "amostra": int(len(d)), "familias": round(float(W)),
            "renda": round(float((d.RENDA_TOTAL * w).sum() / W), 2),
            "diretos": round(float((d.diretos * w).sum() / W), 2),
            "contribuicoes": round(float((d.contribuicoes * w).sum() / W), 2),
            "consumoIBGE": round(float((d.consumoIBGE * w).sum() / W), 2),
            "gastos": [round(float(gm[n]), 2) for n in nomes],
        })
    return out


res = {"nomes": nomes}
for col in ["faixa", "cor", "cor2", "sexo", "regiao", "situacao", "fonte", "cor_faixa", "fonte_faixa"]:
    res[col] = resumo(col)
fam["todos"] = "Brasil"
res["todos"] = resumo("todos")
json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
