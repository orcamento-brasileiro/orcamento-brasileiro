"""Dimensões saúde e educação (e, quando houver os dados, renda e trabalho) do protótipo do índice.

Lido por calculo.py. Os dados vêm de fonte_saude.py (saida/saude.csv) e fonte_educacao.py (saida/educacao.csv).

Saúde (contas pela residência, janela de três anos, suavizadas como as taxas de mortalidade):
- mortalidade infantil: óbitos de menores de 1 ano (SIM, com a mesma correção do sub-registro da vida longa)
  por mil nascidos vivos (SINASC); nas cidades com registro ruim, a da região imediata;
- pré-natal inadequado: nascidos cuja mãe fez menos de 7 consultas;
- mães adolescentes: nascidos de mães de 10 a 19 anos;
- internações sensíveis à atenção primária, sobre o total de internações pelo SUS dos moradores;
- vacinação no primeiro ano de vida (fonte_vacinas.py): média da cobertura de penta, pólio e pneumo (3ª, 3ª e
  2ª doses, menores de 1 ano) e tríplice viral D1 (1 ano), cada uma limitada a 100%, média dos anos da janela,
  sem suavização. Só os anos refeitos com os microdados da RNDS, pela residência (2023 e 2024; FONTES_VACINA).
  Até 2022 a cobertura oficial do TabNet é pelo local de aplicação (passa de 100% na cidade-polo, que vacina as
  crianças das vizinhas) e sofre com as doses que não chegaram ao sistema na troca de 2021 e 2022: fica no
  vacinas.csv, mas não entra. Nas janelas sem ano pela residência, a saúde fica sem essa nota;
- suicídios por 100 mil moradores (SIM, suavizados como os homicídios; a conta fica em calculo.py).

Educação (indicadores publicados pelo Inep, sem suavização: não vêm com contagens):
- nota do Saeb (rede pública) nos anos iniciais e finais do fundamental: a edição mais recente da janela
  (o Saeb é a cada dois anos);
- distorção idade-série e abandono, fundamental e médio, todas as redes: média dos anos da janela que existem;
- adultos de 25 anos ou mais com superior completo (Censo 2010 e 2022, ligados ano a ano): a escolaridade de
  quem já saiu da escola, que os outros indicadores não veem (o IDHM e o IPS também medem os adultos);
- creche: matrículas em creche (Censo Escolar, todas as redes, fonte_creche.py) sobre as crianças de 0 a 3 anos,
  média dos anos da janela (creche_janela()). A meta é a do Plano Nacional de Educação, 50%. A matrícula conta
  na cidade da escola.
A dimensão é a média das notas que a cidade tem (cidade pequena sem Saeb fica com as outras).

Renda e trabalho (média dos anos da janela):
- pobreza: pessoas no Cadastro Único com renda por pessoa de até meio salário mínimo, sobre a população
  (fonte_cadunico.py; a linha sobe com o salário mínimo, acima da inflação, e a revisão cadastral de 2023
  derrubou o número sem mudança de renda: as duas coisas ficam marcadas na série);
- emprego formal: vínculos ativos em 31/12 (RAIS) sobre a população de 15 anos ou mais (fonte_rais.py);
- massa salarial formal por habitante: soma das remunerações de dezembro, em reais de dezembro de 2024 (IPCA),
  por habitante, em escala logarítmica (dobrar de R$ 100 para R$ 200 vale o mesmo que de R$ 1.000 para 2.000).
A renda é a média de duas notas: pobreza e trabalho formal (a média das notas de emprego e de massa salarial).
O trabalho formal pesa metade, não dois terços, porque a RAIS mede mal a cidade pequena: nas de até 5 mil
habitantes, metade do emprego com carteira é público, e o agricultor familiar sem carteira não aparece.
A RAIS conta o emprego no município da empresa, não no de quem trabalha: medido na cidade, Barueri teria 147
vínculos por 100 adultos e Jandira, ao lado, 24. Por isso emprego e massa salarial são medidos no arranjo
populacional do IBGE (2ª edição, 2016, com o deslocamento casa–trabalho do Censo 2010): as cidades ligadas por
gente que vai trabalhar ou estudar na outra todo dia somam empregos e moradores, e todas ficam com a taxa do
arranjo. As cidades fora de arranjo ficam com o próprio número (arranjos()).
Sem a RAIS, a dimensão fica só com a pobreza.

Moradia e infraestrutura (fonte_infraestrutura.py e fonte_cultura.py; nove notas, a dimensão é a média das que a
cidade tem):
- água: moradores com água encanada dentro de casa, da rede, de poço, de nascente ou de cisterna (Censo 2022);
- esgoto: rede geral, pluvial ou fossa séptica (Censo 2022); a meta é a do Marco do Saneamento, 90%;
- lixo coletado em casa ou em caçamba (Censo 2022);
- rua: média das notas de rua pavimentada, calçada, bueiro, iluminação pública e arborização (pelo menos uma
  árvore na face da quadra), nos setores urbanos que o IBGE percorreu na Pesquisa do Entorno (Censo 2022; a
  arborização não se liga a 2010, ver fonte_infraestrutura.ARBORIZACAO);
- internet: média das notas de banda larga fixa por domicílio e da parte dos moradores com sinal 4G (Anatel,
  média dos anos da janela);
- parto longe de casa: nascidos de mães que moram a 50 km ou mais, em linha reta, da cidade onde o bebê nasceu
  (SINASC, soma da janela); 50 km em linha reta é mais ou menos uma hora de estrada;
- casa: média das notas de parede boa (alvenaria, taipa rebocada ou madeira de obra; "outro material" fica
  fora da conta) e de casa sem aperto (até 3 moradores por dormitório), por domicílio (Censo);
- trajeto longo: trabalhadores que levam mais de uma hora de casa até o trabalho, entre os que trabalham fora de
  casa, pela cidade onde moram (Censo). Pega a cidade-dormitório: Jandira 27%, Barueri 20%, a mediana 3%;
- cultura ao alcance: quantos de cinco tipos de equipamento cultural (biblioteca, museu, teatro ou sala de
  espetáculo, centro cultural e cinema) existem na cidade ou em outra com sede a até 30 km, em linha reta (Munic
  do IBGE de 2014, 2018 e 2021; cinema pela Ancine, ano a ano; média dos anos da janela).
Os indicadores do Censo ligam 2010 a 2022 em linha reta, ano a ano (interpolar()); de 2022 em diante ficam no
valor de 2022, sem projetar. Onde falta 2010 (as cinco cidades criadas depois), fica o de 2022.
"""
import csv
import urllib.request
import json
import warnings
import os
from pathlib import Path

