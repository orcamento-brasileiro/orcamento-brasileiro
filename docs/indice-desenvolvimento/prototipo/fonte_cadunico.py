"""CadÚnico: pessoas por faixa de renda familiar per capita, por município, em dezembro de 2015 a 2024.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/fonte_cadunico.py

Grava em docs/indice-desenvolvimento/prototipo/saida/ (fora do git):
- cadunico.csv: ibge (7 dígitos), ano, mes e as contagens abaixo;
- cadunico_faixas.csv: os limites de renda que valem em cada mês de referência.

Só agregados por município; nenhum dado de pessoa. Fontes do MDS (Secretaria de Avaliação, Gestão da Informação
e Cadastro Único, SAGICAD), com cache em data/raw/mds-sagi/ (baixa só o que não existir):

1. VIS DATA 3 (https://visdata.mds.gov.br/vis/data3/), exportação CSV por município de duas tabelas:
   - "Pessoas cadastradas no Cadastro Único - por faixa de renda familiar per capita (até fev/2023)"
     (metadado 10957; colunas n_pess_070_cad, n_pess_070_140_cad, n_pess_311_cad, n_pess_cad − n_pess_311_cad):
     extrema pobreza, pobreza, até ½ salário mínimo, acima de ½ salário mínimo. Usada de 2015 a 2022.
   - "Pessoas cadastradas no Cadastro Único - por faixa de renda familiar per capita (a partir de mar/2023)"
     (metadado 7102). O metadado lista n_pess_070_cad, mas o link público só devolve n_pess_140_cad (até a linha
     de pobreza do Bolsa Família, R$ 218), n_pess_311_cad e acima de ½ salário mínimo. Usada em 2023 e 2024;
     por isso pessoas_extrema_pobreza e pessoas_pobreza ficam vazias nesses anos.
   O link público do VIS é cifrado; o script o pega na busca do próprio VIS pelo título exato da tabela.
2. API do MI Social (Solr do MDS), um mês por chamada, todos os municípios:
   https://aplicacoes.mds.gov.br/sagi/servicos/misocial?q=*:*&fq=anomes_s:AAAAMM&fq=tipo_s:mes_mu&wt=csv&fl=...
   Dá as famílias (cadun_qtde_fam_sit_extrema_pobreza_s, cadun_qtd_familias_cadastradas_i: a extrema pobreza
   por família existe em todos os anos, inclusive 2023 e 2024) e serve de conferência das pessoas
   (cadun_qtd_pessoas_cadastradas_i, ..._pobreza_pbf_i, ..._rfpc_ate_meio_sm_i). Em dezembro de 2018 o campo
   ..._pobreza_pbf_i do MI Social não bate com o VIS (nem com ..._baixa_renda_i + ..._rfpc_ate_meio_sm_i);
   o VIS é coerente nesse mês, por isso as pessoas vêm do VIS.

Colunas de pessoas (as faixas são exclusivas e somam):
    extrema pobreza + pobreza = até a linha de pobreza ("pobreza segundo a faixa do Bolsa Família" do MDS)
    até a linha de pobreza + baixa renda = até ½ salário mínimo
    até ½ salário mínimo + acima de ½ salário mínimo = cadastradas
"Pobreza" é só a faixa do meio, entre as duas linhas.

Limites de renda familiar per capita mensal (texto dos metadados 10957 e 7102 do VIS; salário mínimo das leis e
decretos anuais). Os de extrema pobreza e pobreza são valores nominais fixos, corrigidos de tempos em tempos;
o de baixa renda acompanha o salário mínimo:
    mai/2014–jun/2016   R$ 77     R$ 154
    jul/2016–mai/2018   R$ 85     R$ 170
    jun/2018–out/2021   R$ 89     R$ 178
    nov/2021            R$ 100    R$ 200
    dez/2021–fev/2023   R$ 105    R$ 210
    mar/2023 em diante  R$ 109    R$ 218   (a Lei 14.601/2023 só tem a linha de R$ 218; R$ 109 é a faixa 1 do MDS)

Quebras de série que aparecem nos dados (série nacional mensal do VIS):
- as linhas nominais mudam entre dezembros (2016, 2018, 2021, 2023) e perdem valor real entre uma correção e outra
  (R$ 89 de jun/2018 a out/2021); a linha de ½ salário mínimo sobe com o salário mínimo todo ano;
- quedas de um mês para o outro no total de pessoas, compatíveis com a exclusão periódica de cadastros
  desatualizados: nov→dez/2016 (82,0 → 77,9 milhões), nov→dez/2018 (76,2 → 73,6), out→nov/2020 (77,5 → 74,8);
- 2021–2022: o cadastro incha (75,2 milhões em dez/2020, 93,6 em dez/2022), com o Auxílio Brasil e a explosão das
  famílias de uma pessoa só; a extrema pobreza de pessoas vai a 50,2 milhões em dez/2022;
- mar/2023: tabela nova no VIS (linha do Bolsa Família de R$ 218; sem extrema pobreza de pessoas no link público);
- mai→jun/2023: pessoas até ½ salário mínimo caem de 82,3 para 73,7 milhões com o total parado (~95 milhões):
  reclassificação de renda da revisão e averiguação cadastral de 2023 (cruzamento da renda declarada com registros
  federais), não saída do cadastro;
- municípios com mais pessoas até ½ salário mínimo do que habitantes (de 3 a 27 por ano); o caso extremo é
  Cruzália (SP) em 2017, com a extrema pobreza indo de 96 para 3.637 pessoas e voltando depois.
"""
import csv
import io
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
CACHE = RAIZ_DADOS / "mds-sagi"
AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = range(2015, 2025)
MES = 12            # dezembro: todos os anos têm dado nesse mês nas duas fontes
UA = {"User-Agent": "orcamento-brasileiro/prototipo"}

