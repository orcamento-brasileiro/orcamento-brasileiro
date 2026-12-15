"""Baixa o RGF Anexo 1 (pessoal do Executivo, fim do ANO) inteiro, com as deduções linha a linha,
das prefeituras com pessoal de 2025 acima de LIMIAR da receita em site/public/data/cidades/pessoal.json.
1 consulta por segundo (limite da API do SICONFI); retoma de onde parou.

    python3 -I baixar_rgf.py RAIZ_DO_REPOSITORIO saida.jsonl [ANO=2025] [LIMIAR=0.45]
"""
import json, sys, time, urllib.parse, urllib.request, pathlib
RAIZ, SAIDA = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
ANO = int(sys.argv[3]) if len(sys.argv) > 3 else 2025
LIMIAR = float(sys.argv[4]) if len(sys.argv) > 4 else .45
pes = json.loads((RAIZ / "site/public/data/cidades/pessoal.json").read_text())["anos"]["2025"]
cods = sorted((k for k, v in pes.items() if v and v[0] and v[1] and v[0] / v[1] >= LIMIAR),
              key=lambda k: -pes[k][0] / pes[k][1])
feitos = {json.loads(l)["ibge"] for l in SAIDA.open()} if SAIDA.exists() else set()
with SAIDA.open("a") as f:
    for i, cod in enumerate(cods):
        if cod in feitos:
            continue
        itens = None
        for per, nr in (("Q", 3), ("S", 2)):
            q = urllib.parse.urlencode({"an_exercicio": ANO, "in_periodicidade": per, "nr_periodo": nr,
                                        "co_tipo_demonstrativo": "RGF", "no_anexo": "RGF-Anexo 01",
                                        "co_esfera": "M", "co_poder": "E", "id_ente": cod})
            for tent in range(3):
                try:
                    req = urllib.request.Request("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf?" + q,
                                                 headers={"User-Agent": "orcamento-br (pesquisa)", "Accept": "application/json"})
                    d = json.load(urllib.request.urlopen(req, timeout=60))
                    itens = [{"coluna": r["coluna"], "conta": r["conta"], "valor": r["valor"]} for r in d["items"]
                             if r["coluna"].lower().startswith(("total", "valor", "% sobre", "inscritas"))]
                    break
                except Exception:
                    time.sleep(10 * (tent + 1))
            time.sleep(1.05)
            if itens:
                break
        f.write(json.dumps({"ibge": cod, "itens": itens}, ensure_ascii=False) + "\n"); f.flush()
        if i % 100 == 0:
            print(i, len(cods), flush=True)
print("fim", flush=True)