import numpy as np

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = list(range(2015, 2025))
SAUDE = ["nascidos", "consultas_7", "maes_ate_19", "obitos_infantis", "internacoes", "icsap"]
VACINAS = ["penta", "polio", "pneumo", "triplice_d1"]
FONTES_VACINA = {"microdados-rnds"}   # pela residência; o TabNet (local de aplicação) fica de fora
EDUCACAO = ["nota_ai", "nota_af", "tdi_fun", "tdi_med", "aband_fun", "aband_med"]
PISO_META = {   # valor que dá nota 0 -> valor que dá nota 1, pela regra de calibra.py: o pior e o melhor que 1%
                # das cidades ou 1% dos brasileiros vivem em 2015–2024, ou a meta que a lei fixa para cada cidade
    "mort_infantil": (27.0, 6.9),        # por mil nascidos vivos (menores de 1 ano)
    "prenatal_inadequado": (0.67, 0.07), # proporção dos nascidos sem 7 consultas
    "maes_ate_19": (0.31, 0.06),         # proporção dos nascidos de mães de 10 a 19 anos
    "icsap": (0.47, 0.07),               # proporção das internações
    "vacinas": (46.0, 95.0),             # % média das quatro vacinas; meta do Programa Nacional de Imunizações
    "nota_ai": (4.2, 7.8),               # nota média padronizada do Saeb (0 a 10)
    "nota_af": (3.8, 6.5),
    "tdi_fun": (40.0, 2.3),              # % com 2 anos ou mais de atraso
    "tdi_med": (61.0, 4.7),
    "aband_fun": (6.8, 0.0),             # % que abandonou no ano
    "aband_med": (19.0, 0.0),
    "pobreza": (0.9, 0.07),              # proporção da população no CadÚnico com até meio salário mínimo
    "emprego_formal": (0.04, 0.52),      # vínculos ativos ÷ população de 15 anos ou mais, no arranjo
    "massa_salarial": (74.0, 2300.0),    # R$ de dez/2024 por habitante por mês, em log
    "agua": (0.33, 0.99),                # Marco do Saneamento (Lei 14.026/2020): 99% com água até 2033
    "esgoto": (0.01, 0.9),               # e 90% com esgoto
    "lixo": (0.27, 1.0),
    "pavimento": (0.29, 1.0),
    "calcada": (0.17, 0.99),
    "bueiro": (0.0, 0.95),
    "iluminacao": (0.79, 1.0),
    "arvore": (0.11, 0.99),              # moradores com árvore na face da quadra (só Censo 2022)
    "trajeto_longo": (0.38, 0.0),        # trabalhadores a mais de 1 hora de casa até o trabalho
    "cultura": (0.33, 5.0),              # tipos de equipamento cultural a até 30 km da sede, de cinco (média da janela)
    "banda_larga": (0.01, 1.08),         # acessos fixos por domicílio (passa de 1 onde há muitas empresas)
    "sinal_4g": (0.05, 1.0),             # parte dos moradores com sinal 4G ou 5G
    "parto_longe": (0.99, 0.0),          # parte dos nascidos a 50 km ou mais de casa
    "parede": (0.82, 1.0),               # domicílios com parede boa (alvenaria, taipa rebocada, madeira de obra)
    "aperto": (0.2, 0.0),                # domicílios com mais de 3 moradores por dormitório
    "superior": (0.03, 0.37),            # adultos de 25 anos ou mais com superior completo
    "creche": (0.0, 0.5),                # matrículas em creche ÷ crianças de 0 a 3 anos; meta do Plano Nacional de Educação
}
CENSO_INFRA = ["agua", "esgoto", "lixo", "pavimento", "calcada", "bueiro", "iluminacao", "arvore", "parede", "aperto",
               "trajeto_longo"]
