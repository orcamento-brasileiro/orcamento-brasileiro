"""Análise: o sistema de impostos favorece alguma classe social?

    uv run analise-imposto-topo              # baixa a planilha da Receita (19 MB) e roda
    uv run analise-imposto-topo --sem-baixar # roda com os insumos guardados no repositório, sem rede

Fonte: Receita Federal, "Grandes Números do IRPF 2025, ano-calendário 2024, Tabelas" (as declarações de imposto de
renda entregues em 2025, sobre o ano de 2024), em
https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025

Tabelas usadas, somando formulário e estado:
    8   por faixa de renda total (tributável + tributação exclusiva + isenta), em salários mínimos por mês
    9   a mesma coisa, só para quem recebeu lucros e dividendos ou retiradas de sócio de microempresa
    15  por natureza da ocupação (empregado, servidor, dono de empresa, aposentado…)
    16  por ocupação principal (médico, advogado, juiz…)
    3   por sexo

Duas contas da página vêm do estudo da POF do IBGE (2017–2018) feito com a formalização das leis em Lean
(docs/analises-lean, estudo 4): o imposto no consumo da faixa de renda mais alta da POF e o total da família mais
pobre. Ficam em `POF`, abaixo, com a origem.

Saída: data/analises/imposto-topo/{insumos,resultados}.json, com cópia em analises/imposto-topo/. O README da
análise explica cada conta.
"""

from __future__ import annotations

import argparse
import io
import json
import time
import urllib.error
import zipfile
from datetime import date

from . import cidades as c
from .divida_federal import _get

PASTA = c.RAIZ / "data" / "analises" / "imposto-topo"
COPIA = c.RAIZ / "analises" / "imposto-topo"
CRU = c.RAIZ / "data" / "raw" / "receita-federal" / "grandes-numeros-irpf-2025-ac2024.xlsx"
INSUMOS = "insumos.json"
RESULTADOS = "resultados.json"

URL = ("https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/estudos/imposto-de-renda/"
       "estudos-por-ano/grandes-numeros-do-IRPF-2008-a-2025/"
       "grandes-numeros-do-irpf-2025-ano-calendario-2024-tabelas/@@download/file")
ANO = 2024
SALARIO_MINIMO = 1412  # de 2024; as faixas da Receita são em salários mínimos do ano-calendário

FAIXAS = [  # nome na planilha, de, até (salários mínimos por mês; None = sem teto)
    ("Até 1/2", 0, 0.5), ("De 1/2 a 1", 0.5, 1), ("De 1 a 2", 1, 2), ("De 2 a 3", 2, 3), ("De 3 a 5", 3, 5),
    ("De 5 a 7", 5, 7), ("De 7 a 10", 7, 10), ("De 10 a 15", 10, 15), ("De 15 a 20", 15, 20),
    ("De 20 a 30", 20, 30), ("De 30 a 40", 30, 40), ("De 40 a 60", 40, 60), ("De 60 a 80", 60, 80),
    ("De 80 a 160", 80, 160), ("De 160 a 240", 160, 240), ("De 240 a 320", 240, 320), ("Mais de 320", 320, None),
]
COLUNAS = {
    "declarantes": "qtde_contribuintes",
    "tributavel": "rendimento_tributavel_total",
    "exclusiva": "rend_sujeitos_a_tribut_exclusiva",
    "decimo": "rend_tribut_exclusiva_decimo_terceiro",
    "ganho_capital": "rend_tribut_excl_alienacao_bens_direitos",
    "isentos": "rend_isentos_e_nao_tributaveis",
    "dividendos": "rend_isentos_lucros_dividendos",
    "socio_simples": "rend_isentos_socio_me_simples",
    "poupanca": "rend_isentos_poupanca",
    "heranca": "rend_isentos_transf_heranca",
    "imposto": "imposto_devido_total",
    "inss": "deducao_previd_oficial",
}
POF = {
    "fonte": "IBGE, POF 2017–2018, microdados; docs/analises-lean, estudo 4 (Analises/Grupos.lean)",
    "consumo_faixa_de_cima": 6.7,   # % da renda em imposto no consumo, famílias acima de R$ 23.850 por mês
    "renda_faixa_de_cima": 42003,   # renda média por mês dessas famílias, em reais de 2018
    "total_mais_pobre": 19.9,       # % da renda em imposto (consumo + diretos), famílias até R$ 1.908 por mês
}
# Imposto que a empresa pagou sobre o lucro antes de distribuí-lo, em dois cenários: a Receita não publica por faixa.
EMPRESA = {"baixo": 0.15, "maximo": 0.34}
OCUPACOES_MINIMO = 5000  # ocupações com pelo menos tantos declarantes
OCUPACOES_QUANTAS = 15


# ── Download ─────────────────────────────────────────────────────────────────────────────────────