VIS = "https://visdata.mds.gov.br/vis"
# título exato no VIS -> (nome no cache, colunas esperadas: pedaço do cabeçalho de cada coluna de valor)
TABELAS_VIS = {
    "ate_2023_02": ("Pessoas cadastradas no Cadastro Único - por faixa de renda familiar per capita (até fev/2023)",
                    ["extrema pobreza", "situação de pobreza", "até meio salário", "acima de meio salário"]),
    "desde_2023_03": ("Pessoas cadastradas no Cadastro Único - por faixa de renda familiar per capita "
                      "(a partir de mar/2023)",
                      ["segundo a faixa do Programa Bolsa Família", "até meio salário", "acima de meio salário"]),
}
VIRADA = (2023, 3)   # primeiro mês da tabela nova

MISOCIAL = "https://aplicacoes.mds.gov.br/sagi/servicos/misocial"
CAMPOS_MISOCIAL = {
    "pessoas_cadastradas": "cadun_qtd_pessoas_cadastradas_i",
    "pessoas_ate_linha_pobreza": "cadun_qtd_pessoas_cadastradas_pobreza_pbf_i",
    "pessoas_baixa_renda": "cadun_qtd_pessoas_cadastradas_baixa_renda_i",
    "pessoas_ate_meio_sm": "cadun_qtd_pessoas_cadastradas_rfpc_ate_meio_sm_i",
    "familias_cadastradas": "cadun_qtd_familias_cadastradas_i",
    "familias_extrema_pobreza": "cadun_qtde_fam_sit_extrema_pobreza_s",
    "familias_pobreza": "cadun_qtde_fam_sit_pobreza_s",
}

COLUNAS = ["ibge", "ano", "mes", "pessoas_extrema_pobreza", "pessoas_pobreza", "pessoas_baixa_renda",
           "pessoas_ate_linha_pobreza", "pessoas_ate_meio_sm", "pessoas_cadastradas",
           "familias_extrema_pobreza", "familias_cadastradas"]

# (ano, mês inicial) -> (linha de extrema pobreza, linha de pobreza), em reais por pessoa por mês
LINHAS = [((2014, 5), (77, 154)), ((2016, 7), (85, 170)), ((2018, 6), (89, 178)), ((2021, 11), (100, 200)),
          ((2021, 12), (105, 210)), ((2023, 3), (109, 218))]