RUA = ["pavimento", "calcada", "bueiro", "iluminacao", "arvore"]
CASA = ["parede", "aperto"]
LOG = {"massa_salarial"}
RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
IPCA = RAIZ_DADOS / "ipca" / "ipca_1737.json"
ARRANJOS = RAIZ_DADOS / "ibge" / "arranjos-2ed" / "tab01.xlsx"
URL_ARRANJOS = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/divisao_regional/arranjos_populacionais/"
                "tabelas_xls_2ed/tab01.xlsx")


def nota(x: np.ndarray, chave: str) -> np.ndarray:
    piso, meta = PISO_META[chave]
    if chave in LOG:
        with np.errstate(all="ignore"):
            return np.clip((np.log(x) - np.log(piso)) / (np.log(meta) - np.log(piso)), 0, 1)
    return np.clip((x - piso) / (meta - piso), 0, 1)


def carregar_saude(mun: list[dict]) -> dict[str, np.ndarray]:
    """{variável: (n, anos)}."""
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    out = {k: np.zeros((len(mun), len(ANOS))) for k in SAUDE}
    for l in csv.DictReader((SAIDA / "saude.csv").open()):
        i = idx.get(l["ibge"])
        if i is not None and ANOS[0] <= int(l["ano"]) <= ANOS[-1]:
            for k in SAUDE:
                out[k][i, int(l["ano"]) - ANOS[0]] = float(l[k])
    return out


