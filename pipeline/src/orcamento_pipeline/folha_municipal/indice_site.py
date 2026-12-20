"""Os dados da página /transparencia-verificada: o índice, as notas e os avisos de cada Prefeitura e Câmara, e do
Governo e da Assembleia de cada estado.

    uv run folha-municipal indice-site

Lê notas.csv, marcas.csv e orgaos.csv (cidades) e notas-estados.csv e portais-estados.csv (estados; estados.py),
todos em pipeline/referencia/folha-municipal, no git, e grava
site/public/data/indicadores/transparencia-verificada.json. Não guarda cópia: a publicação diária refaz o arquivo
a partir desses três, que estão no git. Só agregados por órgão: nenhum nome de pessoa.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from datetime import date

from ..cidades import RAIZ
from .comum import ORGAOS, PASTA_REF, chave_orgao, ler_csv
from .notas import NOTAS

MARCAS = PASTA_REF / "marcas.csv"

# O que medimos, um tema por tipo de dado que tentamos tirar do portal. Hoje só a folha dos políticos; a folha de
# todos os servidores, as licitações e os contratos entram aqui quando houver robô para eles, cada um com as
# mesmas quatro notas (publica todo mês, está em dia, dá para baixar, vem completo).
TEMAS = [
    {"id": "folha-politicos", "nome": "Folha dos políticos", "pergunta": "O portal mostra quanto ganham os políticos?"},
    {"id": "folha-servidores", "nome": "Folha dos servidores", "pergunta": "O portal mostra quanto ganham os servidores?"},
    {"id": "verba", "nome": "Verba dos deputados", "pergunta": "O portal mostra em que os deputados gastam a verba?"},
]
# Os temas de cada tipo de órgão, na ordem da coluna "temas" de cada linha. A folha da Assembleia entra aqui
# quando houver robô para ela.
TEMAS_DO_ORGAO = {"p": ["folha-politicos"], "c": ["folha-politicos"], "g": ["folha-servidores"], "a": ["verba"]}
COMPONENTES = ("disponibilidade", "atualidade", "nota_formato", "completude")
SAIDA = RAIZ / "site" / "public" / "data" / "indicadores" / "transparencia-verificada.json"

# o aviso curto da lista; a frase inteira vem de marcas.csv
BARREIRA_CURTA = {"cpf": "Pede CPF", "login": "Pede login", "captcha": "Pede captcha",
                  "anti-robo": "Bloqueia programas", "token": "Pede chave de acesso",
                  "robots": "Proíbe a leitura por programas"}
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


# A categoria do índice: A de 90 a 100, B de 75 a 89, C de 50 a 74, D abaixo de 50 (decidido em 20/12/2026).
LETRAS = ((90, "A"), (75, "B"), (50, "C"), (0, "D"))
MENOS = "−"


def letra(valor: int | None, barreiras: list[str]) -> str:
    """A letra do índice e o sinal da barreira: qualquer barreira (captcha, bloqueio de programas, login, CPF) ganha
    o "−"; pedir o CPF de quem consulta também desce uma letra (A vira B−). Sem índice, sem letra."""
    if valor is None:
        return ""
    i = next(k for k, (de, _) in enumerate(LETRAS) if valor >= de)
    if "cpf" in barreiras:
        i = min(i + 1, len(LETRAS) - 1)
    return LETRAS[i][1] + (MENOS if barreiras else "")


def indice(valores: list[int | None]) -> int | None:
    """A média das notas que existem (a de formato falta quando a folha vem do Tribunal de Contas); None sem nota."""
    v = [x for x in valores if x is not None]
    return round(statistics.fmean(v)) if v else None


def _mes_antes(mes: str, atraso: int | None) -> str:
    """O último mês com valor: o mês da coleta menos o atraso ("2026-12", 1 → "2026-11")."""
    if not mes or atraso is None:
        return ""
    a, m = (int(x) for x in mes.split("-")[:2])
    total = a * 12 + m - 1 - atraso
    return f"{total // 12}-{total % 12 + 1:02d}"


def _fatos_cidade(n: dict) -> list:
    """O que está por trás das notas, para o site responder com palavras e não com número:
    [meses com valor nos últimos 12, último mês com valor (AAAA-MM), formato, colunas que faltam, itens conferidos]."""
    return [_int(n.get("meses_com_valor")), _mes_antes(n.get("mes_coleta", ""), _int(n.get("atraso_meses"))),
            n.get("formato", ""), n.get("faltam", "").replace(" ", ""), _int(n.get("itens_conferidos"))]


def portal(o: dict | None) -> str:
    """O endereço do portal para quem lê: a página da folha que achamos, ou o site do órgão quando o link da folha
    leva parâmetros (matrícula, token, sessão), que não servem para abrir no navegador de outra pessoa."""
    if not o:
        return ""
    link, site = (o.get("link") or "").strip(), (o.get("site") or "").strip()
    if link.startswith("http") and "?" not in link:
        return link
    return site if site.startswith("http") else link.split("?")[0] if link.startswith("http") else ""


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
        # por tema: [publica, emDia, formato, completo, índice do tema, "tce" quando a folha vem do Tribunal, fatos]
        notas_tema = None
        if n:
            comp = [_int(n.get(c)) for c in COMPONENTES]
            notas_tema = [*comp, indice(comp), "tce" if n.get("fonte") == "tce" else "", fatos(n)]
        temas = [notas_tema]
        geral = indice([t[4] for t in temas if t])
        tipos_barreira = sorted(t.strip() for t in (m or {}).get("barreira", "").split(";") if t.strip()) \
            if m and m.get("mostrar") == "sim" else []
        linhas.append([base["uf"], base["municipio"], _int(base.get("ibge")), orgao, portal(por_chave.get(k)), geral,
                       tipo, texto, temas, letra(geral, tipos_barreira), ";".join(tipos_barreira)])
        cont["com_folha" if n else "em_conferencia" if texto == "Em conferência" else (m.get("marca") or "outro")] += 1
        if m and m.get("mostrar") == "sim" and m.get("barreira"):
            cont["com_barreira"] += 1
            for t in m["barreira"].split(";"):
                barreiras[t.strip()] += 1
    # o que o órgão disse ao PNTP × o que entregou (só os avisos que vão ao site contam como "não entregou")
    pntp = Counter()
    # cobertura: dos órgãos do mapa (todas as Prefeituras e Câmaras), quantos entregaram a folha, por estado
    ufs: dict[str, list] = {}
    por_uf: dict[str, list[int]] = {}
    for l in linhas:
        if l[5] is not None:
            por_uf.setdefault(l[0], []).append(l[5])
    for o in orgaos:
        k = chave_orgao(o["uf"], o["municipio"], o["orgao"])
        u = ufs.setdefault(o["uf"], [0, 0, None])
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
    for uf, u in ufs.items():
        u[2] = indice(por_uf.get(uf, []))
    return {
        "gerado": date.today().isoformat(),
        "mesColeta": max((r.get("mes_coleta") or "" for r in notas.values()), default=""),
        "resumo": {**dict(cont), "orgaos_no_pais": len(orgaos), "com_indice": sum(l[5] is not None for l in linhas), "barreiras": dict(barreiras.most_common()),
                   "pntp": dict(pntp)},
        "indice": indice([l[5] for l in linhas]),
        "letras": {l: sum(x[9].rstrip(MENOS) == l for x in linhas) for _, l in LETRAS},
        "temas": TEMAS,
        "temasDoOrgao": TEMAS_DO_ORGAO,
        # o Governo e a Assembleia de cada estado, na mesma forma de "orgaos"
        "estados": estados(),
        # uf: [órgãos no mapa, órgãos que entregaram a folha, índice médio dos que entregaram]
        "ufs": dict(sorted(ufs.items())),
        "colunas": ["uf", "municipio", "ibge", "orgao", "portal", "indice", "aviso", "texto", "temas", "letra",
                    "barreiras"],
        "orgaos": linhas,
    }


def fatos(n: dict) -> list:
    """Os fatos da cidade; nos estados vem também quantos meses o robô leu (pode ser menos que 12)."""
    return _fatos_cidade(n) + ([_int(n["meses_lidos"])] if n.get("meses_lidos") else [])


def estados() -> list[list]:
    """Uma linha por Governo e por Assembleia, na forma das linhas das cidades: [uf, uf (o site escreve o nome), None, "g"|"a", portal,
    índice, aviso, texto, temas, letra, barreiras]. Sem nota e sem barreira: "Ainda não medimos" (sem robô)."""
    from .estados import NOTAS_ESTADOS, ler_portais
    notas = {(r["uf"], r["orgao"]): r for r in ler_csv(NOTAS_ESTADOS)} if NOTAS_ESTADOS.exists() else {}
    linhas = []
    for p in ler_portais():
        n = notas.get((p["uf"], p["orgao"]))
        tipos = [t.strip() for t in p["barreira"].split(";") if t.strip()]
        tipo, texto = "", ""
        if tipos:
            tipo, texto = "b", " e ".join(BARREIRA_CURTA.get(t, t) for t in tipos)
        elif p["marca"] == "nao-achamos":
            tipo, texto = "m", "Ainda não achamos a verba" if p["tema"] == "verba" else "Ainda não achamos a folha"
        elif not n:
            tipo, texto = "m", "Ainda não medimos"
        notas_tema = None
        if n:
            comp = [_int(n.get(c)) for c in COMPONENTES]
            notas_tema = [*comp, indice(comp), "", fatos(n)]
        geral = indice([notas_tema[4]] if notas_tema else [])
        linhas.append([p["uf"], p["uf"], None, "g" if p["orgao"] == "governo" else "a",
                       p["portal"], geral, tipo, texto, [notas_tema], letra(geral, sorted(tipos)), ";".join(sorted(tipos))])
    return linhas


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
