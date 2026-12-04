"""A Defesa e os militares (página /defesa): quanto custa, quem recebe, quem paga e como o Brasil fica perto de outros países.

    uv run defesa               # refaz tudo: orçamento, relatório do Tesouro, folha do Portal e Banco Mundial
    uv run defesa --sem-folha   # não baixa a folha (três zips, ~56 MB): fica a do último mês guardado
    uv run defesa --sem-baixar  # só copia a versão guardada em pipeline/referencia

Quatro fontes, todas públicas:

- Portal da Transparência (CGU), orçamento da despesa: os mesmos CSVs do Explorer (uv run orcamento), já no cache
  de data/raw/orcamento-despesa. Daqui sai o que o Ministério da Defesa (órgão superior 52000) pagou em cada ano,
  por grupo de despesa, por força e nas três ações de pessoal militar: 2867 (ativos), 214H (inativos: reserva e
  reforma) e 0179 (pensões). Até 2015 a ação 0179 juntava inativos e pensões: a série começa em 2016.
- Tesouro Nacional, Relatório Resumido da Execução Orçamentária da União de dezembro (API do SICONFI): a
  contribuição para as pensões militares e a despesa com pensões e com inativos (anexo 4.3), os servidores civis
  (anexo 4.2) e o INSS (anexo 14). O anexo 4.3 existe na API de 2023 em diante; os anos anteriores, lidos do anexo
  14 de cada relatório, ficam anotados em pipeline/referencia/defesa-manual.json.
- Portal da Transparência, download de dados dos servidores: três zips por mês ({AAAAMM}_Militares,
  _Reserva_Reforma_Militares e _Pensionistas_DEFESA), cada um com Cadastro.csv e Remuneracao.csv. Trazem nome e
  CPF parcial de cada pessoa: aqui são lidos linha a linha de dentro do zip, somados por posto, força e tipo de
  pensão, e o zip é apagado. Nenhum nome é guardado. O Portal bloqueia quem baixa muito seguido: se bloquear,
  fica a folha do mês anterior.
- Banco Mundial (indicador MS.MIL.XPND.GD.ZS, com dados do SIPRI): o gasto militar de cada país em % do PIB.

Valores em R$ bilhões, salvo indicação. O orçamento é o valor pago ("realizado"); o relatório do Tesouro é o
liquidado (o reconhecido no ano, pago ou não) e inclui inativos e pensionistas militares pagos por outro
ministério: por isso as pensões e a reserva aparecem um pouco maiores lá do que no orçamento da Defesa.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import unicodedata
import urllib.error
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

import duckdb

from . import cidades as c
from .fontes import baixar_ipca, baixar_orcamento_despesa
from .supersalarios import _get
from .supersalarios_federal import Bloqueado, _linhas, _num, _zip
from .transformar import carregar, fatores_ipca

SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "defesa.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "defesa.json"
MANUAL = c.RAIZ / "pipeline" / "referencia" / "defesa-manual.json"
PASTA_ORCAMENTO = c.RAIZ / "data" / "raw" / "orcamento-despesa"
PASTA_IPCA = c.RAIZ / "data" / "raw" / "ipca"
PASTA_FOLHA = c.RAIZ / "data" / "raw" / "defesa"
FONTE = ("Controladoria-Geral da União, Portal da Transparência (orçamento da despesa e folha dos militares); "
         "Tesouro Nacional, Relatório Resumido da Execução Orçamentária da União; Banco Mundial, com dados do SIPRI")

ORGAO_DEFESA = "52000"
PRIMEIRO_ANO = 2016            # antes, a ação 0179 juntava inativos e pensões
PRIMEIRO_ANO_ANEXO_43 = 2023   # o anexo 4.3 do relatório do Tesouro só existe na API daqui em diante
URL_SICONFI = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
URL_BANCO_MUNDIAL = "https://api.worldbank.org/v2"
INDICADOR = "MS.MIL.XPND.GD.ZS"

# As três ações de pessoal militar no orçamento da Defesa.
ACOES = {"ativa": "2867", "reserva": "214H", "pensoes": "0179"}
# As forças, pelo nome do órgão (o comando e os fundos de cada uma).
FORCAS = [("exercito", "Exército", ("exercito",)), ("marinha", "Marinha", ("marinha", "naval", "maritimo")),
          ("aeronautica", "Aeronáutica", ("aeronautic",))]
# O nome de cada investimento em palavras de quem não é da área; os outros saem com o nome da ação.
NOMES_INVESTIMENTOS = {
    "14T7": "Tecnologia nuclear da Marinha",
    "3138": "Aviação do Exército",
    "14T0": "Caças (projeto FX-2)",
    "20XV": "Controle do espaço aéreo",
    "123H": "Submarino de propulsão nuclear",
    "123G": "Estaleiro e base naval dos submarinos",
    "123I": "Submarinos convencionais",
    "14XJ": "Cargueiro KC-390",
    "123J": "Helicópteros",
    "14T4": "Blindados (projeto Forças Blindadas)",
    "14T5": "Sistema de monitoramento das fronteiras (Sisfron)",
    "1N47": "Navios-patrulha",
    "21A0": "Prontidão das forças",
}
QUANTOS_INVESTIMENTOS = 8
QUANTOS_MINISTERIOS = 8
# Juros e amortização (com a rolagem) da dívida: ficam fora da conta de "quanto pesa no orçamento".
GRUPOS_DA_DIVIDA = "('2', '6')"

# A contribuição para a pensão militar, em % do que cada um recebe (Lei 3.765, art. 3º-A, e MP 2.215-10, art. 31;
# as mesmas de pipeline/referencia/defesa-manual.json, conferidas no teste). O desconto aparece na folha: quem paga
# 12% (10,5 + 1,5) manteve a regra antiga das pensões, e a filha que paga 13,5% (10,5 + 3) é a "filha não inválida
# pensionista vitalícia" de que fala a lei.
ALIQUOTA = 10.5
ADICIONAL_REGRA_ANTIGA = 1.5
ADICIONAL_FILHA_VITALICIA = 3.0
FOLGA_ALIQUOTA = 0.25   # pontos percentuais em volta da alíquota (o desconto é sobre parcelas, o bruto arredonda)
ANOS_RECENTES = 6       # quantos anos completos de pensões novas a página mostra
# As faixas de valor da pensão das filhas: (rótulo, até quanto, em R$ por mês).
FAIXAS_FILHAS = [("ate-3", 3000), ("3-6", 6000), ("6-10", 10000), ("10-20", 20000), ("mais-de-20", float("inf"))]

# Os postos da figura "quanto ganha": (nome, grupo, cargos do arquivo, sem acento e em minúsculas). Os postos
# equivalentes da Marinha e da Aeronáutica entram juntos com o do Exército.
POSTOS = [
    ("Recruta", "praca", ("soldado-recruta", "marinheiro-recruta, soldado-recruta")),
    ("Soldado ou marinheiro", "praca", ("soldado", "soldado de 1a classe/ 2a classe", "soldado de 1a classe",
                                        "marinheiro, soldado fuzileiro naval")),
    ("Cabo", "praca", ("cabo (engajado)", "cabo")),
    ("Terceiro-sargento", "graduado", ("terceiro-sargento",)),
    ("Segundo-sargento", "graduado", ("segundo-sargento",)),
    ("Primeiro-sargento", "graduado", ("primeiro-sargento",)),
    ("Subtenente ou suboficial", "graduado", ("subtenente", "suboficial")),
    ("Segundo-tenente", "oficial", ("segundo-tenente",)),
    ("Primeiro-tenente", "oficial", ("primeiro-tenente",)),
    ("Capitão", "oficial", ("capitao", "capitao-tenente")),
    ("Major", "oficial", ("major", "capitao-de-corveta")),
    ("Tenente-coronel", "oficial", ("tenente-coronel", "capitao-de-fragata")),
    ("Coronel", "oficial", ("coronel", "capitao-de-mar-e-guerra")),
    ("General de brigada", "oficial", ("general-de-brigada", "contra-almirante", "brigadeiro")),
]
# Os postos de quem serve por pouco tempo: a página diz quantos são na ativa.
SOLDADOS = ("Recruta", "Soldado ou marinheiro")
# Os tipos de pensionista, pelo começo do tipo no arquivo (os acentos vêm quebrados na fonte).
TIPOS_PENSAO = ["filha", "conjuge", "companheiro", "outros"]
# As faixas de "quando começou a pensão": (rótulo, primeiro ano, último ano).
INICIOS = [("ate-1989", 0, 1989), ("1990", 1990, 1999), ("2000", 2000, 2009), ("2010", 2010, 2019), ("2020", 2020, 9999)]

G20 = {"ARG": "Argentina", "AUS": "Austrália", "BRA": "Brasil", "CAN": "Canadá", "CHN": "China", "FRA": "França",
       "DEU": "Alemanha", "IND": "Índia", "IDN": "Indonésia", "ITA": "Itália", "JPN": "Japão", "KOR": "Coreia do Sul",
       "MEX": "México", "RUS": "Rússia", "SAU": "Arábia Saudita", "ZAF": "África do Sul", "TUR": "Turquia",
       "GBR": "Reino Unido", "USA": "Estados Unidos"}


def _normal(s: object) -> str:
    """Sem acento, em minúsculas e com espaços simples ("Capitão-de-Mar-e-Guerra" → "capitao-de-mar-e-guerra")."""
    sem = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return " ".join(sem.lower().split())


def _bi(v: object) -> float:
    """Reais → R$ bilhões (o DuckDB devolve Decimal; a API do Tesouro, número)."""
    return round(float(v or 0) / 1e9, 2)


# ---------------------------------------------------------------------------------------------------------------
# 1. O orçamento da Defesa


def forca_de(orgao: str) -> str:
    nome = _normal(orgao)
    return next((i for i, _, termos in FORCAS if any(t in nome for t in termos)), "outros")


def nome_curto(orgao: str) -> str:
    """"Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome" → "Desenvolvimento e Assistência Social"."""
    nome = re.sub(r"^Minist[ée]rio d[aeo]s? ", "", (orgao or "").strip())
    return nome.split(",")[0]


def ler_orcamento(con: duckdb.DuckDBPyConnection, anos: list[int], ipca: dict) -> dict:
    """O que a Defesa pagou em cada ano (tabela `despesa`, de transformar.carregar), em R$ bilhões."""
    filtro = f"orgao_superior_cod = '{ORGAO_DEFESA}'"
    pessoal = "gnd_cod = '1'"
    linhas = {r[0]: r[1:] for r in con.execute(f"""
        SELECT ano,
               sum(realizado) FILTER (WHERE {filtro}),
               sum(realizado) FILTER (WHERE {filtro} AND {pessoal}),
               sum(realizado) FILTER (WHERE {filtro} AND {pessoal} AND acao_cod = '{ACOES['ativa']}'),
               sum(realizado) FILTER (WHERE {filtro} AND {pessoal} AND acao_cod = '{ACOES['reserva']}'),
               sum(realizado) FILTER (WHERE {filtro} AND {pessoal} AND acao_cod = '{ACOES['pensoes']}'),
               sum(realizado) FILTER (WHERE {filtro} AND gnd_cod = '3'),
               sum(realizado) FILTER (WHERE {filtro} AND gnd_cod = '4'),
               sum(realizado) FILTER (WHERE {filtro} AND gnd_cod = '5'),
               sum(realizado) FILTER (WHERE {pessoal}),
               sum(realizado) FILTER (WHERE {filtro} AND gnd_cod NOT IN {GRUPOS_DA_DIVIDA}),
               sum(realizado) FILTER (WHERE gnd_cod NOT IN {GRUPOS_DA_DIVIDA})
        FROM despesa GROUP BY ano""").fetchall()}
    falta = [a for a in anos if a not in linhas or not linhas[a][0]]
    if falta:
        raise ValueError(f"orçamento: sem o gasto da Defesa em {falta}")
    # "inversoes" é o dinheiro posto no capital de estatais (em 2018 e 2019, a Emgepron, que contrata navios para a
    # Marinha): está dentro de divida_outros e explica o salto do total em 2019.
    # "sem_divida" é o gasto da Defesa e "uniao_sem_divida" o de todo o governo federal, os dois sem juros nem
    # amortização da dívida: a razão entre eles é quanto a Defesa pesa no orçamento.
    chaves = ("total", "pessoal", "ativa", "reserva", "pensoes", "dia_a_dia", "investimento", "inversoes", "pessoal_uniao",
              "sem_divida", "uniao_sem_divida")
    serie = {k: [_bi(linhas[a][i]) for a in anos] for i, k in enumerate(chaves)}
    # O que sobra do pessoal (servidores civis, sentenças) e do total (dívida, inversões).
    serie["civis_outros"] = [round(p - a - r - n, 2) for p, a, r, n in
                             zip(serie["pessoal"], serie["ativa"], serie["reserva"], serie["pensoes"])]
    serie["divida_outros"] = [round(t - p - d - i, 2) for t, p, d, i in
                              zip(serie["total"], serie["pessoal"], serie["dia_a_dia"], serie["investimento"])]
    # O total em reais do último ano completo do IPCA.
    serie["total_corrigido"] = [round(t * ipca["fatores"][str(a)], 2) for a, t in zip(anos, serie["total"])]

    ano = anos[-1]
    forcas: dict[str, dict] = {i: {"id": i, "nome": n, "gasto": 0.0, "pessoal": 0.0, "investimento": 0.0} for i, n, _ in FORCAS}
    for orgao, total, pes, inv in con.execute(f"""
            SELECT orgao, sum(realizado), sum(realizado) FILTER (WHERE {pessoal}), sum(realizado) FILTER (WHERE gnd_cod = '4')
            FROM despesa WHERE {filtro} AND ano = {ano} GROUP BY orgao""").fetchall():
        f = forcas.get(forca_de(orgao))
        if f:
            f["gasto"] += float(total or 0)
            f["pessoal"] += float(pes or 0)
            f["investimento"] += float(inv or 0)
    for f in forcas.values():
        f.update({k: _bi(f[k]) for k in ("gasto", "pessoal", "investimento")})

    investimentos = [{"acao": cod, "nome": NOMES_INVESTIMENTOS.get(cod) or nome.capitalize(), "valor": _bi(v)}
                     for cod, nome, v in con.execute(f"""
                        SELECT acao_cod, any_value(acao), sum(realizado) v FROM despesa
                        WHERE {filtro} AND ano = {ano} AND gnd_cod = '4' GROUP BY acao_cod ORDER BY v DESC
                        LIMIT {QUANTOS_INVESTIMENTOS}""").fetchall()]
    # Os maiores ministérios do último ano, sem a dívida, e a posição da Defesa entre todos.
    orgaos = [(cod, nome_curto(nome), _bi(v)) for cod, nome, v in con.execute(f"""
        SELECT orgao_superior_cod, any_value(orgao_superior), sum(realizado) v FROM despesa
        WHERE ano = {ano} AND gnd_cod NOT IN {GRUPOS_DA_DIVIDA} GROUP BY orgao_superior_cod ORDER BY v DESC""").fetchall()]
    posicao = next(i for i, (cod, _, _) in enumerate(orgaos, 1) if cod == ORGAO_DEFESA)
    ministerios = [{"cod": cod, "nome": nome, "valor": v} for cod, nome, v in orgaos[:max(QUANTOS_MINISTERIOS, posicao)]]
    return {"anos": anos, **serie, "ipca_base": ipca["base"], "forcas": sorted(forcas.values(), key=lambda f: -f["gasto"]),
            "investimentos": investimentos, "ministerios": ministerios, "posicao_entre_ministerios": posicao}


def baixar_orcamento(anos: list[int]) -> dict:
    csvs = [baixar_orcamento_despesa(a, PASTA_ORCAMENTO) for a in anos]   # do cache, se o Explorer já baixou
    ipca = fatores_ipca(baixar_ipca(PASTA_IPCA), anos)
    con = duckdb.connect()
    carregar(con, csvs)
    return ler_orcamento(con, anos, ipca)


# ---------------------------------------------------------------------------------------------------------------
# 2. O relatório do Tesouro: contribuição e benefícios


def _rreo(ano: int, anexo: str) -> list[dict]:
    consulta = urllib.parse.urlencode({"an_exercicio": ano, "nr_periodo": 6, "co_tipo_demonstrativo": "RREO",
                                       "id_ente": 1, "no_anexo": anexo})
    return json.loads(_get(f"{URL_SICONFI}?{consulta}", timeout=180))["items"]


def _valor(itens: list[dict], conta: str, coluna: str, ano: int | None = None) -> float:
    """O valor de uma linha do relatório, em R$ bilhões: a conta pelo código e a coluna pelo começo do nome."""
    achados = [i["valor"] for i in itens if i["cod_conta"] == conta and i["coluna"].upper().startswith(coluna.upper())
               and (ano is None or str(ano) in i["coluna"])]
    if len(achados) != 1:
        raise ValueError(f"relatório do Tesouro: esperava uma linha para {conta} / {coluna}, achei {len(achados)}")
    return _bi(achados[0])


def ler_militares(itens: list[dict], ano: int) -> dict:
    """Anexo 4.3: a contribuição para as pensões militares e a despesa com pensões e com inativos."""
    receita, despesa = "RECEITAS REALIZADAS ATÉ O BIMESTRE", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE"
    return {"contribuicao": _valor(itens, "TotalReceitasRPPSFinanceiro", receita, ano),
            "pensoes": _valor(itens, "TotalDasDespesasRPPSFinanceiro", despesa, ano),
            "inativos": _valor(itens, "TotalDespesas", despesa, ano)}


def ler_civis(itens: list[dict], ano: int) -> dict:
    """Anexo 4.2: os servidores civis, com a contribuição de quem trabalha e a parte do governo como empregador."""
    receita, despesa = "RECEITAS REALIZADAS ATÉ O BIMESTRE", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE"
    return {"contribuicao": _valor(itens, "TotalReceitasRPPSPrevidenciario", receita, ano),
            "servidores": _valor(itens, "ReceitaDeContribuicoesDosSeguradosPrevidenciario", receita, ano),
            "governo": _valor(itens, "ReceitaDeContribuicoesPatronalPrevidenciario", receita, ano),
            "beneficios": _valor(itens, "TotalDasDespesasRPPSPrevidenciario", despesa, ano)}


def ler_inss(itens: list[dict]) -> dict:
    """Anexo 14 (o resumo): o INSS."""
    return {"contribuicao": _valor(itens, "ReceitasPrevidenciariasRealizadasRGPSDemonstrativoSimplificado", "Até o Bimestre"),
            "beneficios": _valor(itens, "DespesasPrevidenciariasLiquidadasRGPSDemonstrativoSimplificado", "Até o Bimestre")}


def baixar_protecao(ultimo: int, antes: dict) -> dict:
    """A série da contribuição e da despesa (anos anotados à mão + anexo 4.3) e a comparação do último ano."""
    anos = list(antes["anos"])
    serie = {k: list(antes[k]) for k in ("contribuicao", "pensoes", "inativos")}
    for ano in range(PRIMEIRO_ANO_ANEXO_43, ultimo + 1):
        m = ler_militares(_rreo(ano, "RREO-Anexo 04.3"), ano)
        anos.append(ano)
        for k in serie:
            serie[k].append(m[k])
    militares = {"contribuicao": serie["contribuicao"][-1], "beneficios": round(serie["pensoes"][-1] + serie["inativos"][-1], 2)}
    comparacao = {"ano": ultimo, "inss": ler_inss(_rreo(ultimo, "RREO-Anexo 14")),
                  "civis": ler_civis(_rreo(ultimo, "RREO-Anexo 04.2"), ultimo), "militares": militares}
    return {"anos": anos, **serie, "comparacao": comparacao}


# ---------------------------------------------------------------------------------------------------------------
# 3. A folha: quantos são e quanto recebem


def _folha(zf: zipfile.ZipFile) -> tuple[dict[str, dict], dict[str, float], dict[str, float]]:
    """({id: primeira linha do cadastro}, {id: remuneração bruta do mês}, {id: desconto para a pensão militar}) de um zip."""
    cadastro: dict[str, dict] = {}
    for r in _linhas(zf, "_Cadastro.csv"):
        cadastro.setdefault(r.get("Id_SERVIDOR_PORTAL") or "", r)
    bruto: dict[str, float] = defaultdict(float)
    desconto: dict[str, float] = defaultdict(float)
    for r in _linhas(zf, "_Remuneracao.csv"):
        i = r.get("Id_SERVIDOR_PORTAL") or ""
        bruto[i] += _num(r.get("REMUNERAÇÃO BÁSICA BRUTA (R$)"))
        desconto[i] += abs(_num(r.get("PENSÃO MILITAR (R$)")))   # vem negativo no arquivo
    return cadastro, bruto, desconto


def paga(i: str, aliquota: float, bruto: dict[str, float], desconto: dict[str, float]) -> bool:
    """Se o desconto para a pensão militar da pessoa é a alíquota dada (em % do bruto, com a folga)."""
    return bruto.get(i, 0.0) > 0 and abs(100 * desconto.get(i, 0.0) / bruto[i] - aliquota) <= FOLGA_ALIQUOTA


def _resumo(ids, bruto: dict[str, float]) -> dict:
    """Quantas pessoas, quanto receberam no mês (R$ milhões) e quanto recebeu a do meio (R$)."""
    valores = [bruto.get(i, 0.0) for i in ids]
    pagos = [v for v in valores if v > 0]
    return {"n": len(valores), "bruto": round(sum(valores) / 1e6, 1), "mediana": round(statistics.median(pagos)) if pagos else 0}


def tipo_de_pensao(tipo: str) -> str:
    t = _normal(tipo)
    if t == "filha":
        return "filha"
    if "njuge" in t or t.startswith(("viuv", "vi va")):
        return "conjuge"
    return "companheiro" if t.startswith("companheir") else "outros"


def somar_ativa(cadastro: dict[str, dict], bruto: dict[str, float], desconto: dict[str, float]) -> dict:
    por_posto: dict[str, list[str]] = defaultdict(list)
    de_cargo = {cargo: nome for nome, _, cargos in POSTOS for cargo in cargos}
    por_forca: Counter = Counter()
    fora: Counter = Counter()
    for i, r in cadastro.items():
        cargo = _normal(r.get("DESCRICAO_CARGO"))
        if cargo in de_cargo:
            por_posto[de_cargo[cargo]].append(i)
        else:
            fora[cargo] += 1
        por_forca[forca_de(r.get("ORG_LOTACAO") or "")] += 1
    postos = [{"nome": nome, "grupo": grupo, **_resumo(por_posto[nome], bruto)} for nome, grupo, _ in POSTOS]
    for p in postos:
        del p["bruto"]
    return {**_resumo(cadastro, bruto), "por_forca": {i: por_forca[i] for i, _, _ in FORCAS},
            "soldados": sum(p["n"] for p in postos if p["nome"] in SOLDADOS),
            "recrutas": next(p["n"] for p in postos if p["nome"] == "Recruta"),
            "mantem_regra": sum(paga(i, ALIQUOTA + ADICIONAL_REGRA_ANTIGA, bruto, desconto) for i in cadastro),
            "postos": postos, "outros_cargos": dict(fora.most_common(8))}


def somar_reserva(cadastro: dict[str, dict], bruto: dict[str, float], desconto: dict[str, float]) -> dict:
    de_cargo = {cargo: nome for nome, _, cargos in POSTOS for cargo in cargos}
    postos = Counter(de_cargo.get(_normal(r.get("DESCRICAO_CARGO")), "Outros") for r in cadastro.values())
    return {**_resumo(cadastro, bruto), "soldados": sum(postos[n] for n in SOLDADOS),
            "mantem_regra": sum(paga(i, ALIQUOTA + ADICIONAL_REGRA_ANTIGA, bruto, desconto) for i in cadastro),
            "postos": [[nome, n] for nome, n in postos.most_common(4) if nome != "Outros"]}


def somar_filhas(filhas: list[str], cadastro: dict[str, dict], bruto: dict[str, float], desconto: dict[str, float], filhos: int) -> dict:
    """As pensões pagas a filhas: quantas são vitalícias (pagam o adicional), quando começaram, de quanto são e de quantos militares vêm."""
    vitalicias = [i for i in filhas if paga(i, ALIQUOTA + ADICIONAL_FILHA_VITALICIA, bruto, desconto)]
    sao_vitalicias = set(vitalicias)
    anos, anos_vitalicias = Counter(), Counter()
    for i in filhas:
        data = (cadastro[i].get("DATA_INICIO_PENSAO") or "").strip()
        if len(data) == 10 and data[6:].isdigit():
            anos[int(data[6:])] += 1
            anos_vitalicias[int(data[6:])] += i in sao_vitalicias
    ultimo = max(anos) - 1 if anos else 0   # o ano da folha está pela metade: os anos completos vão até o anterior
    faixas = Counter(next(rot for rot, ate in FAIXAS_FILHAS if bruto.get(i, 0.0) < ate) for i in filhas if bruto.get(i, 0.0) > 0)
    # O instituidor é o militar que deixou a pensão. O nome e o CPF dele só servem para contar: não saem daqui.
    instituidores = {(cadastro[i].get("CPF_INSTITUIDOR_PENSAO"), cadastro[i].get("NOME_INSTITUIDOR_PENSAO")) for i in filhas}
    return {**_resumo(filhas, bruto), "vitalicias": _resumo(vitalicias, bruto), "filhos": filhos, "instituidores": len(instituidores),
            "desde_2001": sum(n for a, n in anos.items() if a >= 2001), "antes_2001": sum(n for a, n in anos.items() if a < 2001),
            "por_ano": [[a, anos[a], anos_vitalicias[a]] for a in range(ultimo - ANOS_RECENTES + 1, ultimo + 1)],
            "faixas": [[rot, faixas[rot]] for rot, _ in FAIXAS_FILHAS]}


def somar_pensoes(cadastro: dict[str, dict], bruto: dict[str, float], desconto: dict[str, float]) -> dict:
    por_tipo: dict[str, list[str]] = defaultdict(list)
    inicio: Counter = Counter()
    antes_1950 = filhos = 0
    for i, r in cadastro.items():
        por_tipo[tipo_de_pensao(r.get("TIPO_PENSAO") or "")].append(i)
        filhos += _normal(r.get("TIPO_PENSAO")) == "filho"
        data = (r.get("DATA_INICIO_PENSAO") or "").strip()   # "31/12/1987"
        if len(data) == 10 and data[6:].isdigit():
            ano = int(data[6:])
            inicio[next(rot for rot, de, ate in INICIOS if de <= ano <= ate)] += 1
            antes_1950 += ano < 1950
    return {**_resumo(cadastro, bruto), "tipos": [{"id": t, **_resumo(por_tipo[t], bruto)} for t in TIPOS_PENSAO],
            "inicio": [[rot, inicio[rot]] for rot, _, _ in INICIOS], "antes_1950": antes_1950,
            "filhas": somar_filhas(por_tipo["filha"], cadastro, bruto, desconto, filhos)}


def somar_mes(ano: int, mes: int) -> dict | None:
    """A folha de um mês, somada. None se o mês ainda não saiu (o Portal publica o zip vazio antes de publicar os dados)."""
    tmp = PASTA_FOLHA / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    partes = {}
    try:
        for chave, arquivo, somar in (("ativa", "Militares", somar_ativa), ("reserva", "Reserva_Reforma_Militares", somar_reserva),
                                      ("pensionistas", "Pensionistas_DEFESA", somar_pensoes)):
            zf = _zip(f"{ano}{mes:02d}_{arquivo}.zip", tmp)
            if zf is None:
                return None
            cadastro, bruto, desconto = _folha(zf)
            if len(cadastro) < 1000:
                return None
            partes[chave] = somar(cadastro, bruto, desconto)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # os zips têm nome e CPF parcial: não ficam no disco
    return {"mes": f"{ano}-{mes:02d}", **partes}


def baixar_folha(hoje: date, tentativas: int = 6) -> dict:
    """A folha do mês mais recente que o Portal já publicou; o resultado fica em data/raw/defesa/folha-v3-AAAA-MM.json."""
    ano, mes = hoje.year, hoje.month
    for _ in range(tentativas):
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
        cache = PASTA_FOLHA / f"folha-v3-{ano}-{mes:02d}.json"   # v3: com as vitalícias novas de cada ano
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        print(f"  folha de {mes:02d}/{ano}…", flush=True)
        folha = somar_mes(ano, mes)
        if folha:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(folha, ensure_ascii=False), encoding="utf-8")
            return folha
    raise ValueError(f"folha: nenhum dos últimos {tentativas} meses está publicado")


# ---------------------------------------------------------------------------------------------------------------
# 4. Os outros países


def ler_paises(linhas: list[dict], paises: set[str]) -> dict:
    """O gasto militar em % do PIB no ano mais recente em que o Brasil tem dado: posição, mediana e o G20."""
    anos = sorted({l["date"] for l in linhas if l["countryiso3code"] == "BRA" and l["value"] is not None})
    if not anos:
        raise ValueError("Banco Mundial: sem dado do Brasil")
    ano = anos[-1]
    valores = {l["countryiso3code"]: l["value"] for l in linhas
               if l["date"] == ano and l["value"] is not None and l["countryiso3code"] in paises}
    ordem = sorted(valores, key=lambda p: -valores[p])
    g20 = [[p, G20[p], round(valores[p], 2)] for p in ordem if p in G20]
    return {"ano": int(ano), "brasil": round(valores["BRA"], 2), "posicao": ordem.index("BRA") + 1, "total": len(ordem),
            "mediana": round(statistics.median(valores.values()), 2), "g20": g20,
            "posicao_g20": [p for p, _, _ in g20].index("BRA") + 1}


def baixar_paises(hoje: date) -> dict:
    consulta = f"format=json&per_page=20000&date={hoje.year - 4}:{hoje.year}"
    linhas = json.loads(_get(f"{URL_BANCO_MUNDIAL}/country/all/indicator/{INDICADOR}?{consulta}"))[1]
    cadastro = json.loads(_get(f"{URL_BANCO_MUNDIAL}/country?format=json&per_page=400"))[1]
    paises = {p["id"] for p in cadastro if p["region"]["value"] != "Aggregates"}   # sem "Mundo", "América Latina"…
    return ler_paises(linhas, paises)


# ---------------------------------------------------------------------------------------------------------------


def de_cada_cem(parte: float, total: float) -> float:
    return round(100 * parte / total, 1)


def conferir(doc: dict) -> list[str]:
    """Os erros do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    o, pr, pe, pa = doc["orcamento"], doc["protecao"], doc["pessoas"], doc["paises"]
    for j, ano in enumerate(o["anos"]):
        partes = sum(o[k][j] for k in ("ativa", "reserva", "pensoes", "civis_outros", "dia_a_dia", "investimento", "divida_outros"))
        if abs(partes - o["total"][j]) > 0.05:
            erros.append(f"orçamento {ano}: as partes somam {partes:.2f}, não {o['total'][j]}")
        if min(o[k][j] for k in ("ativa", "reserva", "pensoes", "civis_outros", "divida_outros")) <= 0:
            erros.append(f"orçamento {ano}: há uma parte zerada ou negativa (a ação de pessoal mudou de código?)")
    if abs(sum(f["gasto"] for f in o["forcas"]) - o["total"][-1]) > 0.1 * o["total"][-1]:
        erros.append("orçamento: as três forças ficam longe do total da Defesa")
    if len(pr["anos"]) != len(set(pr["anos"])) or pr["anos"] != sorted(pr["anos"]):
        erros.append("relatório do Tesouro: anos repetidos ou fora de ordem")
    comp = pr["comparacao"]
    for nome in ("inss", "civis", "militares"):
        if not 0 < comp[nome]["contribuicao"] < comp[nome]["beneficios"]:
            erros.append(f"relatório do Tesouro: a contribuição de {nome} não é menor que os benefícios")
    if abs(comp["civis"]["servidores"] + comp["civis"]["governo"] - comp["civis"]["contribuicao"]) > 0.05:
        erros.append("relatório do Tesouro: servidores + governo não somam a contribuição dos civis")
    if sum(t["n"] for t in pe["pensionistas"]["tipos"]) != pe["pensionistas"]["n"]:
        erros.append("folha: os tipos de pensão não somam o total de pensionistas")
    if sum(pe["ativa"]["por_forca"].values()) != pe["ativa"]["n"]:
        erros.append("folha: há militares na ativa fora das três forças")
    f = pe["pensionistas"]["filhas"]
    if f["n"] != pe["pensionistas"]["tipos"][0]["n"] or not 0 < f["vitalicias"]["n"] <= f["n"]:
        erros.append("folha: as filhas com pensão vitalícia não cabem no total de filhas")
    if f["desde_2001"] + f["antes_2001"] > f["n"] or sum(n for _, n in f["faixas"]) > f["n"]:
        erros.append("folha: os anos de início ou as faixas de valor das filhas passam do total")
    if any(not 0 <= v <= n for _, n, v in f["por_ano"]):
        erros.append("folha: há ano com mais pensões vitalícias novas que pensões novas")
    if not 0 < o["sem_divida"][-1] < o["uniao_sem_divida"][-1] or not any(m["cod"] == ORGAO_DEFESA for m in o["ministerios"]):
        erros.append("orçamento: a Defesa não aparece dentro do gasto federal sem a dívida")
    if any(p["n"] == 0 for p in pe["ativa"]["postos"]):
        erros.append("folha: há posto sem ninguém (o nome do cargo mudou no arquivo?)")
    if len(pa["g20"]) != len(G20):
        erros.append(f"Banco Mundial: {len(pa['g20'])} países do G20 com dado, não {len(G20)}")
    return erros


