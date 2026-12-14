"""O salário do prefeito, do vice e dos vereadores na página de cada cidade ("Quanto ganham o prefeito e os vereadores?").

    uv run folha-municipal-site               # monta o resumo com a folha juntada (data/folha-municipal/politicos.csv)
    uv run folha-municipal-site --sem-baixar  # só copia pipeline/referencia/folha-municipal/site.json para o site

Lê a junção que o `folha-municipal publicar` grava (politicos.csv e estado.csv, os mesmos arquivos do bucket) e o
mapa (orgaos.csv, para o link da folha de cada órgão). A janela são os 12 meses antes do mês mais recente de coleta;
o mês em que um órgão foi coletado fica de fora, porque a folha dele ainda pode estar pela metade.

O valor de cada cargo é o típico: a mediana dos meses com valor. Assim o 13º, as férias e os atrasados, que o portal
soma no mês em que foram pagos, não viram o salário. Um valor típico abaixo de R$ 1.500 ou acima do teto do
funcionalismo (o salário de ministro do STF) quase sempre é erro de leitura do portal: o órgão fica como "ainda não
coletado", sem número na página.

Órgão cujo portal só publica o líquido (a Câmara do Rio, a de Guarulhos): sem nenhum bruto na janela, o líquido faz
o papel do bruto e o órgão sai com `liquido: true`; a página diz que é o líquido, depois dos descontos, e não o compara
com as cidades parecidas, que estão no bruto. Basta um bruto na janela para o órgão ficar só no bruto.

Órgão que não publica a folha por pessoa, mas mostra o salário de outro jeito (o empenho do 13º dos vereadores, ou o
valor de cada cargo sem o nome de quem recebe): o valor entra à mão em pipeline/referencia/folha-municipal/sem-folha.csv,
sem nomes, e a página diz de onde veio. A folha, quando existir, sempre ganha.

Saída: site/public/data/indicadores/folha-municipal.json, com cópia em pipeline/referencia/folha-municipal/site.json.
Nada além de nome, cargo, bruto e líquido dos eleitos, que são públicos (Lei 12.527/2011, art. 8º; STF, ARE 652.777).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import date

from ..cidades import RAIZ
from .comum import ESPELHO, ESTADO_JUNTO, ORGAOS, PASTA_REF, POLITICOS, ler_csv, sem_acento

RESUMO = RAIZ / "site" / "public" / "data" / "indicadores" / "folha-municipal.json"
REFERENCIA = PASTA_REF / "site.json"
SEM_FOLHA = PASTA_REF / "sem-folha.csv"
TETO = 46366.19      # salário de ministro do STF desde fev/2025 (Lei 14.520/2023): o teto do funcionalismo
MINIMO = 1500.0      # abaixo disso, o valor típico de um eleito é erro de leitura
CADASTRO = "ipm-cadastro"  # salário-base do cadastro de pessoal da IPM, para órgão sem folha (ipm_cadastro.py)
FONTE = ("Folha de pagamento publicada por cada prefeitura e Câmara no portal de transparência, lida pelo "
         "Orçamento Brasileiro (pipeline/…/folha_municipal)")

_VICE_PRESIDENTE = re.compile(r"VICE[\s\-_.]*PRESID")
_PRESIDENTE = re.compile(r"PRESID")


def _presidente(cargo: str) -> bool:
    c = sem_acento(cargo)
    return bool(_PRESIDENTE.search(c)) and not _VICE_PRESIDENTE.search(c)


def _mes_antes(aaaamm: str, n: int = 1) -> str:
    a, m = int(aaaamm[:4]), int(aaaamm[5:7])
    k = a * 12 + m - 1 - n
    return f"{k // 12}-{k % 12 + 1:02d}"


def _janela(linhas: list[dict]) -> tuple[str, str]:
    """Os 12 meses que terminam no mês anterior ao da coleta mais recente."""
    ultimo = max(r["coletado_em"][:7] for r in linhas)
    ate = _mes_antes(ultimo)
    return _mes_antes(ate, 11), ate


def _valor(s: str) -> float:
    try:
        return float(s or 0)
    except ValueError:
        return 0.0


def _rotulo(mandato: str, cargo: str) -> str:
    """O rótulo da linha na lista: p (prefeito), pa (prefeita), v (vice), pr (presidente da Câmara), vp (vice-presidente
    da Câmara), ve (vereador), va (vereadora). Feminino só quando o próprio portal escreve o cargo assim. O cargo como
    está no portal não vai para a página: vem com código, abreviado ou como "agente político"."""
    c = sem_acento(cargo)
    if mandato == "prefeito":
        return "pa" if re.match(r"\s*PREFEITA\b", c) else "p"
    if mandato == "vice-prefeito":
        return "v"
    if _VICE_PRESIDENTE.search(c):
        return "vp"
    if _PRESIDENTE.search(c):
        return "pr"
    return "va" if re.search(r"\bVEREADORA\b", c) else "ve"


def _tipico(valores: list[float]) -> float | None:
    bons = [v for v in valores if v > 0]
    if not bons:
        return None
    t = round(statistics.median(bons), 2)
    return t if MINIMO <= t <= TETO else None


def _orgao(linhas: list[dict], meses: list[str], link: str) -> dict | None:
    """O resumo de um órgão (prefeitura ou Câmara) na janela; None se não há valor que dê para mostrar."""
    por_mes: dict[str, list[dict]] = defaultdict(list)
    for r in linhas:
        por_mes[r["competencia"]].append(r)
    com_valor = [m for m in meses if any(_valor(r["bruto"]) > 0 for r in por_mes.get(m, []))]
    if not com_valor:
        return None
    ultimo = com_valor[-1]
    # Uma linha por pessoa no último mês (o portal às vezes repete a pessoa no mês: fica a de maior bruto).
    pessoas: dict[str, dict] = {}
    for r in por_mes[ultimo]:
        k = sem_acento(r["nome"]).strip()
        if k and (k not in pessoas or _valor(r["bruto"]) > _valor(pessoas[k]["bruto"])):
            pessoas[k] = r
    lista = [[r["nome"].strip(), _rotulo(r["mandato"], r["cargo"]), round(_valor(r["bruto"]), 2),
              round(_valor(r["liquido"]), 2) if (r.get("liquido") or "").strip() else None]
             for r in pessoas.values()]
    ordem = {"p": 0, "pa": 0, "v": 1, "pr": 2, "vp": 3, "ve": 4, "va": 4}
    lista.sort(key=lambda p: (ordem[p[1]], -p[2], sem_acento(p[0])))
    # Por pessoa e mês, o maior valor; o mês soma as pessoas.
    por_pessoa_mes: dict[tuple[str, str, str], float] = {}
    for r in linhas:
        k = (r["competencia"], r["mandato"], sem_acento(r["nome"]).strip())
        por_pessoa_mes[k] = max(por_pessoa_mes.get(k, 0.0), _valor(r["bruto"]))
    total = round(sum(v for (m, _, _), v in por_pessoa_mes.items() if m in meses), 2)
    out = {"link": link, "de": com_valor[0], "ate": ultimo, "meses": len(com_valor),
           "coleta": max(r["coletado_em"][:10] for r in linhas), "pessoas": lista, "total": total}
    return out


def _so_liquido(linhas: list[dict]) -> tuple[list[dict], bool]:
    """Portal que só publica o líquido (nenhum bruto na janela): o líquido passa a ser o valor, e o órgão é marcado."""
    if any(_valor(r["bruto"]) > 0 for r in linhas) or not any(_valor(r["liquido"]) > 0 for r in linhas):
        return linhas, False
    return [dict(r, bruto=r["liquido"], liquido="") for r in linhas], True


def _prefeitura(linhas: list[dict], meses: list[str], link: str) -> dict | None:
    o = _orgao(linhas, meses, link)
    if not o:
        return None
    pref = _tipico([_valor(r["bruto"]) for r in linhas if r["mandato"] == "prefeito"])
    if pref is None:
        return None
    o["prefeito"] = pref
    o["vice"] = _tipico([_valor(r["bruto"]) for r in linhas if r["mandato"] == "vice-prefeito"])
    # Mês a mês, o bruto do prefeito (somando, no mês em que dois passaram pelo cargo); None = mês sem a linha dele.
    soma: dict[str, dict[str, float]] = defaultdict(dict)
    for r in linhas:
        if r["mandato"] == "prefeito":
            k = sem_acento(r["nome"]).strip()
            soma[r["competencia"]][k] = max(soma[r["competencia"]].get(k, 0.0), _valor(r["bruto"]))
    o["serie"] = [round(sum(soma[m].values()), 2) if m in soma else None for m in meses]
    return o


def _camara(linhas: list[dict], meses: list[str], link: str) -> dict | None:
    o = _orgao(linhas, meses, link)
    if not o:
        return None
    vere = [r for r in linhas if r["mandato"] == "vereador"]
    comuns = [_valor(r["bruto"]) for r in vere if not _PRESIDENTE.search(sem_acento(r["cargo"]))]
    # O vereador comum: o valor que mais se repete (empate: a mediana); o presidente, a mediana dos meses dele.
    cont = Counter(v for v in comuns if v > 0)
    if not cont:
        return None
    topo = max(cont.values())
    moda = statistics.median(v for v, n in cont.items() if n == topo)
    if not MINIMO <= moda <= TETO:
        return None
    o["vereador"] = round(moda, 2)
    pres = _tipico([_valor(r["bruto"]) for r in vere if _presidente(r["cargo"])])
    o["presidente"] = pres if pres and pres > moda else None
    # Quem recebe mais que o vereador comum (presidente, Mesa Diretora): o maior valor típico entre as pessoas.
    por_pessoa: dict[str, list[float]] = defaultdict(list)
    for r in vere:
        por_pessoa[sem_acento(r["nome"]).strip()].append(_valor(r["bruto"]))
    tipicos = [t for t in (_tipico(v) for v in por_pessoa.values()) if t]
    o["maior"] = max(tipicos) if tipicos and max(tipicos) > moda * 1.01 else None
    o["vereadores"] = sum(1 for p in o["pessoas"] if p[1] in ("pr", "vp", "ve", "va"))
    return o


def resumir() -> dict:
    todas = [r for r in ler_csv(POLITICOS) if r["competencia"] < r["coletado_em"][:7]]
    if not todas:
        raise SystemExit(f"falta {POLITICOS}: rode `folha-municipal publicar --sem-enviar` antes")
    de, ate = _janela(todas)
    meses = [_mes_antes(ate, 11 - i) for i in range(12)]
    links = {(o["ibge"], o["orgao"]): o.get("link", "") for o in ler_csv(ORGAOS)}
    coletados = {(r["ibge"], r["orgao"]) for r in ler_csv(ESTADO_JUNTO) if r["situacao"] == "coletado"}
    grupos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in todas:
        if r["ibge"] and de <= r["competencia"] <= ate and (r["ibge"], r["orgao"]) in coletados:
            grupos[(r["ibge"], r["orgao"])].append(r)
    mun: dict[str, dict] = {}
    for (ibge, orgao), linhas in grupos.items():
        # O salário-base do cadastro da IPM (ipm_cadastro.py) só vale para o órgão sem folha: com folha, fica a folha.
        folha = [r for r in linhas if r["empresa"] != CADASTRO]
        linhas = folha or linhas
        linhas, so_liquido = _so_liquido(linhas)
        feito = (_prefeitura if orgao == "prefeitura" else _camara)(linhas, meses, links.get((ibge, orgao), ""))
        if feito and not folha:
            # Uma observação do cadastro, não a folha do mês: a página diz isso na fonte.
            feito["base"] = max(r["coletado_em"][:10] for r in linhas)
            feito["link"] = linhas[0]["fonte"].replace("/api/transparencia-pessoal-funcionarios",
                                                       "/transparencia/item/api-de-dados-abertos-de-pessoal")
        if feito and so_liquido:
            feito["liquido"] = True
            if orgao == "camara":
                # No líquido, quem "recebe mais" é quem tem menos desconto: presidente e "alguns até" ficam de fora.
                feito["presidente"] = feito["maior"] = None
        if feito:
            mun.setdefault(ibge, {})["p" if orgao == "prefeitura" else "c"] = feito
    versao = json.loads(ESPELHO.read_text())["versao"] if ESPELHO.exists() else None
    return {"fonte": FONTE, "gerado": date.today().isoformat(), "versao": versao, "teto": TETO,
            "meses": meses, "mun": dict(sorted(mun.items()))}


def _faixa(r: dict, campo: str) -> float | None:
    if not (r.get(campo) or "").strip():
        return None
    valor = round(float(r[campo]), 2)
    if not MINIMO <= valor <= TETO:
        raise SystemExit(f"{SEM_FOLHA.name}: {campo} fora da faixa em {r['municipio']}: {valor}")
    return valor


def com_sem_folha(doc: dict) -> dict:
    """Põe no resumo os órgãos de sem-folha.csv, só onde não há folha coletada do órgão (a folha ganha).

    `fonte` = empenho: a Câmara não publica a folha dos vereadores; o subsídio sai dos empenhos dela (`empenho` = a data
    em que foram vistos). `fonte` = por-cargo: o portal publica só o valor de cada cargo, sem o nome de quem recebe
    (`porCargo` = o mês do valor). Nos dois, não há lista de pessoas nem meses."""
    for r in ler_csv(SEM_FOLHA) if SEM_FOLHA.exists() else []:
        chave = "p" if r["orgao"] == "prefeitura" else "c"
        cidade = doc["mun"].setdefault(r["ibge"], {})
        if chave in cidade and not (cidade[chave].get("empenho") or cidade[chave].get("porCargo")):
            continue
        if r["fonte"] not in ("empenho", "por-cargo"):
            raise SystemExit(f"{SEM_FOLHA.name}: fonte desconhecida em {r['municipio']}: {r['fonte']}")
        o = {"link": r["link"], "de": None, "ate": None, "meses": 0, "coleta": r["data"], "pessoas": [], "total": 0}
        if r["fonte"] == "empenho":
            o["empenho"] = r["data"]
        else:
            o["porCargo"] = r["competencia"]
        o["como"] = r["como"]
        if chave == "p":
            prefeito = _faixa(r, "prefeito")
            if prefeito is None:
                raise SystemExit(f"{SEM_FOLHA.name}: falta o prefeito em {r['municipio']}")
            o |= {"prefeito": prefeito, "vice": _faixa(r, "vice"), "serie": [None] * len(doc.get("meses") or [])}
        else:
            vereador = _faixa(r, "vereador")
            if vereador is None:
                raise SystemExit(f"{SEM_FOLHA.name}: falta o vereador em {r['municipio']}")
            o |= {"vereador": vereador, "presidente": None, "maior": None, "vereadores": int(r["vereadores"])}
        cidade[chave] = o
    doc["mun"] = dict(sorted(doc["mun"].items()))
    return doc


def publicar(doc: dict) -> None:
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    for destino in (RESUMO, REFERENCIA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    pref = sum("p" in v for v in doc["mun"].values())
    cam = sum("c" in v for v in doc["mun"].values())
    print(f"{doc['meses'][0]} a {doc['meses'][-1]}: {len(doc['mun'])} cidades ({pref} prefeituras, {cam} Câmaras); "
          f"{RESUMO.relative_to(RAIZ)} e {REFERENCIA.relative_to(RAIZ)} ({len(texto) / 1e6:.1f} MB)")


def main() -> None:
    p = argparse.ArgumentParser(prog="folha-municipal-site", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sem-baixar", action="store_true", help=f"só copia {REFERENCIA.relative_to(RAIZ)} para o site")
    a = p.parse_args()
    if a.sem_baixar:
        RESUMO.parent.mkdir(parents=True, exist_ok=True)
        doc = com_sem_folha(json.loads(REFERENCIA.read_text(encoding="utf-8")))
        RESUMO.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"cópia de referência: {RESUMO.relative_to(RAIZ)}")
        return
    publicar(com_sem_folha(resumir()))


if __name__ == "__main__":
    main()