def _baixar_planilha() -> bytes:
    """A planilha vem às vezes cortada no meio: baixa de novo até o arquivo abrir."""
    for i in range(8):
        try:
            b = _get(URL, timeout=600)
            zipfile.ZipFile(io.BytesIO(b)).testzip()
            return b
        except (urllib.error.URLError, TimeoutError, ConnectionError, zipfile.BadZipFile) as e:
            print(f"  de novo ({type(e).__name__})", flush=True)
            time.sleep(5 * (i + 1))
    raise RuntimeError("a planilha da Receita não veio inteira em 8 tentativas")


def _somar(ws, chave_col: int, chaves: set[str] | None = None) -> dict[str, dict[str, float]]:
    linhas = ws.iter_rows(values_only=True)
    next(linhas)
    cab = next(linhas)
    ix = {nome: i for i, nome in enumerate(cab) if nome}
    soma: dict[str, dict[str, float]] = {}
    sigilo: dict[str, int] = {}
    for r in linhas:
        k = r[chave_col]
        if not isinstance(k, str) or (chaves is not None and k not in chaves):
            continue
        d = soma.setdefault(k, {n: 0.0 for n in COLUNAS})
        for n, col in COLUNAS.items():
            v = r[ix[col]]
            if isinstance(v, (int, float)):
                d[n] += v
            elif n == "declarantes":  # "x": a Receita esconde a contagem por sigilo; os valores em reais entram
                sigilo[k] = sigilo.get(k, 0) + 1
    for k, d in soma.items():
        for n in d:
            d[n] = round(d[n], 2)
        if k in sigilo:
            d["linhas_com_sigilo"] = sigilo[k]
    return soma


def baixar() -> dict:
    import openpyxl

    if CRU.exists():
        b = CRU.read_bytes()
    else:
        print("baixando a planilha da Receita (19 MB)", flush=True)
        b = _baixar_planilha()
        CRU.parent.mkdir(parents=True, exist_ok=True)
        CRU.write_bytes(b)
    wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True)
    nomes = {f[0] for f in FAIXAS}
    return {
        "fonte": URL,
        "ano": ANO,
        "baixado_em": date.today().isoformat(),
        "faixas": _somar(wb["Tab8"], 2, nomes),
        "com_dividendos": _somar(wb["Tab9"], 2, nomes),
        "natureza": _somar(wb["Tab15"], 2),
        "ocupacao": _somar(wb["Tab16"], 1),
        "sexo": _somar(wb["Tab3"], 0),
        "pof": POF,
    }


# ── Contas ───────────────────────────────────────────────────────────────────────────────────────

def renda(d: dict) -> float:
    """Renda total, como a Receita define a faixa: tributável + tributação exclusiva + isenta."""
    return d["tributavel"] + d["exclusiva"] + d["isentos"]


def ir_pessoa(d: dict) -> float:
    """O imposto devido na declaração mais uma estimativa do retido na fonte sobre a tributação exclusiva, que a
    tabela não traz: o 13º com a alíquota média dos rendimentos tributáveis do grupo; o resto (aplicações, ganho de
    capital, participação nos lucros, juros sobre capital próprio) a 15%, a menor alíquota das aplicações."""
    media = d["imposto"] / d["tributavel"] if d["tributavel"] else 0.0
    return d["imposto"] + media * d["decimo"] + 0.15 * (d["exclusiva"] - d["decimo"])


def dividendos(d: dict) -> float:
    return d["dividendos"] + d["socio_simples"]


def com_empresa(d: dict, e: float) -> float:
    """Imposto da pessoa + INSS + o que a empresa pagou antes de distribuir o lucro, se pagou `e` dele; em fração da
    renda contada antes do imposto da empresa."""
    t = dividendos(d) * e / (1 - e)
    return (ir_pessoa(d) + d["inss"] + t) / (renda(d) + t)


def aliquota_minima(renda_anual: float) -> float:
    """Lei 9.250, art. 16-A (Lei 15.270/2025): 0 até R$ 600 mil no ano; sobe em linha até 10% em R$ 1,2 milhão."""
    if renda_anual <= 600_000:
        return 0.0
    return min(0.10, (renda_anual / 60_000 - 10) / 100)


def com_minimo(d: dict, de_sm: float) -> float:
    """O mínimo de 2026 sem o redutor (por isso, o máximo que ele cobraria): a alíquota mínima da renda mais baixa
    da faixa sobre a renda sem poupança, herança e ganho de capital, menos o que a pessoa já paga."""
    base = renda(d) - d["poupanca"] - d["heranca"] - d["ganho_capital"]
    ir = ir_pessoa(d)
    return (ir + max(0.0, aliquota_minima(12 * de_sm * SALARIO_MINIMO) * base - ir)) / renda(d)


def _r(x: float, casas: int = 4) -> float:
    return round(x, casas)


