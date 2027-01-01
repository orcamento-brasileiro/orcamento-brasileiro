"""Cidades que anotam o ônibus numa área em que as outras não anotam (Administração, Assistência social…).

    uv run onibus-area                  # último ano fechado; ~10 min depois do saude-entidades, ~1h10 sem ele
    uv run onibus-area --so-cache       # monta a saída com o que já está no cache
    uv run onibus-area --sem-baixar     # só copia pipeline/referencia/onibus-area.json (publicação)

Por quê: a página da cidade compara cada área com a das cidades parecidas. Em Cuiabá, em 2025, a Administração
leva R$ 14 de cada R$ 100, contra R$ 8 nas parecidas, mas R$ 4 desses R$ 14 são transporte coletivo. A página avisa
(site/src/lib/onibus-area.ts); o valor oficial da área não muda.

A regra permite: cada gasto tem uma função (a área) e uma subfunção, e as subfunções podem ser combinadas com funções
diferentes daquela a que estão ligadas (Portaria MOG 42/1999, art. 1º, § 4º). A subfunção 453, "transportes coletivos
urbanos", é ligada ao Urbanismo (15), e a maior parte do dinheiro está no Transporte (26). Aqui ficam as outras áreas.

Fonte: a Matriz de Saldos Contábeis (MSC) de dezembro de cada prefeitura (SICONFI, msc_orcamentaria, MSCC, classe 6,
saldo final). A DCA, de onde sai o valor das áreas, só mostra a 453 dentro de "demais subfunções". Empenhado = contas
6.2.2.1.3.xx, sem a modalidade 91 (a prefeitura pagando a ela mesma). Conferido em Cuiabá, 2025: R$ 4.447,5 mi na MSC
e na DCA.

Quem é consultado (a API aceita uma consulta por segundo):
- as cidades em que o cache do saude-entidades (MSC de encerramento, só o liquidado) já mostra a 453 noutra área;
- as que não mandaram a MSC de encerramento, como Cuiabá: dessas, só as que têm na DCA, em alguma área, "demais
  subfunções" de pelo menos 0,5% do gasto, porque é ali dentro que o ônibus tem de caber.
Fica de fora quem só empenhou e nada liquidou no ano: nesse caso o cache do saude-entidades não acusa.

Saída em pipeline/referencia/onibus-area.json, com cópia em site/public/data/indicadores/:
    {"fonte", "ano", "mun": {ibge: {função: empenhado na 453}}}
Só entra a área em que a MSC e a DCA dão o mesmo total (2% de folga) e o ônibus é pelo menos 0,1% do gasto da cidade.
O que a página mostra, e a partir de quanto, é decidido no site.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import cidades as c
from .fontes import ano_fechado

SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "onibus-area.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "onibus-area.json"
MUNICIPIOS = c.RAIZ / "site" / "public" / "data" / "cidades" / "municipios.json"
FONTE = ("Tesouro Nacional, SICONFI: Matriz de Saldos Contábeis (MSC) de dezembro, despesa empenhada na subfunção 453 "
         "(transportes coletivos urbanos) fora das funções Urbanismo e Transporte")
ONIBUS = "453"
DO_ONIBUS = ("15", "26")   # as áreas em que a 453 costuma estar: aí não há o que avisar
MES_VIRADA = 5             # a DCA, com que os valores são conferidos, vence em 30 de abril
CABE = 0.005
MINIMO = 0.001
FOLGA = 0.02


def compactar(itens: list[dict]) -> dict:
    """Linhas da MSC -> {"f": {função: empenhado}, "b": {função: empenhado na 453}}."""
    f: dict[str, float] = defaultdict(float)
    b: dict[str, float] = defaultdict(float)
    for r in itens:
        nd = str(r.get("natureza_despesa") or "")
        if not str(r.get("conta_contabil") or "").startswith("62213") or nd[2:4] == "91" or r.get("funcao") is None:
            continue
        v = -r["valor"] if r.get("natureza_conta") == "D" else r["valor"]   # saldo final: o empenhado é crédito
        fun = str(r["funcao"]).zfill(2)
        f[fun] += v
        if str(r.get("subfuncao") or "").zfill(3) == ONIBUS:
            b[fun] += v
    return {"f": {k: round(v, 2) for k, v in f.items()}, "b": {k: round(v, 2) for k, v in b.items() if abs(v) >= 0.005}}


def baixar(cache: c.CacheAno, ano: int, ibge: int, consultar: bool) -> dict | None:
    """As somas da cidade; {"f": {}, "b": {}} se ela não mandou a MSC de dezembro; None se a consulta falhou."""
    if str(ibge) in cache.dados:
        return cache.dados[str(ibge)]
    if not consultar:
        return None
    itens: list[dict] = []
    try:
        while True:
            d = c._get("msc_orcamentaria", {"id_ente": ibge, "an_referencia": ano, "me_referencia": 12, "classe_conta": 6,
                                            "co_tipo_matriz": "MSCC", "id_tv": "ending_balance", "offset": len(itens)})
            itens += d["items"]
            if not d.get("hasMore"):
                break
    except Exception as e:
        print(f"  {ibge}: {e}", flush=True)
        return None
    cache.guardar(ibge, itens)
    return cache.dados[str(ibge)]


def precisa_consultar(cidade: dict, liquidado: list[list] | None) -> bool:
    """Vale gastar uma consulta com esta cidade? `liquidado`: as linhas dela no cache do saude-entidades."""
    if liquidado:
        return any(sub == ONIBUS and fun not in DO_ONIBUS and nat[1:3] != "91" and v > 0 for fun, sub, nat, v in liquidado)
    total = (cidade.get("total") or [0])[0]
    demais = [v for k, v in (cidade.get("s") or {}).items() if k.endswith(".FU") and k[:2] not in DO_ONIBUS]
    return total > 0 and max(demais, default=0) >= CABE * total


def resumir(cidade: dict, msc: dict) -> dict[str, int]:
    """{função: empenhado na 453} das áreas em que a MSC confirma a DCA."""
    total = (cidade.get("total") or [0])[0]
    out = {}
    for fun, v in sorted(msc["b"].items()):
        dca = (cidade.get("f") or {}).get(fun, [0])[0]
        if fun in DO_ONIBUS or total <= 0 or v < MINIMO * total or dca <= 0:
            continue
        if abs(msc["f"][fun] - dca) <= FOLGA * dca:
            out[fun] = round(v)
    return out


def main() -> None:
    p = argparse.ArgumentParser(prog="onibus-area", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ano", type=int, default=ano_fechado(MES_VIRADA))
    p.add_argument("--paralelo", type=int, default=6)
    p.add_argument("--so-cache", action="store_true", help="monta a saída com o que já está no cache, sem consultar")
    p.add_argument("--sem-baixar", action="store_true", help="só copia a referência para o site")
    args = p.parse_args()
    if args.sem_baixar:
        SAIDA.parent.mkdir(parents=True, exist_ok=True)
        SAIDA.write_text(REFERENCIA.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"saída: {SAIDA.relative_to(c.RAIZ)} (cópia da referência)")
        return

    # Só as cidades com a DCA do ano: é com ela que o valor aparece na página.
    doc = json.loads(MUNICIPIOS.read_text(encoding="utf-8"))
    todas = [x for x in doc["cidades"] if x.get("ano") == args.ano and x["ibge"] != c.IBGE_DF]
    liquidado = c.CacheAno(args.ano, anexo="msc-liquidado").dados
    fila = sorted((x for x in todas if precisa_consultar(x, liquidado.get(str(x["ibge"])))), key=lambda x: -x["pop"])
    cache = c.CacheAno(args.ano, anexo="msc-onibus", filtro=compactar)
    faltam = sum(str(x["ibge"]) not in cache.dados for x in fila)
    print(f"MSC {args.ano}: {len(todas)} cidades com a DCA, {len(fila)} a conferir, {faltam} a consultar", flush=True)
    try:
        with ThreadPoolExecutor(args.paralelo) as ex:
            lidas = list(ex.map(lambda x: baixar(cache, args.ano, x["ibge"], not args.so_cache), fila))
    finally:
        cache.salvar()

    mun = {str(x["ibge"]): r for x, m in zip(fila, lidas) if m and (r := resumir(x, m))}
    falhas = sum(1 for m in lidas if m is None)
    print(f"{len(mun)} cidades com o ônibus noutra área; {sum(1 for m in lidas if m and not m['f'])} sem a MSC de "
          f"dezembro; {falhas} sem resposta", flush=True)
    nomes = {str(x["ibge"]): x for x in todas}
    for ibge, r in sorted(mun.items(), key=lambda kv: -sum(kv[1].values()) / nomes[kv[0]]["total"][0]):
        x = nomes[ibge]
        for fun, v in r.items():
            print(f"  {x['nome']} ({x['uf']}): {doc['funcoes'][fun]}, R$ {v / 1e6:.1f} mi, "
                  f"R$ {100 * v / x['total'][0]:.2f} de cada R$ 100 do gasto (a área leva {100 * x['f'][fun][0] / x['total'][0]:.2f})")
    if falhas:
        raise SystemExit("há cidades sem resposta: rode de novo antes de guardar a referência")
    texto = json.dumps({"fonte": FONTE, "ano": args.ano, "mun": dict(sorted(mun.items()))}, ensure_ascii=False, indent=1) + "\n"
    for destino in (REFERENCIA, SAIDA):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} e {SAIDA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
