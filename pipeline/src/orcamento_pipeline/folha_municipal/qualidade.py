"""Conferência de qualidade da folha municipal publicada (politicos.csv): só lê, não corrige nada.

    uv run --project pipeline python -m orcamento_pipeline.folha_municipal.qualidade \
        --dados <pasta com politicos.csv e estado.csv> [--saida pipeline/referencia/folha-municipal] [--bruto data/raw]

Grava `qualidade.csv` (um caso por linha) e `qualidade-resumo.json` (contagens por tipo e por robô) na pasta de saída.
O relatório em texto (`qualidade.md`) é escrito à mão a partir desses dois.

Fontes de comparação:
- População: Censo 2022 (data/raw/ibge/censo-2022-populacao-municipios.json).
- Eleitos de 2024: data/raw/tse/consulta_cand_2024.zip (só cargo, nome, nome de urna e resultado; nada de CPF).
- Tetos: subsídio do deputado federal e do ministro do STF (DL 172/2022 e Lei 14.520/2023), por competência.

Nenhuma coluna de dado pessoal é guardada nem impressa: a busca por CPF/PIS só conta quantas células batem.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import statistics
import unicodedata
import zipfile
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from ..cidades import RAIZ

BRUTO = RAIZ / "data" / "raw"   # --bruto muda (num worktree, aponte para o data/raw do checkout principal)
POPULACAO = "ibge/censo-2022-populacao-municipios.json"
TSE_2024 = "tse/consulta_cand_2024.zip"
TSE_MUNICIPIOS = "tse/municipios_brasileiros_tse.csv"

ULTIMO_MES = "2026-11"   # último mês fechado na 10ª publicação (dez/2026 ainda está em curso)
MES_CORRENTE = "2026-12"


def subsidio_federal(comp: str) -> float:
    """Subsídio do deputado federal = ministro do STF (DL 172/2022; Lei 14.520/2023)."""
    if comp >= "2025-02":
        return 46366.19
    if comp >= "2024-02":
        return 44008.52
    if comp >= "2023-04":
        return 41650.92
    if comp >= "2023-01":
        return 39293.32
    return 39293.32  # antes de 2023 o teto era menor (33.763,00); usar o de 2023 é folgado de propósito


def pct_vereador(pop: int) -> float:
    """CF art. 29, VI: teto do subsídio do vereador em % do subsídio do deputado estadual."""
    if pop <= 10_000:
        return 0.20
    if pop <= 50_000:
        return 0.30
    if pop <= 100_000:
        return 0.40
    if pop <= 300_000:
        return 0.50
    if pop <= 500_000:
        return 0.60
    return 0.75


_FAIXAS_VEREADORES = [  # CF art. 29, IV (EC 58/2009): população até X -> no máximo N vereadores
    (15_000, 9), (30_000, 11), (50_000, 13), (80_000, 15), (120_000, 17), (160_000, 19), (300_000, 21),
    (450_000, 23), (600_000, 25), (750_000, 27), (900_000, 29), (1_050_000, 31), (1_200_000, 33),
    (1_350_000, 35), (1_500_000, 37), (1_800_000, 39), (2_400_000, 41), (3_000_000, 43), (4_000_000, 45),
    (5_000_000, 47), (6_000_000, 49), (7_000_000, 51), (8_000_000, 53),
]


def max_vereadores(pop: int) -> int:
    for lim, n in _FAIXAS_VEREADORES:
        if pop <= lim:
            return n
    return 55


def teto_vereador(pop: int, comp: str) -> float:
    # o deputado estadual ganha no máximo 75% do federal; usar o máximo deixa o teto folgado (sem falso positivo)
    return round(pct_vereador(pop) * 0.75 * subsidio_federal(comp), 2)


def norm(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_PARTICULAS = {"DA", "DE", "DO", "DAS", "DOS", "E", "D"}


def tokens(nome: str) -> list[str]:
    return [t for t in norm(nome).split() if t not in _PARTICULAS]


def mesmo_nome(a: str, b: str) -> bool:
    """Nome da folha × nome do TSE. Folhas cortam e abreviam; o TSE traz o nome completo."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    sa, sb = set(ta), set(tb)
    menor = sa if len(sa) <= len(sb) else sb
    # todos os nomes de um dentro do outro, com pelo menos dois nomes
    if len(menor) >= 2 and menor <= (sa | sb) and len(sa & sb) >= min(len(sa), len(sb)):
        return True
    # mesmo primeiro nome e mesmo último sobrenome (ou o último de um no meio do outro)
    if ta[0] == tb[0] and (ta[-1] == tb[-1] or ta[-1] in sb or tb[-1] in sa) and len(sa & sb) >= 2:
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.88


def indice_nomes(nomes) -> dict:
    """Índice rápido (nome inteiro e par primeiro+último nome) para comparar muitas cidades."""
    idx = {"nomes": set(), "pares": set()}
    for n in nomes:
        t = tokens(n)
        if t:
            idx["nomes"].add(" ".join(t))
            idx["pares"].add((t[0], t[-1]))
    return idx


def bate(nome: str, idx: dict) -> bool:
    t = tokens(nome)
    return bool(t) and (" ".join(t) in idx["nomes"] or (t[0], t[-1]) in idx["pares"])


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (s * 10) % 11 % 10
        if dv != int(d[n]):
            return False
    return True


