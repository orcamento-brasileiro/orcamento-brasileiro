"""CAUC (Tesouro Nacional) × convênios comuns recebidos no ano.

    python3 -I cauc.py municipios-cauc.csv voluntarias.json minimos.json ANO_MINIMOS

municipios-cauc.csv: "Relatório da situação dos municípios no CAUC", Tesouro Transparente (CKAN,
dataset 72b5f371-0c35-4613-8076-c99c821a6410), atualizado em dias úteis. Cada item traz a data de
validade da comprovação; "!" quer dizer que o CAUC não achou a comprovação.

voluntarias.json: saída do voluntarias.py ({ibge: [candidatas, emendas, sobra]}); a sobra é o
convênio comum fora de saúde, educação e assistência, o único que a regra em Lean deixa barrar
(Legislacao/Repasses.lean, teoremas pessoal_so_barra_voluntaria_comum e mesma_tabela).

Cuidado: o CAUC é foto do dia, e a exigência vale na assinatura do convênio, não no pagamento.
Quem aparece aqui recebeu convênio no ano e hoje tem pendência; não quer dizer que assinou
irregular.
"""
import csv
import io
import json
import sys
from collections import Counter

CAUC, VOL, MIN, ANO = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
linhas = open(CAUC, encoding="latin-1").read().splitlines()
print(linhas[0])
cauc = {x["Código IBGE"]: x for x in csv.DictReader(io.StringIO("\n".join(linhas[3:])), delimiter=";")}
ADIMPLENCIA = ["1.1", "1.3", "1.4", "1.5", "2.1.1", "2.1.2"]  # LRF art. 25, § 1º, IV, "a"
MINIMOS = ["5.1", "5.2"]                                     # LRF art. 25, § 1º, IV, "b"
PREVIDENCIA = ["1.1", "4.2"]  # onde a exclusão do parcelamento (ADCT 116, § 7º) deve aparecer

itens = [k for k in next(iter(cauc.values())) if k[:1].isdigit()]
print(f"{len(cauc)} municípios")
for k in itens:
    c = Counter("pendente" if x[k] == "!" else "desabilitado" if x[k] == "Desabilitado" else "ok"
                for x in cauc.values())
    print(f"  item {k}: {dict(c)}")


def pend(x, ks):
    return [k for k in ks if x.get(k) == "!"]


vol = json.load(open(VOL))
casos = []
for ibge, (cand, em, sobra) in vol.items():
    x = cauc.get(ibge)
    if not x or sobra <= 0:
        continue
    p = pend(x, ADIMPLENCIA) + pend(x, MINIMOS)
    if p:
        casos.append((sobra, ibge, x["Nome do Ente Federado"], x["UF"], p))
casos.sort(reverse=True)
print(f"\nConvênio comum recebido no ano e pendência hoje em adimplência ou mínimos: {len(casos)} "
      f"prefeituras, R$ {sum(c[0] for c in casos) / 1e6:.1f} mi")
for c in casos[:15]:
    print(f"  {c[2]} ({c[3]}) R$ {c[0] / 1e3:,.0f} mil, itens {', '.join(c[4])}")

# O CAUC diz que cumpriu o mínimo; o relatório da própria prefeitura diz que não.
m = json.load(open(MIN))["anos"][ANO]


def abaixo(v, i):
    return v[i] is not None and v[i + 1] is not None and 5 <= v[i] < v[i + 1]


for nome, i, item in (("saúde", 0, "5.2"), ("educação", 2, "5.1")):
    ab = [k for k, v in m.items() if abaixo(v, i)]
    ok = [k for k in ab if cauc.get(k, {}).get(item) not in (None, "!")]
    print(f"\n{nome}: {len(ab)} prefeituras declararam no RREO de {ANO} menos que o mínimo "
          f"(ignorando < 5%, provável erro); o CAUC marca {len(ok)} delas como regulares no item {item}")
