"""A regra fiscal do governo federal (página /regra-fiscal): limite de gasto, meta, descontos e gasto segurado.

    uv run regra-fiscal               # confere pipeline/referencia/regra-fiscal.json e copia para o site
    uv run regra-fiscal --sem-baixar  # o mesmo (não há nada para baixar; a opção existe para a publicação)

Os números vêm de documentos que só existem em PDF ou em lei: o limite, a previsão do ano, os descontos da
meta e o gasto segurado saem do Relatório de Avaliação de Receitas e Despesas Primárias, publicado a cada
dois meses; a meta e a faixa, da lei de diretrizes orçamentárias de cada ano. Por isso o arquivo de
referência é atualizado à mão a cada relatório, com as fontes e as páginas anotadas em docs/regra-fiscal.md.
Este programa só confere se as contas do arquivo fecham e o copia para site/public/data/federal/regra-fiscal.json.

Valores em R$ milhões, como nas fontes. O resultado é o do Banco Central (série 4639), com o sinal do dia a
dia: negativo é falta (déficit), positivo é sobra (superávit).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
REFERENCIA = RAIZ / "pipeline" / "referencia" / "regra-fiscal.json"
SAIDA = RAIZ / "site" / "public" / "data" / "federal" / "regra-fiscal.json"

# As fontes arredondam cada parcela a R$ 0,1 milhão, então uma soma pode diferir do total por alguns décimos.
FOLGA = 0.5


def para_a_meta(ano: dict) -> float:
    """O que conta para a meta: o resultado do Banco Central mais os descontos que a lei permite."""
    return round(ano["resultado"] + ano["descontos_total"], 1)


def cumpriu(ano: dict) -> bool:
    """A meta é cumprida quando o que conta para ela fica no mínimo da faixa ou acima dele."""
    return para_a_meta(ano) >= ano["faixa"][0]


def conferir(doc: dict) -> list[str]:
    """Os erros de conta do arquivo, um por linha. Lista vazia quer dizer que tudo fecha."""
    erros: list[str] = []
    regra = doc["regra"]
    # O máximo menor da Emenda Constitucional 143 (art. 2º, § 2º), que vale nos anos em que a dívida bruta subiu.
    freio = regra.get("freio")
    if freio and not regra["piso"] <= freio["teto"] < regra["teto"]:
        erros.append(f"o máximo com a dívida subindo ({freio['teto']}%) não fica entre o piso e o teto da lei")
    for ano in doc["anos"]:
        a = ano["ano"]
        minimo, maximo = ano["faixa"]
        if not minimo <= ano["meta"] <= maximo:
            erros.append(f"{a}: a meta ({ano['meta']}) está fora da faixa ({minimo} a {maximo})")
        if abs((ano["meta"] - minimo) - (maximo - ano["meta"])) > FOLGA:
            erros.append(f"{a}: a faixa não está centrada na meta")
        if not regra["piso"] <= ano["crescimento"] <= regra["teto"]:
            erros.append(f"{a}: crescimento de {ano['crescimento']}% fora do piso e do teto da lei")
        # "receita" é quanto a arrecadação cresceu acima da inflação (falta nos anos em que o governo não publicou):
        # o crescimento do limite tem de ser a parcela dela (70%, ou 50% depois de meta descumprida), entre piso e teto.
        if "receita" in ano:
            tetos = [regra["teto"]] + ([freio["teto"]] if freio and a >= freio["desde"] else [])
            possiveis = {round(min(max(ano["receita"] * regra[c] / 100, regra["piso"]), teto), 1)
                         for c in ("parcela", "parcela_sem_meta") for teto in tetos}
            if ano["crescimento"] not in possiveis:
                erros.append(f"{a}: crescimento de {ano['crescimento']}% não sai da receita de {ano['receita']}%")
        if "resultado" not in ano:
            continue
        soma = sum(v for _, v in ano["descontos"])
        if abs(soma - ano["descontos_total"]) > FOLGA:
            erros.append(f"{a}: os descontos somam {soma:.1f}, mas o total diz {ano['descontos_total']}")
        soma = sum(v for _, v in ano["fora"])
        if abs(soma - ano["fora_total"]) > FOLGA:
            erros.append(f"{a}: os gastos fora do limite somam {soma:.1f}, mas o total diz {ano['fora_total']}")
        dentro = ano["orcado"] - ano["repasses"] - ano["fora_total"]
        if abs(dentro - ano["dentro"]) > FOLGA:
            erros.append(f"{a}: orçado menos repasses e fora dá {dentro:.1f}, mas 'dentro' diz {ano['dentro']}")
    datas = [c["data"] for c in doc["contencao"]]
    if datas != sorted(datas):
        erros.append("contenção: os relatórios não estão em ordem de data")
    for c in doc["contencao"]:
        if c["bloqueio"] < 0 or c["contingenciamento"] < 0:
            erros.append(f"contenção de {c['data']}: valor negativo")
    return erros


def resumo(doc: dict) -> str:
    linhas = []
    for ano in doc["anos"]:
        if "resultado" not in ano:
            linhas.append(f"  {ano['ano']} ({ano['situacao']}): limite R$ {ano['limite'] / 1000:.1f} bi, meta R$ {ano['meta'] / 1000:.1f} bi")
            continue
        linhas.append(
            f"  {ano['ano']} ({ano['situacao']}): limite R$ {ano['limite'] / 1000:.1f} bi; resultado R$ {ano['resultado'] / 1000:.1f} bi, "
            f"para a meta R$ {para_a_meta(ano) / 1000:.1f} bi, mínimo R$ {ano['faixa'][0] / 1000:.1f} bi: "
            f"{'cumpriu' if cumpriu(ano) else 'não cumpre'}")
    ultimo = doc["contencao"][-1]
    linhas.append(f"  gasto segurado em {ultimo['data']}: R$ {(ultimo['bloqueio'] + ultimo['contingenciamento']) / 1000:.1f} bi")
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="aceita por simetria com os outros programas: aqui nunca há download")
    p.parse_args()
    doc = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    erros = conferir(doc)
    if erros:
        raise SystemExit("regra-fiscal.json não fecha:\n  " + "\n  ".join(erros))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(RAIZ)} (cópia de {REFERENCIA.relative_to(RAIZ)})")


if __name__ == "__main__":
    main()