def pis_valido(d: str) -> bool:
    if len(d) != 11 or d == d[0] * 11:
        return False
    pesos = [3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    r = 11 - sum(int(d[i]) * pesos[i] for i in range(10)) % 11
    return (0 if r in (10, 11) else r) == int(d[10])


def mes_seguinte(c: str) -> str:
    a, m = int(c[:4]), int(c[5:7])
    return f"{a + (m == 12)}-{(m % 12) + 1:02d}"


def meses_entre(a: str, b: str) -> list[str]:
    out = [a]
    while out[-1] < b:
        out.append(mes_seguinte(out[-1]))
    return out


def num(v: str) -> float | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return float("nan")


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def brl(v: float | None) -> str:
    if v is None:
        return "vazio"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def carregar_populacao(bruto: Path) -> dict[str, int]:
    d = json.loads((bruto / POPULACAO).read_text())
    return {s["localidade"]["id"]: int(s["serie"]["2022"]) for s in d[0]["resultados"][0]["series"]}


def carregar_tse(bruto: Path) -> dict[str, dict[str, list[tuple[str, str, str]]]]:
    """ibge -> cargo -> [(nome, urna, resultado)]. Lê só as colunas sem dado pessoal sensível."""
    # a tabela TSE→IBGE tem códigos trocados (ex.: Lagoa Real/BA aponta para o IBGE de Laje); quando o nome do
    # Censo para o código não bate com o nome do TSE e o nome existe no Censo, vale o código do Censo
    d = json.loads((bruto / POPULACAO).read_text())
    censo = {s["localidade"]["id"]: s["localidade"]["nome"] for s in d[0]["resultados"][0]["series"]}
    por_nome = {(norm(n.rsplit(" - ", 1)[0]), n.rsplit(" - ", 1)[1]): i for i, n in censo.items()}
    tse_ibge = {}
    with (bruto / TSE_MUNICIPIOS).open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cod = r["codigo_ibge"]
            nome_censo = norm(censo.get(cod, " - ").rsplit(" - ", 1)[0])
            if nome_censo != norm(r["nome_municipio"]) and (norm(r["nome_municipio"]), r["uf"]) in por_nome:
                cod = por_nome[(norm(r["nome_municipio"]), r["uf"])]
            tse_ibge[r["codigo_tse"].zfill(5)] = cod
    out: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    with zipfile.ZipFile(bruto / TSE_2024) as z, z.open("consulta_cand_2024_BRASIL.csv") as raw:
        leitor = csv.reader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter=";")
        cab = next(leitor)
        i = {c: cab.index(c) for c in ("SG_UE", "DS_CARGO", "NM_CANDIDATO", "NM_URNA_CANDIDATO", "DS_SIT_TOT_TURNO")}
        for r in leitor:
            ibge = tse_ibge.get(r[i["SG_UE"]].zfill(5))
            if ibge:
                out[ibge][r[i["DS_CARGO"]]].append((r[i["NM_CANDIDATO"]], r[i["NM_URNA_CANDIDATO"]],
                                                    r[i["DS_SIT_TOT_TURNO"]]))
    return out


def eleito(res: str) -> bool:
    return res.startswith("ELEITO")


class Casos:
    def __init__(self):
        self.linhas: list[dict] = []

    def add(self, o: dict, tipo: str, detalhe: str, gravidade: str, nome: str = "", competencia: str = "",
            peso: float = 0.0):
        self.linhas.append({
            "ibge": "" if o["ibge"].startswith("?") else o["ibge"], "uf": o["uf"], "municipio": o["municipio"], "orgao": o["orgao"],
            "empresa": o["empresa"], "nome": nome, "competencia": competencia, "tipo": tipo,
            "detalhe": detalhe, "gravidade": gravidade, "_peso": peso, "_fonte": o.get("fonte", ""),
        })


GRAV = {"alta": 0, "media": 1, "baixa": 2}