def _milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def resumo(doc: dict) -> str:
    o, pr, pe, pa = doc["orcamento"], doc["protecao"], doc["pessoas"], doc["paises"]
    m = pr["comparacao"]["militares"]
    fora = pe["reserva"]["n"] + pe["pensionistas"]["n"]
    return (f"{o['anos'][-1]}: Defesa pagou R$ {o['total'][-1]} bi; pessoal {de_cada_cem(o['pessoal'][-1], o['total'][-1])} de cada "
            f"R$ 100; ativa R$ {o['ativa'][-1]} bi, reserva R$ {o['reserva'][-1]} bi, pensões R$ {o['pensoes'][-1]} bi, "
            f"investimento R$ {o['investimento'][-1]} bi\n"
            f"  Tesouro {pr['anos'][-1]}: contribuição R$ {m['contribuicao']} bi de R$ {m['beneficios']} bi "
            f"({de_cada_cem(m['contribuicao'], m['beneficios'])} de cada R$ 100)\n"
            f"  folha de {pe['mes']}: {_milhar(pe['ativa']['n'])} na ativa, {_milhar(fora)} fora dela "
            f"({_milhar(pe['pensionistas']['tipos'][0]['n'])} pensionistas filhas)\n"
            f"  {pa['ano']}: {pa['brasil']}% do PIB, {pa['posicao']}º de {pa['total']} países, {pa['posicao_g20']}º do G20")


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    p.add_argument("--sem-folha", action="store_true", help="não baixa a folha do Portal: fica a do último mês guardado")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    hoje = date.today()
    manual = json.loads(MANUAL.read_text(encoding="utf-8"))
    anterior = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else None
    ultimo = hoje.year - 1   # o último ano fechado
    partes = {}
    passos = [("orcamento", lambda: baixar_orcamento(list(range(PRIMEIRO_ANO, ultimo + 1)))),
              ("protecao", lambda: baixar_protecao(ultimo, manual["protecao_antes"])),
              ("paises", lambda: baixar_paises(hoje))]
    if not args.sem_folha:
        passos.append(("pessoas", lambda: baixar_folha(hoje)))
    for chave, baixar in passos:
        try:
            partes[chave] = baixar()
        except (urllib.error.URLError, OSError, ValueError, KeyError, Bloqueado, zipfile.BadZipFile) as erro:
            if not anterior:
                raise
            print(f"  aviso: {chave} falhou ({erro}); mantendo a da cópia versionada", flush=True)
    falta = [k for k in ("orcamento", "protecao", "pessoas", "paises") if k not in partes and not anterior]
    if falta:
        raise SystemExit(f"defesa: sem {falta} e sem cópia versionada para completar (rode sem --sem-folha)")
    doc = {"fonte": FONTE, "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           **{k: partes.get(k) or anterior[k] for k in ("orcamento", "protecao", "pessoas", "paises")}, "regras": manual["regras"]}
    # Os cargos que ficaram fora da figura dos postos (alunos, cadetes, generais de duas estrelas ou mais): só para conferir.
    fora = doc["pessoas"]["ativa"].pop("outros_cargos", None)
    if fora:
        print("  cargos da ativa fora da figura dos postos:", ", ".join(f"{k} ({v})" for k, v in fora.items()), flush=True)
    erros = conferir(doc)
    if erros:
        aviso = "defesa: as contas não fecham:\n  " + "\n  ".join(erros)
        if not anterior:
            raise SystemExit(aviso)
        print(f"  aviso: {aviso}\n  mantendo a cópia versionada", flush=True)
        copiar_referencia()
        raise SystemExit(1)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
