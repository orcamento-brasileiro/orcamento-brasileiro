# /// script
# dependencies = ["certifi"]
# ///
"""Cidades pedidas nos comentários do @orcamentobrasileiro (desde 16/12/2026, ok dele).

    pedidos.py ler [--ensaio]
        lê os comentários dos últimos Reels, acha os que pedem uma cidade e grava em
        logs/pedidos-comentarios.tsv; refaz pedidos.tsv (a ordem que o proxima.sh segue: mais pedidas
        primeiro, depois as maiores), sem as que já saíram. Comentário longo ou cidade ambígua não conta:
        vai para logs/pedidos-duvida.tsv. Com --ensaio só mostra o que faria, sem gravar nada.
    pedidos.py responder <pasta do post> <link do Reel> [--ensaio]
        quando a cidade da pasta vai ao ar, responde cada comentário que a pediu:
        "@fulano saiu o vídeo de <cidade>! ..." (uma vez por comentário; logs/pedidos-respondidos.tsv).
    pedidos.py promover <id do comentário> <ibge>
        passa um comentário de logs/pedidos-duvida.tsv, conferido à mão, para os pedidos.
"""
import json, os, re, sys, time, unicodedata
from pathlib import Path

RAIZ = Path(os.environ.get("RAIZ", Path.home() / "work/sua-cidade"))
LOGS = RAIZ / "logs"
COMENTARIOS = LOGS / "pedidos-comentarios.tsv"
DUVIDA = LOGS / "pedidos-duvida.tsv"
RESPONDIDOS = LOGS / "pedidos-respondidos.tsv"
NOSSA = "orcamentobrasileiro"
UFS = {"ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma", "mt", "ms", "mg", "pa", "pb", "pr", "pe", "pi",
       "rj", "rn", "rs", "ro", "rr", "sc", "sp", "se", "to",
       # nomes dos estados por extenso, já normalizados, palavra por palavra
       "acre", "alagoas", "amapa", "amazonas", "bahia", "ceara", "distrito", "federal", "espirito", "santo", "goias",
       "maranhao", "mato", "grosso", "sul", "minas", "gerais", "para", "paraiba", "parana", "pernambuco", "piaui",
       "rio", "janeiro", "grande", "norte", "rondonia", "roraima", "santa", "catarina", "sao", "paulo", "sergipe",
       "tocantins", "brasil"}
# palavras que podem acompanhar o nome sem mudar o pedido ("faz de Votorantim pelo amor de Deus")
ENCHIMENTO = set("""faz fazer faca faca facam fala mostra mostre mostrar veja ver vê quero queria queremos gostaria
podia poderia pode podem fazem saber conhecer o a os as de da do das dos e em no na pra pro para por pelo pela favor pfv pf pls
plis amor deus agora tambem tb tbm cidade cidades minha meu nossa nosso aqui ai ae oi ola bom boa dia tarde noite
proxima proximo vez vídeo video sobre e é eh essa esse dessa desse sim que tal hein ne né kkk kkkk kkkkk rs
estado interior regiao região vizinha vizinho perto""".split())


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def slug(s):
    return norm(s).replace(" ", "-")


def municipios():
    return json.load(open(RAIZ / "dados/cidades/municipios.json"))["cidades"]


def indice(cid):
    ix = {}
    for c in cid:
        ix.setdefault(norm(c["nome"]), []).append(c)
    return ix


def acha(texto, ix, cidade_do_post=None):
    """(cidade, None) se o comentário é um pedido claro; (None, motivo) se não."""
    t = norm(re.sub(r"@\w[\w.]*", " ", texto))  # tira menções
    toks = t.split()
    if not toks:
        return None, "vazio"
    achados = []  # (início, fim, nome)
    for n in range(5, 0, -1):
        for i in range(len(toks) - n + 1):
            nome = " ".join(toks[i:i + n])
            if nome in ix and not any(a <= i < b or a < i + n <= b for a, b, _ in achados):
                achados.append((i, i + n, nome))
    if not achados:
        return None, "sem cidade"
    usados = set()
    for a, b, _ in achados:
        usados.update(range(a, b))
    uf = [x for j, x in enumerate(toks) if j not in usados and x in UFS]
    resto = [x for j, x in enumerate(toks) if j not in usados and x not in UFS and x not in ENCHIMENTO
             and not x.isdigit()]
    if resto:  # só o nome, o estado e palavras de pedido ("o mangá roubou" não é pedido de Manga-MG)
        return None, "comentário longo"
    nomes = [n for _, _, n in achados if not (cidade_do_post and n == norm(cidade_do_post))]
    if len(nomes) != 1:
        return None, "nenhuma ou mais de uma cidade"
    cands = ix[nomes[0]]
    if uf:
        cands = [c for c in cands if c["uf"].lower() in uf] or cands
    cands = sorted(cands, key=lambda c: -c["pop"])
    if len(cands) > 1 and cands[0]["pop"] < 3 * cands[1]["pop"]:
        return None, "nome em mais de um estado: " + ", ".join(c["uf"] for c in cands[:4])
    return cands[0], None


def api():
    sys.path.insert(0, str(RAIZ / "codigo"))
    import publicar_instagram as p
    return p, p.token()


def le_comentarios(p, tk, n=30):
    """Reels recentes com seus comentários de primeiro nível."""
    r = p.chama("GET", f"{p.CONTA}/media", tk, fields="id,caption,comments_count", limit=n)
    posts = []
    for m in r.get("data", []):
        item = {"id": m["id"], "titulo": (m.get("caption") or "").split("\n")[0], "comentarios": []}
        if m.get("comments_count"):
            cs = p.chama("GET", f"{m['id']}/comments", tk, fields="id,text,username,timestamp", limit=100)
            item["comentarios"] = cs.get("data", [])
        posts.append(item)
    return posts


