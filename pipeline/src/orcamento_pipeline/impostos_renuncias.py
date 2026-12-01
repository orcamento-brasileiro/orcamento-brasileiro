"""A carga tributária e as renúncias de imposto (página /impostos/carga-e-renuncias): quanto o país cobra e de quanto abre mão.

    uv run impostos-renuncias               # confere pipeline/referencia/impostos-renuncias.json e copia para o site
    uv run impostos-renuncias --sem-baixar  # o mesmo (não há nada para baixar; a opção existe para a publicação)

O total das renúncias federais, a série desde 2021 e as maiores renúncias a página lê de impostos/caminho.json
(caminho_impostos.py, que baixa o Demonstrativo dos Gastos Tributários da Receita Federal), junto com a soma dos
descontos de ICMS dos estados. Aqui fica o que só existe em PDF, em um arquivo de referência atualizado à mão:

- "carga": o boletim anual do Tesouro Nacional, Estimativa da Carga Tributária Bruta do Governo Geral (sai em
  abril). Tabela 1 (por esfera de governo), tabela 2 (por classificação econômica: as "bases") e tabela 3 (cada
  imposto). Cada linha traz [nome, R$ do ano anterior, R$ do ano, % do PIB anterior, % do PIB do ano]. "nota"
  resume, em português comum, por que a carga mudou de um ano para o outro, pelo texto do boletim.
- "diretrizes": o Anexo IV.15 do projeto de lei de diretrizes orçamentárias (Renúncia de Receita Administrada pela
  RFB e Previdência) do ano em curso, quadro VI: o total projetado e a divisão por tributo, com o PIB e a
  arrecadação usados na conta.
- "seguinte": o mesmo anexo do projeto do ano seguinte. Os dois servem só para a pergunta "por que a projeção do
  ano seguinte cai": em 2027 o PIS e a Cofins deixam de existir e a CBS aparece zerada, então a queda do total não
  é corte de benefício. São projeções de abril de cada ano, mais antigas que a série da Receita; por isso o total
  de 2026 daqui não bate com o de lá.
- "meta": o artigo 4º da Emenda Constitucional 109/2021: a meta de 2% do PIB e as renúncias que o parágrafo 2º
  deixou fora dela ("fora": o começo do nome de cada uma, como aparece em impostos/caminho.json).

Este programa só confere se as contas do arquivo fecham e o copia para site/public/data/federal/. Valores em R$
bilhões.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
REFERENCIA = RAIZ / "pipeline" / "referencia" / "impostos-renuncias.json"
SAIDA = RAIZ / "site" / "public" / "data" / "federal" / "impostos-renuncias.json"

# As fontes arredondam cada linha a R$ 1 milhão e cada porcentagem a duas casas.
FOLGA = 0.01
FOLGA_PCT = 0.03


def conferir(doc: dict) -> list[str]:
    """Os erros de soma do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    c = doc["carga"]
    for nome in ("esferas", "bases"):
        for j, rotulo in ((1, f"R$ de {c['anterior']}"), (2, f"R$ de {c['ano']}")):
            soma = sum(l[j] for l in c[nome])
            if abs(soma - c["total"][j - 1]) > FOLGA:
                erros.append(f"carga, {nome}, {rotulo}: as linhas somam {soma:.3f}, não {c['total'][j - 1]}")
        for j, rotulo in ((3, f"% do PIB de {c['anterior']}"), (4, f"% do PIB de {c['ano']}")):
            soma = sum(l[j] for l in c[nome])
            if abs(soma - c["total"][j - 1]) > FOLGA_PCT:
                erros.append(f"carga, {nome}, {rotulo}: as linhas somam {soma:.2f}, não {c['total'][j - 1]}")
    esferas = {l[0]: l[2] for l in c["esferas"]}
    for nome, quem, valor in c["impostos"]:
        if valor > esferas.get(quem, 0):
            erros.append(f"carga: {nome} passa de tudo o que {quem} arrecadou")
    r = doc["diretrizes"]
    soma = sum(v for _, v in r["tributos"])
    if abs(soma - r["total"]) > FOLGA:
        erros.append(f"diretrizes de {r['ano']}: os tributos somam {soma:.3f}, não {r['total']}")
    if abs(100 * r["total"] / r["pib"] - r["pib_pct"]) > FOLGA_PCT:
        erros.append(f"diretrizes: {r['total']} sobre o PIB de {r['pib']} não dá {r['pib_pct']}%")
    if abs(100 * r["total"] / r["arrecadacao"] - r["arrecadacao_pct"]) > FOLGA_PCT:
        erros.append(f"diretrizes: {r['total']} sobre a arrecadação de {r['arrecadacao']} não dá {r['arrecadacao_pct']}%")
    s = doc["seguinte"]
    if s["ano"] != r["ano"] + 1:
        erros.append("o ano seguinte não vem logo depois do ano das diretrizes")
    for nome, antes, _ in s["linhas"]:
        if antes is not None and antes > r["total"]:
            erros.append(f"comparação: {nome} passa do total de {r['ano']}")
    if sum(depois for _, _, depois in s["linhas"]) > s["total"]:
        erros.append(f"comparação: as linhas de {s['ano']} somam mais que o total")
    return erros


def resumo(doc: dict) -> str:
    c, r, s = doc["carga"], doc["diretrizes"], doc["seguinte"]
    return (f"carga de {c['ano']}: R$ {c['total'][1]:.1f} bi, {c['total'][3]}% do PIB "
            f"({', '.join(f'{n} {l[3]}' for n, *l in c['esferas'])})\n"
            f"  renúncias nas diretrizes: R$ {r['total']:.1f} bi em {r['ano']} ({r['pib_pct']}% do PIB) "
            f"e R$ {s['total']:.1f} bi em {s['ano']} ({s['pib_pct']}% do PIB)\n"
            f"  meta da {doc['meta']['norma']}: {doc['meta']['pib_pct']}% do PIB em {doc['meta']['anos']} anos")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="não muda nada: o arquivo de referência é o que vai para o site")
    p.parse_args()
    doc = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    erros = conferir(doc)
    if erros:
        raise SystemExit("impostos e renúncias: as contas não fecham:\n  " + "\n  ".join(erros))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(RAIZ)} (cópia de {REFERENCIA.relative_to(RAIZ)})")


if __name__ == "__main__":
    main()
