"""Dimensão "contas em dia" do índice de gestão: notas com piso e meta fixos, por prefeitura e ano.

    uv run --project pipeline python docs/indice-gestao/prototipo/fiscal.py

Lê saida/fiscal.csv (fonte_fiscal.py) e grava saida/notas_fiscal.csv. Cada indicador vira uma nota de 0 a 1:
nota = (valor - piso) / (meta - piso), presa entre 0 e 1. Passar da meta não dá ponto a mais: guardar dinheiro
demais ou cortar investimento além do necessário não é gestão melhor (ver a metodologia, princípio 5).

Indicadores (DCA consolidada; "receita corrente" = receita corrente realizada menos as deduções do FUNDEB):
- poupança corrente: despesas correntes (pessoal, juros e custeio) / receita corrente, três anos somados;
- pessoal: despesa com pessoal / receita corrente, no ano. Pessoal sem as despesas intraorçamentárias (a
  contribuição patronal e o aporte ao fundo de previdência próprio, que a DCA soma às aposentadorias pagas pelo
  fundo);
- investimento: investimentos e inversões / receita total, três anos somados;
- caixa livre: (caixa - restos a pagar inscritos no ano) / receita corrente, em 31/12;
- dívida: empréstimos e financiamentos (curto e longo prazo) / receita corrente, em 31/12.
A dimensão é a média simples das notas que a prefeitura tem.

Contas que não fecham (receita corrente zerada ou muito abaixo da total, pessoal fora de 15% a 120% da receita)
não ganham nota: ficam com a marca `contas-inconsistentes`, que é também um resultado de gestão.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"

# nome: (piso, meta). Piso maior que a meta quer dizer "menor é melhor".
METAS = {
    "poupanca": (1.05, 0.85),
    "pessoal": (0.65, 0.45),
    "investimento": (0.02, 0.12),
    "caixa_livre": (0.0, 0.10),
    "divida": (1.20, 0.30),
}
ANOS_NOTA = range(2015, 2026)


def nota(valor: float | None, piso: float, meta: float) -> float | None:
    if valor is None:
        return None
    return min(1.0, max(0.0, (valor - piso) / (meta - piso)))


def _f(x: str) -> float | None:
    return float(x) if x not in ("", None) else None


def carregar() -> dict[tuple[str, int], dict]:
    dados = {}
    with open(SAIDA / "fiscal.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = {k: (_f(v) if k not in ("ibge",) else v) for k, v in r.items()}
            # pessoal sem as intraorçamentárias (ver fonte_fiscal.py): sem isso a cidade com regime próprio de
            # previdência conta a contribuição patronal e o aporte ao fundo como pessoal, além das aposentadorias
            d["pessoal_liq"] = d["pessoal"] - d["intra"] if d.get("pessoal") is not None and d.get("intra") is not None else None
            dados[(r["ibge"], int(r["ano"]))] = d
    return dados


def consistente(r: dict) -> bool:
    rc, rec, pes = r.get("rc"), r.get("receita"), r.get("pessoal_liq")
    if not rc or rc <= 0 or not rec or rc < 0.5 * rec:
        return False
    if pes is None or not 0.15 <= pes / rc <= 1.2:
        return False
    return r.get("caixa") is not None


def soma(dados, ibge, ano, campos, anos=3) -> float | None:
    total = 0.0
    for a in range(ano - anos + 1, ano + 1):
        r = dados.get((ibge, a))
        if not r or not consistente(r) or any(r.get(c) is None for c in campos):
            return None
        total += sum(r[c] for c in campos)
    return total


def indicadores(dados, ibge, ano) -> dict | None:
    r = dados.get((ibge, ano))
    if not r:
        return None
    if not consistente(r):
        return {"marca": "contas-inconsistentes"}
    rc = r["rc"]
    rc3 = soma(dados, ibge, ano, ["rc"])
    corr3 = soma(dados, ibge, ano, ["pessoal_liq", "juros", "custeio"])
    inv3 = soma(dados, ibge, ano, ["investimentos", "inversoes"])
    rec3 = soma(dados, ibge, ano, ["receita"])
    rp = (r["rp_processados"] or 0) + (r["rp_nao_processados"] or 0)
    return {
        "marca": "",
        "poupanca": corr3 / rc3 if corr3 is not None and rc3 else None,
        "pessoal": r["pessoal_liq"] / rc,
        "investimento": inv3 / rec3 if inv3 is not None and rec3 else None,
        "caixa_livre": (r["caixa"] - rp) / rc,
        "divida": ((r["emprestimos_curto"] or 0) + (r["emprestimos_longo"] or 0)) / rc,
        "tributos": (r["tributos"] or 0) / rc,   # contexto, fora da nota
    }


def main() -> None:
    dados = carregar()
    entes = sorted({k[0] for k in dados})
    campos = ["ibge", "ano", "pop", "marca", *METAS, "tributos", *(f"n_{k}" for k in METAS), "contas"]
    n = defaultdict(int)
    with open(SAIDA / "notas_fiscal.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(campos)
        for ano in ANOS_NOTA:
            for ibge in entes:
                ind = indicadores(dados, ibge, ano)
                if ind is None:
                    continue
                pop = dados[(ibge, ano)].get("pop")
                if ind["marca"]:
                    w.writerow([ibge, ano, pop, ind["marca"], *[""] * (len(campos) - 4)])
                    n[(ano, "marca")] += 1
                    continue
                notas = {k: nota(ind.get(k), *METAS[k]) for k in METAS}
                validas = [v for v in notas.values() if v is not None]
                dim = sum(validas) / len(validas) if len(validas) >= 3 else None
                w.writerow([ibge, ano, pop, "", *(_fmt(ind.get(k)) for k in METAS), _fmt(ind["tributos"]),
                            *(_fmt(notas[k]) for k in METAS), _fmt(dim)])
                n[(ano, "nota")] += dim is not None
    for ano in ANOS_NOTA:
        print(f"{ano}: {n[(ano, 'nota')]} com nota, {n[(ano, 'marca')]} com contas inconsistentes")


def _fmt(v: float | None) -> str:
    return "" if v is None else f"{v:.4f}"


if __name__ == "__main__":
    main()