# salário mínimo em dezembro de cada ano (2020: MP 919, desde fevereiro; 2023: Lei 14.663, desde maio)
SALARIO_MINIMO = {2015: 788, 2016: 880, 2017: 937, 2018: 954, 2019: 998, 2020: 1045, 2021: 1100, 2022: 1212,
                  2023: 1320, 2024: 1412}


def baixar(url: str | None, cache: Path, dados: bytes | None = None) -> bytes:
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=UA), timeout=600) as r:
            conteudo = r.read()
        cache.write_bytes(conteudo)
    return cache.read_bytes()


_links_vis: dict[str, str] = {}


def link_vis(titulo: str) -> str:
    """Parâmetro q[] (cifrado) do link público do VIS DATA 3 para a tabela com esse título exato."""
    if titulo not in _links_vis:
        dados = urllib.parse.urlencode({"q": titulo, "cpo": "relevancia", "cpot": "asc", "qt": 30, "p": 0,
                                        "olvy": 1, "fct": "programa_social_hd"}).encode()
        req = urllib.request.Request(f"{VIS}/tabelas/busca_metadados_mis2.php", data=dados, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            html = json.load(r)["res"]
        for cartao in html.split("chkIndicador-")[1:]:
            t = re.findall(r"<h\d[^>]*>(.*?)</h\d>", cartao, re.S)
            m = re.search(r"compartilharLinkVis3\('[^']*v\.php\?([^']+)'", cartao)
            if t and m and re.sub("<[^>]+>", "", t[0]).strip() == titulo:
                _links_vis[titulo] = m.group(1)
                break
        else:
            raise RuntimeError(f"tabela não encontrada na busca do VIS: {titulo}")
    return _links_vis[titulo]


def vis(tabela: str, ano: int) -> dict[str, list[int | None]]:
    """código de 6 dígitos -> valores das colunas da tabela do VIS, por município, em dezembro do ano."""
    titulo, esperadas = TABELAS_VIS[tabela]
    cache = CACHE / f"vis-pessoas-faixa-renda-{tabela.replace('_', '-')}-{ano}{MES:02d}.csv"
    url = None
    if not cache.exists():
        ref = f"{ano}-{MES:02d}-01"
        url = (f"{VIS}/data3/v.php?wt_dsf=1&wt_cag=1&wt=json&wt_ctpc=1&saida_dados_sem_formatacao=1&"
               f"{link_vis(titulo)}&ag=m&dt1={ref}&dt2={ref}"
               "&export=1&export_tipo=csv&start=0&length=3147483647&tp_funcao_consulta=0")
    linhas = list(csv.reader(io.StringIO(baixar(url, cache).decode("latin-1"))))
    cab = linhas[0][3:]
    assert len(cab) == len(esperadas) and all(e in c for e, c in zip(esperadas, cab)), (tabela, cab)
    saida = {}
    for l in linhas[1:]:
        assert l[1] == f"{ano}-{MES:02d}-01", l
        saida[l[0]] = [int(x) if x.strip() else None for x in l[3:]]
    return saida


def misocial(ano: int) -> dict[str, dict[str, int | None]]:
    """código de 6 dígitos -> {coluna: valor}, em dezembro do ano."""
    q = urllib.parse.urlencode([("q", "*:*"), ("fq", f"anomes_s:{ano}{MES:02d}"), ("fq", "tipo_s:mes_mu"),
                                ("wt", "csv"), ("rows", "100000"), ("sort", "codigo_ibge asc"),
                                ("fl", ",".join(["codigo_ibge", "anomes_s", *CAMPOS_MISOCIAL.values()]))])
    bruto = baixar(f"{MISOCIAL}?{q}", CACHE / f"misocial-cadunico-{ano}{MES:02d}.csv")
    return {l["codigo_ibge"]: {k: (int(float(l[c])) if l[c] else None) for k, c in CAMPOS_MISOCIAL.items()}
            for l in csv.DictReader(io.StringIO(bruto.decode("utf-8")))}


def pessoas(ano: int) -> dict[str, dict[str, int | None]]:
    """código de 6 dígitos -> contagens de pessoas por faixa (VIS), em dezembro do ano."""
    saida = {}
    if (ano, MES) < VIRADA:
        for cod, (ext, pob, ate_meio, acima) in vis("ate_2023_02", ano).items():
            if ate_meio is None:
                continue
            saida[cod] = {"pessoas_extrema_pobreza": ext or 0, "pessoas_pobreza": pob or 0,
                          "pessoas_ate_linha_pobreza": (ext or 0) + (pob or 0)}
            saida[cod] |= {"pessoas_ate_meio_sm": ate_meio, "pessoas_cadastradas": ate_meio + (acima or 0)}
    else:
        for cod, (ate_linha, ate_meio, acima) in vis("desde_2023_03", ano).items():
            if ate_meio is None:
                continue
            saida[cod] = {"pessoas_extrema_pobreza": None, "pessoas_pobreza": None,
                          "pessoas_ate_linha_pobreza": ate_linha or 0,
                          "pessoas_ate_meio_sm": ate_meio, "pessoas_cadastradas": ate_meio + (acima or 0)}
    for v in saida.values():
        v["pessoas_baixa_renda"] = v["pessoas_ate_meio_sm"] - v["pessoas_ate_linha_pobreza"]
        assert v["pessoas_baixa_renda"] >= 0, v
    return saida


def linhas_de(ano: int, mes: int) -> tuple[int, int]:
    return [v for (a, m), v in LINHAS if (a, m) <= (ano, mes)][-1]


def main() -> None:
    SAIDA.mkdir(exist_ok=True)
    seis = {str(m["id"])[:6]: str(m["id"]) for m in
            json.loads((RAIZ_DADOS / "ibge" / "localidades-municipios.json").read_text())}
    saida = []
    print("ano   munic.   cadastradas   ext.pobreza   até linha  até ½ s.m.  fam.ext.pob.   "
          "MI Social ≠ VIS (municípios: cadastradas / até linha / até ½ s.m.)")
    for ano in ANOS:
        pes, ms = pessoas(ano), misocial(ano)
        tot = defaultdict(int)
        diverg = [0, 0, 0]
        for cod in sorted(set(pes) | {c for c, v in ms.items() if v["pessoas_cadastradas"] is not None}):
            p, m = pes.get(cod), ms.get(cod) or {}
            if p is None:
                print(f"  {ano}: {cod} só no MI Social; fica de fora")
                continue
            for i, k in enumerate(["pessoas_cadastradas", "pessoas_ate_linha_pobreza", "pessoas_ate_meio_sm"]):
                diverg[i] += m.get(k) != p[k]
            linha = {"ibge": seis[cod], "ano": ano, "mes": MES, **p,
                     "familias_extrema_pobreza": m.get("familias_extrema_pobreza"),
                     "familias_cadastradas": m.get("familias_cadastradas")}
            saida.append(linha)
            for k in COLUNAS[3:]:
                tot[k] += linha[k] or 0
        ext = f"{tot['pessoas_extrema_pobreza']:,}" if (ano, MES) < VIRADA else "—"
        print(f"{ano}  {sum(1 for l in saida if l['ano'] == ano):>6,}  {tot['pessoas_cadastradas']:>12,}  {ext:>12}  "
              f"{tot['pessoas_ate_linha_pobreza']:>11,} {tot['pessoas_ate_meio_sm']:>11,}  "
              f"{tot['familias_extrema_pobreza']:>11,}   {diverg[0]} / {diverg[1]} / {diverg[2]}")
    with (SAIDA / "cadunico.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        for l in saida:
            w.writerow({k: ("" if l[k] is None else l[k]) for k in COLUNAS})
    with (SAIDA / "cadunico_faixas.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ano", "mes", "linha_extrema_pobreza", "linha_pobreza", "meio_salario_minimo",
                    "tem_extrema_pobreza_de_pessoas"])
        for ano in ANOS:
            e, p = linhas_de(ano, MES)
            w.writerow([ano, MES, e, p, SALARIO_MINIMO[ano] / 2, int((ano, MES) < VIRADA)])
    print(f"gravado: {SAIDA / 'cadunico.csv'} ({len(saida):,} linhas)")


if __name__ == "__main__":
    main()
