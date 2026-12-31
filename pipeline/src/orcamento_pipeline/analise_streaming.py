"""Lei do streaming (Lei 15.616/2026): de cada R$ 100 da nova cobrança, para onde vai o dinheiro?

    uv run analise-streaming                      # refaz os números, sem usar a rede
    uv run analise-streaming --lean <pasta>       # antes, refaz as contas da lei com o Lean

As contas da lei (quanto cada empresa deve e quanto sobra depois do abatimento) vêm das funções escritas e provadas em
Lean no repositório público legislacao-tributaria-em-lean. `--lean` recebe a pasta desse repositório, roda
analises/streaming/Contas.lean nele e grava analises/streaming/contas-lean.json, com o commit usado. Sem `--lean`, o
comando lê o arquivo gravado.

Lê também

- analises/streaming/insumos.json: o que a lei, os vetos e a Constituição dizem e os números da Ancine, com a fonte;
- pipeline/referencia/receitas-uniao.json: a Condecine que já existe, por ministério (Portal da Transparência).

Saída: data/analises/streaming/resultados.json, com cópia em analises/streaming/resultados.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

from . import cidades as c

PASTA = c.RAIZ / "analises" / "streaming"
INSUMOS = PASTA / "insumos.json"
CONTAS = PASTA / "contas-lean.json"
RECEITAS = c.RAIZ / "pipeline" / "referencia" / "receitas-uniao.json"
SAIDA = c.RAIZ / "data" / "analises" / "streaming" / "resultados.json"
COPIA = PASTA / "resultados.json"
FAZENDA = "25000"


def _ler(arq: Path) -> dict:
    return json.loads(arq.read_text(encoding="utf-8"))


def _gravar(arq: Path, doc: dict) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _r(v: float | Fraction, casas: int = 2) -> float:
    return round(float(v), casas)


# --- as contas da lei, no Lean -------------------------------------------------------------------------------------

def linhas_do_lean(texto: str) -> list[dict]:
    """As linhas escritas por Contas.lean: serviço;receita;devida;abatendo o máximo;catálogo brasileiro."""
    saida = []
    for linha in texto.splitlines():
        partes = linha.strip().split(";")
        if len(partes) != 5:
            continue
        servico, receita, *valores = partes
        devida, abatendo, brasileiro = (_r(Fraction(v)) for v in valores)
        saida.append({"servico": servico, "receita": int(receita), "devida": devida, "abatendo_o_maximo": abatendo,
                      "catalogo_brasileiro": brasileiro})
    return saida


def rodar_lean(repo: Path) -> dict:
    def roda(*cmd: str) -> str:
        return subprocess.run(cmd, cwd=repo, check=True, capture_output=True, text=True).stdout

    roda("lake", "build", "Legislacao.TaxasFederais")
    contas = linhas_do_lean(roda("lake", "env", "lean", "--run", str(PASTA / "Contas.lean")))
    if not contas:
        raise SystemExit("o Lean não escreveu nenhuma conta")
    return {"repositorio": "https://github.com/orcamento-brasileiro/legislacao-tributaria-em-lean",
            "commit": roda("git", "rev-parse", "HEAD").strip(), "contas": contas}


# --- o resto -------------------------------------------------------------------------------------------------------

def vale_a_partir(publicada: date) -> date:
    """"Após decorrido 1 (um) ano de sua publicação oficial": o dia seguinte ao aniversário da publicação.

    É como o STJ contou a mesma frase no Código de Processo Civil: publicado em 17/3/2015, vale desde 18/3/2016."""
    try:
        aniversario = publicada.replace(year=publicada.year + 1)
    except ValueError:  # 29 de fevereiro
        aniversario = date(publicada.year + 1, 3, 1)
    return aniversario + timedelta(days=1)


def reparte(devida: float, paga: float, solta: float) -> dict:
    """De cada R$ 100 devidos: o que a empresa abate, o que fica livre para o governo e o que chega ao fundo."""
    cem = Fraction(100) / Fraction(str(devida))
    fica, vai = (Fraction(str(devida)) - Fraction(str(paga))) * cem, Fraction(str(paga)) * cem
    livre = vai * Fraction(str(solta))
    return {"empresa": _r(fica), "livre": _r(livre), "fundo": _r(vai - livre)}


def fatias(ins: dict, no_fundo: float) -> dict:
    """As fatias que a lei marca no dinheiro do fundo, também em reais dos R$ 100 devidos."""
    lista = [f | {"dos_100": _r(no_fundo * f["parte"] / 100)} for f in ins["lista"]]
    marcado = sum(f["parte"] for f in ins["lista"])
    return {"norma": ins["norma"], "lista": lista, "marcado": marcado, "sem_marca": 100 - marcado}


def cota(ins: dict, vale: date) -> list[dict]:
    """A parte mínima de conteúdo brasileiro no catálogo, no fim de cada ano, até o limite."""
    saida, pct, ano = [], ins["primeira"], vale.year
    while True:
        saida.append({"ano": ano, "pct": _r(min(pct, ins["limite"]), 1)})
        if pct >= ins["limite"]:
            return saida
        pct, ano = round(pct + ins["aumento_por_ano"], 6), ano + 1


def condecine_de_hoje(receitas: dict, desde: int = 2018) -> list[dict]:
    """A Condecine arrecadada por ano (R$ milhões) e quanto dela aparece no Ministério da Fazenda."""
    itens = {k for k, nome in receitas["dims"]["item"].items() if nome == "Condecine"}
    i = {nome: n for n, nome in enumerate(receitas["colunas"])}
    saida = []
    for a in receitas["anos"]:
        if a["ano"] < desde:
            continue
        linhas = [x for x in a["linhas"] if x[i["item"]] in itens]
        total = sum(x[i["realizado"]] for x in linhas)
        fazenda = sum(x[i["realizado"]] for x in linhas if x[i["orgao"]] == FAZENDA)
        saida.append({"ano": a["ano"], "ate": a["ate"], "mi": _r(total / 1e6, 1), "fazenda_mi": _r(fazenda / 1e6, 1),
                      "fazenda_de_cada_100": _r(100 * fazenda / total)})
    return saida


def calcular(ins: dict, lean: dict, receitas: dict) -> dict:
    solta = ins["desvinculacao"]["parte"]
    conta = {(x["servico"], x["receita"]): x for x in lean["contas"]}
    grande = conta["video-sob-demanda", 1_000_000_000]
    video = conta["compartilhamento", 1_000_000_000]
    antes, depois = conta["video-sob-demanda", 95_999_999], conta["video-sob-demanda", 96_000_000]
    maximo = reparte(grande["devida"], grande["abatendo_o_maximo"], solta)
    vale = vale_a_partir(date.fromisoformat(ins["lei"]["publicada_em"]))
    f = ins["fundo_2025"]
    cat = ins["catalogos_2025"]
    exemplos = []
    for r in (4_000_000, 10_000_000, 100_000_000, 1_000_000_000):
        v, p = conta["video-sob-demanda", r], conta["compartilhamento", r]
        exemplos.append({"receita": r, "streaming": v["devida"], "streaming_abatendo": v["abatendo_o_maximo"],
                         "streaming_catalogo_brasileiro": v["catalogo_brasileiro"], "compartilhamento": p["devida"],
                         "streaming_de_cada_100": _r(100 * v["devida"] / r),
                         "compartilhamento_de_cada_100": _r(100 * p["devida"] / r)})
    return {
        "atualizado_em": ins["atualizado_em"],
        "lei": ins["lei"] | {"vale_a_partir": vale.isoformat()},
        "vetos": ins["vetos"],
        "contagem_do_prazo": ins["contagem_do_prazo"],
        "desvinculacao": ins["desvinculacao"],
        "lean": {"repositorio": lean["repositorio"], "commit": lean["commit"]},
        "de_cada_100": {
            "abatendo_o_maximo": maximo,
            "sem_abater": reparte(grande["devida"], grande["devida"], solta),
            "compartilhamento": reparte(video["devida"], video["abatendo_o_maximo"], solta),
        },
        "exemplo_grande": {
            "receita": grande["receita"], "devida": grande["devida"],
            "abatido": _r(grande["devida"] - grande["abatendo_o_maximo"]), "paga": grande["abatendo_o_maximo"],
            "livre": _r(grande["devida"] * maximo["livre"] / 100), "fundo": _r(grande["devida"] * maximo["fundo"] / 100),
        },
        "exemplos": exemplos,
        "salto": {"em": depois["receita"], "antes": round(antes["devida"]), "depois": round(depois["devida"]),
                  "a_mais": round(depois["devida"] - antes["devida"])},
        "entrada": {"em": 4_800_000, "devida": conta["video-sob-demanda", 4_800_000]["devida"]},
        "assinatura": {"preco": ins["assinatura_exemplo"], "teto": _r(ins["assinatura_exemplo"] * ins["lei"]["aliquota_maxima"])},
        "fatias_do_fundo": fatias(ins["fatias_do_fundo"], maximo["fundo"]),
        "cota": cota(ins["cota"], vale),
        "condecine_de_hoje": condecine_de_hoje(receitas),
        "fundo_2025": f | {
            "liquida_de_cada_100": _r(100 * f["condecine_liquida_mi"] / f["condecine_bruta_mi"], 1),
            "empenhado_de_cada_100": _r(100 * f["empenhado_mi"] / f["receita_mi"], 1),
            "empenhado": [e | {"de_cada_100": _r(100 * e["mi"] / f["empenhado_mi"])} for e in f["empenhado"]],
        },
        "catalogos_2025": cat | {"lista": [x | {"de_cada_100": _r(100 * x["brasileiras"] / x["total"], 1)} for x in cat["lista"]]},
    }


def main() -> None:
    p = argparse.ArgumentParser(prog="analise-streaming", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lean", type=Path, metavar="PASTA", help="refaz as contas da lei com o repositório de leis em Lean")
    a = p.parse_args()
    if a.lean:
        _gravar(CONTAS, rodar_lean(a.lean.resolve()))
    doc = calcular(_ler(INSUMOS), _ler(CONTAS), _ler(RECEITAS))
    for destino in (SAIDA, COPIA):
        _gravar(destino, doc)
    for nome, x in doc["de_cada_100"].items():
        print(f"de cada R$ 100, {nome}: empresa {x['empresa']}, livre {x['livre']}, fundo {x['fundo']}")
    for x in doc["exemplos"]:
        print(f"receita de R$ {x['receita']:,}: streaming {x['streaming']:,} ({x['streaming_abatendo']:,} abatendo), "
              f"compartilhamento {x['compartilhamento']:,}")
    print("salto:", doc["salto"], "| vale a partir de", doc["lei"]["vale_a_partir"])
    print("cota:", ", ".join(f"{x['ano']}: {x['pct']}%" for x in doc["cota"]))
    print("Condecine na Fazenda, de cada R$ 100:", ", ".join(f"{x['ano']}: {x['fazenda_de_cada_100']}" for x in doc["condecine_de_hoje"]))
    print(f"saída: {SAIDA.relative_to(c.RAIZ)} e {COPIA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