def carregar_vacinas(mun: list[dict]) -> np.ndarray | None:
    """(n, anos): média da cobertura das quatro vacinas, cada uma limitada a 100%; NaN onde não há ou onde a
    fonte não está em FONTES_VACINA. None se fonte_vacinas.py ainda não rodou."""
    arq = SAIDA / "vacinas.csv"
    if not arq.exists():
        return None
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    soma, n = np.zeros((len(mun), len(ANOS))), np.zeros((len(mun), len(ANOS)))
    for l in csv.DictReader(arq.open()):
        i = idx.get(l["ibge"])
        if (i is None or l["vacina"] not in VACINAS or l["cobertura"] == "" or l["fonte"] not in FONTES_VACINA
                or not ANOS[0] <= int(l["ano"]) <= ANOS[-1]):
            continue
        t = int(l["ano"]) - ANOS[0]
        soma[i, t] += min(float(l["cobertura"]), 100.0)
        n[i, t] += 1
    return np.divide(soma, n, out=np.full(soma.shape, np.nan), where=n > 0)


def vacinas_janela(v: np.ndarray, fim: int) -> np.ndarray:
    t = fim - ANOS[0]
    return nanmedia(v[:, t - 2:t + 1], axis=1)


def carregar_educacao(mun: list[dict]) -> dict[str, np.ndarray]:
    """{indicador: (n, anos de 2015 a 2025)}, NaN onde não há."""
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    anos = list(range(2015, 2026))
    out = {k: np.full((len(mun), len(anos)), np.nan) for k in EDUCACAO}
    for l in csv.DictReader((SAIDA / "educacao.csv").open()):
        i = idx.get(l["ibge"])
        if i is not None and l["indicador"] in out and 2015 <= int(l["ano"]) <= 2025:
            out[l["indicador"]][i, int(l["ano"]) - 2015] = float(l["valor"])
    if (SAIDA / "infraestrutura.csv").exists():   # escolaridade dos adultos, pelo Censo, ligada de 2010 a 2022
        c22, c10 = ler_censo(mun, "infraestrutura.csv", ["superior"]), ler_censo(mun, "infraestrutura_2010.csv",
                                                                                 ["superior"])
        out["superior"] = interpolar(c10["superior"], c22["superior"], anos)
    return out


def carregar_creche(mun: list[dict]) -> np.ndarray | None:
    """Matrículas em creche (n, anos de ANOS), de saida/creche.csv (fonte_creche.py); None se não houver."""
    arq = SAIDA / "creche.csv"
    if not arq.exists():
        return None
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    out = np.full((len(mun), len(ANOS)), np.nan)
    for l in csv.DictReader(arq.open()):
        i, ano = idx.get(l["ibge"]), int(l["ano"])
        if i is not None and ANOS[0] <= ano <= ANOS[-1]:
            out[i, ano - ANOS[0]] = float(l["matriculas"])
    return out


def creche_janela(mat: np.ndarray, pop: np.ndarray, fim: int) -> np.ndarray:
    """Média dos anos da janela de matrículas em creche ÷ crianças de 0 a 3 anos (menores de 1 ano mais 3/4 da
    faixa de 1 a 4), limitada a 1: a cidade-polo pode ter mais matrículas que crianças, com as das vizinhas."""
    t = fim - ANOS[0]
    criancas = pop[:, t - 2:t + 1, 0] + 0.75 * pop[:, t - 2:t + 1, 1]
    with np.errstate(all="ignore"):
        return np.minimum(nanmedia(np.where(criancas > 0, mat[:, t - 2:t + 1] / criancas, np.nan), axis=1), 1.0)


