"""O que cada prefeitura informou ao Tesouro sobre o dinheiro de emenda parlamentar: quanto chegou,
quanto empenhou, liquidou e pagou, e em que área (função), ano a ano desde 2023.

    uv run emendas-msc                          # 2023 até o último ano fechado; ~6 h na primeira vez
    uv run emendas-msc --uf SP --limite 20      # um teste curto
    uv run emendas-msc --so-cache               # monta a saída só com o que já está no cache

Fonte: a Matriz de Saldos Contábeis (MSC) que cada prefeitura manda todo mês ao Tesouro (SICONFI, API
aberta em apidatalake.tesouro.gov.br, msc_orcamentaria), classe 6 (execução do orçamento). Cada linha
traz a fonte do recurso (4 dígitos: o 1º diz se é dinheiro do ano ou de anos anteriores, os outros 3 são
a fonte padronizada da Portaria STN 710/2021) e um "complemento da fonte" (o CO, 4 dígitos) que marca as
emendas. Desde 2023 essa marcação é a mesma para todos os entes:

- fonte 706: transferência especial da União (a emenda "Pix", art. 166-A da Constituição);
- CO 3110 e 3111: emenda individual federal (com finalidade definida, ou a Pix junto com a fonte 706);
- CO 3120 e 3121: emenda de bancada federal;
- CO 3130: emenda de comissão; CO 3140: emenda de relator;
- fonte 710: transferência especial do estado (a Pix das emendas de deputado estadual);
- CO 3210 e 3211: emenda individual estadual; CO 3220 e 3221: emenda de bancada estadual.

(Anexo II da Portaria STN 710/2021, na redação da Portaria STN 636/2026, que também cria, a partir de
2027, a marca "EP" para as emendas do próprio orçamento, como as dos vereadores.) A emenda com finalidade
definida (o fundo a fundo da saúde, o convênio) entra na fonte da área (600 do SUS, 700 dos convênios…)
e só se distingue pelo CO. A marca vale para a receita (o que chegou) e para a despesa paga com ela.

Contas usadas (classe 6, PCASP):
- 6.2.1.2 receita realizada (o que chegou). Os rendimentos da aplicação financeira (natureza 1.3.2.1)
  ficam à parte: são da emenda, mas não vieram de Brasília.
- 6.2.2.1.3.01 a .07, crédito empenhado. .03 liquidado a pagar, .04 pago, .07 liquidado inscrito em
  restos a pagar processados: liquidado = .03 + .04 + .07; pago = .04. No encerramento do ano o que não
  foi pago sai de .01–.03 e vai para .05–.07, então .03 + .04 sozinhos dão só o pago.
- 6.3.1.4 e 6.3.2.2: restos a pagar (não processados e processados) pagos no ano, isto é, empenhos de
  anos anteriores pagos neste. A emenda muitas vezes é paga assim, no ano seguinte.

Matriz: a mensal de dezembro (MSCC), saldo final, que já inclui o encerramento e é mandada por mais
prefeituras que a de encerramento (MSCE). Se a de dezembro faltar, usa a MSCE (movimento do período).
Conferido em Pitangueiras (SP), 2025: as duas dão o mesmo valor, e o empenhado e o pago da saúde batem
com a DCA (R$ 57,95 mi e R$ 49,39 mi).

Comparação: o que a prefeitura e os fundos municipais receberam de emenda federal segundo a CGU (Portal
da Transparência, pipeline/referencia/emendas.json, coluna "prefeitura"). A marcação é autodeclarada e,
num teste com 26 cidades (docs/levantamento-emenda-siconfi.md), só uma parte das prefeituras marca tudo:
umas não marcam nada, outras marcam a receita e não a despesa, outras põem todas as emendas na fonte 706.
Por isso cada cidade sai com uma "qualidade" (ver `qualidade`), e o site só deve mostrar as que batem.

Cache por ente em data/raw/siconfi/msc-emendas/{ano}.json.gz: [medida, tipo, função, grupo de despesa,
valor], só as linhas de emenda, mais os totais do ente. Saída em pipeline/referencia/emendas-msc.json:
    {"fonte", "gerado", "anos", "tipos": {código: rótulo}, "funcoes": {código: nome},
     "resumo": {qualidade: número de cidades}, "brasil": {ano: {...}},
     "mun": {ibge: {"q": qualidade, "r": recebido na MSC / CGU, "d": empenhado / recebido,
                    "a": {ano: {"cgu": valor, "rec": {tipo: valor}, "rend": valor, "emp": valor,
                                "liq": valor, "pag": valor, "rpp": valor, "f": {função: liquidado},
                                "g": {grupo: liquidado}, "est": {"rec": valor, "emp": valor, "liq": valor,
                                "pag": valor, "rpp": valor}}}}}}
"rec", "emp", "liq", "pag", "rpp", "f" e "g" são das emendas federais; "est", das estaduais.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import cidades as c
from .fontes import ano_fechado

REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "emendas-msc.json"
CGU = c.RAIZ / "pipeline" / "referencia" / "emendas.json"
MES_VIRADA = 3        # a MSC de dezembro vence no fim de janeiro; a partir de março o ano anterior conta como fechado
PRIMEIRO_ANO = 2023   # as fontes padronizadas (Portaria Conjunta STN/SOF 20/2021) valem desde o orçamento de 2023
FONTE = ("Tesouro Nacional, SICONFI: Matriz de Saldos Contábeis (MSC) de dezembro, classe 6, fontes e "
         "complementos de fonte de emendas parlamentares; comparação com a CGU, Portal da Transparência")

TIPOS = {"pix": "transferência especial (Pix) federal", "indiv": "emenda individual federal",
         "bancada": "emenda de bancada federal", "comissao": "emenda de comissão",
         "relator": "emenda de relator", "est_pix": "transferência especial (Pix) do estado",
         "est_indiv": "emenda individual estadual", "est_bancada": "emenda de bancada estadual"}
ESTADUAIS = {"est_pix", "est_indiv", "est_bancada"}
CO_TIPO = {"3110": "indiv", "3111": "indiv", "3120": "bancada", "3121": "bancada", "3130": "comissao",
           "3140": "relator", "3210": "est_indiv", "3211": "est_indiv", "3220": "est_bancada", "3221": "est_bancada"}

FUNCOES = {"01": "Legislativa", "02": "Judiciária", "03": "Essencial à Justiça", "04": "Administração",
           "05": "Defesa nacional", "06": "Segurança pública", "07": "Relações exteriores",
           "08": "Assistência social", "09": "Previdência social", "10": "Saúde", "11": "Trabalho",
           "12": "Educação", "13": "Cultura", "14": "Direitos da cidadania", "15": "Urbanismo",
           "16": "Habitação", "17": "Saneamento", "18": "Gestão ambiental", "19": "Ciência e tecnologia",
           "20": "Agricultura", "21": "Organização agrária", "22": "Indústria", "23": "Comércio e serviços",
           "24": "Comunicações", "25": "Energia", "26": "Transporte", "27": "Desporto e lazer",
           "28": "Encargos especiais", "99": "Reserva de contingência"}
GRUPOS = {"1": "pessoal", "2": "juros", "3": "custeio", "4": "investimentos (obras e equipamentos)",
          "5": "inversões financeiras", "6": "amortização"}

RECEITA = "621200000"
EMPENHADO = {f"62213{i:02d}00" for i in range(1, 8)}   # 622130100 … 622130700
LIQUIDADO = {"622130300", "622130400", "622130700"}
PAGO = {"622130400"}
RP_PAGO = {"631400000", "632200000"}


def tipo_de(fonte: str | None, co: str | None) -> str | None:
    """Tipo de emenda pela fonte (4 dígitos, o 1º é o exercício) e pelo complemento; None se não é emenda."""
    f = (fonte or "")[1:]
    if f == "706":
        return "pix"
    if f == "710":
        return "est_pix"
    return CO_TIPO.get(co or "")


def compactar(itens: list[dict]) -> list[list]:
    """Linhas da MSC -> [medida, tipo, função, grupo, valor], somadas; só as de emenda, mais os totais do ente
    (medida "rec_total" e "emp_total", tipo ""). Cada item traz "_s": +1 se o valor é movimento do período
    (débito positivo), -1 se é saldo final (crédito positivo)."""
    soma: dict[tuple[str, str, str, str], float] = defaultdict(float)
    for r in itens:
        conta = r.get("conta_contabil")
        v = (r["valor"] if r.get("natureza_conta") == "D" else -r["valor"]) * r.get("_s", 1)
        t = tipo_de(r.get("fonte_recursos"), r.get("complemento_fonte"))
        if conta == RECEITA:
            soma[("rec_total", "", "", "")] += v
            if t:
                rend = str(r.get("natureza_receita") or "").startswith("1321")
                soma[("rend" if rend else "rec", t, "", "")] += v
            continue
        if conta in EMPENHADO:
            soma[("emp_total", "", "", "")] += v
        if not t or conta not in EMPENHADO | RP_PAGO:
            continue
        nd = str(r.get("natureza_despesa") or "")
        if nd[2:4] == "91":   # intraorçamentária: a prefeitura pagando a ela mesma
            continue
        fun = str(r.get("funcao") or "").zfill(2) if r.get("funcao") is not None else ""
        grupo = nd[1:2]
        if conta in RP_PAGO:
            soma[("rpp", t, fun, grupo)] += v
            continue
        soma[("emp", t, fun, grupo)] += v
        if conta in LIQUIDADO:
            soma[("liq", t, fun, grupo)] += v
        if conta in PAGO:
            soma[("pag", t, fun, grupo)] += v
    return [[m, t, f, g, round(v, 2)] for (m, t, f, g), v in sorted(soma.items()) if abs(v) >= 0.005]


def _paginas(params: dict) -> list[dict]:
    itens: list[dict] = []
    offset = 0
    while True:
        d = c._get("msc_orcamentaria", {**params, "offset": offset})
        itens += d["items"]
        if not d.get("hasMore"):
            return itens
        offset += d["limit"]


def baixar(cache: c.CacheAno, ano: int, ibge: int, consultar: bool) -> list[list] | None:
    """Linhas compactadas do ente; [] se ele não mandou a MSC de dezembro; None se a consulta falhou."""
    if str(ibge) in cache.dados:
        return cache.dados[str(ibge)]
    if not consultar:
        return None
    base = {"id_ente": ibge, "an_referencia": ano, "me_referencia": 12, "classe_conta": 6}
    try:
        itens = _paginas({**base, "co_tipo_matriz": "MSCC", "id_tv": "ending_balance"})
        sinal = -1
        if not itens:
            itens = _paginas({**base, "co_tipo_matriz": "MSCE", "id_tv": "period_change"})
            sinal = 1
    except Exception as e:
        print(f"  {ibge} {ano}: {e}", flush=True)
        return None
    for r in itens:
        r["_s"] = sinal
    cache.guardar(ibge, itens)
    return cache.dados[str(ibge)]


def resumir_ano(linhas: list[list], cgu: float) -> dict:
    """Linhas compactadas de um ano -> o bloco "a"[ano] da saída."""
    rec: dict[str, float] = defaultdict(float)
    fed = {"emp": 0.0, "liq": 0.0, "pag": 0.0, "rpp": 0.0}
    est = {"rec": 0.0, "emp": 0.0, "liq": 0.0, "pag": 0.0, "rpp": 0.0}
    fun: dict[str, float] = defaultdict(float)
    grp: dict[str, float] = defaultdict(float)
    rend = 0.0
    for m, t, f, g, v in linhas:
        if not t:
            continue
        if m == "rend":
            rend += v
        elif t in ESTADUAIS:
            if m in est:
                est[m] += v
        elif m == "rec":
            rec[t] += v
        elif m in fed:
            fed[m] += v
            if m == "liq":
                fun[f or "??"] += v
                grp[g or "?"] += v
    out = {"cgu": round(cgu), "rec": {t: round(v) for t, v in rec.items() if round(v)}, "rend": round(rend),
           **{k: round(v) for k, v in fed.items()},
           "f": {k: round(v) for k, v in sorted(fun.items(), key=lambda kv: -kv[1]) if round(v) > 0},
           "g": {k: round(v) for k, v in sorted(grp.items()) if round(v) > 0}}
    if any(round(v) for v in est.values()):
        out["est"] = {k: round(v) for k, v in est.items()}
    return out


def qualidade(anos: dict[str, dict]) -> tuple[str, float | None, float | None]:
    """Quanto dá para confiar na marcação da cidade, somando os anos:
    - "bate": o que a prefeitura diz ter recebido de emenda federal fica entre 70% e 130% do que a CGU diz
      ter pago a ela, e o empenhado com a marca é pelo menos metade do recebido (a despesa também é marcada);
    - "so_receita": marca o que chegou, mas quase nada da despesa (empenhado < 30% do recebido);
    - "parcial": marca menos de 70% do que a CGU diz ter chegado (mas pelo menos 10%);
    - "acima": marca mais de 130% (outros recursos marcados como emenda, ou a CGU não achou o repasse);
    - "nao_marca": a CGU diz que chegou dinheiro e a MSC não marca nem 10% dele;
    - "sem_emenda": nem a CGU nem a MSC têm emenda (menos de R$ 50 mil);
    - "sem_msc": a prefeitura não mandou a MSC de dezembro de nenhum dos anos.
    Devolve (qualidade, recebido / CGU, empenhado / recebido)."""
    if not anos:
        return "sem_msc", None, None
    cgu = sum(a["cgu"] for a in anos.values())
    rec = sum(sum(a["rec"].values()) for a in anos.values())
    emp = sum(a["emp"] for a in anos.values())
    r = rec / cgu if cgu > 0 else None
    d = emp / rec if rec > 0 else None
    if cgu < 50_000 and rec < 50_000:
        return "sem_emenda", r, d
    if cgu > 0 and rec < 0.1 * cgu:
        return "nao_marca", r, d
    if d is not None and d < 0.3:
        return "so_receita", r, d
    if r is None or r > 1.3:
        return "acima", r, d
    if r < 0.7:
        return "parcial", r, d
    return ("bate" if d is not None and d >= 0.5 else "parcial"), r, d


def montar(entes: list[dict], por_ano: dict[int, list], cgu_mun: dict) -> dict:
    mun: dict[str, dict] = {}
    brasil: dict[str, dict] = {}
    for i, e in enumerate(entes):
        ibge = str(e["cod_ibge"])
        anos = {}
        for ano, brutos in por_ano.items():
            linhas = brutos[i]
            if linhas:   # [] = não mandou; None = falhou
                cgu = (cgu_mun.get(ibge, {}).get(str(ano)) or [0, 0])[1]
                anos[str(ano)] = resumir_ano(linhas, cgu)
        q, r, d = qualidade(anos)
        mun[ibge] = {"q": q, "r": None if r is None else round(r, 3), "d": None if d is None else round(d, 3), "a": anos}
    for ano in por_ano:
        b = defaultdict(float)
        for m in mun.values():
            a = m["a"].get(str(ano))
            if not a:
                continue
            b["cidades"] += 1
            b["cgu"] += a["cgu"]
            b["rec"] += sum(a["rec"].values())
            for k in ("emp", "liq", "pag", "rpp"):
                b[k] += a[k]
            if m["q"] == "bate":
                b["cidades_bate"] += 1
                b["cgu_bate"] += a["cgu"]
                b["rec_bate"] += sum(a["rec"].values())
                b["pag_bate"] += a["pag"] + a["rpp"]
        brasil[str(ano)] = {k: round(v) for k, v in b.items()}
    resumo: dict[str, int] = defaultdict(int)
    for m in mun.values():
        resumo[m["q"]] += 1
    return {"fonte": FONTE, "gerado": date.today().isoformat(), "anos": sorted(por_ano), "tipos": TIPOS,
            "funcoes": FUNCOES, "grupos": GRUPOS, "resumo": dict(sorted(resumo.items(), key=lambda kv: -kv[1])),
            "brasil": brasil, "mun": mun}


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-msc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--anos", help=f"ex.: 2023,2024 (padrão: {PRIMEIRO_ANO} até o último ano fechado)")
    p.add_argument("--uf", help="só as cidades de um estado (teste)")
    p.add_argument("--ibge", help="só estas cidades, separadas por vírgula (teste)")
    p.add_argument("--limite", type=int, help="no máximo N cidades (teste)")
    p.add_argument("--paralelo", type=int, default=3)
    p.add_argument("--so-cache", action="store_true", help="monta a saída com o que já está no cache, sem consultar")
    args = p.parse_args()

    anos = [int(a) for a in args.anos.split(",")] if args.anos else list(range(PRIMEIRO_ANO, ano_fechado(MES_VIRADA) + 1))
    entes = [e for e in c.baixar_entes() if e.get("esfera") == "M"]
    if args.uf:
        entes = [e for e in entes if e.get("uf") == args.uf.upper()]
    if args.ibge:
        quero = {int(x) for x in args.ibge.split(",")}
        entes = [e for e in entes if e["cod_ibge"] in quero]
    # Os maiores primeiro: se a carga parar no meio, as cidades com mais gente já estão prontas.
    entes.sort(key=lambda e: -(e.get("populacao") or 0))
    if args.limite:
        entes = entes[: args.limite]

    por_ano: dict[int, list] = {}
    for ano in anos:
        cache = c.CacheAno(ano, anexo="msc-emendas", filtro=compactar)
        faltam = sum(str(e["cod_ibge"]) not in cache.dados for e in entes)
        print(f"MSC {ano}: {len(entes)} cidades, {faltam} a consultar", flush=True)
        t0 = time.time()
        feitas = 0

        def um(e: dict, cache=cache, ano=ano):
            nonlocal feitas
            r = baixar(cache, ano, e["cod_ibge"], not args.so_cache)
            feitas += 1
            if feitas % 200 == 0:
                print(f"  {ano}: {feitas}/{len(entes)} ({time.time() - t0:.0f}s)", flush=True)
            return r

        try:
            with ThreadPoolExecutor(args.paralelo) as ex:
                por_ano[ano] = list(ex.map(um, entes))
        finally:
            cache.salvar()
        sem = sum(1 for b in por_ano[ano] if b == [])
        falhas = sum(1 for b in por_ano[ano] if b is None)
        print(f"  {ano}: {len(entes) - sem - falhas} com MSC; {sem} sem a de dezembro; {falhas} falharam", flush=True)

    cgu_mun = json.loads(CGU.read_text(encoding="utf-8"))["mun"]
    doc = montar(entes, por_ano, cgu_mun)
    print("qualidade da marcação:", ", ".join(f"{k} {v}" for k, v in doc["resumo"].items()), flush=True)
    for ano, b in doc["brasil"].items():
        if b.get("cgu"):
            print(f"  {ano}: CGU R$ {b['cgu'] / 1e9:.2f} bi às prefeituras; MSC marca R$ {b['rec'] / 1e9:.2f} bi recebidos, "
                  f"R$ {b['emp'] / 1e9:.2f} bi empenhados, R$ {(b['pag'] + b['rpp']) / 1e9:.2f} bi pagos (com restos)", flush=True)
    REFERENCIA.parent.mkdir(parents=True, exist_ok=True)
    REFERENCIA.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} ({REFERENCIA.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
