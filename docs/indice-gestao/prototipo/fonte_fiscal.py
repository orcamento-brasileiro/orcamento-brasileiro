"""Contas de cada prefeitura, ano a ano, a partir da DCA (Siconfi), para a dimensão fiscal do índice de gestão.

    uv run --project pipeline python docs/indice-gestao/prototipo/fonte_fiscal.py
    uv run --project pipeline python docs/indice-gestao/prototipo/fonte_fiscal.py --siconfi /outra/pasta

Lê os caches da Declaração de Contas Anuais em data/raw/siconfi/ (os mesmos do mapa):
- dca-ic: receitas (Anexo I-C): receita corrente líquida de deduções, receita total, tributos próprios;
- dca-id: despesa por natureza (Anexo I-D): pessoal, juros, custeio, investimentos, amortização, restos a pagar
  inscritos no ano;
- dca-iab: balanço patrimonial (Anexo I-AB): caixa, ativo e passivo financeiro, empréstimos.
dca-id e dca-iab não costumam estar no checkout: `uv run semente aplicar dca-id dca-iab` os baixa do release
`dados-siconfi`, ou `--siconfi` aponta outra pasta com os mesmos arquivos ({anexo}/{ano}.json.gz).

A leitura usa as funções do próprio pipeline (receitas.receita, contas.natureza, contas.balanco), para que os
números sejam os mesmos do mapa e da página da cidade.

Saída: saida/fiscal.csv, uma linha por prefeitura e ano (2013 em diante), só números agregados do ente.
A DCA é consolidada: soma a Prefeitura, a Câmara, as autarquias, as fundações e o fundo de previdência.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path

from orcamento_pipeline import contas, receitas
from orcamento_pipeline.cidades import PASTA_BRUTO, _so_letras

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
ANOS = range(2013, 2026)

CAMPOS = ["ibge", "ano", "pop", "rc", "receita", "propria", "tributos", "iptu", "iss", "cota_icms",
          "despesa", "intra", *contas.NATUREZA, *contas.BALANCO]


def ler(anexo: str, ano: int, pastas: list[Path]) -> dict[str, list[dict]]:
    for pasta in pastas:
        arq = pasta / anexo / f"{ano}.json.gz"
        if arq.exists():
            with gzip.open(arq, "rt", encoding="utf-8") as f:
                return json.load(f)
    return {}


def receita_corrente(itens: list[dict]) -> float | None:
    """Receita corrente realizada menos as deduções (FUNDEB e outras), sem as intraorçamentárias.

    Não é a receita corrente líquida da LRF: esta ainda tira a contribuição dos servidores ao regime próprio, a
    compensação entre regimes e, para os limites, as emendas parlamentares obrigatórias. Fica 3% a 5% acima dela
    (mediana de +3,9% contra o RGF de 2025).
    """
    liq: dict[str, float] = {}
    for i in itens:
        conta = " ".join((i["conta"] or "").split())
        if not conta[:1].isdigit():
            continue
        chave = conta.split(" ")[0]
        if not chave.startswith("1.0.0.0"):
            continue
        v = float(i["valor"] or 0)
        realizada = "Realizadas" in i["coluna"]
        liq[chave] = liq.get(chave, 0.0) + (v if realizada else -abs(v))
    return max(liq.values(), default=None) if liq else None


def total_empenhado(itens: list[dict], nomes: tuple[str, ...]) -> float | None:
    """A linha de total (sem código) da coluna de despesa empenhada."""
    valores = [float(i["valor"] or 0) for i in itens
               if i["coluna"] == "Despesas Empenhadas" and _so_letras(i["conta"] or "") in nomes]
    return max(valores) if valores else None


def populacao(itens: list[dict]) -> int | None:
    return next((int(i["populacao"]) for i in itens if i.get("populacao")), None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--siconfi", type=Path, action="append", default=[],
                    help="outra pasta com {anexo}/{ano}.json.gz (pode repetir)")
    args = ap.parse_args()
    pastas = [*args.siconfi, PASTA_BRUTO]
    SAIDA.mkdir(exist_ok=True)
    linhas = 0
    with open(SAIDA / "fiscal.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CAMPOS)
        for ano in ANOS:
            ic, id_, iab, ie = (ler(a, ano, pastas) for a in ("dca-ic", "dca-id", "dca-iab", "dca-ie"))
            if not (ic and id_ and iab):
                print(f"{ano}: falta anexo ({'ic ' if not ic else ''}{'id ' if not id_ else ''}"
                      f"{'iab' if not iab else ''})")
            n = 0
            for ibge in sorted(set(ic) | set(id_) | set(iab)):
                if len(ibge) != 7 or ibge.startswith("53"):   # só prefeituras; Brasília é o DF
                    continue
                r = receitas.receita(ic.get(ibge) or []) if ic.get(ibge) else None
                nat = contas.natureza(id_.get(ibge) or []) if id_.get(ibge) else None
                bal = contas.balanco(iab.get(ibge) or []) if iab.get(ibge) else None
                if not (r or nat or bal):
                    continue
                d = dict(zip(receitas.CAMPOS, r)) if r else {}
                tributos = (sum(d.get(k, 0) for k in ("iptu", "iss", "itbi", "taxas", "cosip", "outros_tributos"))
                            if r else None)
                pop = populacao(ic.get(ibge) or []) or populacao(id_.get(ibge) or [])
                # O Anexo I-D soma as despesas intraorçamentárias (a contribuição patronal e o aporte ao fundo de
                # previdência próprio, pagos pela prefeitura a ela mesma); o I-E traz a despesa sem elas. A
                # diferença é quase toda pessoal: sem tirá-la, a cidade com regime próprio paga pessoal duas vezes.
                despesa = total_empenhado(ie.get(ibge) or [], ("despesasexcetointraorcamentarias",))
                total_id = total_empenhado(id_.get(ibge) or [], ("totalgeraldadespesa",))
                intra = max(0.0, total_id - despesa) if despesa and total_id else None
                w.writerow([ibge, ano, pop,
                            _r(receita_corrente(ic.get(ibge) or [])) if r else "",
                            _r(d.get("receita")), _r(d.get("propria")), _r(tributos), _r(d.get("iptu")),
                            _r(d.get("iss")), _r(d.get("cota_icms")), _r(despesa), _r(intra),
                            *(nat or [""] * len(contas.NATUREZA)), *(bal or [""] * len(contas.BALANCO))])
                n += 1
            linhas += n
            print(f"{ano}: {n} prefeituras", flush=True)
    print(f"saída: {SAIDA / 'fiscal.csv'} ({linhas} linhas)")


def _r(v: float | None) -> int | str:
    return "" if v is None else round(v)


if __name__ == "__main__":
    main()
