"""As previsões do orçamento federal (página /previsoes): a aposta do projeto, se ela costuma acertar e o que o Congresso muda.

    uv run previsoes-orcamento               # baixa o realizado no Banco Central e monta o arquivo
    uv run previsoes-orcamento --sem-baixar  # só copia a versão guardada em pipeline/referencia

Duas fontes:

- Banco Central (SGS): o crescimento real do PIB de cada ano (série 7326) e a inflação do ano, que é o IPCA
  acumulado em 12 meses em dezembro (série 13522). É o "que aconteceu".
- pipeline/referencia/previsoes-orcamento-manual.json, atualizado à mão, com o que só existe em PDF:
    · "aposta": os parâmetros do projeto de orçamento do ano seguinte e a expectativa do mercado na semana do
      envio (Informativo das consultorias de orçamento da Câmara e do Senado, que sai em setembro);
    · "corrente": para o ano em curso, a previsão do projeto, a da última revisão bimestral e a do mercado
      (mesmo informativo);
    · "historico": o crescimento e a inflação previstos em cada projeto de orçamento ([ano, PIB, IPCA]), com a
      fonte de cada ano em "historico_fontes";
    · "sensibilidade": quanto a arrecadação muda com 1 ponto em cada parâmetro, em R$ bilhões (Anexo de Riscos
      Fiscais do projeto de lei de diretrizes orçamentárias, tabela "Receitas - impacto da variação de 1 p.p.");
    · "receita": a arrecadação prevista na lei e a efetiva do último ano fechado, em R$ bilhões (mesmo anexo,
      tabela "Previsão das receitas administradas pela RFB");
    · "congresso": o que o Congresso mudou no último orçamento votado (Agência Câmara e Agência Senado).

Se o Banco Central não responder, fica o realizado da cópia versionada.
"""

from __future__ import annotations

import argparse
import json
import shutil
import urllib.error
from datetime import datetime, timezone

from . import cidades as c
from .contas_federal import SGS, _get

SAIDA = c.RAIZ / "site" / "public" / "data" / "federal" / "previsoes-orcamento.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "previsoes-orcamento.json"
MANUAL = c.RAIZ / "pipeline" / "referencia" / "previsoes-orcamento-manual.json"
FONTE = ("Banco Central (SGS 7326 e 13522); consultorias de orçamento da Câmara e do Senado, informativos sobre o "
         "projeto de lei orçamentária; Ministério do Planejamento, anexo de riscos fiscais do projeto de lei de "
         "diretrizes orçamentárias; mensagens dos projetos de lei orçamentária")
SERIE_PIB, SERIE_IPCA = 7326, 13522
# As fontes arredondam cada linha a R$ 1 milhão: a soma pode diferir do total por alguns milhões.
FOLGA = 0.02


def pib_por_ano(pontos: list[dict]) -> dict[int, float]:
    """A série anual do Banco Central ("01/01/2025" → 2,29) como {ano: crescimento em %}."""
    return {int(p["data"][-4:]): float(p["valor"]) for p in pontos}


def ipca_por_ano(pontos: list[dict]) -> dict[int, float]:
    """O IPCA acumulado em 12 meses de cada dezembro: a inflação do ano."""
    return {int(p["data"][-4:]): float(p["valor"]) for p in pontos if p["data"][3:5] == "12"}


def baixar_realizado(desde: int) -> dict:
    """{"anos", "pib", "ipca"} dos anos fechados a partir de `desde` em que o Banco Central tem os dois números."""
    pib = pib_por_ano(json.loads(_get(SGS.format(serie=SERIE_PIB, ano=desde))))
    ipca = ipca_por_ano(json.loads(_get(SGS.format(serie=SERIE_IPCA, ano=desde))))
    anos = sorted(a for a in pib if a in ipca and a >= desde)
    if not anos:
        raise ValueError("Banco Central: nenhum ano com crescimento e inflação")
    return {"anos": anos, "pib": [round(pib[a], 2) for a in anos], "ipca": [round(ipca[a], 2) for a in anos]}


def comparar(doc: dict) -> list[dict]:
    """Ano a ano, o previsto no projeto de orçamento e o que aconteceu (só os anos que já fecharam)."""
    real = doc["realizado"]
    feito = {a: (real["pib"][i], real["ipca"][i]) for i, a in enumerate(real["anos"])}
    return [{"ano": ano, "pib_previsto": pib, "pib": feito[ano][0], "ipca_previsto": ipca, "ipca": feito[ano][1]}
            for ano, pib, ipca in doc["historico"] if ano in feito]


