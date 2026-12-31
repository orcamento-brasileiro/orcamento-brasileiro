"""Os portais das maiores empresas mostram o vínculo do servidor (efetivo, comissionado, temporário)?

    uv run --project pipeline python docs/indice-gestao/prototipo/vinculo_portais.py [--por-empresa 12]

Para uma amostra de prefeituras que o robô da folha já coletou (Betha, Fiorilli, Núcleo Gov, Portal TP; IPM pela API
aberta de pessoal, sem o relatório que pede Turnstile), abre a folha inteira do último mês, com o mesmo cliente do robô,
e anota:
- as colunas que o portal mostra e qual delas é o vínculo (a regra de `comum.COLUNAS["vinculo"]`);
- quantos registros a folha tem no mês;
- quantos registros caem em cada valor do vínculo, e esses valores agrupados (efetivo, comissionado, temporário...).

Nada de pessoa é gravado nem impresso: os registros são lidos na memória e só a contagem por valor do vínculo sai.
Na Fiorilli só o cabeçalho é lido (contar pede percorrer a tabela página a página).

Saída: saida/vinculo_portais.csv (uma linha por prefeitura testada).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from orcamento_pipeline.folha_municipal import comum
from orcamento_pipeline.folha_municipal.robos import betha, fiorilli, nucleogov, portaltp

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]
FOLHA = RAIZ / "pipeline" / "referencia" / "folha-municipal"
SAIDA = AQUI / "saida" / "vinculo_portais.csv"
VINCULO = comum.COLUNAS["vinculo"]
# Depois do vínculo, a forma de entrada diz o mesmo: tipo_admissao (Núcleo Gov), formaInvestidura (IPM).
ADMISSAO = re.compile(r"TIPOADMISS|FORMAINVESTID|FORMADEINVESTID|TIPODEADMISS")
MAX_REGISTROS = 20000
GRUPOS = [  # a ordem importa: o primeiro que casar
    ("inativo", r"APOSENT|INATIV|PENSION"),
    ("estagiario", r"ESTAG"),
    ("politico", r"AGENTE POLIT|POLITIC|ELETIV|ELEIT|MANDATO|SUBSIDIO|PREFEIT|SECRETARI|VEREAD"),
    ("comissionado", r"COMISS|\bCC\b|LIVRE NOMEA|NOMEAD|CONFIANCA|AD NUTUM|EXCLUSIVAMENTE EM"),
    ("temporario", r"TEMPOR|CONTRAT|DETERMINADO|EMERGENC|EXCEPCIONAL|SELETIV|\bPSS\b|DESIGNAD|PRAZO"),
    ("efetivo", r"EFETIV|ESTATUT|CONCURS|ESTAVE|PERMANENTE|\bRJU\b|CARREIRA"),
    ("clt", r"\bCLT\b|CELETIST|EMPREGO PUBLICO|EMPREGADO"),
    ("cedido", r"CEDID|CEDEN|DISPOSI|REQUISITAD"),
]
CAMPOS = ["empresa", "uf", "municipio", "ibge", "situacao", "mes", "registros", "campo_vinculo", "colunas",
          "valores", *[g for g, _ in GRUPOS], "outros", "detalhe"]


def grupo(valor: str) -> str:
    v = comum.sem_acento(valor or "").upper()
    for g, rx in GRUPOS:
        if re.search(rx, v):
            return g
    return "outros"


def nomes(campos) -> list[str]:
    return [re.sub(r"[^A-Z0-9]", "", comum.sem_acento(str(c)).upper()) for c in campos]


def achar_vinculo(chaves: list[str]) -> str | None:
    for rx in (VINCULO, ADMISSAO):
        for k, n in zip(chaves, nomes(chaves)):
            if rx.search(n):
                return k
    return None


def resultado(o: dict, empresa: str, mes: str, regs: list[dict] | None, chaves: list[str], campo: str | None,
              contagem: Counter | None = None, detalhe: str = "") -> dict:
    """Só contagens: os registros são descartados aqui."""
    if contagem is None and regs is not None and campo:
        contagem = Counter(str(r.get(campo) or "").strip() for r in regs)
    out = {"empresa": empresa, "uf": o["uf"], "municipio": o["municipio"], "ibge": o["ibge"], "situacao": "lido",
           "mes": mes, "registros": len(regs) if regs is not None else (sum(contagem.values()) if contagem else ""),
           "campo_vinculo": campo or "", "colunas": "; ".join(chaves), "detalhe": detalhe}
    por = Counter()
    for v, n in (contagem or {}).items():
        por[grupo(v)] += n
    out.update({g: por.get(g, 0) if contagem else "" for g, _ in GRUPOS})
    out["outros"] = por.get("outros", 0) if contagem else ""
    out["valores"] = json.dumps(dict((contagem or Counter()).most_common(12)), ensure_ascii=False)
    return out


def com_texto(r: dict) -> list[str]:
    return [k for k, v in r.items() if isinstance(v, str) and re.search(r"[A-Za-zÀ-ÿ]", v)]


# --- uma função por empresa: devolve o resultado de um órgão ---

def t_betha(o: dict) -> dict:
    b = betha.Betha()
    portal, do_link = betha.ler_link(o["link"])
    consulta = int(o["consulta"]) if (o.get("consulta") or "").isdigit() else do_link
    filtros = b.api(portal, f"/consulta/{consulta}/filtros") or []
    tabular = b.api(portal, f"/consulta/{consulta}/tabular") or []
    rot = {f["key"]: (f.get("label") or (f.get("propriedade") or {}).get("title") or f["key"]) for f in filtros + tabular}
    chaves_f = [f["key"] for f in filtros]
    c = b.campos(portal, consulta) or {}
    comp = c.get("competencia")
    meses = sorted((m for m in (betha._mes(x) for x in b.valores(portal, consulta, comp)) if m), reverse=True) if comp else []
    if not meses:
        return resultado(o, "betha", "", None, list(rot.values()), None, detalhe="sem mês")
    ano, mes = meses[0]
    filtro_mes = {comp: [f"{mes:02d}/{ano}"]}
    campo = next((k for rx in (VINCULO, ADMISSAO) for k in rot
                  if rx.search(nomes([k])[0]) or rx.search(nomes([rot[k]])[0])), None)
    total = (b.api(portal, f"/busca-textual/{consulta}?offset=0&limit=1&hiperlink=false", filtro_mes) or {}).get("totalHits")
    contagem = None
    if campo and campo in chaves_f:  # o vínculo é filtro: conta valor a valor, sem ler as linhas
        contagem = Counter()
        for v in b.valores(portal, consulta, campo):
            r = b.api(portal, f"/busca-textual/{consulta}?offset=0&limit=1&hiperlink=false",
                      {**filtro_mes, campo: [v]}) or {}
            contagem[v] = int(r.get("totalHits") or 0)
    elif campo and total and total <= MAX_REGISTROS:  # só coluna: lê o mês e conta na memória
        contagem = Counter(str(r.get(campo) or "").strip() for r in b.linhas(portal, consulta, filtro_mes))
    out = resultado(o, "betha", f"{ano}-{mes:02d}", None, [rot[k] for k in rot], rot.get(campo) if campo else None,
                    contagem, detalhe=f"vínculo {'é filtro' if campo in chaves_f else 'só coluna'}" if campo else "")
    out["registros"] = total
    return out


def t_portaltp(o: dict) -> dict:
    p = portaltp.PortalTP(portaltp.host_do_link(o["link"]))
    ano, mes = map(int, o["ultimo_mes"].split("-"))
    regs = p.mes(ano, mes)
    chaves = sorted({k for r in regs[:50] for k in com_texto(r) if not re.match(r"(nome|valor)_rem\d+", k)})
    campo = achar_vinculo(chaves)
    return resultado(o, "portaltp", o["ultimo_mes"], regs, chaves, campo)


def t_nucleogov(o: dict) -> dict:
    ng = nucleogov.NucleoGov(nucleogov.base_do_link(o["link"]))
    modulo, x = nucleogov.achar_modulo(ng)
    if modulo == "megasoft":
        r = ng.um("megasoft/servidores", pagina=1, tamanhoDaPagina=5000) or {}
        regs = next((v for v in r.values() if isinstance(v, list)), []) if isinstance(r, dict) else []
        mes = f"{r.get('ano')}-{int(r.get('mes') or 0):02d}" if isinstance(r, dict) else ""
    else:
        um = x.get("ultimoMes") or {}
        ano, mes_n = int(um["ano"]), int(um["mes"])
        regs, ini = [], 0
        while ini < MAX_REGISTROS:
            r = ng.um(f"{modulo}/listar", ano=str(ano), mes=f"{mes_n:02d}", limit=f"{ini}, 500") or {}
            d = r.get("dados") or []
            regs += d
            ini += 500
            if not d or ini >= int(r.get("total") or 0):
                break
        mes = f"{ano}-{mes_n:02d}"
    folha = [r for r in regs if not re.search(r"13|DECIMO|AUXILIO|FERIAS|RESCIS",
                                              comum.sem_acento(str(r.get("tipo_folha") or r.get("tipo") or "")).upper())]
    chaves = sorted({k for r in folha[:50] for k in com_texto(r)})
    campo = achar_vinculo(chaves)
    return resultado(o, "nucleogov", mes, folha, chaves, campo, detalhe=f"módulo {modulo}")


def t_fiorilli(o: dict) -> dict:
    f = fiorilli.Fiorilli(fiorilli.base(o["link"]))
    pagina = f.abrir()
    vistas = fiorilli.colunas(pagina)
    todas = list(fiorilli._nomes(pagina).values())
    campo = achar_vinculo(vistas)
    escondida = None if campo else achar_vinculo(todas)
    return resultado(o, "fiorilli", "", None, vistas, campo,
                     detalhe=f"coluna definida mas escondida: {escondida}" if escondida else "só o cabeçalho")


def t_ipm(o: dict) -> dict:
    from urllib.parse import urlsplit
    from orcamento_pipeline.folha_municipal import ipm_salario_base as isb
    host = urlsplit(o["link"]).hostname or ""
    if not host.endswith(".atende.net"):
        raise comum.SemConsulta(f"link fora do atende.net: {o['link']}")
    fonte = f"https://{host}{isb.ROTA}"
    regs, pagina = [], 1
    while len(regs) < MAX_REGISTROS:
        d = isb.ler_pagina(fonte, pagina)
        regs += d.get("registros") or []
        if pagina >= int(d.get("totalPaginas") or 0):
            break
        pagina += 1
    entidade = [r for r in regs if isb.tipo_entidade(str(r.get("entidade") or "")) == "prefeitura"] or regs
    chaves = sorted({k for r in entidade[:50] for k in com_texto(r)})
    campo = achar_vinculo(chaves)
    return resultado(o, "ipm", "cadastro de hoje", entidade, chaves, campo, detalhe="API aberta de pessoal (retrato)")


TESTES = {"betha": t_betha, "fiorilli": t_fiorilli, "nucleogov": t_nucleogov, "portaltp": t_portaltp, "ipm": t_ipm}


def amostra(empresa: str, n: int, semente: int = 20261220) -> list[dict]:
    if empresa == "ipm":
        orgaos = [o for o in csv.DictReader(open(FOLHA / "orgaos.csv", encoding="utf-8"))
                  if o["empresa"] == "ipm" and o["orgao"] == "prefeitura" and ".atende.net" in (o["link"] or "")]
    else:
        orgaos = [o for o in csv.DictReader(open(FOLHA / "estado" / f"{empresa}.csv", encoding="utf-8"))
                  if o["orgao"] == "prefeitura" and o["situacao"] == "coletado"]
    random.Random(semente).shuffle(orgaos)
    return orgaos[:n]


def rodar(empresa: str, n: int) -> list[dict]:
    out = []
    for o in amostra(empresa, n):
        try:
            r = TESTES[empresa](o)
        except Exception as e:  # noqa: BLE001 — um portal fora do ar não para o teste
            r = {"empresa": empresa, "uf": o["uf"], "municipio": o["municipio"], "ibge": o["ibge"],
                 "situacao": "erro", "detalhe": f"{type(e).__name__}: {str(e)[:160]}"}
            if not isinstance(e, (ConnectionError, comum.SemConsulta, TimeoutError, OSError, ValueError, KeyError)):
                traceback.print_exc(file=sys.stderr)
        print(empresa, o["municipio"], o["uf"], r["situacao"], r.get("campo_vinculo", ""), r.get("registros", ""),
              flush=True)
        out.append(r)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--por-empresa", type=int, default=12)
    ap.add_argument("--empresas", default=",".join(TESTES))
    a = ap.parse_args()
    empresas = a.empresas.split(",")
    with ThreadPoolExecutor(len(empresas)) as ex:
        todos = [r for rs in ex.map(lambda e: rodar(e, a.por_empresa), empresas) for r in rs]
    SAIDA.parent.mkdir(exist_ok=True)
    with open(SAIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, CAMPOS, extrasaction="ignore")
        w.writeheader()
        w.writerows(todos)
    print(f"\n{len(todos)} prefeituras em {SAIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
