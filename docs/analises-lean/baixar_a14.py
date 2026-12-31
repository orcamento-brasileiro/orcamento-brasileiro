"""Baixa o RREO Anexo 14 (6º bimestre de 2025) de todas as prefeituras, 1 consulta por segundo.
Guarda as linhas de saúde, educação e Fundeb (valor e %) em a14/2025.jsonl; retoma de onde parou."""
import json, sys, time, urllib.request, urllib.parse, pathlib
RAIZ = pathlib.Path(sys.argv[1]); SAIDA = pathlib.Path(sys.argv[2])
entes = json.loads((RAIZ / "data/raw/siconfi/entes.json").read_text())
mins = json.loads((RAIZ / "site/public/data/cidades/minimos.json").read_text())["anos"]["2025"]
cods = [str(e["cod_ibge"]) for e in entes if e["esfera"] == "M" and str(e["cod_ibge"]) in mins]
populacao = {str(e["cod_ibge"]): e.get("populacao") or 0 for e in entes}
feitos = set()
if SAIDA.exists():
    feitos = {json.loads(l)["ibge"] for l in SAIDA.open()}
with SAIDA.open("a") as f:
    for i, cod in enumerate(cods):
        if cod in feitos:
            continue
        tipos = ("RREO Simplificado", "RREO") if populacao.get(cod, 0) < 50000 else ("RREO", "RREO Simplificado")
        linhas = None
        for tent in range(6):
            tipo = tipos[tent % 2]
            q = urllib.parse.urlencode({"an_exercicio": 2025, "nr_periodo": 6, "co_tipo_demonstrativo": tipo,
                                        "no_anexo": "RREO-Anexo 14", "id_ente": cod})
            url = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo?" + q
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "orcamento-br (pesquisa)", "Accept": "application/json"})
                d = json.load(urllib.request.urlopen(req, timeout=60))
                time.sleep(1.05)
                linhas = [{"conta": r["conta"], "coluna": r["coluna"], "valor": r["valor"]} for r in d["items"]
                          if any(w in r["conta"].lower() for w in ("saúde", "ensino", "fundeb", "impostos"))]
                if linhas:
                    break
                if tent % 2 == 1:
                    break
            except Exception as e:
                time.sleep(5 * (tent + 1))
        f.write(json.dumps({"ibge": cod, "linhas": linhas}, ensure_ascii=False) + "\n"); f.flush()
        if i % 200 == 0:
            print(i, len(cods), flush=True)
        time.sleep(1.05)
print("fim", flush=True)
