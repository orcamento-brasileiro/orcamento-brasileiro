"""Os dados da página /transparencia-verificada: notas e avisos de cada Prefeitura e Câmara.

    uv run folha-municipal indice-site

Lê notas.csv, marcas.csv e orgaos.csv (pipeline/referencia/folha-municipal, no git) e grava
site/public/data/indicadores/transparencia-verificada.json. Não guarda cópia: a publicação diária refaz o arquivo
a partir desses três, que estão no git. Só agregados por órgão: nenhum nome de pessoa.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import date

from ..cidades import RAIZ
from .comum import ORGAOS, PASTA_REF, chave_orgao, ler_csv
from .notas import NOTAS

MARCAS = PASTA_REF / "marcas.csv"
SAIDA = RAIZ / "site" / "public" / "data" / "indicadores" / "transparencia-verificada.json"

# o aviso curto da lista; a frase inteira vem de marcas.csv
BARREIRA_CURTA = {"cpf": "Pede CPF", "login": "Pede login", "captcha": "Pede captcha",
                  "anti-robo": "Bloqueia programas", "token": "Pede chave de acesso"}
MARCA_CURTA = {"fora-do-ar": "Fora do ar", "nao-achamos": "Ainda não achamos a folha",
               "sem-folha-mensal": "Sem folha mês a mês", "sem-eleitos": "A folha não traz os políticos",
               "nao-avaliado": "Ainda não avaliado"}


def _int(v):
    return int(v) if v not in (None, "") else None


def aviso(m: dict | None) -> tuple[str, str]:
    """('b', 'Pede CPF') para barreira, ('m', 'Ainda não achamos a folha') para marca, ('', '') sem aviso."""
    if not m or m.get("mostrar") != "sim":
        return "", ""
    if m.get("barreira"):
        tipos = [t.strip() for t in m["barreira"].split(";")]
        return "b", " e ".join(BARREIRA_CURTA.get(t, t) for t in tipos)
    curto = MARCA_CURTA.get(m.get("marca", ""), "")
    if m.get("marca") == "fora-do-ar" and m.get("datas"):
        curto = f"Fora do ar em {m['datas']}"
    return ("m", curto) if curto else ("", "")


def montar() -> dict:
    notas = {chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_csv(NOTAS)}
    marcas = {chave_orgao(r["uf"], r["municipio"], r["orgao"]): r for r in ler_csv(MARCAS)}
    orgaos = ler_csv(ORGAOS)
    linhas, cont, barreiras = [], Counter(), Counter()
    por_chave = {chave_orgao(o["uf"], o["municipio"], o["orgao"]): o for o in orgaos}
    for k in sorted(set(notas) | {k for k, m in marcas.items() if m.get("mostrar") == "sim"} | set(por_chave)):
        n, m = notas.get(k), marcas.get(k)
        tipo, texto = aviso(m)
        base = n or (m if m and m.get("mostrar") == "sim" else None) or por_chave[k]
        if not n and not tipo:
            # sem folha e sem marca mostrada: a falha pode ser do nosso programa, então não acusa o portal
            tipo, texto = "m", "Em conferência"
        orgao = "p" if base["orgao"] == "prefeitura" else "c"
        notas_org = [_int(n.get(c)) if n else None for c in ("disponibilidade", "atualidade", "nota_formato", "completude")]
        extra = "tce" if n and n.get("fonte") == "tce" else ""
        linhas.append([base["uf"], base["municipio"], _int(base.get("ibge")), orgao, *notas_org, tipo, texto, extra])
        cont["com_folha" if n else "em_conferencia" if texto == "Em conferência" else (m.get("marca") or "outro")] += 1
        if m and m.get("mostrar") == "sim" and m.get("barreira"):
            cont["com_barreira"] += 1
            for t in m["barreira"].split(";"):
                barreiras[t.strip()] += 1
    # o que o órgão disse ao PNTP × o que entregou (só os avisos que vão ao site contam como "não entregou")
    pntp = Counter()
    # cobertura: dos órgãos do mapa (todas as Prefeituras e Câmaras), quantos entregaram a folha, por estado
    ufs: dict[str, list[int]] = {}
    for o in orgaos:
        k = chave_orgao(o["uf"], o["municipio"], o["orgao"])
        u = ufs.setdefault(o["uf"], [0, 0])
        u[0] += 1
        u[1] += k in notas
        diz = {("True", "True"): "publica_exporta", ("True", "False"): "publica",
               ("False", "False"): "nao_publica"}.get((o.get("publica"), o.get("exporta")))
        if not diz:
            continue
        pntp[f"{diz}"] += 1
        if k in notas:
            pntp[f"{diz}_entregou"] += 1
        elif marcas.get(k, {}).get("mostrar") == "sim":
            pntp[f"{diz}_aviso"] += 1
    return {
        "gerado": date.today().isoformat(),
        "mesColeta": max((r.get("mes_coleta") or "" for r in notas.values()), default=""),
        "resumo": {**dict(cont), "orgaos_no_pais": len(orgaos), "barreiras": dict(barreiras.most_common()),
                   "pntp": dict(pntp)},
        # uf: [órgãos no mapa, órgãos que entregaram a folha]
        "ufs": dict(sorted(ufs.items())),
        "colunas": ["uf", "municipio", "ibge", "orgao", "publica", "emDia", "formato", "completo", "aviso", "texto",
                    "extra"],
        "orgaos": linhas,
    }


def main() -> None:
    doc = montar()
    texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(texto, encoding="utf-8")
    r = doc["resumo"]
    print(f"{len(doc['orgaos'])} órgãos ({r.get('com_folha', 0)} com folha, {r.get('com_barreira', 0)} com barreira); "
          f"{SAIDA.relative_to(RAIZ)} ({len(texto) / 1e6:.1f} MB)")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