def tsv(arq):
    return [l.rstrip("\n").split("\t") for l in open(arq) if l.strip() and not l.startswith("#")] if arq.exists() else []


def fim():
    """Cidades que já saíram ou estão prontas (não entram em pedidos.tsv)."""
    reg = tsv(RAIZ / "registro.tsv")
    feitas = {r[1] for r in reg if len(r) > 2 and r[2] in ("publicado", "pronto", "instagram", "pulada", "recusada")}
    return feitas


def ler(ensaio=False):
    cid = municipios()
    ix = indice(cid)
    porslug = {f"{c['uf'].lower()}-{slug(c['nome'])}": c for c in cid}
    p, tk = api()
    posts = le_comentarios(p, tk)
    vistos = {r[0] for r in tsv(COMENTARIOS)} | {r[0] for r in tsv(DUVIDA)}
    novos, duvidas = [], []
    for x in posts:
        m = re.search(r"prefeitura (?:de|do|da|dos|das) (.+?) em \d{4}", x.get("titulo", ""))
        do_post = m.group(1) if m else None
        for c in x.get("comentarios", []):
            if c.get("username") == NOSSA or not c.get("text") or c["id"] in vistos:
                continue
            cidade, motivo = acha(c["text"], ix, do_post)
            linha = [c["id"], x["id"], c.get("username", ""), c.get("timestamp", ""), c["text"].replace("\t", " ").replace("\n", " ")]
            if cidade:
                novos.append([c["id"], x["id"], c.get("username", ""), str(cidade["ibge"]),
                              f"{cidade['nome']} ({cidade['uf']})", c.get("timestamp", ""), linha[4]])
            elif motivo not in ("sem cidade", "vazio"):
                duvidas.append(linha + [motivo])
    todos = tsv(COMENTARIOS) + novos
    conta = {}
    for r in todos:
        conta[r[3]] = conta.get(r[3], 0) + 1
    feitas = fim()
    pop = {str(c["ibge"]): c for c in cid}
    feitas |= {str(porslug[s]["ibge"]) for s in feitas if s in porslug}
    fila = sorted((i for i in conta if i not in feitas), key=lambda i: (-conta[i], -pop[i]["pop"]))
    texto = ("# Cidades pedidas nos comentários, na ordem em que entram na fila (mais pedidas, depois maiores).\n"
             "# Refeito por pedidos.py ler a cada post; editar à mão some na próxima vez.\n# ibge\tcidade\tvezes\n")
    texto += "".join(f"{i}\t{pop[i]['nome']} ({pop[i]['uf']})\t{conta[i]}\n" for i in fila)
    if ensaio:
        print(f"{len(novos)} pedidos, {len(duvidas)} em dúvida")
        for r in novos:
            print("  pedido:", r[4], "←", r[6][:70])
        for r in duvidas:
            print("  dúvida:", r[5], "←", r[4][:70])
        print(texto)
        return
    with open(COMENTARIOS, "a") as f:
        f.writelines("\t".join(r) + "\n" for r in novos)
    with open(DUVIDA, "a") as f:
        f.writelines("\t".join(r) + "\n" for r in duvidas)
    (RAIZ / "pedidos.tsv.novo").write_text(texto)
    os.replace(RAIZ / "pedidos.tsv.novo", RAIZ / "pedidos.tsv")
    print(f"pedidos: {len(novos)} novos, {len(duvidas)} em dúvida, {len(fila)} cidades na frente da fila")


def responder(pasta, link, ensaio=False):
    nome = Path(pasta).name
    cid = municipios()
    c = next((c for c in cid if f"{c['uf'].lower()}-{slug(c['nome'])}" == nome), None)
    if not c:
        return
    feitos = {r[0] for r in tsv(RESPONDIDOS)}
    alvo = [r for r in tsv(COMENTARIOS) if r[3] == str(c["ibge"]) and r[0] not in feitos]
    if not alvo:
        return
    p, tk = (None, None) if ensaio else api()
    for r in alvo[:15]:
        msg = f"@{r[2]} saiu o vídeo de {c['nome']}! 🎬 Tá no nosso perfil: @{NOSSA}"
        if ensaio:
            print("responderia", r[0], msg)
            continue
        try:
            rid = p.chama("POST", f"{r[0]}/replies", tk, message=msg)["id"]
        except SystemExit as e:  # comentário apagado etc.: anota e segue
            rid = "erro: " + str(e)[:120]
        with open(RESPONDIDOS, "a") as f:
            f.write("\t".join([r[0], r[2], r[3], link, rid, time.strftime("%Y-%m-%dT%H:%M:%S%z")]) + "\n")
        print("respondeu", r[2], c["nome"], rid)
        time.sleep(5)


def promover(comentario, ibge):
    """Um pedido que o leitor deixou em dúvida e eu conferi: passa para pedidos-comentarios.tsv."""
    d = next((r for r in tsv(DUVIDA) if r[0] == comentario), None)
    if not d:
        sys.exit(f"{comentario} não está em {DUVIDA}")
    c = next(c for c in municipios() if str(c["ibge"]) == ibge)
    with open(COMENTARIOS, "a") as f:
        f.write("\t".join([d[0], d[1], d[2], ibge, f"{c['nome']} ({c['uf']})", d[3], d[4]]) + "\n")
    print("promovido:", d[2], c["nome"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "ler":
        ler("--ensaio" in a)
    elif a and a[0] == "promover" and len(a) == 3:
        promover(a[1], a[2])
    elif a and a[0] == "responder" and len(a) >= 3:
        responder(a[1], a[2], "--ensaio" in a)
    else:
        sys.exit(__doc__)
