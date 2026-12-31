# /// script
# dependencies = ["num2words", "truststore"]
# ///
"""Monta o vídeo "Sua Cidade" de qualquer cidade no estilo Vox (o molde é o vídeo de São Paulo, aprovado em 11/12/2026).

    uv run --no-project --script docs/video-vox/cidade.py <ibge>              # dados, roteiro, mapas, foto e a cena
    uv run --no-project --script docs/video-vox/cidade.py --audio <pasta>     # depois da voz: narração com respiro e tempos

Escreve em docs/video-vox/saida/cidades/<uf>-<nome>/:
    dados.json      os números (os do site, como o dados_cidade.py do agente, mais água, gasto por aluno e receita por origem)
    roteiro.json    as frases a, b, r, c–h no formato do voz.py (cada trecho [fala, legenda])
    marcas.json     onde, na fala, entra cada peça da cena ("c:22#2" = a 2ª vez que a frase c diz "22")
    index.html      a cena (molde.html com as marcas, as áreas e os blocos que a cidade tem)
    assets/         mosaicos Esri (Brasil, estado, cidade, centro), foto, contornos, dados.js, cidade.js
    foto.json       de onde veio a foto e a licença
Sai com código 2 e a lista do que falta quando a cidade não deve virar vídeo.

Os números e as frases saem dos dados; nada da cidade fica escrito à mão. Os mesmos arquivos do site que o
agente usa (site/public/data), mais aluno-todas-<ano>.json (aluno.py --todas) e a DCA do Siconfi (prepara.receitas).
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import truststore  # noqa: E402  (os certificados do sistema: o Python do uv não confia na cadeia daqui)

truststore.inject_into_ssl()
sys.dont_write_bytecode = True  # a pasta do agente (docs/divulgacao/videos/cidade) é só leitura
AQUI = Path(__file__).resolve().parent
RAIZ = Path.home() / "Projects/orcamento-br"
# no Mac, os caminhos do repositório; na caixa mao (o agente), o video.sh da caixa passa os de lá
CID = Path(os.environ.get("VOX_CODIGO", RAIZ / "docs/divulgacao/videos/cidade"))   # dados_cidade.py e gera_cidade.py
SITE = Path(os.environ.get("VOX_DADOS", RAIZ / "site/public/data"))                # os arquivos que o site serve
SAIDA = Path(os.environ.get("VOX_SAIDA", AQUI / "saida/cidades"))
COMUM = Path(os.environ.get("VOX_COMUM", AQUI / "cena/assets"))  # brasil.jpg, sat_meta.js, three.min.js e fontes/
SKILL = Path(os.environ.get("VOX_SKILL", AQUI / "skill"))       # stitch_maps.py da finn-vox-maps
sys.path.insert(0, str(CID))
sys.path.insert(0, str(AQUI))
from dados_cidade import coletar  # noqa: E402
from gera_cidade import DO, dinheiro, ext, ext_dec, milhar, moradores, por_pessoa, slug, tela, virgula  # noqa: E402
from icones import ICONES  # noqa: E402


def ext_f(n):
    """ext() no feminino, para contar cidades: "quarenta e duas", "duzentas e uma" (Osasco saiu "quarenta e dois")."""
    tr = {"um": "uma", "dois": "duas"}
    return " ".join(tr.get(w, w[:-5] + "entas" if w.endswith("entos") else w) for w in ext(n).split())
from prepara import centro as centroide, receitas  # noqa: E402

UA = {"User-Agent": "orcamento-br-video/1.0"}
FOLGA = 1.9
# referência: São Paulo, para quem a coreografia da câmera foi feita (alvo = centro do retângulo da cidade)
SP = {"alvo": [-46.5945, -23.6825], "ext": 0.639, "est_alvo": [-48.6355, -22.5475], "est_ext": 8.2557}
CONGRESSO = [-47.8640, -15.7999]
# fotos escolhidas à mão, no lugar da automática: São Paulo usa a do vídeo aprovado em 10/12 (CC0, sem crédito)
# fotos escolhidas à mão, olhando (12/12: a busca automática trouxe Belém de Lisboa, refeitório, foto dos anos 1940)
FOTO_ESCOLHIDA = {
    "3550308": "Sao Paulo Brazil Skyline Aerial, December 2024.jpg",
    "5208707": "Goiânia vista do setor Bueno.jpg",
    "4314902": "Vista da Câmara Municipal de Porto Alegre pelo Tribunal Regional Federal da 4.ª Região.jpg",
    "3518800": "Vista do Jardim Cocaia - Guarulhos - panoramio.jpg",
    "1501402": "A panoramic view of the historic center of Belém do Pará.jpg",
    "3509502": "Vista aérea centro de Campinas 07.jpg",
    "2111300": "Vista de São Luís, MA.jpg",
    "2704302": "Ponta Verde vista da Pajuçara - panoramio.jpg",
}

# como cada área aparece: (falado depois de "para", rótulo na tela, linha de baixo)
AREA = {
    "12": ("a educação", "educação", None), "10": ("a saúde", "saúde", None),
    "09": ("a aposentadoria dos servidores", "aposentadorias", "dos servidores"),
    "26": ("o transporte", "transporte", None), "15": ("ruas e praças", "ruas e praças", None),
    "28": ("dívida e repasses", "dívida e repasses", None), "16": ("moradia", "moradia", None),
    "04": ("a administração", "administração", None), "08": ("a assistência social", "assistência social", None),
    "06": ("a segurança", "segurança", "guarda e defesa civil"), "17": ("água e esgoto", "água e esgoto", None),
    "01": ("a Câmara de vereadores", "Câmara", "de vereadores"), "13": ("a cultura", "cultura", None),
    "27": ("o esporte", "esporte", None), "18": ("o meio ambiente", "meio ambiente", None),
    "20": ("a agricultura", "agricultura", None), "14": ("direitos da cidadania", "direitos", "da cidadania"),
    "11": ("o trabalho", "trabalho", None), "23": ("comércio e serviços", "comércio", "e serviços"),
    "24": ("a comunicação", "comunicação", None), "19": ("ciência e tecnologia", "ciência", "e tecnologia"),
    "22": ("a indústria", "indústria", None), "25": ("a energia", "energia", None),
}
COR = {"12": "#0e6b3b", "10": "#c8331f", "09": "#1b1b1b", "26": "#e0b400", "15": "#3f6fb5", "28": "#8a7f68",
       "16": "#e58a3a", "04": "#8e5aa8", "08": "#d98aa6", "06": "#2f4a63", "17": "#4fa59a", "01": "#6b4f2a", "13": "#b7a22e"}
SOBRA = ["#7a9e3c", "#a3485a", "#5b7f99", "#c98d5a", "#6d6d9e", "#9c7b3a", "#3c7a6b", "#b05f8f"]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode())


def cap(s):
    return s[0].upper() + s[1:]


class Frase:
    """Uma frase do roteiro. m() devolve a âncora de uma palavra da legenda, contando as repetições na frase."""

    def __init__(self, fid):
        self.id, self.trechos = fid, []

    def t(self, fala, leg=None):
        self.trechos.append([fala, leg or fala])
        return len(self.trechos) - 1

    def m(self, ti, palavra, n=1):
        alvo = norm(palavra)
        antes = sum(1 for tr in self.trechos[:ti] for w in tr[1].split() if norm(w) == alvo)
        dentro = sum(1 for w in self.trechos[ti][1].split() if norm(w) == alvo)
        if dentro < n:
            raise SystemExit(f"âncora: a frase {self.id} (trecho {ti}) não diz {palavra!r} {n} vez(es): {self.trechos[ti][1]}")
        k = antes + n
        return f"{self.id}:{alvo}" + (f"#{k}" if k > 1 else "")


def baixa(url, timeout=60, tentativas=3):
    for i in range(tentativas):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception:
            if i == tentativas - 1:
                raise
            time.sleep(2 * (i + 1))


def aneis(f):
    g = f["geometry"]
    return [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]


def caixa(rs):
    xs = [x for r in rs for x, _ in r]
    ys = [y for r in rs for _, y in r]
    c = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
    return c, max(max(ys) - min(ys), (max(xs) - min(xs)) * math.cos(math.radians(c[1]))), (min(xs), max(xs), min(ys), max(ys))


def dentro(p, rs):
    x, y = p
    n = 0
    for r in rs:
        for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                n += 1
    return n % 2 == 1


def mediana(v):
    v = sorted(v)
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


# ---------------------------------------------------------------- dados
def dados(ibge):
    d = coletar(ibge, SITE)
    mun = json.load(open(SITE / "cidades/municipios.json"))["cidades"]
    grupo = {str(c["ibge"]) for c in mun if c.get("faixa") == d["faixa"]}
    problemas = [p for p in d["problemas"] if not p.startswith(("sem mortalidade", "sem emendas"))]
    san = json.load(open(SITE / "indicadores/saneamento.json"))
    v = san["mun"].get(str(ibge))
    if v and v[0]:
        partes = [x[1] / x[0] for k, x in san["mun"].items() if k in grupo and x[0]]
        d["agua"] = {"parte": v[1] / v[0], "mediana": mediana(partes), "ano": san["ano"]}
    else:
        d["agua"] = None
        problemas.append("sem água encanada")
    if d.get("prefeito"):  # o salário do meio, entre os prefeitos das cidades do mesmo tamanho (o mesmo grupo da posição)
        fo = json.load(open(SITE / "indicadores/folha-municipal.json"))
        sal = [fo["mun"][k]["p"]["prefeito"] for k in grupo if fo["mun"].get(k, {}).get("p", {}).get("prefeito")]
        d["prefeito"]["mediana"] = mediana(sal) if len(sal) == d["prefeito"]["de"] else None
    arq = AQUI / f"aluno-todas-{d['ano']}.json"
    al = json.load(open(arq)) if arq.exists() else None
    if al and str(ibge) in al["cidades"]:
        x, fx = al["cidades"][str(ibge)], al["faixas"][str(d["faixa"])]
        d["aluno"] = {"por_aluno": x[0], "rede_municipal": x[1], "conveniadas": x[2], "mediana": fx["mediana"], "n": fx["n"], "ano": al["ano"]}
    else:
        d["aluno"] = None
        problemas.append(f"sem gasto por aluno (rode aluno.py --todas {d['ano']})")
    try:
        d["receitas"] = receitas(int(ibge), d["ano"])
        if d["gasto"]["receita"] and abs(d["receitas"]["total"] / d["gasto"]["receita"] - 1) > 0.03:
            problemas.append(f"receita por origem ({d['receitas']['total'] / 1e6:.0f} mi) não bate com a receita ({d['gasto']['receita'] / 1e6:.0f} mi)")
    except Exception as e:  # noqa: BLE001
        d["receitas"] = None
        problemas.append(f"sem receita por origem (DCA): {e}")
    if len([a for a in d["areas"] if a["cod"] != "outras"]) < 5:
        problemas.append("menos de cinco áreas com 1% do gasto")
    d["problemas_vox"] = problemas
    return d


# ---------------------------------------------------------------- roteiro
def roteiro(d):
    nome, ano, grande = d["nome"], d["ano"], d["faixa"] == 6
    de_nome = ("do " if nome in DO else "de ") + nome
    outras = "as outras cidades grandes" if grande else "as outras cidades do mesmo tamanho"
    nas_outras = "nas outras cidades grandes" if grande else "nas outras cidades do mesmo tamanho"
    M, V, F = {}, {}, []

    # a · abertura
    a = Frase("a")
    pf, pl, _ = moradores(d["pop"])
    a.t(f"Para onde foi o dinheiro da prefeitura {de_nome} em {ext(ano)}?", f"Para onde foi o dinheiro da prefeitura {de_nome} em {ano}?")
    a.t(f"A cidade tem {pf} moradores.", f"A cidade tem {pl} de moradores." if d["pop"] >= 1e6 else f"A cidade tem {pl} moradores.")
    prefixo = f"Para onde foi o dinheiro da prefeitura {de_nome[:3]}".split()
    M["aNome"] = a.m(0, nome.split()[0], 1 + sum(norm(w) == norm(nome.split()[0]) for w in prefixo))
    M["aPop"] = a.m(1, pl.split()[0])
    M["aCidade"] = a.m(1, "cidade")
    V["popTxt"] = pl + (" de" if d["pop"] >= 1e6 else "") + " moradores"
    F.append(a)

    # b · recebeu, gastou, por morador
    b = Frase("b")
    g = d["gasto"]
    R, G = g["receita"], g["empenhado"]
    S = R - G
    rf, rl = dinheiro(R)
    sf, sl = dinheiro(abs(S))
    verbo = "sobraram" if S >= 0 else "faltaram"
    b.t(f"A prefeitura recebeu {rf}" + (" de reais" if rf.endswith(("ões", "ão")) else ""), f"A prefeitura recebeu {rl}")
    M["bR"] = b.m(0, "R$")
    if 0 <= S / R < 0.02:
        b.t(f"e gastou quase tudo: {verbo} {sf}.", f"e gastou quase tudo: {verbo} {sl}.")
        M["bQuase"] = b.m(1, "quase")
        V["gastou"] = "quase tudo"
    elif -0.02 < S / R < 0:  # gastou mais do que recebeu, por pouco: "quase tudo" com "faltaram" se contradizia (BH, 11/12)
        b.t(f"e gastou um pouco mais: {verbo} {sf}.", f"e gastou um pouco mais: {verbo} {sl}.")
        M["bQuase"] = b.m(1, "pouco")
        V["gastou"] = "um pouco mais"
    else:
        gf, gl = dinheiro(G)
        b.t(f"e gastou {gf}: {verbo} {sf}.", f"e gastou {gl}: {verbo} {sl}.")
        M["bQuase"] = b.m(1, "R$")
        V["gastou"] = tela(G)
    M["bGastou"] = b.m(1, "gastou")
    M["bSobra"] = b.m(1, verbo)
    V["saldoVerbo"], V["saldo"] = verbo, tela(abs(S))
    pmf, pml = por_pessoa(g["por_morador"])
    b.t(f"Dá {pmf} por morador.", f"Dá {pml} por morador.")
    M["bDa"], M["bPm"], M["bPor"] = b.m(2, "Dá"), b.m(2, pml.split()[1]), b.m(2, "por")
    rz = g["por_morador"] / g["mediana_por_morador"]
    if abs(rz - 1) < 0.05:
        ef, el, kb, kw = "quase o mesmo que", "quase o mesmo que", "quase igual", "ao que gastam, por morador,"
    elif 1.45 <= rz < 1.55:
        ef, el, kb, kw = "uma vez e meia o que", "uma vez e meia o que", "1,5 vez", "o que gastam, por morador,"
    elif 1.9 <= rz < 2.1:
        ef, el, kb, kw = "o dobro do que", "o dobro do que", "o dobro", "do que gastam, por morador,"
    elif 2.9 <= rz < 3.1:
        ef, el, kb, kw = "o triplo do que", "o triplo do que", "o triplo", "do que gastam, por morador,"
    else:
        p_ = round(abs(rz - 1) * 100)
        lado = "a mais" if rz > 1 else "a menos"
        ef, el, kb, kw = f"{ext(p_)} por cento {lado} do que", f"{p_}% {lado} do que", f"{'+' if rz > 1 else '−'}{p_}%", f"{lado} do que gastam, por morador,"
    fx = d["faixa_nome"]
    fx_fala = re.sub(r"\d+", lambda m_: ext(int(m_.group())), fx)
    com = "com " if fx.startswith(("mais", "até")) else ""
    n = d["n_parecidas"]
    b.t(f"É {ef} gastam, por morador, as outras {ext_f(n)} cidades {com}{fx_fala}.", f"É {el} gastam, por morador, as outras {n} cidades {com}{fx}.")
    M["bUma"], M["bGastam"], M["bOutras"] = b.m(3, b.trechos[3][1].split()[1]), b.m(3, "gastam,"), b.m(3, "outras")
    V["razao"], V["razaoKw"] = kb, f"{kw} {outras}"
    V["grupo"] = f"AS {n + 1} CIDADES {com.upper()}{fx.replace('habitantes', 'moradores').upper()}"
    F.append(b)

    # r · de onde veio
    r = Frase("r")
    pc = d["receitas"]["por_cem"]
    r.t("De onde veio esse dinheiro?")
    M["rEsse"] = r.m(0, "esse")
    r.t(f"De cada cem reais, {ext(pc['propria'])} são impostos que a própria prefeitura cobra, como o ISS e o IPTU.",
        f"De cada R$ 100, R$ {pc['propria']} são impostos que a própria prefeitura cobra, como o ISS e o IPTU.")
    M["rCada"], M["rProp"], M["rIss"], M["rIptu"] = r.m(1, "cada"), r.m(1, str(pc["propria"])), r.m(1, "ISS"), r.m(1, "IPTU.")
    ve = lambda x: "veio" if x == 1 else "vieram"  # noqa: E731
    r.t(f"{cap(ext(pc['estado']))} {ve(pc['estado'])} do governo do estado: a parte da cidade no ICMS e no IPVA.",
        f"R$ {pc['estado']} {ve(pc['estado'])} do governo do estado: a parte da cidade no ICMS e no IPVA.")
    M["rEst"], M["rEstado"], M["rParte"], M["rIcms"], M["rIpva"] = (r.m(2, str(pc["estado"])), r.m(2, "estado:"), r.m(2, "parte"),
                                                                  r.m(2, "ICMS"), r.m(2, "IPVA."))
    if pc["fundeb"] > 0:
        r.t(f"{cap(ext(pc['fundeb']))} {ve(pc['fundeb'])} do Fundeb, o fundo da educação.", f"R$ {pc['fundeb']} {ve(pc['fundeb'])} do Fundeb, o fundo da educação.")
        M["rFun"], M["rFundo"] = r.m(3, str(pc["fundeb"])), r.m(3, "fundo")
    so = pc["uniao"] < 10
    i = r.t(f"E {'só ' if so else ''}{ext(pc['uniao'])} {ve(pc['uniao'])} do governo federal.", f"E {'só ' if so else ''}R$ {pc['uniao']} {ve(pc['uniao'])} do governo federal.")
    M["rSo"], M["rUn"], M["rGov"], M["rFederal"] = r.m(i, "só" if so else "E"), r.m(i, str(pc["uniao"])), r.m(i, "governo"), r.m(i, "federal.")
    V["rSoTxt"] = "e só" if so else "e"
    # o resto, para fechar os R$ 100 (sem isso a conta parava em ~83 e ninguém dizia de onde vinha o resto; 11/12)
    resto = 100 - pc["propria"] - pc["estado"] - pc["fundeb"] - pc["uniao"]
    if resto > 0:
        de_onde = ("de empréstimos, do rendimento do dinheiro em caixa e de outras receitas" if pc["emprestimos"] >= 1
                   else "do rendimento do dinheiro em caixa, da contribuição dos servidores para a aposentadoria e de outras receitas")
        i = r.t(f"Os outros {ext(resto)} vieram {de_onde}.", f"Os outros R$ {resto} vieram {de_onde}.")
        M["rOutros"], M["rCaixa"] = r.m(i, str(resto)), r.m(i, "caixa,")
        M["rEmp"] = r.m(i, "empréstimos,") if pc["emprestimos"] >= 1 else M["rOutros"]
        M["rUnFim"] = M["rOutros"] + "-0.25"
        V["rResto"] = f"R$ {resto}"
        V["rRestoSub"] = "empréstimos, caixa e outras" if pc["emprestimos"] >= 1 else "rendimento do caixa e outras"
    else:
        M["rOutros"] = M["rCaixa"] = M["rEmp"] = M["rFederal"]
        M["rUnFim"] = "c^-0.55"
    F.append(r)

    # c · para onde foi
    c = Frase("c")
    A = [x for x in d["areas"] if x["cod"] != "outras"][:5]
    v = [x["por_cem"] for x in A]
    p = [AREA.get(x["cod"], (x["nome"].lower(), x["nome"].lower(), None))[0] for x in A]
    resto = 100 - sum(v)
    c.t(f"E para onde foi? De cada cem reais gastos, {ext(v[0])} foram para {p[0]}", f"E para onde foi? De cada R$ 100 gastos, R$ {v[0]} foram para {p[0]}")
    c.t(f"e {ext(v[1])} para {p[1]}.", f"e R$ {v[1]} para {p[1]}.")
    c.t(f"{cap(ext(v[2]))} foram para {p[2]},", f"R$ {v[2]} foram para {p[2]},")
    c.t(f"{ext(v[3])} para {p[3]} e {ext(v[4])} para {p[4]}.", f"R$ {v[3]} para {p[3]} e R$ {v[4]} para {p[4]}.")
    c.t(f"Os outros {ext(resto)} se dividiram entre todas as outras áreas.", f"Os outros R$ {resto} se dividiram entre todas as outras áreas.")
    M["cDe"], M["c100"], M["cGastos"] = c.m(0, "De", 1), c.m(0, "100"), c.m(0, "gastos,")
    onde = [(0, 1), (1, 1), (2, 1), (3, 1), (3, 1 + (v[3] == v[4]))]
    for k, (ti, nn) in enumerate(onde):
        M[f"cV{k}"] = c.m(ti, str(v[k]), nn)
        palavra = next(w for w in p[k].split() if w not in ("a", "o", "as", "os"))
        M[f"cW{k}"] = c.m(ti, palavra.rstrip(",."), 1)
    M["cOutros"], M["cResto"], M["cDividiram"] = c.m(4, "outros"), c.m(4, str(resto)), c.m(4, "dividiram")
    sobra = iter(SOBRA)
    areas = []
    for x in A:
        _, rot, sub = AREA.get(x["cod"], (None, x["nome"].lower(), None))
        areas.append({"cod": x["cod"], "rot": cap(rot), "tela": rot, "sub": sub, "v": x["por_cem"], "cor": COR.get(x["cod"]) or next(sobra)})
    areas.append({"cod": "outras", "rot": "Outras áreas", "sub": "todas juntas", "v": resto, "cor": "#b9b09a"})
    F.append(c)

    # d · como a cidade está
    dd = Frase("d")
    dd.t("E a cidade, como está?")
    M["dComo"] = dd.m(0, "como")
    al = d["aluno"]

    def mil(x):
        if x >= 10000:
            n_ = int(round(x, -3))
            return f"{ext(n_ // 1000)} mil", f"R$ {n_ // 1000} mil"
        n_ = int(round(x, -2))
        return ext(n_), f"R$ {milhar(n_)}"
    af, alg = mil(al["por_aluno"])
    mf, mlg = mil(al["mediana"])
    dd.t(f"A prefeitura gasta {af} reais por aluno a cada ano; {outras}, {mf}.", f"A prefeitura gasta {alg} por aluno a cada ano; {outras}, {mlg}.")
    M["dGasta"], M["dAl"], M["dAluno"], M["dOutras"] = dd.m(1, "gasta"), dd.m(1, alg.split()[1]), dd.m(1, "aluno"), dd.m(1, "outras")
    M["dMed"] = dd.m(1, mlg.split()[1], 1 + (mlg.split()[1] == alg.split()[1]))
    ide = d["ideb"]
    dif = ide["nota"] - ide["mediana"]
    rel = "quase igual às outras" if abs(dif) <= 0.2 else "acima das outras" if dif > 0 else "abaixo das outras"
    dd.t(f"As escolas da prefeitura tiraram {ext_dec(ide['nota'])} na nota do MEC, {rel}.", f"As escolas da prefeitura tiraram {virgula(ide['nota'])} na nota do MEC, {rel}.")
    M["dEscolas"], M["dNota"], M["dNotaW"] = dd.m(2, "escolas"), dd.m(2, virgula(ide["nota"])), dd.m(2, "nota")
    M["dRel"], M["dRelFim"] = dd.m(2, rel.split()[0]), dd.m(2, "outras.")
    V["idebSelo"] = "PERTO" if abs(dif) <= 0.2 else "ACIMA" if dif > 0 else "ABAIXO"
    ag, es = d["agua"], d["esgoto"]
    if ag["parte"] >= 0.97 and es["parte"] >= 0.97:
        frase = "Quase todo mundo tem água encanada e esgoto"
    else:
        frase = f"{cap(ext(round(ag['parte'] * 100)))} por cento dos moradores têm água encanada, e {ext(round(es['parte'] * 100))}, esgoto ligado à rede"
        leg = f"{round(ag['parte'] * 100)}% dos moradores têm água encanada, e {round(es['parte'] * 100)}%, esgoto ligado à rede"
    acima = ag["parte"] > ag["mediana"] + 0.02 and es["parte"] > es["mediana"] + 0.02
    abaixo = ag["parte"] < ag["mediana"] - 0.02 and es["parte"] < es["mediana"] - 0.02
    cmp_ = f", mais do que {nas_outras}." if acima else f", menos do que {nas_outras}." if abaixo else "."
    i = dd.t(frase + cmp_, (frase if frase.startswith("Quase") else leg) + cmp_)
    M["dAguaIn"] = dd.m(i, dd.trechos[i][1].split()[0])
    M["dEsg"] = dd.m(i, "esgoto")
    if acima or abaixo:
        M["dAguaSelo"] = M["dCmp"] = dd.m(i, "mais" if acima else "menos")
        M["dEsgSelo"] = M["dCmp"] + "+0.25"
    else:
        M["dAguaSelo"] = dd.m(i, "encanada,") if not frase.startswith("Quase") else dd.m(i, "encanada")
        M["dEsgSelo"] = dd.m(i, "rede.")
    sel = lambda x, ref: "PERTO" if abs(x - ref) <= 0.02 else "ACIMA" if x > ref else "ABAIXO"  # noqa: E731
    V["aguaSelo"], V["esgSelo"] = sel(ag["parte"], ag["mediana"]), sel(es["parte"], es["mediana"])
    it = d["internacoes"]
    ri = it["por_mil"] / it["brasil"]
    if ri < 0.9:
        t_ = "E há menos internações pelo SUS do que no Brasil."
    elif ri > 1.1:
        t_ = "E há mais internações pelo SUS do que no Brasil."
    else:
        t_ = "E as internações pelo SUS ficam perto da média do Brasil."
    i = dd.t(t_)
    M["dInt"], M["dIntSelo"] = dd.m(i, dd.trechos[i][1].split()[1]), dd.m(i, "Brasil.")
    V["intSelo"] = "ABAIXO" if ri < 0.9 else "ACIMA" if ri > 1.1 else "PERTO"
    F.append(dd)

    # e · dívida e nota do Tesouro
    dv, capag = d["divida"], d["capag"]
    e = Frase("e")
    tem = {"resto": "rResto" in V}
    if dv and dv["dcl"] > 0:
        df, dl = dinheiro(dv["dcl"])
        e.t(f"A prefeitura deve {df}" + (" de reais" if df.endswith(("ões", "ão")) else "") + ", já descontado o que tem em caixa.",
            f"A prefeitura deve {dl}, já descontado o que tem em caixa.")
        M["ePref"], M["eR"], M["eJa"] = e.m(0, "prefeitura"), e.m(0, "R$"), e.m(0, "já")
        pct = round(dv["parte"] * 100)
        if pct >= 1:
            e.t(f"É {ext(pct)} por cento do que ela arrecada num ano; o limite do Senado é cento e vinte por cento.",
                f"É {pct}% do que ela arrecada num ano; o limite do Senado é 120%.")
            M["ePct"] = e.m(1, f"{pct}%")
        else:
            e.t("É menos de um por cento do que ela arrecada num ano; o limite do Senado é cento e vinte por cento.",
                "É menos de 1% do que ela arrecada num ano; o limite do Senado é 120%.")
            M["ePct"] = e.m(1, "1%")
        M["eArrecada"], M["eLimite"] = e.m(1, "arrecada"), e.m(1, "limite")
        V["dclPct"] = f"{pct}%" if pct >= 1 else "<1%"
        tem["dcl"] = True
    elif dv:
        e.t("A prefeitura tem mais dinheiro em caixa do que dívidas.")
        M["ePref"], M["eCaixa"] = e.m(0, "prefeitura"), e.m(0, "caixa")
        tem["semdivida"] = True
    if capag:
        bom = capag[0] in "AB"
        i = e.t(f"O Tesouro dá nota {capag.replace('+', ' mais')}: ela {'pode' if bom else 'não pode'} pegar empréstimo com garantia da União.",
                f"O Tesouro dá nota {capag}: ela {'pode' if bom else 'não pode'} pegar empréstimo com garantia da União.")
        M["eTesouro"], M["eNota"], M["ePode"] = e.m(i, "Tesouro"), e.m(i, f"{capag}:"), e.m(i, "pode" if bom else "não")
        V["capagPode"] = ("pode" if bom else "não pode") + " pegar empréstimo com garantia da União"
        tem["capag"] = True
    if e.trechos:
        F.append(e)

    # f · emendas
    em = d["emendas"]
    if em and em["valor"] >= 1e5 and em["mediana_por_morador"]:
        f = Frase("f")
        ef_, el_ = dinheiro(em["valor"])
        ef_ = ef_.replace(" mil reais", " mil")
        f.t(f"Deputados e senadores mandaram {ef_} em emendas.", f"Deputados e senadores mandaram {el_} em emendas.")
        un = el_.split()[2] if len(el_.split()) > 2 else "mil"
        M["fR"], M["fUn"] = f.m(0, "R$"), f.m(0, un)
        V["emendas"], V["emUn"] = f"R$ {el_.split()[1]}", f"{un} em emendas"
        pf_, pl_ = por_pessoa(em["por_morador"])
        f.t(f"São {pf_} por morador,", f"São {pl_} por morador,")
        M["fSao"], M["fPm"] = f.m(1, "São"), f.m(1, pl_.split()[1])
        rr = em["por_morador"] / em["mediana_por_morador"]
        rel, car = (("menos da metade do que chega", "MENOS DA METADE") if rr < 0.5 else ("menos do que chega", "ABAIXO") if rr < 0.9 else
                    ("perto do que chega", "PERTO") if rr <= 1.1 else ("mais do que chega", "ACIMA") if rr < 2 else ("mais que o dobro do que chega", "MAIS QUE O DOBRO"))
        f.t(f"{rel} às {outras.split(' ', 1)[1]}.")
        M["fRel"], M["fChega"] = f.m(2, rel.split()[0]), f.m(2, "chega")
        V["emSelo"] = car
        F.append(f)

    # g · o prefeito
    pr = d["prefeito"]
    if pr and pr["de"] >= 10:
        gg = Frase("g")
        pos, de_ = pr["posicao"], pr["de"]
        from num2words import num2words
        if pos <= de_ / 2:
            k, lado = pos, "maior"
        else:
            k, lado = de_ - pos + 1, "menor"
        rf_ = f"o {lado}" if k == 1 else f"o {num2words(k, lang='pt_BR', to='ordinal')} {lado}"
        rl_ = f"o {lado}" if k == 1 else f"o {k}º {lado}"
        sal = pr["salario"]
        gg.t(f"E o prefeito recebe {ext(int(round(sal, -2)))} reais por mês, antes dos descontos:", f"E o prefeito recebe R$ {milhar(round(sal))} por mês, antes dos descontos:")
        M["gPref"], M["gR"], M["gPor"] = gg.m(0, "prefeito"), gg.m(0, "R$"), gg.m(0, "por")
        med = pr.get("mediana")
        if k <= 10 or not med:  # no topo ou no fim da lista, a posição
            gg.t(f"{rf_} salário entre {ext_f(de_)} cidades {'grandes' if grande else 'do mesmo tamanho'}.", f"{rl_} salário entre {de_} cidades {'grandes' if grande else 'do mesmo tamanho'}.")
            M["gPos"] = gg.m(1, f"{k}º" if k > 1 else lado)
            M["gLado"], M["gDe"] = gg.m(1, lado), gg.m(1, str(de_))
            V["pos"], V["lado"], V["salDe"] = f"{k}º", lado, str(de_)
            tem["gpos"] = True
        else:  # no meio da lista, a comparação com o salário do meio, como nos outros números ("127º menor" confundia)
            rs = sal / med
            p_ = round(abs(rs - 1) * 100)
            if rs < 0.9 or rs > 1.1:
                lado_ = "a mais" if rs > 1 else "a menos"
                rf2, rl2, car = f"{ext(p_)} por cento {lado_} do que ganham", f"{p_}% {lado_} do que ganham", "ACIMA" if rs > 1 else "ABAIXO"
            else:
                rf2, rl2, car = "perto do que ganham", "perto do que ganham", "PERTO"
            gg.t(f"{rf2} os prefeitos d{outras}.", f"{rl2} os prefeitos d{outras}.")
            M["gRel"], M["gGanham"] = gg.m(1, rl2.split()[0]), gg.m(1, "ganham")
            V["salSelo"] = car
            tem["gmed"] = True
        F.append(gg)

    # h · fecho
    h = Frase("h")
    h.t("E você, dividiria esse dinheiro de outro jeito?")
    h.t("Deixa nos comentários.")
    # os convites, falados e na tela: comentar a cidade, seguir a página e ver o site. A pergunta saiu do meio do vídeo
    # (15/12: ficava estranho na explicação) e se juntou ao "segue a página", que traz seguidores
    h.t("Quer ver a sua cidade? Comenta o nome dela e segue a página: ela pode ser a próxima.")
    h.t("E veja os números da sua no orçamento brasileiro ponto com ponto bê erre.",
        "E veja os números da sua em orcamentobrasileiro.com.br")
    M["hDividiria"], M["hDinheiro"], M["hDe"] = h.m(0, "dividiria"), h.m(0, "dinheiro"), h.m(0, "de")
    M["hDeixa"], M["hComentarios"] = h.m(1, "Deixa"), h.m(1, "comentários.")
    M["hQuer"], M["hComenta"], M["hVeja"], M["hPagina"] = h.m(2, "Quer"), h.m(2, "Comenta"), h.m(3, "veja"), h.m(3, "orcamentobrasileiro.com.br")
    F.append(h)

    # as fronteiras entre as frases (as que a cidade não tem somem: o corte vai direto para a seguinte)
    ids = [x.id for x in F]
    prox = lambda fid: ids[ids.index(fid) + 1]  # noqa: E731
    M["ab"], M["br"], M["cd"] = "a|b", "b|r", "c|d"
    M["de"] = f"d|{prox('d')}"
    M["ef"] = f"e|{prox('e')}" if "e" in ids else M["de"]
    M["fg"] = f"f|{prox('f')}" if "f" in ids else M["ef"]
    M["gh"] = f"g|{prox('g')}" if "g" in ids else M["fg"]
    tem.update({k: k in ids for k in "efg"})
    for k in ("dcl", "semdivida", "capag", "gpos", "gmed"):
        tem.setdefault(k, False)
    M["rDepoisEst"] = M["rFun"] if pc["fundeb"] > 0 else M["rUn"]
    if tem["e"]:
        M["e3"] = M["eTesouro"] + "-0.45" if tem["capag"] else M["ef"]
        M["e2"] = M["ePct"] + "-0.45" if tem["dcl"] else M["e3"]
    if tem["g"]:
        M["g2"] = M["gPos"] + "-0.25" if tem["gpos"] else M["gh"]
    V["grupoTxt"] = V["grupo"].lower()[3:]
    tem["fundeb"] = pc["fundeb"] > 0
    tem["pref"] = d.get("prefeitura_ll") is not None
    return F, M, V, areas, tem


# ---------------------------------------------------------------- lugares, mapas e foto
def wikidata(ibge):
    q = (f'SELECT ?item ?coord ?img ?cat WHERE {{ ?item wdt:P1585 "{ibge}" . OPTIONAL {{ ?item wdt:P625 ?coord }} '
         f'OPTIONAL {{ ?item wdt:P18 ?img }} OPTIONAL {{ ?item wdt:P373 ?cat }} }}')
    url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q)
    b = json.loads(baixa(url))["results"]["bindings"]
    if not b:
        return None, [], None
    c = b[0].get("coord", {}).get("value")
    ll = [float(x) for x in re.findall(r"-?\d+\.?\d*", c)] if c else None
    imgs = list(dict.fromkeys(x["img"]["value"] for x in b if "img" in x))
    cat = next((x["cat"]["value"] for x in b if "cat" in x), None)  # categoria da cidade no Commons, ex.: "Belém (Pará)"
    return ll, imgs, cat


# antigas sedes que o OpenStreetMap ainda marca como prefeitura
PREF_ANTIGA = {"paço da liberdade"}  # Manaus: hoje Museu da Cidade


def prefeitura(ibge, rs, perto):
    """O prédio da prefeitura no OpenStreetMap (Overpass): as "townhall" dentro do município, a sede primeiro
    (townhall:type=city), depois as que se chamam Prefeitura, Paço ou Centro Administrativo (sem sub-prefeituras,
    regionais e anexos); empate: a mais perto do centro. Só vale se cair dentro do contorno do IBGE."""
    q = f'[out:json][timeout:90];area["IBGE:GEOCODIGO"="{ibge}"]->.a;nwr["amenity"="townhall"](area.a);out center tags;'
    els = None
    for i in range(6):
        url = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")[i % 2]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
            els = json.loads(urllib.request.urlopen(req, timeout=120).read())["elements"]
            break
        except Exception:  # noqa: BLE001
            time.sleep(6 * (i + 1))
    if els is None:  # sem o prédio o pino fica no centro ("Centro"); o agente não perde a noite por isso
        print("aviso: Overpass não respondeu; o pino vai no centro da cidade", file=sys.stderr)
        return None, None
    fora = ("sub", "regional", "anexo", "secretaria", "câmara", "camara", "região", "aeron", "poupa", "descomplica")
    melhor = []
    for e in els:
        c = e.get("center") or {"lon": e.get("lon"), "lat": e.get("lat")}
        t = e.get("tags", {})
        nm = (t.get("name") or "").strip()
        ll = [c["lon"], c["lat"]]
        if not dentro(ll, rs):
            continue
        if any(f in nm.lower() for f in ("câmara", "camara", "assembleia")):
            continue
        if nm.lower() in PREF_ANTIGA:  # prédio que foi sede e virou outra coisa
            continue
        if t.get("townhall:type") == "city" and not any(f in nm.lower() for f in fora):  # Salvador: um "Anexo" vinha marcado como sede
            nota = 0
        elif nm.lower().startswith(("prefeitura", "paço", "paco", "centro administrativo", "palácio")) and not any(f in nm.lower() for f in fora):
            nota = 1
        else:
            continue
        melhor.append((nota, math.hypot(ll[0] - perto[0], ll[1] - perto[1]), ll, nm))
    if not melhor:
        return None, None
    melhor.sort()
    return melhor[0][2], melhor[0][3]


LIVRES = ("cc0", "public domain", "pd", "cc by 2", "cc by 3", "cc by 4", "cc by-sa 2", "cc by-sa 3", "cc by-sa 4", "cc by 1", "cc by-sa 1")


def sem_acento(x):
    return unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().casefold()


VISTA = re.compile(r"\b(skyline|panorama|panor[aâ]mica|vist[ao]s?|views?|aerial|a[ée]rea|horizon)\b", re.I)


def foto(imgs, pasta, nome, cat=None):
    """A foto escolhida à mão (FOTO_ESCOLHIDA) ou a do Wikidata (P18); se nenhuma servir, uma vista da cidade buscada no
    Wikimedia Commons. Serve: JPEG deitado, largo o bastante para o quadro (968×560), licença livre, de 1990 para cá.
    A da busca, além disso, precisa ser vista da cidade (no nome do arquivo) e estar numa categoria da própria cidade
    no Commons: em 12/12 a busca por título trouxe Belém de Lisboa, São Luís do Paraitinga e um busto em Guarulhos."""
    def api(params):
        """O Commons às vezes devolve erro de limite em vez de "query": espera e tenta de novo; sem resposta, None."""
        for espera in (0, 15, 30, 60):
            time.sleep(espera)
            try:
                r = json.loads(baixa("https://commons.wikimedia.org/w/api.php?action=query&format=json&" + params))
            except Exception:  # noqa: BLE001
                continue
            if "query" in r:
                return r["query"]
        print("Commons sem resposta:", params[:120], file=sys.stderr)
        return None

    def info_de(titulos):
        if not titulos:
            return []
        q = api("prop=imageinfo|categories&iiprop=url|mime|size|extmetadata&iiurlwidth=1800&clshow=!hidden&cllimit=max&titles="
                + urllib.parse.quote("|".join("File:" + t for t in titulos)))
        pgs = q["pages"].values() if q else []
        por = {p_["title"][5:]: ((p_.get("imageinfo") or [None])[0], [c_["title"][9:] for c_ in p_.get("categories", [])]) for p_ in pgs}
        return [(t, *por.get(t.replace("_", " "), (None, []))) for t in titulos]

    def procura(q):
        r = api("list=search&srnamespace=6&srlimit=20&srsearch=" + urllib.parse.quote(q))
        return [x["title"][5:] for x in r.get("search", [])] if r else []

    def grava(candidatos):
        for arq, ii, larg, r0, r1 in candidatos:
            if not ii or ii.get("mime") != "image/jpeg" or ii.get("width", 0) < larg or not r0 <= ii["width"] / ii["height"] <= r1:
                continue
            meta = ii.get("extmetadata", {})
            lic = meta.get("LicenseShortName", {}).get("value", "")
            ano = re.search(r"(1[89]\d\d|20\d\d)", meta.get("DateTimeOriginal", {}).get("value", "") or "")
            if not lic.lower().startswith(LIVRES) or (ano and int(ano.group(1)) < 1990):
                continue
            autor = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
            autor = re.sub(r"\s+", " ", autor)[:60]
            (pasta / "assets/foto.jpg").write_bytes(baixa(ii.get("thumburl") or ii["url"], timeout=120))
            precisa = not lic.lower().startswith(("cc0", "public domain", "pd"))
            de = "escolhida à mão" if arq.replace("_", " ") in fixas else "Wikidata" if arq in p18 else "busca no Commons"
            info = {"arquivo": arq, "pagina": ii.get("descriptionurl"), "licenca": lic, "autor": autor, "de": de,
                    "credito": f"Foto: {autor} ({lic}), Wikimedia Commons" if precisa else None}
            (pasta / "foto.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
            return info
        return None

    p18 = [urllib.parse.unquote(u.rsplit("/", 1)[1]) for u in imgs]
    fixas = set(FOTO_ESCOLHIDA.values())  # escolhida à mão: vale até panorama (o quadro corta as pontas)
    info = grava([(t, ii, 1000, 1.25, 4.0 if t.replace("_", " ") in fixas else 2.4) for t, ii, _ in info_de(p18)])
    if info:
        return info

    vistas = "(skyline OR panorama OR vista OR aerial OR aérea OR panorâmica)"  # "centro" trazia hospital e centro cultural
    # dentro da árvore de categorias da cidade (deepcat); a árvore desce longe (São Paulo aparece em Campinas),
    # então toda candidata ainda precisa de uma categoria direta com o nome da cidade
    arvore = procura(f'deepcat:"{cat}" {vistas} filemime:image/jpeg') if cat else []
    titulo = [t for t in procura(f'intitle:"{nome}" {vistas} filemime:image/jpeg') if t not in arvore]

    def da_cidade(t, cats):
        """Vista (pelo nome do arquivo) e da cidade: uma categoria direta com a categoria da cidade ("Belém, Pará"),
        ou, se veio da árvore da cidade, uma categoria direta com o nome dela ("Aerial photographs of Belém")."""
        if not VISTA.search(t.replace("_", " ")):
            return False
        cs = [sem_acento(c_) for c_ in cats]
        if any(sem_acento(cat or nome) in c_ for c_ in cs):
            return True
        return t in arvore and any(re.search(r"\b" + re.escape(sem_acento(nome)) + r"\b", c_) for c_ in cs)

    achadas = info_de(arvore + titulo)
    if os.environ.get("VOX_FOTO_DEBUG"):
        for t, ii, cats in achadas:
            print("  ", "ok" if da_cidade(t, cats) else "--", t[:60], ii and (ii.get("width"), ii.get("height")), cats[:3], file=sys.stderr)
    info = grava([(t, ii, 1280, 1.3, 2.1) for t, ii, cats in achadas if da_cidade(t, cats)])
    if info:
        return info
    (pasta / "foto.json").write_text(json.dumps({"arquivo": None, "motivo": "nenhuma foto JPEG larga com licença livre"}, ensure_ascii=False))
    return None


def zoom_para(lon0, lon1, lat0, lat1, z_max, tiles_max):
    for z in range(z_max, 3, -1):
        n = 2 ** z
        cols = int((lon1 + 180) / 360 * n) - int((lon0 + 180) / 360 * n) + 1
        ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)  # noqa: E731
        rows = ty(lat0) - ty(lat1) + 1
        if cols <= tiles_max and rows <= tiles_max:
            return z
    return 4


def mapas(pasta, d, alvo, k, est_alvo, ke, est_box, pref):
    m = {}
    hl, hb = max(7.0 * ke, (est_box[1] - est_box[0]) / 2 * 1.25), max(4.75 * ke, (est_box[3] - est_box[2]) / 2 * 1.25)
    e = [est_alvo[0] - hl, est_alvo[0] + hl, est_alvo[1] - hb, est_alvo[1] + hb]
    m["estado"] = {"service": "World_Imagery", "z": zoom_para(*e, 9, 11), "lon_min": e[0], "lon_max": e[1], "lat_min": e[2], "lat_max": e[3]}
    c = [alvo[0] - 0.75 * k, alvo[0] + 0.75 * k, alvo[1] - 0.725 * k, alvo[1] + 0.725 * k]
    m["cidade"] = {"service": "World_Imagery", "z": zoom_para(*c, 15, 10), "lon_min": c[0], "lon_max": c[1], "lat_min": c[2], "lat_max": c[3]}
    # o prédio: um pouco mais largo que o de SP (±0,0185°), para o fundo da descida não cair no mosaico da cidade
    p = [pref[0] - 0.03, pref[0] + 0.03, pref[1] - 0.025, pref[1] + 0.025]
    m["centro"] = {"service": "World_Imagery", "z": 16, "lon_min": p[0], "lon_max": p[1], "lat_min": p[2], "lat_max": p[3]}
    # o bairro: entre a cidade e o prédio, para o fundo das cenas coladas na prefeitura não virar borrão (11/12)
    b = [pref[0] - 0.13, pref[0] + 0.13, pref[1] - 0.11, pref[1] + 0.11]
    m["bairro"] = {"service": "World_Imagery", "z": zoom_para(*b, 15, 14), "lon_min": b[0], "lon_max": b[1], "lat_min": b[2], "lat_max": b[3]}
    (pasta / "mapas.json").write_text(json.dumps(m, indent=1))
    meta_ok = (pasta / "assets/sat_meta.js").exists() and json.loads((pasta / "mapas.ok").read_text() if (pasta / "mapas.ok").exists() else "{}") == m
    if not meta_ok:
        cfg, out = str(pasta / "mapas.json"), str(pasta / "assets")
        roda = ("import sys, runpy, truststore; truststore.inject_into_ssl(); "
                f"sys.argv = ['stitch_maps.py', '--config', {cfg!r}, '--out', {out!r}]; runpy.run_path({str(SKILL / 'scripts/stitch_maps.py')!r}, run_name='__main__')")
        subprocess.run([sys.executable, "-c", roda], check=True)
        (pasta / "mapas.ok").write_text(json.dumps(m))
    # o Brasil é o mesmo para todas as cidades (o do vídeo de São Paulo)
    sp_meta = json.loads((COMUM / "sat_meta.js").read_text().split("=", 1)[1].rstrip().rstrip(";"))
    meta = json.loads((pasta / "assets/sat_meta.js").read_text().split("=", 1)[1].rstrip().rstrip(";"))
    meta = {"brasil": sp_meta["brasil"], **{k_: meta[k_] for k_ in ("estado", "cidade", "bairro", "centro")}}
    shutil.copy(COMUM / "brasil.jpg", pasta / "assets/brasil.jpg")
    (pasta / "assets/sat_meta.js").write_text("window.SAT_META_V3 = " + json.dumps(meta) + ";")


# ---------------------------------------------------------------- a cena
def cena(pasta, d, F, M, V, areas, tem, geo):
    html = (AQUI / "molde.html").read_text()
    # blocos que a cidade não tem
    for chave, ok in tem.items():
        html = re.sub(rf"<!--se:{chave}-->(.*?)<!--/se:{chave}-->", lambda m_: m_.group(1) if ok else "", html, flags=re.S)
        html = re.sub(rf"<!--senao:{chave}-->(.*?)<!--/senao:{chave}-->", lambda m_: "" if ok else m_.group(1), html, flags=re.S)
    # uma cena por área, com o desenho dela
    bl = []
    for k, a in enumerate(areas[:5]):
        ini = M[f"cV{k}"]
        fim = M[f"cV{k + 1}"] if k < 4 else M["cOutros"]
        sub = f'<div class="sub" data-in="{M[f"cW{k}"]}+0.3" style="font-size:36px">{a["sub"]}</div>' if a["sub"] else ""
        bl.append(f'''  <div class="cena" data-de="{ini}-0.3" data-ate="{fim}-0.3">
    <div class="area" style="top:270px">
      <div class="icone" data-in="{ini}-0.25" data-a="pop" data-cor="{k}"><svg viewBox="0 0 200 200">{ICONES.get(a["cod"], ICONES["outra"])}</svg></div>
      <div class="area-txt"><div class="cifra" data-in="{ini}" data-a="pop" data-v="area{k}"></div>
        <div><span class="destaque escuro" data-in="{M[f"cW{k}"]}" style="font-size:54px;font-weight:900">{a["tela"]}</span></div>{sub}</div>
    </div>
  </div>''')
    html = html.replace("<!--AREAS-->", "\n".join(bl)).replace("<!--ICONE_ALUNO-->", ICONES["aluno"])
    faltam = sorted(set(re.findall(r"\{\{(\w+)\}\}", html)) - set(M))
    if faltam:
        raise SystemExit(f"marcas que faltam no roteiro: {faltam}")
    html = re.sub(r"\{\{(\w+)\}\}", lambda m_: M[m_.group(1)], html)
    (pasta / "index.html").write_text(html)
    for k, a in enumerate(areas):
        V[f"area{k}"] = f"R$ {a['v']}"
    cfg = {"nome": d["nome"], "de_nome": ("do " if d["nome"] in DO else "de ") + d["nome"], "uf": d["uf"], "ibge": d["ibge"], "ano": d["ano"],
           "grande": d["faixa"] == 6, "areas": areas, "V": V, "M": M, "tem": tem, **geo}
    (pasta / "assets/cidade.js").write_text("window.CIDADE = " + json.dumps(cfg, ensure_ascii=False) + ";\n")
    (pasta / "assets/dados.js").write_text("window.DADOS = " + json.dumps(d, ensure_ascii=False) + ";\n")
    shutil.copy(COMUM / "three.min.js", pasta / "assets/three.min.js")
    shutil.copytree(COMUM / "fontes", pasta / "assets/fontes", dirs_exist_ok=True)


def monta(ibge):
    d = dados(ibge)
    nome, uf = d["nome"].split(" (")[0], d["uf"]
    d["nome"] = nome
    if d["problemas_vox"]:
        print(f"{nome} ({uf}) não vira vídeo: " + "; ".join(d["problemas_vox"]), file=sys.stderr)
        sys.exit(2)
    pasta = SAIDA / f"{uf.lower()}-{slug(nome)}"
    (pasta / "assets").mkdir(parents=True, exist_ok=True)

    # contornos (IBGE, do site) e os pontos das cidades da mesma faixa
    mun = json.load(open(SITE / "mapa/municipios.geojson"))
    est = json.load(open(SITE / "mapa/estados.geojson"))
    cod_uf = str(ibge)[:2]
    rs = [r for f in mun["features"] if f["properties"]["id"] == str(ibge) for r in aneis(f)]
    ers = [r for f in est["features"] if f["properties"]["id"] == cod_uf for r in aneis(f)]
    alvo, ext_c, _ = caixa(rs)
    est_alvo, ext_e, est_box = caixa(ers)
    geojs = {"estados": [{"id": f["properties"]["id"], "r": r} for f in est["features"] for r in aneis(f)],
             "mun": [{"id": f["properties"]["id"], "r": r} for f in mun["features"] if f["properties"]["id"] == str(ibge) for r in aneis(f)]}
    (pasta / "assets/geo.js").write_text("window.GEO=" + json.dumps(geojs, separators=(",", ":")) + ";\n")
    cidades = json.load(open(SITE / "cidades/municipios.json"))["cidades"]
    grupo = {str(c["ibge"]): c for c in cidades if c.get("faixa") == d["faixa"]}
    pontos = []
    for f in mun["features"]:
        i = str(f["properties"]["id"])
        i = "53" if i == "5300108" else i
        if i in grupo:
            pontos.append({"ibge": i, "nome": grupo[i]["nome"].split(" (")[0], "uf": grupo[i]["uf"], "ll": centroide(f["geometry"])})
    if d["faixa"] != 6:  # nas faixas pequenas são milhares de cidades: um ponto a cada uma basta até ~400
        passo = max(1, len(pontos) // 400)
        pontos = [p for j, p in enumerate(pontos) if j % passo == 0 or p["ibge"] == str(ibge)]
    (pasta / "assets/parecidas.js").write_text("window.PARECIDAS = " + json.dumps(pontos, ensure_ascii=False) + ";\n")
    (pasta / "assets/receitas.js").write_text("window.RECEITAS = " + json.dumps(d["receitas"], ensure_ascii=False) + ";\n")

    # o centro (Wikidata), o prédio da prefeitura (OpenStreetMap) e a foto (Wikimedia Commons)
    wd_ll, imgs, cat = wikidata(ibge)
    if str(ibge) in FOTO_ESCOLHIDA:  # foto escolhida à mão (a do vídeo aprovado) vem antes da do Wikidata
        imgs = ["https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(FOTO_ESCOLHIDA[str(ibge)])] + imgs
    centro_ll = wd_ll if wd_ll and dentro(wd_ll, rs) else centroide({"type": "MultiPolygon", "coordinates": [[r] for r in rs]})
    # guardado na pasta: o Overpass às vezes volta incompleto, e a mesma cidade trocava "Prefeitura" por "Centro" (11/12)
    pj = pasta / "prefeitura.json"
    if pj.exists():
        pref, pref_nome = json.loads(pj.read_text())
    else:
        pref, pref_nome = prefeitura(ibge, rs, centro_ll)
        if pref:
            pj.write_text(json.dumps([pref, pref_nome], ensure_ascii=False))
    d["prefeitura_ll"] = pref
    print("centro:", centro_ll, "| prefeitura:", pref, pref_nome)
    k = max(0.15, min(2.5, ext_c / SP["ext"]))
    ke = max(0.2, min(2.5, ext_e / SP["est_ext"]))
    mapas(pasta, d, alvo, k, est_alvo, ke, est_box, pref or centro_ll)
    fi = foto(imgs, pasta, nome, cat)
    print("foto:", fi and (fi["arquivo"], fi["licenca"]))
    if not fi and (pasta / "assets/foto.jpg").exists():
        (pasta / "assets/foto.jpg").unlink()

    F, M, V, areas, tem = roteiro(d)
    tem["foto"] = fi is not None
    V["fotoCredito"] = (fi or {}).get("credito") or ""
    dist = math.hypot(CONGRESSO[0] - alvo[0], CONGRESSO[1] - alvo[1])
    geo = {"alvo": alvo, "k": k, "estAlvo": est_alvo, "ke": ke, "ufCod": cod_uf, "centro": centro_ll, "pref": pref or centro_ll,
           "spAlvo": SP["alvo"], "spEstAlvo": SP["est_alvo"], "congresso": CONGRESSO,
           "fedAlvo": [(CONGRESSO[0] + alvo[0]) / 2, (CONGRESSO[1] + alvo[1]) / 2], "emR": min(48, max(20, 24 * dist / 8.0)),
           # nas emendas o mapa sobe (as barras ficam embaixo e cobriam o pino); longe de Brasília, a câmera também se afasta
           "emAlvo": [(CONGRESSO[0] + alvo[0]) / 2, (CONGRESSO[1] + alvo[1]) / 2 - 2.0 - 0.08 * max(0.0, dist - 8.0)]}
    cena(pasta, d, F, M, V, areas, tem, geo)
    rot = {"titulo": f"Sua Cidade: {nome}", "ibge": d["ibge"],
           "voz": "Gemini TTS, voz Schedar. Estilo: Português do Brasil. Jornalista explicando um dado com clareza: voz calma e firme, ritmo ágil de vídeo curto, sem dramatizar. Pausa curta entre as frases.",
           "frases": [{"id": f.id, "trechos": f.trechos} for f in F]}
    (pasta / "roteiro.json").write_text(json.dumps(rot, ensure_ascii=False, indent=1))
    (pasta / "marcas.json").write_text(json.dumps(M, ensure_ascii=False, indent=1))
    legendas(pasta, d, F, tem)
    (pasta / "dados.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    for f in F:
        print(f"[{f.id}] " + " ".join(t[1] for t in f.trechos))
    print(pasta)


LEGENDA_MAX = 2200
UF_NOME = {"AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
           "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul",
           "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
           "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima",
           "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins"}


def hashtags(nome, uf):
    """A da cidade, a do estado (12/12: pedido dele; some quando é igual, como em São Paulo e Rio) e as fixas."""
    tags = list(dict.fromkeys(["#" + slug(nome).replace("-", ""), "#" + slug(UF_NOME[uf]).replace("-", "")]))
    return " ".join(tags + ["#suacidade", "#orcamentopublico", "#dinheiropublico", "#prefeitura", "#transparencia"])


# Só no Instagram: quem comenta o nome de uma cidade num post recebe as contas dela por mensagem, na hora (o robô do
# repositório privado instagram-dm, desde 19/12/2026). YouTube e TikTok não têm isso: a linha sai da legenda deles.
LINHA_DM = "📩 Comenta o nome da sua cidade que a gente te manda as contas dela por mensagem, na hora."


def legendas(pasta, d, F, tem):
    """legenda.txt (Instagram) e youtube.json (Short), como o agente espera: o texto é o mesmo que aparece no vídeo,
    frase a frase (a legenda de cada trecho, com os números escritos), mais o convite, as fontes, o mote e as tags."""
    nome, ano = d["nome"], d["ano"]
    de_nome = ("do " if nome in DO else "de ") + nome
    txt = {f.id: " ".join(t[1] for t in f.trechos) for f in F}
    hs = hashtags(nome, d["uf"])
    linhas = [f"Para onde foi o dinheiro da prefeitura {de_nome} em {ano}? 🏙️", "", LINHA_DM, ""]
    for fid in ("b", "r", "c", "d", "e", "f", "g"):
        if fid in txt:
            linhas += [txt[fid], ""]
    linhas += ["E você, dividiria esse dinheiro de outro jeito? E qual cidade você quer ver na próxima? Conta aqui nos comentários 👇", "",
               "Fontes: Tesouro Nacional (Siconfi), INEP, Ministério da Saúde, IBGE, CGU"
               + (" e a folha da prefeitura" if "g" in txt else "") + f". Dados de {ano}.", "",
               "🔎 Os números da sua cidade: orcamentobrasileiro.com.br", "",
               "📍 Segue a página para ver os números da sua cidade.", "",
               "Dinheiro público é de todos. A gente mostra para onde ele vai.", "",
               hs]
    # O Instagram recusa legenda com mais de 2.200 caracteres (Salvador, 12/12/2026: 2.289). Se passar, tira as frases
    # do fim do vídeo (prefeito, emendas, dívida), uma a uma; o vídeo continua com elas.
    for fid in ("g", "f", "e"):
        if len("\n".join(linhas)) <= LEGENDA_MAX:
            break
        if fid in txt:
            i = linhas.index(txt[fid])
            del linhas[i:i + 2]
    legenda = "\n".join(linhas)
    if len(legenda) > LEGENDA_MAX:
        raise SystemExit(f"legenda com {len(legenda)} caracteres; o Instagram aceita {LEGENDA_MAX}")
    (pasta / "legenda.txt").write_text(legenda + "\n")
    desc = (legenda.replace(LINHA_DM + "\n\n", "").replace("📍 Segue a página para ver os números da sua cidade.", "📍 Se inscreve no canal para ver os números da sua cidade.")
            .replace(hs, "#Shorts " + hs))
    (pasta / "youtube.json").write_text(json.dumps({
        "titulo": f"Para onde foi o dinheiro da prefeitura {de_nome} em {ano}?"[:100], "descricao": desc,
        "tags": list(dict.fromkeys([nome, f"prefeitura {de_nome}", UF_NOME[d["uf"]], "orçamento público", "dinheiro público", "Sua Cidade"]))}, ensure_ascii=False, indent=1))


def audio(pasta, respiros=(("r", 1.0),)):
    """Depois da voz (pasta/voz/narracao.wav e tempos.json): respiro depois da frase r, narração com folga e tempos.js."""
    pasta = Path(pasta)
    tempos = json.load(open(pasta / "voz/tempos.json"))
    fs = tempos["frases"]
    # os pontos na fala original (o atrim corta a gravação original), e cada tempo empurrado pela soma dos respiros antes dele
    cortes = []
    for fid, seg in respiros:
        i = next(k for k, f in enumerate(fs) if f["id"] == fid)
        cortes.append(((fs[i]["t1"] + fs[i + 1]["t0"]) / 2, seg))
    cortes.sort()
    for f in fs:
        for obj in [f] + f["palavras"]:
            for kk in ("t0", "t1"):
                obj[kk] = round(obj[kk] + sum(seg for ponto, seg in cortes if obj[kk] > ponto), 3)
    dur = round(max(p["t1"] for f in fs for p in f["palavras"]) + FOLGA, 2)
    filtros, pedacos, ini = [], [], 0.0
    for k, (ponto, seg) in enumerate(cortes):
        filtros.append(f"[0]atrim={ini}:{ponto},asetpts=PTS-STARTPTS[p{k}];anullsrc=r=24000:cl=mono,atrim=0:{seg}[s{k}]")
        pedacos += [f"[p{k}]", f"[s{k}]"]
        ini = ponto
    filtros.append(f"[0]atrim=start={ini},asetpts=PTS-STARTPTS[fim]")
    pedacos.append("[fim]")
    grafo = ";".join(filtros) + ";" + "".join(pedacos) + f"concat=n={len(pedacos)}:v=0:a=1,aresample=48000,apad=whole_dur={dur}"
    (pasta / "audio").mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(pasta / "voz/narracao.wav"), "-filter_complex", grafo, "-ar", "48000",
                    str(pasta / "audio/narracao.wav")], check=True)
    palavras = [{"f": f["id"], "w": p["w"], "t0": p["t0"], "t1": p["t1"]} for f in fs for p in f["palavras"]]
    frases = [{"id": f["id"], "t0": f["t0"], "t1": f["t1"], "legenda": f["legenda"]} for f in fs]
    (pasta / "assets/tempos.js").write_text("window.TEMPOS = " + json.dumps(palavras, ensure_ascii=False) + ";\n"
                                           + "window.FRASES = " + json.dumps(frases, ensure_ascii=False) + ";\n" + f"window.DURACAO = {dur};\n")
    print("duração:", dur, "| palavras:", len(palavras))


if __name__ == "__main__":
    if sys.argv[1] == "--audio":
        audio(sys.argv[2])
    else:
        monta(sys.argv[1])