def saude_janela(s: dict[str, np.ndarray], fim: int) -> dict[str, np.ndarray]:
    t = fim - ANOS[0]
    return {k: v[:, t - 2:t + 1].sum(axis=1) for k, v in s.items()}


def educacao_janela(e: dict[str, np.ndarray], fim: int) -> dict[str, np.ndarray]:
    """Valor de cada indicador na janela que termina em fim (NaN se não houver)."""
    out = {}
    t = fim - 2015
    for k, v in e.items():
        bloco = v[:, max(0, t - 2):t + 1]
        if k.startswith("nota"):   # a edição mais recente do Saeb na janela
            ultimo = np.full(v.shape[0], np.nan)
            for j in range(bloco.shape[1]):
                ultimo = np.where(np.isnan(bloco[:, j]), ultimo, bloco[:, j])
            out[k] = ultimo
        else:
            out[k] = nanmedia(bloco, axis=1)
    return out


def nanmedia(m: np.ndarray, axis: int) -> np.ndarray:
    """Média sem os NaN; NaN onde não há nenhum valor (sem o aviso do numpy)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(m, axis=axis)


def media_disponivel(notas: list[np.ndarray]) -> np.ndarray:
    return nanmedia(np.stack(notas), axis=0)


def educacao_dimensao(ej: dict[str, np.ndarray]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    notas = {k: nota(v, k) for k, v in ej.items()}
    return media_disponivel(list(notas.values())), notas


def ipca_dezembro() -> dict[int, float]:
    """Ano -> número-índice do IPCA em dezembro (SIDRA 1737, já baixado pelo pipeline)."""
    linhas = json.loads(IPCA.read_text())[1:]
    return {int(l["D3C"][:4]): float(l["V"]) for l in linhas if l["D3C"].endswith("12") and l["V"] not in ("...", "-")}


def carregar_renda(mun: list[dict]) -> dict[str, np.ndarray]:
    """{variável: (n, anos)}, NaN onde não há: pobreza_pessoas, vinculos, massa_real (R$ de dez/2024)."""
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    seis = {m["ibge"][:6]: i for i, m in enumerate(mun)}
    n, a = len(mun), len(ANOS)
    out = {k: np.full((n, a), np.nan) for k in ("pobreza_pessoas", "vinculos", "massa_real")}
    arq = SAIDA / "cadunico.csv"
    if arq.exists():
        for l in csv.DictReader(arq.open()):
            i = idx.get(l["ibge"])
            if i is not None and ANOS[0] <= int(l["ano"]) <= ANOS[-1] and l["pessoas_ate_meio_sm"] not in ("", None):
                out["pobreza_pessoas"][i, int(l["ano"]) - ANOS[0]] = float(l["pessoas_ate_meio_sm"])
    arq = SAIDA / "rais.csv"
    if arq.exists():
        ipca = ipca_dezembro()
        for l in csv.DictReader(arq.open()):
            i = seis.get(str(l["ibge6"])[:6])
            ano = int(l["ano"])
            if i is None or not ANOS[0] <= ano <= ANOS[-1]:
                continue
            out["vinculos"][i, ano - ANOS[0]] = float(l["vinculos_ativos_31dez"] or "nan")
            if l.get("massa_salarial_dez") not in ("", None) and ano in ipca and 2024 in ipca:
                out["massa_real"][i, ano - ANOS[0]] = float(l["massa_salarial_dez"]) * ipca[2024] / ipca[ano]
    return out


def arranjos(mun: list[dict]) -> tuple[np.ndarray, list[str]]:
    """(grupo (n,) inteiro, nome do arranjo ou "" por cidade): cidades do mesmo arranjo populacional têm o mesmo
    grupo; as de fora ficam sozinhas. Sem a tabela do IBGE (nem rede), cada cidade é o próprio grupo."""
    if not ARRANJOS.exists():
        try:
            ARRANJOS.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(URL_ARRANJOS, timeout=120) as r:
                ARRANJOS.write_bytes(r.read())
        except OSError:
            return np.arange(len(mun)), [""] * len(mun)
    import openpyxl
    nomes, atual = {}, None
    for linha in list(openpyxl.load_workbook(ARRANJOS, read_only=True).worksheets[0].iter_rows(values_only=True))[2:]:
        if linha[0] and linha[1] is None:
            atual = str(linha[0]).strip()
        elif linha[1]:
            nomes[str(int(linha[1]))] = atual
    rotulo = [nomes.get(m["ibge"], "") for m in mun]
    ids = {nome: k for k, nome in enumerate(sorted(set(rotulo) - {""}))}
    grupo = np.array([ids[x] if x else len(ids) + i for i, x in enumerate(rotulo)])
    return grupo, rotulo


def por_grupo(x: np.ndarray, grupo: np.ndarray) -> np.ndarray:
    """Soma de x (n, k) dentro de cada grupo, devolvida para cada cidade do grupo; NaN conta como zero."""
    soma = np.zeros((grupo.max() + 1,) + x.shape[1:])
    np.add.at(soma, grupo, np.nan_to_num(x))
    return soma[grupo]


def renda_dimensao(r: dict[str, np.ndarray], pop: np.ndarray, fim: int,
                   grupo: np.ndarray | None = None) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """pop: (n, anos, 18) população por faixa; grupo: o arranjo de cada cidade (arranjos()), onde emprego e
    massa salarial são medidos. Valores e notas da janela que termina em fim."""
    t = fim - ANOS[0]
    total = pop[:, t - 2:t + 1].sum(axis=2)            # (n, 3)
    adulta = pop[:, t - 2:t + 1, 4:].sum(axis=2)       # 15 anos ou mais

    def taxa(num: np.ndarray, den: np.ndarray) -> np.ndarray:
        if grupo is None:
            return num / den
        ok = np.isfinite(num)                          # a cidade sem RAIS no ano não entra no denominador
        n_, d_ = por_grupo(np.where(ok, num, 0.0), grupo), por_grupo(np.where(ok, den, 0.0), grupo)
        return np.where(d_ > 0, n_ / d_, np.nan)
    with np.errstate(all="ignore"):
        v = {"pobreza": np.minimum(nanmedia(r["pobreza_pessoas"][:, t - 2:t + 1] / total, axis=1), 1.0),
             "emprego_formal": nanmedia(taxa(r["vinculos"][:, t - 2:t + 1], adulta), axis=1),
             "massa_salarial": nanmedia(taxa(r["massa_real"][:, t - 2:t + 1], total), axis=1)}
    notas = {k: nota(x, k) for k, x in v.items()}
    # emprego e salário viram uma nota só, "trabalho formal", com o mesmo peso da pobreza: na cidade pequena a
    # RAIS mede sobretudo a folha da prefeitura, e no campo não vê o agricultor sem carteira
    trabalho = media_disponivel([notas["emprego_formal"], notas["massa_salarial"]])
    return media_disponivel([notas["pobreza"], trabalho]), v


def interpolar(v2010: np.ndarray, v2022: np.ndarray, anos=None) -> np.ndarray:
    """(n,) e (n,) -> (n, anos): linha reta de 2010 a 2022, o valor de 2022 dali em diante; só 2022 onde falta 2010."""
    anos = np.array(ANOS if anos is None else anos, dtype=float)
    peso = np.clip((anos - 2010) / 12, 0, 1)[None, :]
    linha = v2010[:, None] + (v2022 - v2010)[:, None] * peso
    return np.where(np.isfinite(v2010)[:, None], linha, np.repeat(v2022[:, None], len(anos), axis=1))


def ler_censo(mun: list[dict], nome: str, campos: list[str]) -> dict[str, np.ndarray]:
    """{campo: (n,)} de um dos .csv do Censo em saida/; NaN onde não há (ou se o arquivo não existe)."""
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    v = {k: np.full(len(mun), np.nan) for k in campos}
    if (SAIDA / nome).exists():
        for l in csv.DictReader((SAIDA / nome).open()):
            i = idx.get(l["ibge"])
            if i is not None:
                for k in campos:
                    if l.get(k, "") != "":
                        v[k][i] = float(l[k])
    return v


def carregar_infraestrutura(mun: list[dict]) -> dict[str, np.ndarray] | None:
    """{indicador: (n, anos)}, NaN onde não há: os do Censo (interpolados entre 2010 e 2022 se houver o
    infraestrutura_2010.csv), banda_larga, sinal_4g, nascidos, longe e cultura. None sem o infraestrutura.csv."""
    arq = SAIDA / "infraestrutura.csv"
    if not arq.exists():
        return None
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    n, a = len(mun), len(ANOS)
    c22, c10 = ler_censo(mun, "infraestrutura.csv", CENSO_INFRA), ler_censo(mun, "infraestrutura_2010.csv", CENSO_INFRA)
    out = {k: interpolar(c10[k], c22[k]) for k in CENSO_INFRA}
    for k in ("banda_larga", "sinal_4g", "nascidos", "longe", "cultura"):
        out[k] = np.full((n, a), np.nan)
    for nome, campos in (("internet.csv", {"banda_larga": "banda_larga", "sinal_4g": "sinal_4g"}),
                         ("parto.csv", {"nascidos": "nascidos", "longe": "longe_50km"}),
                         ("cultura.csv", {"cultura": "alcance"})):
        if not (SAIDA / nome).exists():
            continue
        for l in csv.DictReader((SAIDA / nome).open()):
            i, ano = idx.get(l["ibge"]), int(l["ano"])
            if i is None or not ANOS[0] <= ano <= ANOS[-1]:
                continue
            for k, c in campos.items():
                if l[c] != "":
                    out[k][i, ano - ANOS[0]] = float(l[c])
    return out


def infraestrutura_dimensao(inf: dict[str, np.ndarray], fim: int) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Nota da dimensão (n,) e os valores da janela que termina em fim: os do Censo, banda_larga e sinal_4g (média
    dos anos), parto_longe (soma da janela), cultura (média dos anos) e as notas compostas rua e internet."""
    t = fim - ANOS[0]
    v = {k: nanmedia(inf[k][:, t - 2:t + 1], axis=1) for k in CENSO_INFRA}
    v["banda_larga"] = nanmedia(inf["banda_larga"][:, t - 2:t + 1], axis=1)
    v["sinal_4g"] = nanmedia(inf["sinal_4g"][:, t - 2:t + 1], axis=1)
    if "cultura" in inf:
        v["cultura"] = nanmedia(inf["cultura"][:, t - 2:t + 1], axis=1)
    nasc = np.nansum(inf["nascidos"][:, t - 2:t + 1], axis=1)
    with np.errstate(all="ignore"):
        v["parto_longe"] = np.where(nasc > 0, np.nansum(inf["longe"][:, t - 2:t + 1], axis=1) / nasc, np.nan)
    v["rua"] = media_disponivel([nota(v[k], k) for k in RUA])
    v["internet"] = media_disponivel([nota(v["banda_larga"], "banda_larga"), nota(v["sinal_4g"], "sinal_4g")])
    v["casa"] = media_disponivel([nota(v[k], k) for k in CASA])
    notas = [nota(v["agua"], "agua"), nota(v["esgoto"], "esgoto"), nota(v["lixo"], "lixo"), v["rua"],
             v["internet"], nota(v["parto_longe"], "parto_longe"), v["casa"], nota(v["trajeto_longo"], "trajeto_longo")]
    if "cultura" in v:
        notas.append(nota(v["cultura"], "cultura"))
    return media_disponivel(notas), v
