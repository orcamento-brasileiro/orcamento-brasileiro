#!/usr/bin/env python3
"""Prepara o vídeo "Sua Cidade" de São Paulo inteiro (frases a–h) para a cena no estilo Vox.

Lê (só leitura) a pasta do vídeo atual, fora do git:
    docs/divulgacao/videos/cidade/_saida/narracao-sao-paulo.wav  (voz Schedar, a mesma do vídeo publicado)
    docs/divulgacao/videos/cidade/_saida/tempos-sao-paulo.json    (tempos por palavra que o produzir.sh gera)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/geo.js    (contornos dos estados e dos municípios de SP)
    docs/divulgacao/videos/cidade/_cidades/sp-sao-paulo/dados.json
e do site: site/public/data/cidades/municipios.json e mapa/municipios.geojson (as cidades da mesma faixa).

e a receita por origem da prefeitura (Siconfi, DCA Anexo I-C), guardada em saida/dca-receitas-<ano>.json.

Com --respiro r:2.0, põe 2 s de silêncio na pausa depois da frase r (para a animação terminar antes do corte)
e atrasa os tempos de tudo o que vem depois.

Com --voz <pasta>, usa a narracao.wav e o tempos.json dessa pasta (a voz nova do roteiro-sp-v2.json, gravada
pelo voz.py e conferida pelo tempos_whisper.py na caixa mao) em vez dos do vídeo publicado.

Escreve:
    saida/audio/narracao.wav      a narração inteira, com folga no fim para o cartão final
    cena/assets/tempos.js         palavras com tempo
    cena/assets/parecidas.js      as cidades da mesma faixa de população, com um ponto de cada
    cena/assets/receitas.js       de cada R$ 100 que entraram, quanto veio de cada origem
    cena/assets/geo.js, dados.js, three.min.js

    python3 docs/video-vox/prepara.py [--voz docs/video-vox/saida/voz-v2] [--respiro r:2.0]
"""
import argparse
import json
import shutil
import subprocess
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = Path.home() / "Projects/orcamento-br"
CID = RAIZ / "docs/divulgacao/videos/cidade"
SAIDA_ATUAL = CID / "_saida"
PASTA_SP = CID / "_cidades/sp-sao-paulo"
SITE = RAIZ / "site/public/data"
ASSETS = AQUI / "cena/assets"
FOLGA = 1.9  # o cartão final fica um pouco depois da última palavra (no publicado: 78,2 s de fala, 79,8 de vídeo)
DCA = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca?an_exercicio={ano}&no_anexo=DCA-Anexo%20I-C&id_ente={ibge}"


def receitas(ibge, ano):
    """De onde veio a receita do ano: líquida das deduções (Fundeb e outras), como a receita de dados.json.

    Grupos: impostos da prefeitura (1.1: ISS, IPTU, ITBI, imposto de renda retido e taxas), governo do estado
    (1.7.2), Fundeb (1.7.5.1), governo federal (1.7.1), empréstimos (2.1) e o resto (rendimento do caixa,
    contribuição dos servidores à previdência, venda de bens, transferências de capital e outras)."""
    cache = AQUI / f"saida/dca-receitas-{ibge}-{ano}.json"
    if not cache.exists():
        req = urllib.request.Request(DCA.format(ano=ano, ibge=ibge), headers={"User-Agent": "orcamento-br-video"})
        cache.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    v = {}
    for x in json.load(open(cache))["items"]:
        if x["cod_conta"].startswith("RI") or " - " not in x["conta"]:
            continue  # intraorçamentárias e totais
        cod = x["conta"].split(" - ")[0].strip()
        sinal = 1 if x["coluna"] == "Receitas Brutas Realizadas" else -1
        v[cod] = v.get(cod, 0) + sinal * x["valor"]
    g = lambda c: v.get(c, 0.0)
    total = g("1.0.0.0.00.0.0") + g("2.0.0.0.00.0.0")
    r = {"ano": ano, "total": total,
         "propria": g("1.1.0.0.00.0.0"), "iss": g("1.1.1.4.51.0.0"), "iptu": g("1.1.1.2.50.0.0"), "itbi": g("1.1.1.2.53.0.0"),
         "estado": g("1.7.2.0.00.0.0") + g("2.4.2.0.00.0.0"), "icms": g("1.7.2.1.50.0.0"), "ipva": g("1.7.2.1.51.0.0"),
         "fundeb": g("1.7.5.1.00.0.0"),
         "uniao": g("1.7.1.0.00.0.0") + g("2.4.1.0.00.0.0"), "sus": g("1.7.1.3.50.0.0"), "fpm": g("1.7.1.1.00.0.0"),
         "emprestimos": g("2.1.0.0.00.0.0")}
    r["outras"] = total - sum(r[k] for k in ("propria", "estado", "fundeb", "uniao", "emprestimos"))
    # de cada R$ 100, em inteiros que somam 100 (maiores restos)
    ks = ["propria", "estado", "fundeb", "uniao", "emprestimos", "outras"]
    bruto = {k: 100 * r[k] / total for k in ks}
    cem = {k: int(bruto[k]) for k in ks}
    for k in sorted(ks, key=lambda k: bruto[k] - cem[k], reverse=True)[:100 - sum(cem.values())]:
        cem[k] += 1
    r["por_cem"] = cem
    return r


