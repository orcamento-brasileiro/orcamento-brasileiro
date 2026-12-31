"""Pisos e metas por uma regra só, a partir de saida/indicadores_serie.csv (todas as cidades, todas as janelas):

- piso (nota 0): o pior entre o valor que só 1% das cidades têm e o que só 1% dos brasileiros vivem (1º percentil
  do lado ruim, sem peso e com peso da população, em toda a série). Assim nem 1% das cidades nem 1% das pessoas
  ficam com zero: só com as cidades, o tempo até o trabalho, que é coisa de região metropolitana, deixava São
  Paulo, Rio e as periferias, um quinto da população, todos no zero. Com 2% em vez de 1%, 80 cidades ficavam com a
  vida longa perto de zero (73 delas com a estimativa da região, nas de registro ruim), e a média geométrica as
  derrubava por um número que nem é delas;
- meta (nota 1): a meta que a lei ou o plano nacional fixa para cada cidade, quando há (OFICIAL); senão, o melhor
  entre o que 1% das cidades e 1% dos brasileiros já alcançam (99º percentil);
- arredondamento: proporções ao ponto percentual; o resto com dois algarismos significativos.

Os pisos e metas ficam escritos em calculo.py e dimensoes.py: fixos, para a nota de um ano poder ser comparada com
a de outro. Esta conta só se refaz de propósito (indicador novo, série nova).

Uso: calibra.py [--q 0.01]. Imprime a tabela e grava saida/pisos_metas.json."""
import csv, json, math, sys
import numpy as np
import calculo
import dimensoes as dim
from dimensoes import SAIDA

OFICIAL = {
    "vacinas": (95.0, "Programa Nacional de Imunizações: 95% em cada cidade"),
    "agua": (0.99, "Marco do Saneamento (Lei 14.026/2020): 99% com água até 2033"),
    "esgoto": (0.90, "Marco do Saneamento: 90% com esgoto até 2033"),
    "creche": (0.50, "Plano Nacional de Educação (Lei 13.005/2014), meta 1: 50% das crianças de 0 a 3 anos"),
}
PROPORCAO = {"prenatal_inadequado", "maes_ate_19", "icsap", "pobreza", "emprego_formal", "agua", "esgoto", "lixo",
             "pavimento", "calcada", "bueiro", "iluminacao", "arvore", "trajeto_longo", "banda_larga", "sinal_4g",
             "parto_longe", "parede", "aperto", "superior", "creche"}


def arredonda(k: str, x: float) -> float:
    if k in PROPORCAO:
        return round(x, 2)
    if x == 0:
        return 0.0
    casas = 1 - int(math.floor(math.log10(abs(x))))
    return round(x, casas)


def quantil(x: np.ndarray, w: np.ndarray | None, q: float) -> float:
    if w is None:
        return float(np.percentile(x, 100 * q))
    o = np.argsort(x)
    c = np.cumsum(w[o]) / w.sum()
    return float(np.interp(q, c, x[o]))


def propor(linhas: list[dict], q: float = 0.01) -> dict[str, tuple[float, float]]:
    atual = {**calculo.PISO_META, **dim.PISO_META}
    hab = np.array([float(l["habitantes"]) for l in linhas])
    out = {}
    for k, (piso0, meta0) in atual.items():
        x = np.array([float(l[k]) if l[k] != "" else np.nan for l in linhas])
        ok = np.isfinite(x) & ((x > 0) if k in dim.LOG else True)
        if not ok.any():                          # indicador sem dado: fica como está
            out[k] = (piso0, meta0)
            continue
        alto = meta0 > piso0                      # maior é melhor?
        pior, melhor = (min, max) if alto else (max, min)
        ruim, bom = (q, 1 - q) if alto else (1 - q, q)
        piso = pior(quantil(x[ok], None, ruim), quantil(x[ok], hab[ok], ruim))
        meta = melhor(quantil(x[ok], None, bom), quantil(x[ok], hab[ok], bom))
        out[k] = (arredonda(k, piso), OFICIAL[k][0] if k in OFICIAL else arredonda(k, meta))
    return out


def main() -> None:
    q = float(sys.argv[sys.argv.index("--q") + 1]) if "--q" in sys.argv else 0.01
    linhas = list(csv.DictReader((SAIDA / "indicadores_serie.csv").open()))
    novo = propor(linhas, q)
    atual = {**calculo.PISO_META, **dim.PISO_META}
    for k, (p, m) in novo.items():
        print(f"  {k:20s} {atual[k][0]:>8g} → {atual[k][1]:<8g}  passa a  {p:>8g} → {m:<8g}{'  (meta oficial)' if k in OFICIAL else ''}")
    (SAIDA / ("pisos_metas.json" if q == 0.01 else f"pisos_metas_q{q}.json")).write_text(json.dumps(novo, indent=1))


if __name__ == "__main__":
    main()
