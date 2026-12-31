"""O IBDM, Índice Brasileiro de Desenvolvimento Municipal (página /onde-se-vive-melhor), do Orçamento Brasileiro.

    uv run indice-cidades                # junta a saída do protótipo na cópia de referência e copia para o site
    uv run indice-cidades --sem-baixar   # só copia para o site a cópia guardada em pipeline/referencia

Seis dimensões com o mesmo peso (vida longa, segurança, saúde, educação, renda, moradia e infraestrutura), cada
uma a média de notas de 0 a 1 entre um piso e uma meta fixos; o índice é a média geométrica delas. Janelas de três
anos, de 2015–2017 em diante. Método, escolhas e validação: docs/indice-desenvolvimento/metodologia.md.

O cálculo ainda mora no protótipo (docs/indice-desenvolvimento/prototipo/calculo.py). Ele lê arquivos baixados à
mão (óbitos, nascimentos, internações, CadÚnico, RAIS, Censos, Saeb, Anatel, Munic, Ancine) e leva horas, então roda à mão
(docs/rodar-a-mao.md). Este programa junta as três saídas dele (resultado.csv, serie.csv e pisos_metas.json) num
arquivo só, pipeline/referencia/indice-cidades.json, e a publicação automática só copia esse arquivo para o site:

- site/public/data/indice-cidades/cidades.json: uma linha por cidade (índice, posição com a faixa de 90%, as seis
  dimensões e o índice de cada janela), lida no build e pela tabela da página;
- site/public/data/indice-cidades/uf/{UF}.json: os indicadores de cada cidade e as dimensões de cada janela, que a
  página busca quando alguém abre uma cidade, e quais dos cinco equipamentos culturais a cidade tem e quais estão a
  até 30 km no último ano (cultura.csv do protótipo), para o cartão da página da cidade;
- no mesmo arquivo, o desmatamento e a área queimada da cidade (ambiente.csv do protótipo, MapBiomas), que são
  contexto: aparecem num cartão da página da cidade, mas não entram no índice.

Só números por cidade: nenhum dado de pessoa entra aqui. O nome do índice só aparece aqui na fonte e no site
(site/src/lib/nome-indice.ts): endereços e arquivos não levam o nome.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import cidades as c

RAIZ = c.RAIZ
PROTOTIPO = RAIZ / "docs" / "indice-desenvolvimento" / "prototipo" / "saida"
REFERENCIA = RAIZ / "pipeline" / "referencia" / "indice-cidades.json"
SAIDA = RAIZ / "site" / "public" / "data" / "indice-cidades"
FONTE = ("Orçamento Brasileiro, IBDM (Índice Brasileiro de Desenvolvimento Municipal), a partir de: Ministério da Saúde (óbitos do SIM, nascimentos do SINASC, "
         "internações do SIH, vacinas do SI-PNI e da RNDS); IBGE (Censos 2010 e 2022, estimativas de população, "
         "projeções da população, revisão de 2024); Inep (Saeb, Censo Escolar, taxas de rendimento e distorção); "
         "Ministério do Desenvolvimento Social (CadÚnico); Ministério do Trabalho (RAIS); Anatel (banda larga e 4G); "
         "IBGE, Munic (equipamentos culturais); Ancine (salas de cinema); e, como contexto fora do índice, MapBiomas "
         "(desmatamento e área queimada, Coleção 11)")

DIMENSOES = [("vida_longa", "Vida longa"), ("seguranca", "Segurança"), ("saude", "Saúde"), ("educacao", "Educação"),
             ("renda", "Renda"), ("infraestrutura", "Moradia e infraestrutura")]

# (coluna em resultado.csv, chave em pisos_metas.json, multiplica o piso e a meta por, unidade, casas, dimensão, nome)
INDICADORES = [
    ("e0", "e0", 1, "anos", 1, "vida_longa", "Esperança de vida ao nascer"),
    ("dcnt_100mil", "dcnt", 1, "por 100 mil", 0, "vida_longa", "Mortes por doenças crônicas, de 30 a 69 anos"),
    ("homicidio_100mil", "homicidio", 1, "por 100 mil", 1, "seguranca", "Homicídios"),
    ("transito_100mil", "transito", 1, "por 100 mil", 1, "seguranca", "Mortes no trânsito"),
    ("mort_infantil_mil", "mort_infantil", 1, "por mil nascidos", 1, "saude", "Mortalidade infantil"),
    ("prenatal_inadequado_pct", "prenatal_inadequado", 100, "%", 0, "saude", "Nascidos sem 7 consultas de pré-natal"),
    ("maes_ate_19_pct", "maes_ate_19", 100, "%", 0, "saude", "Nascidos de mães de 10 a 19 anos"),
    ("icsap_pct", "icsap", 100, "%", 0, "saude", "Internações que um posto de saúde poderia ter evitado"),
    ("vacinas_pct", "vacinas", 1, "%", 0, "saude", "Bebês vacinados (penta, pólio, pneumo e tríplice viral)"),
    ("suicidio_100mil", "suicidio", 1, "por 100 mil", 1, "saude", "Suicídios"),
    ("creche_pct", "creche", 100, "%", 0, "educacao", "Crianças de 0 a 3 anos na creche"),
    ("nota_saeb_ai", "nota_ai", 1, "nota", 2, "educacao", "Saeb, anos iniciais, rede pública"),
    ("nota_saeb_af", "nota_af", 1, "nota", 2, "educacao", "Saeb, anos finais, rede pública"),
    ("distorcao_fun", "tdi_fun", 1, "%", 0, "educacao", "Atraso de 2 anos ou mais, fundamental"),
    ("distorcao_med", "tdi_med", 1, "%", 0, "educacao", "Atraso de 2 anos ou mais, médio"),
    ("abandono_fun", "aband_fun", 1, "%", 1, "educacao", "Abandono, fundamental"),
    ("abandono_med", "aband_med", 1, "%", 1, "educacao", "Abandono, médio"),
    ("superior_pct", "superior", 100, "%", 0, "educacao", "Adultos com superior completo"),
    ("pobreza_pct", "pobreza", 100, "%", 0, "renda", "No CadÚnico com até ½ salário mínimo por pessoa"),
    ("emprego_formal_pct", "emprego_formal", 100, "por 100 adultos", 0, "renda", "Empregos com carteira"),
    ("massa_salarial_hab", "massa_salarial", 1, "R$ por mês", 0, "renda", "Salários com carteira por habitante"),
    ("agua_pct", "agua", 100, "%", 0, "infraestrutura", "Água encanada dentro de casa"),
    ("esgoto_pct", "esgoto", 100, "%", 0, "infraestrutura", "Rede de esgoto ou fossa séptica"),
    ("lixo_pct", "lixo", 100, "%", 0, "infraestrutura", "Lixo coletado"),
    ("pavimento_pct", "pavimento", 100, "%", 0, "infraestrutura", "Rua pavimentada"),
    ("calcada_pct", "calcada", 100, "%", 0, "infraestrutura", "Rua com calçada"),
    ("bueiro_pct", "bueiro", 100, "%", 0, "infraestrutura", "Rua com bueiro"),
    ("iluminacao_pct", "iluminacao", 100, "%", 0, "infraestrutura", "Rua com iluminação"),
    ("arvore_pct", "arvore", 100, "%", 0, "infraestrutura", "Rua com árvore na quadra"),
    ("banda_larga_pct", "banda_larga", 100, "por 100 casas", 0, "infraestrutura", "Acessos de banda larga fixa"),
    ("sinal_4g_pct", "sinal_4g", 100, "%", 0, "infraestrutura", "Moradores com sinal 4G"),
    ("parto_longe_pct", "parto_longe", 100, "%", 0, "infraestrutura", "Bebês nascidos a 50 km ou mais de casa"),
    ("parede_pct", "parede", 100, "%", 0, "infraestrutura", "Casas de alvenaria ou madeira de obra"),
    ("aperto_pct", "aperto", 100, "%", 0, "infraestrutura", "Casas com mais de 3 moradores por dormitório"),
    ("trajeto_longo_pct", "trajeto_longo", 100, "%", 0, "infraestrutura", "Trabalhadores a mais de 1 hora do trabalho"),
    ("cultura_alcance", "cultura", 1, "de 5", 1, "infraestrutura",
     "Biblioteca, museu, teatro, centro cultural e cinema a até 30 km"),
]
# As colunas de cidades.json, na ordem de cada linha.
CAMPOS = ["ibge", "nome", "uf", "habitantes", "indice", "posicao", "posicao_melhor", "posicao_pior",
          *[d for d, _ in DIMENSOES], "regiao", "serie"]


def _num(v: str, casas: int) -> float | None:
    if v in ("", None):
        return None
    x = float(v)
    return None if math.isnan(x) else round(x, casas)


def montar(pasta: Path) -> dict:
    """A cópia de referência a partir da saída do protótipo (resultado.csv, serie.csv e pisos_metas.json)."""
    resultado = list(csv.DictReader((pasta / "resultado.csv").open(encoding="utf-8")))
    serie = list(csv.DictReader((pasta / "serie.csv").open(encoding="utf-8")))
    pisos = json.loads((pasta / "pisos_metas.json").read_text(encoding="utf-8"))
    janelas = sorted({l["janela"] for l in serie})
    cultura = _cultura(pasta / "cultura.csv", int(janelas[-1][-4:]))
    ambiente = _ambiente(pasta / "ambiente.csv", int(janelas[-1][-4:]))
    por_janela: dict[str, dict[str, dict]] = {}
    for l in serie:
        por_janela.setdefault(l["ibge"], {})[l["janela"]] = l
    indicadores = [{"id": col, "nome": nome, "dimensao": dim, "unidade": un, "casas": casas,
                    "piso": round(pisos[chave][0] * escala, 4), "meta": round(pisos[chave][1] * escala, 4)}
                   for col, chave, escala, un, casas, dim, nome in INDICADORES]
    cidades = []
    for l in resultado:
        s = por_janela.get(l["ibge"], {})
        cidades.append({
            "ibge": int(l["ibge"]), "nome": l["nome"], "uf": l["uf"], "habitantes": int(float(l["habitantes"])),
            "indice": _num(l["indice"], 3), "posicao": int(l["posicao"]),
            "faixa": [int(l["posicao_melhor"]), int(l["posicao_pior"])],
            "dimensoes": [_num(l[d], 3) for d, _ in DIMENSOES],
            "regiao": l["vida_longa_da"] != "cidade", "aviso": l["aviso"] or None, "arranjo": l["arranjo"] or None,
            "e0_faixa": [_num(l["e0_min"], 1), _num(l["e0_max"], 1)],
            "indicadores": [_num(l[col], casas) for col, _, _, _, casas, _, _ in INDICADORES],
            "serie": [_num(s[j]["indice"], 3) if j in s else None for j in janelas],
            "serie_dimensoes": [[_num(s[j][d], 3) for d, _ in DIMENSOES] if j in s else None for j in janelas],
            "cultura": cultura.get(l["ibge"]),
            "ambiente": ambiente.get(l["ibge"]),
        })
    cidades.sort(key=lambda x: x["posicao"])
    return {"fonte": FONTE, "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "metodologia": "docs/indice-desenvolvimento/metodologia.md", "janela": janelas[-1], "janelas": janelas,
            "dimensoes": [{"id": d, "nome": n} for d, n in DIMENSOES], "indicadores": indicadores, "cidades": cidades}


def _cultura(arq: Path, ano: int) -> dict[str, list[list[int | None]]]:
    """{ibge: [[os cinco tipos na cidade], [os cinco a até 30 km]]} no ano, 1 sim, 0 não, None sem resposta; na
    ordem biblioteca, museu, teatro, centro cultural, cinema. Vazio sem o arquivo."""
    if not arq.exists():
        return {}
    tipos = ["biblioteca", "museu", "teatro", "centro_cultural", "cinema"]
    val = lambda v: None if v == "" else int(v)
    return {l["ibge"]: [[val(l[t]) for t in tipos], [val(l[f"perto_{t}"]) for t in tipos]]
            for l in csv.DictReader(arq.open(encoding="utf-8")) if int(l["ano"]) == ano}


def _ambiente(arq: Path, fim: int) -> dict[str, list[float]]:
    """{ibge: [área em km², desmatamento por ano nos três anos até `fim` e nos três antes deles, área queimada por ano
    nos mesmos dois períodos]}, os quatro em hectares, do ambiente.csv do protótipo (MapBiomas). O desmatamento é só o
    da vegetação primária, a que estava de pé desde 1985, como no Prodes do Inpe: a secundária, cortada de novo depois
    de crescer, é mais da metade do total no Sul e no Sudeste, muitas vezes rodízio de pasto ou roça. Vazio sem o
    arquivo; fica de fora a cidade sem área."""
    if not arq.exists():
        return {}
    agora, antes = range(fim - 2, fim + 1), range(fim - 5, fim - 2)
    soma: dict[str, list[float]] = {}
    for l in csv.DictReader(arq.open(encoding="utf-8")):
        x = soma.setdefault(l["ibge"], [0.0] * 5)
        ano = int(l["ano"])
        if l["area_km2"]:
            x[0] = round(float(l["area_km2"]), 1)
        for k, campo in ((1, "desmate_prim_ha"), (3, "queimada_ha")):
            if ano in agora:
                x[k] += float(l[campo]) / 3
            elif ano in antes:
                x[k + 1] += float(l[campo]) / 3
    return {c: [x[0], *(round(v) for v in x[1:])] for c, x in soma.items() if x[0]}


def conferir(doc: dict) -> list[str]:
    """O que não fecha no arquivo: posições repetidas, notas fora de 0 a 1, faixa que não contém a posição."""
    erros = []
    cid = doc["cidades"]
    n = len(cid)
    if n < 5500:
        erros.append(f"só {n} cidades")
    if sorted(x["posicao"] for x in cid) != list(range(1, n + 1)):
        erros.append("as posições não vão de 1 ao número de cidades sem repetir")
    if len({x["ibge"] for x in cid}) != n:
        erros.append("código do IBGE repetido")
    nj, ni, nd = len(doc["janelas"]), len(doc["indicadores"]), len(doc["dimensoes"])
    for x in cid:
        rot = f'{x["nome"]}/{x["uf"]}'
        notas = [x["indice"], *x["dimensoes"]]
        if any(v is None or not 0 <= v <= 1 for v in notas):
            erros.append(f"{rot}: nota vazia ou fora de 0 a 1")
        if not x["faixa"][0] <= x["posicao"] <= x["faixa"][1]:
            erros.append(f"{rot}: a faixa {x['faixa']} não contém a posição {x['posicao']}")
        if len(x["serie"]) != nj or len(x["serie_dimensoes"]) != nj or len(x["indicadores"]) != ni:
            erros.append(f"{rot}: série ou indicadores com tamanho errado")
        if x["serie"][-1] != x["indice"]:
            erros.append(f"{rot}: o índice da última janela não é o do ranking")
        if any(len(d) != nd for d in x["serie_dimensoes"] if d):
            erros.append(f"{rot}: dimensões da série com tamanho errado")
    for i in doc["indicadores"]:
        if i["piso"] == i["meta"]:
            erros.append(f"{i['id']}: piso igual à meta")
    return erros[:20]


def para_o_site(doc: dict, destino: Path = SAIDA) -> None:
    """Grava cidades.json (o ranking) e uf/{UF}.json (os indicadores e a série de dimensões de cada cidade)."""
    destino.mkdir(parents=True, exist_ok=True)
    pasta_uf = destino / "uf"
    if pasta_uf.exists():
        shutil.rmtree(pasta_uf)
    pasta_uf.mkdir()
    linhas = [[x["ibge"], x["nome"], x["uf"], x["habitantes"], x["indice"], x["posicao"], *x["faixa"], *x["dimensoes"],
               int(x["regiao"]), x["serie"]] for x in doc["cidades"]]
    resumo = {k: doc[k] for k in ("fonte", "gerado_em", "metodologia", "janela", "janelas", "dimensoes", "indicadores")}
    _gravar(destino / "cidades.json", {**resumo, "campos": CAMPOS, "cidades": linhas})
    por_uf: dict[str, dict] = {}
    for x in doc["cidades"]:
        por_uf.setdefault(x["uf"], {})[str(x["ibge"])] = {
            "indicadores": x["indicadores"], "serie_dimensoes": x["serie_dimensoes"], "e0_faixa": x["e0_faixa"],
            "aviso": x["aviso"], "arranjo": x["arranjo"], "cultura": x.get("cultura"), "ambiente": x.get("ambiente")}
    for uf, cid in por_uf.items():
        _gravar(pasta_uf / f"{uf}.json", {"janelas": doc["janelas"], "cidades": cid})


def _gravar(caminho: Path, doc: dict) -> None:
    caminho.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def resumo(doc: dict) -> str:
    cid = doc["cidades"]
    primeira, ultima = cid[0], cid[-1]
    return (f"IBDM {doc['janela']}: {len(cid)} cidades; 1ª {primeira['nome']}/{primeira['uf']} "
            f"({primeira['indice']:.3f}), última {ultima['nome']}/{ultima['uf']} ({ultima['indice']:.3f})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a cópia de referência para o site")
    p.add_argument("--de", type=Path, default=PROTOTIPO, help="pasta com a saída do protótipo")
    a = p.parse_args()
    if a.sem_baixar:
        doc = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    else:
        doc = montar(a.de)
    erros = conferir(doc)
    if erros:
        raise SystemExit("indice-cidades não fecha:\n  " + "\n  ".join(erros))
    if not a.sem_baixar:
        REFERENCIA.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"referência: {REFERENCIA.relative_to(RAIZ)}")
    para_o_site(doc)
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(RAIZ)}/cidades.json e uf/*.json")


if __name__ == "__main__":
    main()