def centro(geom):
    """Centroide de área do maior anel (basta para pôr um ponto no mapa)."""
    aneis = [geom["coordinates"][0]] if geom["type"] == "Polygon" else [p[0] for p in geom["coordinates"]]
    r = max(aneis, key=len)
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
        k = x0 * y1 - x1 * y0
        a += k; cx += (x0 + x1) * k; cy += (y0 + y1) * k
    return [round(cx / (3 * a), 4), round(cy / (3 * a), 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voz", help="pasta com narracao.wav e tempos.json (voz nova)")
    ap.add_argument("--respiro", action="append", default=[], help="frase:segundos de silêncio depois dela, ex. r:2.0")
    arg = ap.parse_args()
    voz = arg.voz
    wav, tjs = ((Path(voz) / "narracao.wav", Path(voz) / "tempos.json") if voz
                else (SAIDA_ATUAL / "narracao-sao-paulo.wav", SAIDA_ATUAL / "tempos-sao-paulo.json"))
    ASSETS.mkdir(parents=True, exist_ok=True)
    (AQUI / "saida/audio").mkdir(parents=True, exist_ok=True)

    tempos = json.load(open(tjs))
    # respiros: silêncio no meio da pausa depois de uma frase; tudo o que vem depois anda junto
    cortes = []
    for r in arg.respiro:
        fid, seg = r.split(":")
        fs = tempos["frases"]
        i = next(k for k, f in enumerate(fs) if f["id"] == fid)
        ponto = (fs[i]["t1"] + fs[i + 1]["t0"]) / 2
        cortes.append((ponto, float(seg)))
        for f in fs:
            for obj in [f] + f["palavras"]:
                for k in ("t0", "t1"):
                    if obj[k] > ponto:
                        obj[k] = round(obj[k] + float(seg), 3)
    cortes.sort()
    DURACAO = round(max(p["t1"] for f in tempos["frases"] for p in f["palavras"]) + FOLGA, 2)
    pedacos, ini, filtros = [], 0.0, []
    for k, (ponto, seg) in enumerate(cortes):
        filtros.append(f"[0]atrim={ini}:{ponto},asetpts=PTS-STARTPTS[p{k}];anullsrc=r=24000:cl=mono,atrim=0:{seg}[s{k}]")
        pedacos += [f"[p{k}]", f"[s{k}]"]; ini = ponto
    filtros.append(f"[0]atrim=start={ini},asetpts=PTS-STARTPTS[fim]"); pedacos.append("[fim]")
    grafo = ";".join(filtros) + ";" + "".join(pedacos) + f"concat=n={len(pedacos)}:v=0:a=1,aresample=48000,apad=whole_dur={DURACAO}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-filter_complex", grafo,
                    "-ar", "48000", str(AQUI / "saida/audio/narracao.wav")], check=True)

    palavras = [{"f": f["id"], "w": p["w"], "t0": p["t0"], "t1": p["t1"]} for f in tempos["frases"] for p in f["palavras"]]
    frases = [{"id": f["id"], "t0": f["t0"], "t1": f["t1"], "legenda": f["legenda"]} for f in tempos["frases"]]
    (ASSETS / "tempos.js").write_text("window.TEMPOS = " + json.dumps(palavras, ensure_ascii=False) + ";\n"
                                      + "window.FRASES = " + json.dumps(frases, ensure_ascii=False) + ";\n"
                                      + f"window.DURACAO = {DURACAO};\n")

    dados = json.load(open(PASTA_SP / "dados.json"))
    mun = json.load(open(SITE / "cidades/municipios.json"))["cidades"]
    faixa = next(c for c in mun if c["ibge"] == dados["ibge"] or str(c["ibge"]) == str(dados["ibge"]))["faixa"]
    grupo = {str(c["ibge"]): c for c in mun if c.get("faixa") == faixa}
    geo = json.load(open(SITE / "mapa/municipios.geojson"))
    pontos = []
    for f in geo["features"]:
        i = str(f["properties"]["id"])
        if i == "5300108":  # no municipios.json o Distrito Federal é "53"
            i = "53"
        if i in grupo:
            pontos.append({"ibge": i, "nome": grupo[i]["nome"].split(" (")[0], "uf": grupo[i]["uf"], "ll": centro(f["geometry"])})
    (ASSETS / "parecidas.js").write_text("window.PARECIDAS = " + json.dumps(pontos, ensure_ascii=False) + ";\n")

    rec = receitas(dados["ibge"], dados["ano"])
    (ASSETS / "receitas.js").write_text("window.RECEITAS = " + json.dumps(rec, ensure_ascii=False) + ";\n")
    print("receitas: total", round(rec["total"] / 1e9, 2), "bi (dados.json:", round(dados["gasto"]["receita"] / 1e9, 2), ") | de cada 100:", rec["por_cem"])

    shutil.copy(PASTA_SP / "geo.js", ASSETS / "geo.js")
    # água encanada (Censo 2022), do mesmo arquivo do site que dá o esgoto: no lugar da frase dos bebês (10/12)
    san = json.load(open(SITE / "indicadores/saneamento.json"))
    parte = {k: v[1] / v[0] for k, v in san["mun"].items() if k in grupo and v[0]}
    esg = {k: v[2] / v[0] for k, v in san["mun"].items() if k in grupo and v[0]}
    med = lambda xs: sorted(xs)[len(xs) // 2] if len(xs) % 2 else sum(sorted(xs)[len(xs) // 2 - 1:len(xs) // 2 + 1]) / 2
    dados["agua"] = {"parte": parte[str(dados["ibge"])], "mediana": med(list(parte.values())), "ano": san["ano"]}
    print("água: SP", round(dados["agua"]["parte"] * 100, 1), "% | mediana", round(dados["agua"]["mediana"] * 100, 1),
          "% | esgoto conferido:", round(esg[str(dados["ibge"])], 4), round(med(list(esg.values())), 4), "(dados.json:",
          round(dados["esgoto"]["parte"], 4), round(dados["esgoto"]["mediana"], 4), ")")
    # gasto por aluno com as creches conveniadas (aluno.py, que lê o Censo Escolar)
    arq_aluno = AQUI / f"aluno-{dados['ibge']}-{dados['ano']}.json"
    dados["aluno"] = json.load(open(arq_aluno))
    print("por aluno: SP", round(dados["aluno"]["por_aluno"]), "| mediana", round(dados["aluno"]["mediana"]))
    (ASSETS / "dados.js").write_text("window.DADOS = " + json.dumps(dados, ensure_ascii=False) + ";\n")
    shutil.copy(AQUI / "skill/node_modules/three/build/three.min.js", ASSETS / "three.min.js")

    # conferência dos números que vão para a tela
    por = {a["nome"]: a["por_cem"] for a in dados["areas"]}
    cinco = ["Educação", "Saúde", "Aposentadorias dos servidores", "Transporte", "Ruas e praças"]
    print("caixas:", {n: por[n] for n in cinco}, "outras:", 100 - sum(por[n] for n in cinco), "| soma:", sum(por.values()))
    print("faixa", faixa, "cidades no grupo:", len(grupo), "pontos:", len(pontos), "| n_parecidas em dados.json:", dados["n_parecidas"])
    print("palavras:", len(palavras), "| fim da fala:", palavras[-1]["t1"], "| duração:", DURACAO)


if __name__ == "__main__":
    main()
