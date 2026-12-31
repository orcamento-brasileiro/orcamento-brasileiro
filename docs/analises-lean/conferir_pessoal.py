"""Limite de pessoal das prefeituras em 2025, em cada leitura de Legislacao/Pessoal.lean.

    python3 -I conferir_pessoal.py RAIZ rgf-2025.jsonl [rgf-2021.jsonl] [voluntarias-2026.json]

rgf-*.jsonl vêm de baixar_rgf.py (RGF Anexo 1 do Executivo, com as deduções linha a linha).
As organizações sociais vêm de pipeline/referencia/saude-entidades.json (MSC de dezembro: elemento
85, contrato de gestão, nas funções saúde e educação).
"""
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

RAIZ = Path(sys.argv[1])
LIM = .54


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


# Deduções do art. 19, § 1º, como o manual do Tesouro as lista (campo de Pessoal.Rgf)
LISTADAS = {
    "indenizacoes por demissao": "indenizacoes",
    "decorrentes de decisao judicial": "judicialAnterior",
    "despesas de exercicios anteriores": "deaAnterior",
    "inativos e pensionistas com recursos vinculados": "inativosVinculados",
    "agentes comunitarios de saude": "agentesSaude",
    "parcela dedutivel referente ao piso salarial": "pisoEnfermagem",
}
SEM_DEDUCAO = ("despesa bruta", "pessoal ativo", "vencimentos", "obrigacoes patronais", "pessoal inativo",
               "aposentadorias", "pensoes", "outras despesas de pessoal decorrentes", "despesas nao computadas",
               "despesa liquida", "despesa total com pessoal", "despesa com pessoal nao executada", "beneficios previdenciarios")


def ler(caminho):
    out = {}
    for l in open(caminho):
        l = json.loads(l)
        if not l["itens"]:
            continue
        r = {"outras": 0.0, "outrasNomes": [], **{v: 0.0 for v in LISTADAS.values()}}
        for i in l["itens"]:
            c, col, v = norm(i["conta"]), norm(i["coluna"]), float(i["valor"] or 0)
            if col.startswith("total"):
                if c.startswith("despesa bruta"):
                    r.setdefault("bruta", v)
                elif c.startswith("despesa liquida"):
                    r.setdefault("liquida", v)
                elif c.startswith("outras despesas de pessoal decorrentes"):
                    r.setdefault("terceirizacao", v)
                elif any(c.startswith(k) for k in LISTADAS):
                    r[next(LISTADAS[k] for k in LISTADAS if c.startswith(k))] += v
                elif not c.startswith(SEM_DEDUCAO):
                    r["outras"] += v
                    r["outrasNomes"].append(i["conta"][:70])
            elif col.startswith("inscritas") and c.startswith("despesa liquida"):
                r.setdefault("rap", v)
            elif col == "valor":
                if c.startswith("despesa total com pessoal"):
                    r.setdefault("dtp", v)
                elif "ajustada para calculo" in c:
                    r.setdefault("rcl", v)
            elif col.startswith("% sobre") and c.startswith("despesa total com pessoal"):
                r.setdefault("pct", v)
        if r.get("bruta") and r.get("rcl"):
            out[l["ibge"]] = r
    return out


r25 = ler(sys.argv[2])
r21 = ler(sys.argv[3]) if len(sys.argv) > 3 and Path(sys.argv[3]).exists() else {}
os_ = json.loads((RAIZ / "pipeline/referencia/saude-entidades.json").read_text())["mun"]
nomes = {str(m["ibge"]): f'{m["nome"]} ({m["uf"]})' for m in json.loads(
    (RAIZ / "site/public/data/cidades/municipios.json").read_text())} if False else {}

listadas = lambda r: sum(r[v] for v in LISTADAS.values())
declarada = lambda r: r["bruta"] - (listadas(r) + r["outras"]) + r.get("rap", 0)   # Pessoal.declarada
dalei = lambda r: r["bruta"] - listadas(r) + r.get("rap", 0)                          # Pessoal.daLei
doe = lambda r: dalei(r) + r["deaAnterior"]                                            # Pessoal.doE

print(f"prefeituras com o RGF completo: {len(r25)}")
conta_errada = [k for k, r in r25.items() if r.get("dtp") and abs(declarada(r) - r["dtp"]) > max(1000, .001 * r["dtp"])]
print(f"\n1. A conta fecha? Bruta − deduções + restos a pagar = despesa total declarada: "
      f"{len(r25) - len(conta_errada)} sim, {len(conta_errada)} não")