def conferir(dados: Path, saida: Path, bruto: Path = BRUTO) -> dict:
    pop = carregar_populacao(bruto)
    with (dados / "politicos.csv").open(encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    with (dados / "estado.csv").open(encoding="utf-8") as f:
        estado = list(csv.DictReader(f))
    casos = Casos()

    # ---------- 0. formato e dado pessoal ----------
    n_cpf = n_pis = n_mascara = n_data = n_banco = 0
    colunas_pessoais: Counter = Counter()
    re_digitos = re.compile(r"(?<!\d)(\d{3}\.?\d{3}\.?\d{3}-?\d{2})(?!\d)")
    re_mascara = re.compile(r"[*xX#]{2,}[.\d*xX#-]{6,}|\d{3}\.\*{3}\.\*{3}-\d{2}|\*{3}\.\d{3}\.\d{3}-\*{2}")
    re_data = re.compile(r"(?<!\d)(0?[1-9]|[12]\d|3[01])[/.-](0?[1-9]|1[0-2])[/.-](19|20)\d{2}(?!\d)")
    re_banco = re.compile(r"\b(AG[EÊ]NCIA|AG\.?\s*\d|CONTA\s*(CORRENTE|N|\d)|BANCO\s|PIX)\b", re.I)
    for r in linhas:
        for col, v in r.items():
            if col == "fonte" or not v:
                continue
            for m in re_digitos.finditer(v):
                d = re.sub(r"\D", "", m.group(1))
                if cpf_valido(d):
                    n_cpf += 1
                    colunas_pessoais[col] += 1
                elif pis_valido(d):
                    n_pis += 1
                    colunas_pessoais[col] += 1
            if re_mascara.search(v):
                n_mascara += 1
                colunas_pessoais[col + " (máscara)"] += 1
            if col not in ("competencia", "coletado_em") and re_data.search(v):
                n_data += 1
                colunas_pessoais[col + " (data)"] += 1
            if col in ("nome", "cargo", "situacao") and re_banco.search(v):
                n_banco += 1
                colunas_pessoais[col + " (banco)"] += 1
    pessoal = {"cpf_valido": n_cpf, "pis_valido": n_pis, "cpf_mascarado": n_mascara, "data": n_data,
               "banco": n_banco, "colunas": dict(colunas_pessoais)}

    # ---------- agrupar por órgão ----------
    por_orgao: dict[tuple, list[dict]] = defaultdict(list)
    for r in linhas:
        if not r["ibge"]:   # sem código: chave própria para não misturar cidades
            r["ibge"] = f"?{r['uf']}-{r['municipio']}"
        r["_b"] = num(r["bruto"])
        r["_l"] = num(r["liquido"])
        r["_n"] = norm(r["nome"])
        por_orgao[(r["ibge"], r["orgao"])].append(r)

    def info(chave):
        r0 = por_orgao[chave][0]
        return {k: r0[k] for k in ("ibge", "uf", "municipio", "orgao", "empresa", "fonte")}

    # formato
    for chave, rs in por_orgao.items():
        o = info(chave)
        ruins = [r for r in rs if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", r["competencia"] or "")]
        if ruins:
            casos.add(o, "competencia_invalida", f"{len(ruins)} linhas com competência fora do formato AAAA-MM",
                      "alta", peso=len(ruins))
        nan = [r for r in rs if (r["_b"] is not None and r["_b"] != r["_b"]) or (r["_l"] is not None and r["_l"] != r["_l"])]
        if nan:
            casos.add(o, "valor_nao_numerico", f"{len(nan)} linhas com bruto/líquido que não é número", "alta")
        if not o["ibge"] or o["ibge"] not in pop:
            vazio = o["ibge"].startswith("?")
            casos.add(o, "ibge_invalido", ("sem código IBGE: o site não acha a cidade" if vazio else
                                           f"código IBGE {o['ibge']} não existe no Censo 2022 (município novo?)"),
                      "alta" if vazio else "baixa", peso=len(rs))
        lixo = [r for r in rs if re.search(r"\b(SUBSIDIOS?|SALARIO|PROVENTOS|VENCIMENTOS?|LIQUIDO|BRUTO)\b", r["_n"])]
        if lixo:
            casos.add(o, "nome_com_lixo", f"{len(lixo)} linhas com palavra de coluna no nome (ex.: "
                      f"{lixo[0]['nome'][:50]!r}): o robô juntou colunas; confira os valores", "alta",
                      nome=lixo[0]["nome"], competencia=lixo[0]["competencia"], peso=len(lixo))
        tam = Counter(len(r["nome"].strip()) for r in rs if r["nome"].strip())
        if tam:
            t_comum, n_comum = tam.most_common(1)[0]
            if t_comum <= 12 and n_comum >= 0.5 * sum(tam.values()) and len({r["_n"] for r in rs}) >= 5:
                casos.add(o, "nome_cortado", f"{n_comum} linhas com o nome cortado em {t_comum} letras (ex.: "
                          f"{rs[0]['nome']!r}): o site não consegue mostrar nem casar o nome", "media",
                          nome=rs[0]["nome"], peso=n_comum)
        vazios = [r for r in rs if not r["_n"]]
        if vazios:
            mand_vazio = ", ".join(sorted({r["mandato"] for r in vazios}))
            casos.add(o, "nome_vazio", f"{len(vazios)} linhas sem nome ({mand_vazio}): o robô não leu a coluna do "
                      "nome ou o portal esconde", "alta",
                      competencia=vazios[0]["competencia"], peso=len(vazios))
        if r_ruim := [r for r in rs if r["_n"] and (len(r["_n"].split()) < 2 or re.search(r"\d", r["nome"])
                      or re.search(r"\b(VEREADORA?|PREFEITO|TOTAL|SUPLENTE)\b", r["_n"]))]:
            nomes = sorted({r["nome"] for r in r_ruim})
            casos.add(o, "nome_invalido", f"{len(r_ruim)} linhas com nome curto, com número ou com cargo no nome "
                      f"(ex.: {nomes[0][:40]!r})", "baixa", nome=nomes[0])

    # ---------- 4. cobertura no tempo ----------
    for chave, rs in por_orgao.items():
        o = info(chave)
        comps = sorted({r["competencia"] for r in rs if re.fullmatch(r"\d{4}-\d{2}", r["competencia"] or "")})
        if not comps:
            continue
        ult = comps[-1]
        futuros = [c for c in comps if c > MES_CORRENTE]
        if futuros:
            casos.add(o, "competencia_futura", f"competências depois de dez/2026: {', '.join(futuros)}", "alta",
                      competencia=futuros[0], peso=len(futuros))
        if MES_CORRENTE in comps:
            n12 = sum(1 for r in rs if r["competencia"] == MES_CORRENTE)
            casos.add(o, "competencia_mes_corrente", f"{n12} linhas em dez/2026, mês ainda em curso (13º ou folha "
                      "parcial?)", "baixa", competencia=MES_CORRENTE)
        if ult < "2025-01":
            casos.add(o, "so_mandato_anterior", f"órgão só tem meses até {ult}: nada do mandato 2025–2028", "alta",
                      competencia=ult, peso=len(rs))
        elif ult < "2026-09":
            casos.add(o, "parou_antes", f"último mês {ult}; a maioria vai até {ULTIMO_MES}", "media" if ult < "2026-06"
                      else "baixa", competencia=ult)
        recentes = [c for c in comps if "2025-01" <= c <= ULTIMO_MES]
        if len(recentes) >= 2:
            faltam = [c for c in meses_entre(recentes[0], recentes[-1]) if c not in recentes]
            if faltam:
                casos.add(o, "mes_faltando", f"{len(faltam)} meses faltando entre {recentes[0]} e {recentes[-1]}: "
                          f"{', '.join(faltam[:8])}{'…' if len(faltam) > 8 else ''}",
                          "media" if len(faltam) >= 3 else "baixa", competencia=faltam[0], peso=len(faltam))
        antigos = [r for r in rs if r["competencia"] < "2025-01"]
        if antigos and ult >= "2025-01":
            casos.add(o, "linhas_mandato_anterior", f"{len(antigos)} linhas antes de 2025 (mandato 2021–2024) junto "
                      "com as atuais: o site não deve somar como se fosse o mandato atual", "baixa",
                      competencia=min(r["competencia"] for r in antigos))

    # ---------- 2. valores implausíveis e 1. teto ----------
    acima_teto_sistematico: dict[tuple, list[dict]] = defaultdict(list)
    por_pessoa: dict[tuple, list[dict]] = defaultdict(list)
    for r in linhas:
        por_pessoa[(r["ibge"], r["orgao"], r["_n"], r["mandato"])].append(r)

    for (ibge, org, nome_n, mand), rs in por_pessoa.items():
        o = info((ibge, org))
        nome = rs[0]["nome"]
        rs.sort(key=lambda r: r["competencia"])
        brutos = [r["_b"] for r in rs if r["_b"] is not None and r["_b"] == r["_b"] and r["_b"] > 0]
        med = statistics.median(brutos) if brutos else None
        p = pop.get(ibge)

        # duplicadas no mesmo mês (risco de somar duas vezes)
        cont = Counter(r["competencia"] for r in rs)
        dup = sorted(c for c, n in cont.items() if n > 1)
        if dup:
            casos.add(o, "duas_linhas_no_mes", f"{len(dup)} meses com 2+ linhas da mesma pessoa ({', '.join(dup[:6])}"
                      f"{'…' if len(dup) > 6 else ''}); 13º/férias em folha separada ou repetição", "baixa",
                      nome=nome, competencia=dup[0], peso=len(dup))

        zero = [r for r in rs if r["_b"] is not None and r["_b"] == r["_b"] and r["_b"] <= 0]
        if zero:
            neg = [r for r in zero if r["_b"] < 0]
            todos = len(zero) == len(rs)
            casos.add(o, "bruto_zero_ou_negativo", f"{len(zero)} de {len(rs)} meses com bruto ≤ 0 ({len(neg)} "
                      f"negativos; pior {brl(min(r['_b'] for r in zero))} em "
                      f"{min(zero, key=lambda r: r['_b'])['competencia']})"
                      + ("; zero em todos os meses: licenciado (secretário) ou portal esconde" if todos and not neg
                         else ""),
                      "baixa" if todos and not neg else "media", nome=nome, competencia=zero[0]["competencia"], peso=len(zero))
        vazio = [r for r in rs if r["_b"] is None]
        if vazio:
            casos.add(o, "bruto_vazio", f"{len(vazio)} meses sem bruto", "baixa", nome=nome,
                      competencia=vazio[0]["competencia"], peso=len(vazio))
        baixo = [r for r in rs if r["_b"] is not None and 0 < r["_b"] < 500]
        if baixo:
            casos.add(o, "bruto_abaixo_500", f"{len(baixo)} meses com bruto entre 0 e R$ 500 (ex.: "
                      f"{brl(baixo[0]['_b'])} em {baixo[0]['competencia']}; mediana da pessoa {brl(med)})", "media",
                      nome=nome, competencia=baixo[0]["competencia"], peso=len(baixo))
        liq_maior = [r for r in rs if r["_b"] and r["_l"] is not None and r["_b"] > 0 and r["_l"] > r["_b"] * 1.01 + 1]
        if liq_maior:
            pior = max(liq_maior, key=lambda r: r["_l"] / r["_b"])
            casos.add(o, "liquido_maior_que_bruto", f"{len(liq_maior)} meses; pior {pior['competencia']}: bruto "
                      f"{brl(pior['_b'])}, líquido {brl(pior['_l'])}",
                      "alta" if pior["_l"] > 2 * pior["_b"] else "media", nome=nome,
                      competencia=pior["competencia"], peso=len(liq_maior))
        liq_zero = [r for r in rs if r["_l"] is not None and r["_l"] <= 0 and (r["_b"] or 0) > 0]
        if liq_zero:
            casos.add(o, "liquido_zero_ou_negativo", f"{len(liq_zero)} meses com bruto > 0 e líquido ≤ 0 "
                      f"(de {liq_zero[0]['competencia']} a {liq_zero[-1]['competencia']})", "media", nome=nome,
                      competencia=liq_zero[0]["competencia"], peso=len(liq_zero))

        # líquido que some a partir de um mês (o portal zera ou esconde; o robô grava vazio)
        com_liq = [r for r in rs if r["_l"] is not None]
        if com_liq and len(com_liq) < len(rs):
            ult_com = max(r["competencia"] for r in com_liq)
            depois = [r for r in rs if r["_l"] is None and r["competencia"] > ult_com]
            if len(depois) >= 2:
                casos.add(o, "liquido_some", f"tem líquido até {ult_com} e fica sem líquido em {len(depois)} meses "
                          f"depois ({depois[0]['competencia']} a {depois[-1]['competencia']}): o portal passou a "
                          "zerar ou esconder o líquido", "media", nome=nome, competencia=depois[0]["competencia"],
                          peso=len(depois))

        if med and len(brutos) >= 3:
            # erro de escala (vírgula/ponto, coluna errada): muito longe do normal da própria pessoa
            escala = [r for r in rs if r["_b"] and r["_b"] == r["_b"] and r["_b"] > 0
                      and (r["_b"] / med >= 15 or r["_b"] / med <= 1 / 15)]
            for r in escala:
                casos.add(o, "fora_de_escala", f"bruto {brl(r['_b'])} contra mediana {brl(med)} da pessoa "
                          f"({r['_b'] / med:.2f}×): vírgula, coluna ou pessoa errada?", "alta", nome=nome,
                          competencia=r["competencia"], peso=max(r["_b"] / med, med / r["_b"]))
            # saltos de um mês para o seguinte (fora de dez/jan, quando entra o 13º)
            ant = None
            saltos = []
            for r in rs:
                b = r["_b"]
                if b is None or b != b or b <= 0:
                    continue
                if ant and r["competencia"] == mes_seguinte(ant["competencia"]):
                    x = b / ant["_b"]
                    if (x >= 2.5 or x <= 0.4) and r["competencia"][5:] not in ("12", "01") and \
                            ant["competencia"][5:] not in ("12",):
                        saltos.append((ant, r, x))
                ant = r
            if saltos:
                a, r, x = max(saltos, key=lambda t: max(t[2], 1 / t[2]))
                casos.add(o, "salto_mes_a_mes", f"{len(saltos)} saltos ≥2,5× fora de dez/jan; maior: "
                          f"{a['competencia']} {brl(a['_b'])} → {r['competencia']} {brl(r['_b'])}", "baixa",
                          nome=nome, competencia=r["competencia"], peso=max(x, 1 / x))

        # teto
        if not p:
            continue
        razoes = []
        for r in rs:
            b = r["_b"]
            if b is None or b != b or b <= 0:
                continue
            teto = teto_vereador(p, r["competencia"]) if mand == "vereador" else subsidio_federal(r["competencia"])
            razoes.append((b / teto, r, teto))
        acima = [t for t in razoes if t[0] > 1]
        if not acima:
            continue
        base = f"teto do vereador para {fmt_int(p)} hab. (CF 29, VI)" if mand == "vereador" \
            else "teto do funcionalismo (subsídio do STF)"
        med_razao = statistics.median(t[0] for t in razoes)
        if med_razao > 1.02 and len(razoes) >= 2:
            pior = max(acima, key=lambda t: t[0])
            acima_teto_sistematico[(ibge, org)].append({
                "nome": nome, "cargo": rs[-1]["cargo"], "mand": mand, "med": med, "razao": med_razao,
                "teto": pior[2], "pior": pior[1], "n": len(acima), "de": len(razoes), "base": base})
        else:
            pior = max(acima, key=lambda t: t[0])
            r, teto = pior[1], pior[2]
            x = r["_b"] / med if med else 0
            mes = r["competencia"][5:]
            if 1.6 <= x <= 2.5 and mes in ("12", "01", "11", "06", "07"):
                motivo = "provável 13º no mês"
            elif 1.2 <= x < 1.6:
                motivo = "provável férias com 1/3 ou acerto"
            elif x >= 2.5:
                motivo = "acerto, rescisão ou verba somada (≥2,5× o normal)"
            else:
                motivo = "acerto, diferença ou verba indenizatória"
            grav = "media" if (pior[0] > 2 or x >= 2.5) else "baixa"
            meses = ", ".join(t[1]["competencia"] for t in acima[:6]) + ("…" if len(acima) > 6 else "")
            casos.add(o, "acima_teto_mes_isolado", f"{len(acima)} meses acima do {base} ({meses}); pior "
                      f"{r['competencia']}: {brl(r['_b'])} contra teto {brl(teto)}, normal da pessoa {brl(med)} "
                      f"({x:.2f}×): {motivo}", grav, nome=nome, competencia=r["competencia"], peso=pior[0])

    # teto todo mês: a Câmara inteira (subsídio fixado acima do teto) ou uma pessoa
    for (ibge, org), pessoas in acima_teto_sistematico.items():
        o = info((ibge, org))
        n_ver = len({r["_n"] for r in por_orgao[(ibge, org)] if r["mandato"] == "vereador"})
        vers = [x for x in pessoas if x["mand"] == "vereador"]
        outros = [x for x in pessoas if x["mand"] != "vereador"]
        if org == "camara" and len(vers) >= 3 and len(vers) >= n_ver / 2:
            razao = statistics.median(x["razao"] for x in vers)
            meds = statistics.median(x["med"] for x in vers)
            pior = max(vers, key=lambda x: x["pior"]["_b"] / x["teto"])
            pico = pior["pior"]["_b"] / pior["teto"]
            casos.add(o, "camara_acima_teto", f"{len(vers)} de {n_ver} vereadores ganham acima do {vers[0]['base']}"
                      f" todo mês: mediana {brl(meds)} contra teto {brl(vers[0]['teto'])} ({razao:.2f}×); maior mês "
                      f"{pior['pior']['competencia']} {brl(pior['pior']['_b'])} ({pico:.1f}× o teto). "
                      + ("Longe demais do teto: conferir se o robô soma verbas ou pega a coluna errada"
                         if razao > 1.5 or pico > 2.5 else "Pode ser o subsídio fixado acima do teto (assunto do "
                         "TCE) ou a faixa de população; dado provavelmente certo"),
                      "alta" if razao > 1.5 or pico > 2.5 else "media", nome=pior["nome"], competencia=pior["pior"]["competencia"],
                      peso=razao)
        else:
            outros = pessoas
        colegas = [statistics.median(v for v in (r["_b"] for r in por_orgao[(ibge, org)] if r["_n"] == n2)
                                     if v and v == v and v > 0) or 0
                   for n2 in {r["_n"] for r in por_orgao[(ibge, org)] if r["mandato"] == "vereador"
                              and r["_b"] and r["_b"] == r["_b"] and r["_b"] > 0}] if org == "camara" else []
        med_colegas = statistics.median(colegas) if colegas else 0
        for x in outros:
            presid = re.search(r"PRESID", norm(x["cargo"]))
            dobro = x["mand"] == "vereador" and med_colegas and 1.8 <= x["med"] / med_colegas <= 2.2
            if dobro:
                motivo, grav = (f"ganha o dobro dos colegas ({brl(med_colegas)}): presidente com representação de "
                                "100% (comum em PE); valor do portal, acima do teto"), "media"
            elif x["mand"] == "vereador" and presid and x["razao"] <= 1.5:
                motivo, grav = "presidente da Câmara: verba de representação acima do teto?", "media"
            elif x["mand"] != "vereador":
                motivo, grav = "prefeito/vice acima do subsídio do STF todo mês: conferir", "alta"
            else:
                motivo = "longe do teto: conferir coluna/verbas" if x["razao"] > 1.5 else \
                    "acima do teto todo mês: subsídio ilegal, faixa de população ou verba somada"
                grav = "alta" if x["razao"] > 1.5 else "media"
            casos.add(o, "acima_teto_todo_mes", f"{x['cargo']}: mediana {brl(x['med'])} acima do {x['base']} "
                      f"({x['razao']:.2f}×) em {x['n']} de {x['de']} meses; pior {x['pior']['competencia']} "
                      f"{brl(x['pior']['_b'])}: {motivo}", grav, nome=x["nome"],
                      competencia=x["pior"]["competencia"], peso=x["razao"])

    # bruto = líquido em quase tudo (coluna copiada?) e valores idênticos em órgãos de cidades diferentes
    for chave, rs in por_orgao.items():
        o = info(chave)
        com_ambos = [r for r in rs if r["_b"] and r["_l"] and r["_b"] == r["_b"] and r["_l"] == r["_l"] and r["_b"] > 0]
        if len(com_ambos) >= 12:
            iguais = sum(1 for r in com_ambos if abs(r["_b"] - r["_l"]) < 0.01)
            if iguais / len(com_ambos) >= 0.9:
                casos.add(o, "bruto_igual_liquido", f"{iguais} de {len(com_ambos)} linhas com bruto = líquido: o "
                          "portal só dá um valor ou o robô copia a mesma coluna", "media", peso=iguais)
        sem_liq = [r for r in rs if r["_l"] is None]
        if len(sem_liq) == len(rs) and len(rs) >= 6:
            casos.add(o, "sem_liquido", f"nenhuma das {len(rs)} linhas tem líquido", "baixa")

    # ---------- 3. pessoas e mandatos ----------
    tse = carregar_tse(bruto)
    idx_ver = {i: indice_nomes(n for n, u, res in d.get("VEREADOR", [])) for i, d in tse.items()}
    eleitos_pv = {i: [n for cg in ("PREFEITO", "VICE-PREFEITO") for n, u, res in d.get(cg, []) if eleito(res)]
                  for i, d in tse.items()}
    nome_cidade = {}
    for r in linhas:
        nome_cidade.setdefault(r["ibge"], f"{r['municipio']}/{r['uf']}")
    with (bruto / TSE_MUNICIPIOS).open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            nome_cidade.setdefault(r["codigo_ibge"], f"{r['nome_municipio'].title()}/{r['uf']}")
    for chave, rs in por_orgao.items():
        ibge, org = chave
        o = info(chave)
        p = pop.get(ibge)
        por_mes: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
        for r in rs:
            # quem não recebeu no mês (licenciado, secretário) não ocupa a cadeira
            if r["_b"] is None or r["_b"] != r["_b"] or r["_b"] > 0:
                por_mes[r["competencia"]][r["mandato"]].add(r["_n"])

        # cargo trocado de órgão
        if org == "camara":
            ex = [r for r in rs if r["mandato"] != "vereador"]
            if ex:
                casos.add(o, "cargo_no_orgao_errado", f"{len(ex)} linhas de prefeito/vice na folha da Câmara "
                          f"(ex.: {ex[0]['cargo']}); o link da Câmara pode ser o da prefeitura", "alta",
                          nome=ex[0]["nome"], competencia=ex[0]["competencia"], peso=len(ex))
        else:
            ex = [r for r in rs if r["mandato"] == "vereador"]
            if ex:
                cam = por_orgao.get((ibge, "camara"), [])
                nomes_cam = {r["_n"] for r in cam}
                em_dobro = {r["_n"] for r in ex} & nomes_cam
                casos.add(o, "cargo_no_orgao_errado", f"{len(ex)} linhas de vereador na folha da prefeitura "
                          f"({len({r['_n'] for r in ex})} pessoas"
                          + (f"; {len(em_dobro)} também na Câmara: risco de contar em dobro)" if em_dobro else ")"),
                          "alta" if em_dobro else "media", nome=ex[0]["nome"], competencia=ex[0]["competencia"],
                          peso=len(ex))

        recentes = {c: v for c, v in por_mes.items() if "2025-01" <= c <= ULTIMO_MES}
        # número de vereadores
        cadeiras = len({norm(n) for n, u, res in tse.get(ibge, {}).get("VEREADOR", []) if eleito(res)})
        if org == "camara" and p and recentes:
            mx = cadeiras or max_vereadores(p)
            ref = f"a Câmara tem {mx} cadeiras (eleitos de 2024 no TSE)" if cadeiras else \
                f"o máximo para {fmt_int(p)} hab. é {mx} (CF 29, IV)"
            contagens = {c: len(v["vereador"]) for c, v in recentes.items() if v["vereador"]}
            if contagens:
                c_max = max(contagens, key=contagens.get)
                n_max = contagens[c_max]
                mediana = statistics.median(contagens.values())
                if mediana > mx:
                    casos.add(o, "vereadores_acima_do_maximo", f"mediana de {mediana:g} vereadores por mês (até "
                              f"{n_max} em {c_max}) e {ref}: servidores, suplentes ou nomes repetidos com grafias "
                              "diferentes", "alta" if mediana > mx + 1 else "media", competencia=c_max,
                              peso=mediana / mx)
                elif n_max > mx + 2:
                    casos.add(o, "vereadores_acima_do_maximo", f"{n_max} vereadores em {c_max} ({ref}; "
                              f"mediana {mediana:g}): suplentes no mês da troca ou linhas a mais", "baixa",
                              competencia=c_max, peso=n_max / mx)
                if mediana < min(5, mx):
                    casos.add(o, "poucos_vereadores", f"mediana de {mediana:g} vereadores por mês (a Câmara tem "
                              f"{mx} cadeiras): coleta parcial ou só a Mesa", "media", competencia=min(contagens),
                              peso=5 - mediana)

        # prefeitos por mês
        if org == "prefeitura" and recentes:
            dois = {c: v["prefeito"] for c, v in recentes.items() if len(v["prefeito"]) > 1}
            if dois:
                c0 = min(dois)
                casos.add(o, "mais_de_um_prefeito", f"{len(dois)} meses com 2+ prefeitos (ex.: {c0}: "
                          f"{len(dois[c0])} nomes): substituição, interino ou mandato antigo junto", "media",
                          competencia=c0, peso=len(dois))
            tem_pref = any(v["prefeito"] for v in recentes.values())
            tem_vice = any(v["vice-prefeito"] for v in recentes.values())
            if not tem_pref:
                casos.add(o, "prefeitura_sem_prefeito", "prefeitura com dados em 2025–2026 mas sem nenhum mês de "
                          "prefeito", "media")
            if not tem_vice:
                casos.add(o, "prefeitura_sem_vice", "nenhum mês de vice-prefeito em 2025–2026 (cidade sem vice, "
                          "vice sem subsídio ou robô não achou o cargo)", "baixa")

        # TSE 2024
        cand = tse.get(ibge)
        if not cand:
            continue
        pv_eleitos = [(n, u) for cg in ("PREFEITO", "VICE-PREFEITO") for n, u, res in cand.get(cg, []) if eleito(res)]
        pv_todos = [(n, u, res) for cg in ("PREFEITO", "VICE-PREFEITO") for n, u, res in cand.get(cg, [])]
        ver_todos = cand.get("VEREADOR", [])
        vistos = set()
        for r in rs:
            if r["mandato"] == "vereador" or r["competencia"] < "2025-02" or r["competencia"] > MES_CORRENTE:
                continue
            if r["_n"] in vistos or not r["_n"]:
                continue
            vistos.add(r["_n"])
            if any(mesmo_nome(r["nome"], n) or mesmo_nome(r["nome"], u) for n, u in pv_eleitos):
                continue
            # o eleito aparece em algum mês do órgão? então é troca (interino, licença), não mandato antigo
            eleito_aparece = any(x["mandato"] != "vereador" and x["competencia"] >= "2025-01" and
                                 any(mesmo_nome(x["nome"], n) for n, u in pv_eleitos) for x in rs)
            meses = sorted(x["competencia"] for x in rs if x["_n"] == r["_n"] and x["competencia"] >= "2025-02")
            perdeu = [res for n, u, res in pv_todos if mesmo_nome(r["nome"], n)]
            vereador = [res for n, u, res in ver_todos if eleito(res) and mesmo_nome(r["nome"], n)]
            chave_nome = " ".join(tokens(r["nome"]))
            outra = [nome_cidade.get(i2, i2) for i2, nms in eleitos_pv.items()
                     if i2[:2] == ibge[:2] and i2 != ibge and chave_nome in {" ".join(tokens(n)) for n in nms}]
            if outra:
                det = (f"{r['cargo']} em {meses[0]}–{meses[-1]} ({len(meses)} meses) é o eleito de 2024 em "
                       f"{', '.join(outra[:2])}: link ou IBGE trocado entre cidades")
                grav = "alta"
            elif perdeu and all(res == "#NULO" for res in perdeu):
                det = (f"{r['cargo']} em {meses[0]}–{meses[-1]} ({len(meses)} meses) teve os votos de 2024 como "
                       "#NULO no TSE (candidatura sub judice na data do arquivo): provável eleito que assumiu "
                       "por decisão judicial; dado provavelmente certo")
                grav = "baixa"
            elif perdeu:
                det = (f"{r['cargo']} em {meses[0]}–{meses[-1]} ({len(meses)} meses) foi candidato em 2024 e não se "
                       "elegeu" + ("; os eleitos não aparecem em nenhum mês: eleição anulada e suplementar (comum), "
                                   "cassação ou mandato antigo; conferir no TSE" if not eleito_aparece
                                   else "; o eleito aparece em outros meses"))
                grav = "media"
            elif vereador:
                det = (f"{r['cargo']} em {meses[0]}–{meses[-1]} ({len(meses)} meses) é vereador eleito em 2024: "
                       "presidente da Câmara no cargo (interino) ou cargo trocado")
                grav = "media"
            else:
                det = (f"{r['cargo']} em {meses[0]}–{meses[-1]} ({len(meses)} meses) não está entre os eleitos de "
                       "2024: mandato antigo, eleição suplementar, interino ou nome diferente do registro")
                grav = "media"
            casos.add(o, "prefeito_nao_eleito_2024", det, grav, nome=r["nome"], competencia=meses[0], peso=len(meses))

        if org == "camara":
            nomes = {r["_n"]: r["nome"] for r in rs if r["mandato"] == "vereador" and "2025-02" <= r["competencia"] <= MES_CORRENTE}
            if len(nomes) >= 5:
                fora = [nm for nm in nomes.values() if not any(mesmo_nome(nm, n) for n, u, res in ver_todos)]
                if len(fora) / len(nomes) >= 0.5:
                    casos.add(o, "vereadores_nao_batem_tse", f"{len(fora)} de {len(nomes)} vereadores de 2025–2026 "
                              "não foram nem candidatos a vereador em 2024 na cidade: Câmara errada, mandato antigo "
                              "ou nomes trocados", "alta", nome=fora[0], peso=len(fora) / len(nomes))
                    # de qual cidade do mesmo estado são esses nomes?
                    melhor = max(((sum(bate(n, idx_ver[i2]) for n in nomes.values()), i2) for i2 in idx_ver
                                  if i2[:2] == ibge[:2] and i2 != ibge), default=(0, None))
                    if melhor[0] >= len(nomes) / 2:
                        casos.linhas[-1]["detalhe"] += (f". Os nomes são os da Câmara de {nome_cidade.get(melhor[1], melhor[1])}"
                                                        f" ({melhor[0]} de {len(nomes)}): links trocados")
                elif len(fora) / len(nomes) >= 0.25:
                    casos.add(o, "vereadores_nao_batem_tse", f"{len(fora)} de {len(nomes)} vereadores de 2025–2026 "
                              "não aparecem entre os candidatos de 2024 (nome de registro diferente?)", "baixa",
                              nome=fora[0], peso=len(fora) / len(nomes))
                # um mês com os vereadores de outra cidade
                if len(fora) / len(nomes) < 0.5 and ibge in idx_ver:
                    for comp, v in sorted(por_mes.items()):
                        ns = v["vereador"]
                        if comp < "2025-02" or len(ns) < 5:
                            continue
                        if statistics.median(len(n) for n in ns) <= 10 or \
                                sum(bool(re.search(r"\b(SUBSIDIOS?|SALARIO|PROVENTOS)\b", n)) for n in ns) >= len(ns) / 2:
                            continue   # nome cortado ou com lixo: já tem caso próprio
                        ok = sum(bate(n, idx_ver[ibge]) for n in ns)
                        if ok / len(ns) >= 0.3:
                            continue
                        outro = max(((sum(bate(n, idx_ver[i2]) for n in ns), i2) for i2 in idx_ver
                                     if i2[:2] == ibge[:2] and i2 != ibge), default=(0, None))
                        quem = (f"são os da Câmara de {nome_cidade.get(outro[1], outro[1])} ({outro[0]} de {len(ns)})"
                                if outro[0] >= len(ns) / 2 else "não batem com nenhuma Câmara do estado")
                        casos.add(o, "mes_de_outra_cidade", f"em {comp} só {ok} de {len(ns)} vereadores são da cidade; "
                                  f"os nomes {quem}. Nos outros meses a Câmara bate com o TSE: o portal publicou "
                                  "nesse mês a folha de outra Câmara (visto na tela em Maracaçumé, Mirandiba e "
                                  "Joselândia)", "alta", competencia=comp, peso=len(ns))

    # nome nos dois órgãos da mesma cidade, no mesmo mês
    for ibge in {k[0] for k in por_orgao}:
        cam, pre = por_orgao.get((ibge, "camara")), por_orgao.get((ibge, "prefeitura"))
        if not cam or not pre:
            continue
        mc = {(r["_n"], r["competencia"]) for r in cam}
        ambos = defaultdict(list)
        for r in pre:
            if (r["_n"], r["competencia"]) in mc:
                ambos[r["_n"]].append(r["competencia"])
        if ambos:
            nm = max(ambos, key=lambda k: len(ambos[k]))
            r0 = next(r for r in pre if r["_n"] == nm)
            rc = next(r for r in cam if r["_n"] == nm)
            meses = sum(len(v) for v in ambos.values())
            casos.add(info((ibge, "prefeitura")), "nome_nos_dois_orgaos",
                      f"{len(ambos)} pessoas aparecem na prefeitura e na Câmara no mesmo mês ({meses} pessoa-meses; "
                      f"ex.: {r0['cargo']} / {rc['cargo']}): conta em dobro se somar os dois órgãos",
                      "alta" if r0["mandato"] == rc["mandato"] else "media",
                      nome=r0["nome"], competencia=min(ambos[nm]), peso=meses)

    # mesmos nomes em cidades diferentes (link de outro órgão)
    nomes_orgao = {k: {r["_n"] for r in v if r["competencia"] >= "2025-01"} for k, v in por_orgao.items()}
    indice = defaultdict(set)
    for k, ns in nomes_orgao.items():
        for n in ns:
            indice[n].add(k)
    pares = Counter()
    for n, ks in indice.items():
        if 1 < len(ks) <= 6:
            ks = sorted(ks)
            for i in range(len(ks)):
                for j in range(i + 1, len(ks)):
                    if ks[i][0] != ks[j][0]:
                        pares[(ks[i], ks[j])] += 1
    for (a, b), n in pares.items():
        menor = min(len(nomes_orgao[a]), len(nomes_orgao[b]))
        if n >= 3 and n / max(menor, 1) >= 0.5:
            ob = info(b)
            casos.add(info(a), "mesmos_nomes_em_outra_cidade", f"{n} de {menor} nomes iguais aos de "
                      f"{ob['municipio']}/{ob['uf']} ({ob['orgao']}, {ob['empresa']}): um dos links é de outro órgão",
                      "alta", peso=n)

    # ---------- estado × arquivo ----------
    chaves_dados = set(por_orgao)
    chaves_estado = {(e["ibge"], e["orgao"]): e for e in estado}
    for k in chaves_dados - set(chaves_estado):
        rs = por_orgao[k]
        casos.add(info(k), "linhas_sem_estado", f"{len(rs)} linhas no politicos.csv de um órgão que não está no "
                  f"estado.csv publicado: o robô gravou a folha mas o estado/<robô>.csv juntado não tem o órgão "
                  "(rodada mais nova que o estado, sobra antiga ou IBGE de outra cidade); ninguém conferiu",
                  "media", peso=len(rs))
    for e in estado:
        k = (e["ibge"], e["orgao"])
        if e["situacao"] == "coletado" and k not in chaves_dados:
            casos.add({"ibge": e["ibge"], "uf": e["uf"], "municipio": e["municipio"], "orgao": e["orgao"],
                       "empresa": e["empresa"]}, "coletado_sem_linhas",
                      "estado diz coletado mas o politicos.csv não tem linhas do órgão", "media")

    # ---------- gravar ----------
    saida.mkdir(parents=True, exist_ok=True)
    casos.linhas.sort(key=lambda c: (GRAV[c["gravidade"]], c["tipo"], -c["_peso"], c["uf"], c["municipio"]))
    cols = ["ibge", "uf", "municipio", "orgao", "empresa", "nome", "competencia", "tipo", "detalhe", "gravidade"]
    with (saida / "qualidade.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(casos.linhas)

    orgaos_empresa = Counter(info(k)["empresa"] for k in por_orgao)
    linhas_empresa = Counter(r["empresa"] for r in linhas)
    por_tipo = Counter((c["tipo"], c["gravidade"]) for c in casos.linhas)
    orgaos_tipo = defaultdict(set)
    for c in casos.linhas:
        orgaos_tipo[c["tipo"]].add((c["ibge"], c["orgao"]))
    emp = defaultdict(lambda: {"orgaos": 0, "linhas": 0, "casos": Counter(), "orgaos_com_alta": set(),
                               "orgaos_com_caso": set()})
    for e, n in orgaos_empresa.items():
        emp[e]["orgaos"] = n
        emp[e]["linhas"] = linhas_empresa[e]
    for c in casos.linhas:
        d = emp[c["empresa"]]
        d["casos"][c["gravidade"]] += 1
        if c["gravidade"] != "baixa":
            d["orgaos_com_caso"].add((c["ibge"], c["orgao"]))
        if c["gravidade"] == "alta":
            d["orgaos_com_alta"].add((c["ibge"], c["orgao"]))
    tipos_emp = defaultdict(Counter)
    for c in casos.linhas:
        if c["gravidade"] != "baixa":
            tipos_emp[c["empresa"]][c["tipo"]] += 1
    resumo = {
        "linhas": len(linhas), "orgaos": len(por_orgao), "casos": len(casos.linhas),
        "por_gravidade": Counter(c["gravidade"] for c in casos.linhas),
        "por_tipo": {f"{t}|{g}": n for (t, g), n in sorted(por_tipo.items())},
        "orgaos_por_tipo": {t: len(v) for t, v in sorted(orgaos_tipo.items())},
        "dado_pessoal": pessoal,
        "por_empresa": {e: {"orgaos": d["orgaos"], "linhas": d["linhas"], "alta": d["casos"]["alta"],
                            "media": d["casos"]["media"], "baixa": d["casos"]["baixa"],
                            "orgaos_com_alta": len(d["orgaos_com_alta"]),
                            "orgaos_com_alta_ou_media": len(d["orgaos_com_caso"]),
                            "tipos": dict(tipos_emp[e].most_common(5))}
                        for e, d in sorted(emp.items(), key=lambda t: -t[1]["orgaos"])},
        "top": [{k: c[k] for k in cols + ["_fonte"]} for c in casos.linhas[:300]],
    }
    (saida / "qualidade-resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1, default=list))
    return resumo


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--saida", type=Path, default=RAIZ / "pipeline" / "referencia" / "folha-municipal")
    ap.add_argument("--bruto", type=Path, default=BRUTO)
    a = ap.parse_args()
    r = conferir(a.dados, a.saida, a.bruto)
    print(json.dumps({k: r[k] for k in ("linhas", "orgaos", "casos", "por_gravidade", "dado_pessoal")},
                     ensure_ascii=False, default=list))
    for k, v in r["por_tipo"].items():
        print(f"{v:7d}  {k}")


if __name__ == "__main__":
    main()
