"""Análise: as emendas parlamentares deram certo?

    uv run analise-emendas-impacto             # refaz as contas com os dados guardados no repositório (segundos, sem rede)
    uv run analise-emendas-impacto --baixar    # antes, baixa das fontes e refaz os dados guardados (analise_emendas_impacto_dados.py)

A pergunta: onde a prefeitura recebeu mais emenda, a vida melhorou mais? A conta compara cidades do mesmo estado, da mesma
faixa de tamanho e com o mesmo ponto de partida, e tenta derrubar cada diferença: ela já existia antes do dinheiro?
Continua entre cidades da mesma região? O método, os limites e o que ficou de fora: analises/emendas-impacto/README.md.

Dados guardados, em analises/emendas-impacto/:

- emendas.parquet: o que cada prefeitura recebeu de emenda por ano e área, em reais de 2024;
- cidades.parquet: as medidas de cada cidade antes e depois, e o que mais entra na conta;
- pais.json: o orçamento federal por ano e as médias do país.

Saída: data/analises/emendas-impacto/resultados.json, com cópia em analises/emendas-impacto/resultados.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np

from . import cidades as c
from .analise_emendas_impacto_dados import CIDADES, EMENDAS, PAIS, PASTA

SAIDA = c.RAIZ / "data" / "analises" / "emendas-impacto" / "resultados.json"
COPIA = PASTA / "resultados.json"
PORTES = (5e3, 1e4, 2e4, 5e4, 1e5, 5e5)          # as faixas de tamanho, em moradores de 2014
PEQUENA = 20_000
# O dinheiro que conta: o Censo foi em agosto de 2022, e os dados de ocupação vão até 2021. Para o resto, até 2023.
ATE_O_CENSO, ATE_2023, DEPOIS_DO_CENSO = (2016, 2021), (2016, 2023), (2023, 2026)


# --- a conta ---------------------------------------------------------------------------------------------------------

def sem_media_do_grupo(x: np.ndarray, grupo: np.ndarray, peso: np.ndarray) -> np.ndarray:
    """Cada valor menos a média do seu grupo: só sobra a diferença entre cidades do mesmo grupo."""
    _, g = np.unique(grupo, return_inverse=True)
    return x - (np.bincount(g, x * peso) / np.bincount(g, peso))[g]


def compara(y, x, controles, grupo, regiao, peso=None, apara: float = 0.01) -> tuple[float, float, int]:
    """Quanto `y` muda para cada unidade a mais de `x`, entre cidades do mesmo grupo e com os mesmos `controles`.

    Devolve a diferença, a margem (um erro-padrão) e o número de cidades. É uma regressão linear com efeito fixo de grupo.
    Cidades da mesma região não contam como informação independente: a margem é calculada por região. O 1% mais alto e o
    1% mais baixo de `y` são trazidos para o limite, para que um erro de registro não mande na conta.
    """
    peso = np.ones(len(y)) if peso is None else peso
    A = np.column_stack([x, *controles]).astype(float)
    ok = np.isfinite(y) & np.isfinite(A).all(axis=1) & np.isfinite(grupo) & np.isfinite(regiao) & np.isfinite(peso) & (peso > 0)
    y, A, grupo, regiao, peso = y[ok].astype(float), A[ok], grupo[ok], regiao[ok], peso[ok]
    y = np.clip(y, *np.quantile(y, [apara, 1 - apara]))
    raiz = np.sqrt(peso)
    A = np.column_stack([sem_media_do_grupo(a, grupo, peso) for a in A.T]) * raiz[:, None]
    y = sem_media_do_grupo(y, grupo, peso) * raiz
    inversa = np.linalg.pinv(A.T @ A)
    b = inversa @ A.T @ y
    _, r = np.unique(regiao, return_inverse=True)
    n = r.max() + 1
    soma = np.zeros((n, A.shape[1]))
    np.add.at(soma, r, A * (y - A @ b)[:, None])
    v = inversa @ (soma.T @ soma) @ inversa * n / (n - 1)
    return float(b[0]), float(np.sqrt(v[0, 0])), len(y)


def em_partes(x: np.ndarray, grupo: np.ndarray, partes: int = 5) -> np.ndarray:
    """A parte (0 a partes-1) de cada cidade dentro do seu grupo, da que tem menos à que tem mais; grupo pequeno fica fora."""
    saida = np.full(len(x), np.nan)
    for g in np.unique(grupo[np.isfinite(grupo)]):
        i = np.flatnonzero((grupo == g) & np.isfinite(x))
        if len(i) >= partes:
            posto = np.empty(len(i))
            posto[np.argsort(x[i], kind="stable")] = np.arange(1, len(i) + 1)
            cortes = np.quantile(np.arange(1, len(i) + 1), np.linspace(0, 1, partes + 1))
            saida[i] = np.clip(np.searchsorted(cortes, posto, side="left") - 1, 0, partes - 1)
    return saida


class Base:
    """Os dados guardados, uma posição por cidade, sem Brasília."""

    def __init__(self) -> None:
        con = duckdb.connect()
        cur = con.execute(f"select * from '{CIDADES}' where pop_2014 > 0 order by ibge")
        nomes = [d[0] for d in cur.description]
        self.col = {n: np.array([np.nan if v is None else v for v in vals], dtype=float) for n, vals in zip(nomes, zip(*cur.fetchall()))}
        self.ibge = self.col["ibge"].astype(int)
        self.onde = {i: k for k, i in enumerate(self.ibge)}
        self.pop = self.col["pop_2014"]
        self.uf = self.ibge // 100000
        self.porte = np.searchsorted(PORTES, self.pop, side="left").astype(float)
        self.parecidas = self.uf * 10 + self.porte
        self.regiao = self.col["regiao"]
        idhm = self.col["idhm"].copy()                 # cinco cidades criadas depois de 2010 ficam com a média do estado
        for u in np.unique(self.uf):
            n = self.uf == u
            idhm[n & ~np.isfinite(idhm)] = np.nanmean(idhm[n])
        self.fixos = [np.log(self.pop), idhm, np.log(self.col["pib_antes"] / self.pop)]
        self.linhas = con.execute(f"select ibge, ano, area, valor from '{EMENDAS}'").fetchall()

    def emenda(self, anos: tuple[int, int], *areas: str) -> np.ndarray:
        """R$ de emenda por morador por ano, no período e nas áreas pedidas (todas, se nenhuma)."""
        v = np.zeros(len(self.ibge))
        for i, ano, area, valor in self.linhas:
            if anos[0] <= ano <= anos[1] and (not areas or area in areas) and i in self.onde:
                v[self.onde[i]] += valor
        return v / (anos[1] - anos[0] + 1) / self.pop


def por_100(v: np.ndarray) -> np.ndarray:
    """Em centenas de reais, com o 1% mais alto trazido para o limite."""
    return np.minimum(v, np.quantile(v, 0.99)) / 100


def log100(v: np.ndarray) -> np.ndarray:
    return 100 * np.log(np.where(v > 0, v, np.nan))


# (nome nos dados, período do dinheiro, peso, conta em porcentagem, tem medida de bem antes)
MEDIDAS = (
    ("rua", ATE_O_CENSO, False, False), ("mortalidade", ATE_2023, False, True), ("evitaveis", ATE_2023, False, False),
    ("consultas", ATE_2023, False, True), ("nota_1a5", ATE_2023, False, True), ("nota_6a9", ATE_2023, False, True),
    ("pib", ATE_2023, True, True), ("ocupados", ATE_O_CENSO, True, True), ("agua", ATE_O_CENSO, False, True), ("esgoto", ATE_O_CENSO, False, True),
)


def par(r: tuple[float, float, int]) -> dict:
    return {"diferenca": round(r[0], 4), "margem": round(r[1], 4)}


def todas_as_medidas(b: Base) -> dict:
    saida = {}
    for nome, anos, em_log, tem_antes in MEDIDAS:
        f = log100 if em_log else (lambda v: v)
        depois, antes = f(b.col[f"{nome}_depois"]), f(b.col[f"{nome}_antes"])
        x, controles = por_100(b.emenda(anos)), [*b.fixos, antes]
        r = {}
        if tem_antes:
            bem_antes = f(b.col[f"{nome}_bem_antes"])
            controles.append(antes - bem_antes)        # o ritmo que a cidade já vinha tendo
            r["antes_do_dinheiro"] = par(compara(antes - bem_antes, x, [*b.fixos, bem_antes], b.parecidas, b.regiao))
        principal = compara(depois - antes, x, controles, b.parecidas, b.regiao)
        r = {**par(principal), "cidades": principal[2], "na_mesma_regiao": par(compara(depois - antes, x, [*controles, b.porte], b.regiao, b.regiao)), **r}
        saida[nome] = r
    # a nota do 1º ao 5º ano, de 2013 a 2015: o dinheiro obrigatório ainda mal tinha saído
    c_, x = b.col, por_100(b.emenda(ATE_2023))
    saida["nota_1a5"]["de_2013_a_2015"] = par(compara(
        c_["nota_1a5_2015"] - c_["nota_1a5_2013"], x, [*b.fixos, c_["nota_1a5_2013"], c_["nota_1a5_2013"] - c_["nota_1a5_2009_2011"]], b.parecidas, b.regiao))
    return saida


def ruas(b: Base) -> dict:
    """A rua pavimentada: só a emenda de obra e a Pix, e as tentativas de derrubar o resultado."""
    antes, ganho = b.col["rua_antes"], b.col["rua_depois"] - b.col["rua_antes"]
    obra, saude = (por_100(b.emenda(ATE_O_CENSO, a)) for a in ("obra", "saude"))
    resto = por_100(b.emenda(ATE_O_CENSO, "saude", "educacao", "outras", "sem código"))
    outras = por_100(b.emenda(ATE_O_CENSO, "educacao", "outras", "sem código"))
    base = [*b.fixos, antes]

    def conta(x, *controles, onde=None, grupo=b.parecidas):
        return par(compara(ganho if onde is None else np.where(onde, ganho, np.nan), x, [*base, *controles], grupo, b.regiao))

    # o que mais a prefeitura recebeu, e quanto a cidade cresceu
    dinheiro = lambda nome: np.log1p(np.clip(np.nan_to_num(b.col[nome] / b.pop), 0, None))
    corrente = dinheiro("receita_corrente")
    outros = [dinheiro(f"receita_{k}") for k in ("fpm", "icms", "royalties", "emprestimos", "convenios_estado", "impostos", "convenios_uniao_2013_2015", "capital_2013_2015")]
    outros.append(np.where(corrente > 0, corrente, np.nan))
    casas = np.log(b.col["rua_moradores_2022"] / b.col["rua_moradores_2010"])
    cresceu = [casas, casas**2, np.log(b.col["pop_2022"] / b.col["pop_2010"]), *((antes / 100) ** k for k in (2, 3, 4))]

    def partes(onde) -> np.ndarray:
        """As cidades em cinco partes, da que menos à que mais recebeu emenda de obra, entre as do mesmo estado que partiram do mesmo ponto."""
        vale = onde & np.isfinite(ganho)
        ponto = np.full(len(antes), np.nan)
        ponto[vale] = np.clip(np.searchsorted(np.quantile(antes[vale], np.linspace(0, 1, 11)), antes[vale], side="left") - 1, 0, 9)
        return em_partes(np.where(vale, obra, np.nan), np.where(vale, b.uf * 100 + ponto, np.nan))

    def grupos(q) -> list[dict]:
        r = b.emenda(ATE_O_CENSO, "obra")
        return [{"emenda": round(r[q == k].mean(), 1), "antes": round(antes[q == k].mean(), 2), "ganho": round(ganho[q == k].mean(), 1), "cidades": int((q == k).sum())} for k in range(5)]

    def do_menor_ao_maior(q) -> dict:
        """O ganho da última parte menos o da primeira, e a faixa de 95% ao sortear as regiões de novo, mil vezes."""
        sorteio, regioes = np.random.default_rng(1), [np.flatnonzero((b.regiao == r) & np.isfinite(q)) for r in np.unique(b.regiao[np.isfinite(q)])]
        diferenca = lambda i: ganho[i][q[i] == 4].mean() - ganho[i][q[i] == 0].mean()
        vezes = [diferenca(np.concatenate([regioes[k] for k in sorteio.integers(0, len(regioes), len(regioes))])) for _ in range(1000)]
        return {"diferenca": round(float(diferenca(np.flatnonzero(np.isfinite(q)))), 2), "faixa95": [round(float(v), 1) for v in np.quantile(vezes, [0.025, 0.975])]}

    pequena, media, grande = b.pop < PEQUENA, (b.pop >= PEQUENA) & (b.pop < 1e5), b.pop >= 1e5
    so_pequenas = conta(obra, resto, *cresceu, *outros, onde=pequena)
    gasto = float(np.sum((6 * b.emenda(ATE_O_CENSO, "obra") * b.pop)[pequena]))

    def custo(diferenca: float) -> int:
        """R$ de emenda de obra por morador a mais em rua pavimentada, nas cidades pequenas."""
        return round(gasto / float(np.nansum((diferenca * b.emenda(ATE_O_CENSO, "obra") / 100 / 100 * b.col["rua_moradores_2022"])[pequena])))

    lado, partes_pequenas = so_pequenas["margem"] * 1.96, partes(pequena)
    return {
        "emenda_de_obra": conta(obra, resto), "emenda_de_saude": conta(saude, obra, outras),
        "emenda_de_obra_depois_do_censo": conta(por_100(b.emenda(DEPOIS_DO_CENSO, "obra")), obra, resto),
        "com_os_outros_dinheiros": conta(obra, resto, *cresceu, *outros),
        "com_os_outros_dinheiros_na_mesma_regiao": conta(obra, resto, *cresceu, *outros, b.porte, grupo=b.regiao),
        "ate_20_mil": so_pequenas, "de_20_a_100_mil": conta(obra, resto, *cresceu, *outros, onde=media),
        "mais_de_100_mil": conta(obra, resto, *cresceu, *outros, onde=grande),
        "grupos": grupos(partes(np.ones(len(antes), bool))), "grupos_ate_20_mil": grupos(partes_pequenas),
        "do_menor_ao_maior_ate_20_mil": do_menor_ao_maior(partes_pequenas),
        "custo_por_morador_ate_20_mil": {"menos": custo(so_pequenas["diferenca"] + lado), "conta": custo(so_pequenas["diferenca"]), "mais": custo(so_pequenas["diferenca"] - lado)},
    }


def orcamento(doc: dict) -> dict:
    """O peso das emendas no que dá para escolher, e o caminho do dinheiro das prefeituras."""
    anos = [{"ano": o["ano"], "emendas_bi": round(o["emendas"], 1),
             "de_cada_100": round(100 * o["emendas"] / (o["emendas"] + o["governo"]), 1),
             "individuais_de_cada_100": round(100 * o["individuais"] / (o["emendas"] + o["governo"]), 1),
             "individuais_obra": round(100 * o["individuais_obra"] / o["individuais"], 1),
             "individuais_pago_no_ano": round(100 * o["individuais_pago_no_ano"] / o["individuais"], 1),
             "individuais_reservado": round(100 * o["individuais"] / o["individuais_autorizado"], 1)} for o in doc["orcamento"]]
    repasses = [{**r, "soma": round(r["governo"] + r["emendas"], 1), "emendas_de_cada_100": round(100 * r["emendas"] / (r["governo"] + r["emendas"]), 1),
                 "emendas_de_cada_100_sem_pac": round(100 * r["emendas"] / (r["governo"] - r["pac"] + r["emendas"]), 1)} for r in doc["repasses_a_prefeituras"]]
    return {"anos": anos, "total_bi": round(sum(o["emendas"] for o in doc["orcamento"]), 1), "repasses_a_prefeituras": repasses,
            "para_escolher_bi": {o["ano"]: round(o["emendas"] + o["governo"], 1) for o in doc["orcamento"] if o["ano"] in (2014, 2025)}}


def calcular(b: Base) -> dict:
    doc = json.loads(PAIS.read_text(encoding="utf-8"))
    return {
        "reais_de": doc["reais_de"],
        "cidades": len(b.ibge),
        "emenda_por_morador_por_ano": dict(zip(("5%", "25%", "metade", "75%", "95%"), (round(float(v)) for v in np.quantile(b.emenda((2016, 2024)), [0.05, 0.25, 0.5, 0.75, 0.95])), strict=True)),
        "cidades_com_emenda": doc["cidades_com_emenda"],
        "orcamento": orcamento(doc),
        "medidas": todas_as_medidas(b),
        "ruas": ruas(b),
        "pais": doc["pais"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baixar", action="store_true", help="baixa das fontes e refaz os dados guardados, antes das contas")
    if ap.parse_args().baixar:
        from .analise_emendas_impacto_dados import baixar
        baixar()
    r = calcular(Base())
    for arq in (SAIDA, COPIA):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    g = r["ruas"]["grupos_ate_20_mil"]
    print(f"Cidades de até 20 mil moradores, de cada 100 moradores a mais em rua pavimentada: {g[0]['ganho']:.1f} onde chegou menos "
          f"emenda de obra, {g[4]['ganho']:.1f} onde chegou mais.")
    for nome, m in r["medidas"].items():
        print(f"  {nome:12s} {m['diferenca']:+.3f} ({m['margem']:.3f})")


if __name__ == "__main__":
    main()