def abaixo_do_previsto(doc: dict, qual: str) -> int:
    """Em quantos anos o crescimento ("pib") ou a inflação ("ipca") veio abaixo do que o projeto previa."""
    return sum(1 for l in comparar(doc) if l[qual] < l[f"{qual}_previsto"])


def conferir(doc: dict) -> list[str]:
    """Os erros de soma e de coerência do arquivo (lista vazia quando tudo fecha)."""
    erros: list[str] = []
    r = doc["receita"]
    for j, nome in enumerate(("prevista", "efetiva")):
        soma = sum(l[1 + j] for l in r["linhas"])
        if abs(soma - r["total"][j]) > FOLGA:
            erros.append(f"receita {nome} de {r['ano']}: as linhas somam {soma:.3f}, não {r['total'][j]}")
    s = doc["sensibilidade"]
    partes = s["pib"] + s["inflacao"] + s["cambio"] + s["massa_salarial"] + s["juros"]
    if abs(partes - s["total"]) > FOLGA:
        erros.append(f"sensibilidade: as partes somam {partes:.3f}, não {s['total']}")
    e = doc["congresso"]["emendas"]
    partes = e["individuais"] + e["bancada"] + e["comissao"] + e["acolhidas"]
    if abs(partes - e["total"]) > 0.15:
        erros.append(f"emendas: as partes somam {partes:.1f}, não {e['total']}")
    anos = [l[0] for l in doc["historico"]]
    if anos != list(range(anos[0], anos[0] + len(anos))):
        erros.append("histórico: os anos não estão em sequência")
    a, cor = doc["aposta"], doc["corrente"]
    if cor["ano"] != a["ano"] - 1:
        erros.append("o ano em curso não é o anterior ao da aposta")
    if doc["historico"][-1][0] == cor["ano"] and [cor["projeto"]["pib"], cor["projeto"]["ipca"]] != doc["historico"][-1][1:]:
        erros.append(f"{cor['ano']}: a previsão do projeto no histórico difere da do ano em curso")
    if not {"pib", "ipca"} <= {i["id"] for i in a["itens"]}:
        erros.append("aposta: faltam o crescimento ou a inflação")
    if not comparar(doc):
        erros.append("nenhum ano do histórico tem o realizado")
    return erros


def montar(manual: dict, realizado: dict) -> dict:
    return {"fonte": FONTE, "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "realizado": realizado, **manual}


def resumo(doc: dict) -> str:
    a = {i["id"]: i for i in doc["aposta"]["itens"]}
    linhas = comparar(doc)
    r = doc["receita"]
    return (f"aposta de {doc['aposta']['ano']}: PIB {a['pib']['governo']}% (mercado {a['pib']['mercado']}%), "
            f"IPCA {a['ipca']['governo']}% (mercado {a['ipca']['mercado']}%)\n"
            f"  {linhas[0]['ano']}–{linhas[-1]['ano']}: crescimento abaixo do previsto em {abaixo_do_previsto(doc, 'pib')} "
            f"de {len(linhas)} anos; inflação acima em {len(linhas) - abaixo_do_previsto(doc, 'ipca')}\n"
            f"  receita de {r['ano']}: prevista R$ {r['total'][0]:.1f} bi, efetiva R$ {r['total'][1]:.1f} bi "
            f"({r['total'][1] - r['total'][0]:+.1f})")


def copiar_referencia() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia de {REFERENCIA.relative_to(c.RAIZ)})")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--sem-baixar", action="store_true", help="só copia a versão guardada em pipeline/referencia")
    args = p.parse_args()
    if args.sem_baixar:
        copiar_referencia()
        return
    manual = json.loads(MANUAL.read_text(encoding="utf-8"))
    anterior = json.loads(REFERENCIA.read_text(encoding="utf-8")) if REFERENCIA.exists() else None
    try:
        realizado = baixar_realizado(manual["historico"][0][0])
    except (urllib.error.URLError, OSError, ValueError, KeyError) as erro:
        if not anterior:
            raise
        print(f"  aviso: Banco Central falhou ({erro}); mantendo o realizado da cópia versionada", flush=True)
        realizado = anterior["realizado"]
    doc = montar(manual, realizado)
    erros = conferir(doc)
    if erros:
        aviso = "previsões do orçamento: as contas não fecham:\n  " + "\n  ".join(erros)
        if anterior:
            copiar_referencia()
        raise SystemExit(aviso)
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (SAIDA, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(resumo(doc))
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {REFERENCIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