for k in conta_errada[:5]:
    r = r25[k]
    print(f"   {k}: recalculada {declarada(r) / 1e6:.1f} mi, declarada {r['dtp'] / 1e6:.1f} mi")

print("\n2. Quantas ficam acima de 54% em cada leitura")
acima = {}
for nome, f in (("declarada (recalculada)", declarada), ("da lei: sem deduções fora da lista", dalei),
                ("do 'e': despesa de exercício anterior não sai", doe)):
    acima[nome] = {k for k, r in r25.items() if f(r) > LIM * r["rcl"]}
    print(f"   {nome:48s} {len(acima[nome]):5d}")
print("   deduções fora da lista:", Counter(n for r in r25.values() for n in r["outrasNomes"]).most_common(6))

print("\n3. Organizações sociais (contrato de gestão) na saúde e na educação: quanto do contrato teria de")
print("   ser salário para a prefeitura passar de 54% (STN e TCE-MT mandam contar; TCE-SP e TCE-PR, não)")
faixas = Counter()
for k, r in r25.items():
    if dalei(r) > LIM * r["rcl"]:
        continue
    os_val = sum((os_.get(k, {}).get(f) or [0, 0, 0])[2] for f in ("10", "12"))
    if os_val <= 0:
        continue
    s = (LIM * r["rcl"] - dalei(r)) / os_val
    faixas["até 30%" if s <= .3 else "30% a 60%" if s <= .6 else "60% a 100%" if s <= 1 else "nem com 100%"] += 1
for k in ("até 30%", "30% a 60%", "60% a 100%", "nem com 100%"):
    print(f"   {k:14s} {faixas[k]:5d}")

print("\n4. Terceirização (art. 18, § 1º): a MSC mostra elemento 34 na saúde e na educação, o RGF não")
sem = [k for k, r in r25.items() if not r.get("terceirizacao")
       and sum((os_.get(k, {}).get(f) or [0] * 5)[4] for f in ("10", "12")) > 0]
print(f"   prefeituras: {len(sem)}")

if r21:
    print("\n5. LC 178, art. 15: quem estava acima em 2021 tem até 2032, cortando 10% do excesso por ano")
    p = Counter()
    fora = []
    for k in acima["declarada (recalculada)"]:
        r = r25[k]
        e25 = declarada(r) / r["rcl"] * 100 - 54
        r0 = r21.get(k)
        if not r0:
            p["sem o RGF de 2021"] += 1
            continue
        e21 = (r0["dtp"] if r0.get("dtp") else declarada(r0)) / r0["rcl"] * 100 - 54
        g = ("excesso novo (não estava acima em 2021)" if e21 <= 0 else
             "dentro da transição (cortou ao menos 30% do excesso de 2021)" if e25 <= .7 * e21 else
             "fora da transição (cortou menos que o exigido)")
        p[g] += 1
        if g.startswith("fora"):
            fora.append((k, e21, e25))
    for k, n in p.most_common():
        print(f"   {k:62s} {n:5d}")

    if len(sys.argv) > 4:
        vol = json.loads(Path(sys.argv[4]).read_text())
        print("\n6. As que ficaram fora da transição em 2025 e receberam repasse voluntário em 2026")
        print("   (LC 178, art. 15, § 1º, e LRF, art. 23, § 3º, I: não poderia receber; já sem saúde, educação,")
        print("   assistência, defesa civil e emendas individuais, de bancada e Pix)")
        com = [(k, e21, e25, vol[k]) for k, e21, e25 in fora if vol.get(k, [0, 0, 0])[2] > 0]
        print(f"   {len(com)} de {len(fora)}; soma R$ {sum(v[2] for *_, v in com) / 1e6:.1f} mi "
              f"(antes de tirar as emendas: R$ {sum(v[0] for *_, v in com) / 1e6:.1f} mi)")
        for k, e21, e25, v in sorted(com, key=lambda x: -x[3][2])[:15]:
            print(f"   {k}  excesso 2021 {e21:5.1f} p.p.  2025 {e25:5.1f} p.p.  voluntárias R$ {v[2] / 1e6:6.2f} mi")