def linha(d: dict) -> dict:
    R = renda(d)
    n = d["declarantes"]
    return {
        "declarantes": int(n),
        "renda_mes": round(R / n / 12) if n else None,
        "renda_bi": _r(R / 1e9, 1),
        "ir_declaracao": _r(d["imposto"] / R),
        "ir": _r(ir_pessoa(d) / R),
        "ir_inss": _r((ir_pessoa(d) + d["inss"]) / R),
        "isento": _r(d["isentos"] / R),
        "dividendos": _r(dividendos(d) / R),
        "exclusiva": _r(d["exclusiva"] / R),
    }


def _ocupacao(nome: str, d: dict) -> dict:
    return {"nome": nome, **linha(d)}


def analisar(ins: dict) -> dict:
    fx = ins["faixas"]
    faixas = []
    for nome, de, ate in FAIXAS:
        d = fx[nome]
        faixas.append({
            "nome": nome, "de_sm": de, "ate_sm": ate,
            "de_reais": round(de * SALARIO_MINIMO), "ate_reais": round(ate * SALARIO_MINIMO) if ate else None,
            **linha(d),
            "empresa_15": _r(com_empresa(d, EMPRESA["baixo"])),
            "empresa_34": _r(com_empresa(d, EMPRESA["maximo"])),
            "com_minimo": _r(com_minimo(d, de)) if aliquota_minima(12 * de * SALARIO_MINIMO) > 0 else None,
            "linhas_com_sigilo": d.get("linhas_com_sigilo", 0),
        })
        # a renda média cai dentro da faixa: confere que a faixa é em salários mínimos de 2024
        m = faixas[-1]["renda_mes"]
        assert de * SALARIO_MINIMO <= m and (ate is None or m <= ate * SALARIO_MINIMO), nome

    pico = max(faixas, key=lambda f: f["ir"])
    topo = faixas[-1]

    # Mesma faixa, com e sem dividendos: Tabela 9 e Tabela 8 menos a 9.
    mesma_faixa = []
    for nome, de, ate in FAIXAS:
        if de < 10:
            continue
        com = ins["com_dividendos"][nome]
        sem = {k: fx[nome][k] - com[k] for k in COLUNAS}
        mesma_faixa.append({"nome": nome, "de_reais": round(de * SALARIO_MINIMO),
                            "ate_reais": round(ate * SALARIO_MINIMO) if ate else None,
                            "com": linha(com), "sem": linha(sem)})

    oc = [(k, d) for k, d in ins["ocupacao"].items() if d["declarantes"] >= OCUPACOES_MINIMO]
    oc.sort(key=lambda x: -renda(x[1]) / x[1]["declarantes"])
    natureza = sorted(ins["natureza"].items(), key=lambda x: -x[1]["declarantes"])

    total = {k: sum(fx[n][k] for n, _, _ in FAIXAS) for k in COLUNAS}
    pof = ins["pof"]
    return {
        "ano": ins["ano"],
        "insumos_baixados_em": ins["baixado_em"],
        "salario_minimo": SALARIO_MINIMO,
        "total": {**linha(total), "imposto_bi": _r(total["imposto"] / 1e9, 1)},
        "faixas": faixas,
        "pico": {"nome": pico["nome"], "ir": pico["ir"], "renda_mes": pico["renda_mes"]},
        "topo": topo,
        "mesma_faixa": mesma_faixa,
        "ocupacoes": {"minimo_declarantes": OCUPACOES_MINIMO, "quantas_no_total": len(oc),
                      "maiores_rendas": [_ocupacao(k, d) for k, d in oc[:OCUPACOES_QUANTAS]]},
        "natureza": [_ocupacao(k, d) for k, d in natureza if d["declarantes"] >= 100_000],
        "sexo": [_ocupacao(k, d) for k, d in ins["sexo"].items() if d["declarantes"] >= 100_000],
        "empresa": EMPRESA,
        "pof": {
            **pof,
            "topo_sem_empresa": _r(topo["ir_inss"] + pof["consumo_faixa_de_cima"] / 100),
            "topo_empresa_15": _r(topo["empresa_15"] + pof["consumo_faixa_de_cima"] / 100),
            "topo_empresa_34": _r(topo["empresa_34"] + pof["consumo_faixa_de_cima"] / 100),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sem-baixar", action="store_true", help="usa os insumos guardados em analises/imposto-topo")
    a = ap.parse_args()
    PASTA.mkdir(parents=True, exist_ok=True)
    COPIA.mkdir(parents=True, exist_ok=True)
    insumos = json.loads((COPIA / INSUMOS).read_text()) if a.sem_baixar else baixar()
    resultados = analisar(insumos)
    for pasta in (PASTA, COPIA):
        (pasta / INSUMOS).write_text(json.dumps(insumos, ensure_ascii=False, indent=1) + "\n")
        (pasta / RESULTADOS).write_text(json.dumps(resultados, ensure_ascii=False, indent=1) + "\n")
    print(f"resultados em {(COPIA / RESULTADOS).relative_to(c.RAIZ)}")
