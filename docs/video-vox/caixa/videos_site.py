# /// script
# dependencies = ["certifi"]
# ///
"""A lista dos vídeos "Sua Cidade" já publicados, para a página de cada cidade no site.

Lê o que o robô já guarda (nenhuma chamada à API do Instagram):
- registro.tsv: as linhas "instagram" e "publicado" têm o link do Reel (coluna 4) e, nas "publicado", o do
  Short (coluna 5). A coluna 2 é a pasta (<uf>-<slug>) ou, nas linhas antigas, o código do IBGE.
- yt-fila/<pasta>/ e publicados/<data>-<pasta>/: extra/capa.png (a capa do Reel).
- dados/cidades/municipios.json: o código do IBGE de cada pasta (o slug é o mesmo do site).

Confere cada Short pelo oEmbed do YouTube (sem chave; responde 401/403/404 para vídeo privado ou apagado) e
só põe na lista os que respondem. Sobe a capa de cada cidade (jpg 540×960) e a lista para o bucket, em
social/sua-cidade/, só quando mudam. A publicação do site (todo dia 6h de Brasília) baixa a lista.

    uv run --no-project --script videos_site.py              # monta, confere e envia
    uv run --no-project --script videos_site.py --sem-enviar  # só monta e mostra
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import publicar_instagram as ig  # noqa: E402  (BUCKET, PUBLICO, segredo)

RAIZ = Path.home() / "work" / "sua-cidade"
ESTADO = RAIZ / "logs" / "videos-site.json"  # a última lista enviada e as capas que já subiram
DESTINO = "social/sua-cidade"
REEL = re.compile(r"^https://www\.instagram\.com/reel/[A-Za-z0-9_-]+/?$")
SHORT = re.compile(r"(?:shorts/|v=|youtu\.be/)([A-Za-z0-9_-]{11})")


def slug(s):
    s = unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def pastas_ibge():
    doc = json.loads((RAIZ / "dados" / "cidades" / "municipios.json").read_text())
    return {f"{c['uf'].lower()}-{slug(c['nome'])}": c["ibge"] for c in doc["cidades"] if c["ibge"] != 53}


def pasta_local(pasta):
    """A pasta mais nova do vídeo na caixa: yt-fila/<pasta> (Reel que ainda não foi ao YouTube) ou publicados/<data>-<pasta>."""
    if not pasta:
        return None
    fila = RAIZ / "yt-fila" / pasta
    achadas = sorted(RAIZ.glob(f"publicados/*-{pasta}"))
    return fila if fila.is_dir() else (achadas[-1] if achadas else None)


def youtube_publico(vid):
    """True se o Short abre para qualquer um; False se é privado ou foi apagado; None se não deu para saber."""
    u = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/shorts/{vid}")
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "orcamento-br"}), timeout=15) as r:
                return r.status == 200
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                return False
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2)
    return None


def envia(arquivo, nome, tipo):
    amb = {"B2_APPLICATION_KEY_ID": ig.segredo("B2_APPLICATION_KEY_ID"), "B2_APPLICATION_KEY": ig.segredo("B2_APPLICATION_KEY")}
    subprocess.run(["uvx", "--from", "b2", "b2", "file", "upload", "--no-progress", "--quiet", "--content-type", tipo,
                    ig.BUCKET, str(arquivo), nome], env={**os.environ, **amb}, check=True, stdout=subprocess.DEVNULL)
    return f"{ig.PUBLICO}/{nome}"


def capa(ibge, pasta, estado, enviar):
    """O endereço da capa da cidade no bucket (sobe se ainda não subiu). O nome leva o hash: capa nova, nome novo."""
    png = pasta / "extra" / "capa.png" if pasta else None
    if not png or not png.exists():
        return None
    h = hashlib.sha1(png.read_bytes()).hexdigest()[:10]
    nome = f"{DESTINO}/capas/{ibge}-{h}.jpg"
    if nome in estado["capas"] or not enviar:
        return f"{ig.PUBLICO}/{nome}"
    with tempfile.TemporaryDirectory() as tmp:
        jpg = Path(tmp) / "capa.jpg"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(png), "-vf", "scale=540:960", "-q:v", "4", str(jpg)], check=True)
        url = envia(jpg, nome, "image/jpeg")
    estado["capas"].append(nome)
    return url


def monta(estado, enviar):
    ibge_de = pastas_ibge()
    pasta_de = {v: k for k, v in ibge_de.items()}
    por_cidade = {}  # ibge -> {"instagram", "youtube", "data"}; a linha mais nova do registro vale
    for linha in (RAIZ / "registro.tsv").read_text().splitlines():
        col = linha.split("\t")
        if len(col) < 4 or col[2] not in ("instagram", "publicado") or not REEL.match(col[3].strip()):
            continue
        chave = col[1].strip()
        ibge = int(chave) if chave.isdigit() else ibge_de.get(chave)
        if ibge is None:
            print(f"aviso: pasta sem cidade: {chave}", file=sys.stderr)
            continue
        v = por_cidade.setdefault(ibge, {})
        if v.get("instagram") != col[3].strip():  # vídeo novo da cidade: o Short antigo não vale para ele
            v.pop("youtube", None)
            v["instagram"] = col[3].strip()
            v["data"] = col[0][:10]  # o dia do Reel
        if col[2] == "publicado" and len(col) > 4 and (m := SHORT.search(col[4])):
            v["youtube"] = m.group(1)
    anterior = estado["lista"].get("cidades", {})
    cidades = {}
    for ibge, v in sorted(por_cidade.items()):
        pasta = pasta_local(pasta_de.get(ibge))
        if v.get("youtube"):
            ok = youtube_publico(v["youtube"])
            if ok is None:  # sem resposta: vale o que estava na última lista
                ok = anterior.get(str(ibge), {}).get("youtube") == v["youtube"]
            if not ok:
                print(f"{ibge}: o Short {v['youtube']} não está público; fica só o Instagram", file=sys.stderr)
                del v["youtube"]
        if c := capa(ibge, pasta, estado, enviar):
            v["capa"] = c
        cidades[str(ibge)] = v
    return {"cidades": cidades}


def main():
    enviar = "--sem-enviar" not in sys.argv
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {"lista": {}, "capas": []}
    lista = monta(estado, enviar)
    n_yt = sum(1 for v in lista["cidades"].values() if "youtube" in v)
    print(f"{datetime.datetime.now().astimezone():%Y-%m-%d %H:%M} {len(lista['cidades'])} cidades com vídeo; {n_yt} com o Short público")
    if not enviar:
        print(json.dumps(lista, ensure_ascii=False, indent=1))
        return
    if lista["cidades"] == estado["lista"].get("cidades"):
        print("lista igual à enviada; nada a fazer")
    else:
        lista = {"gerado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), **lista}
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "videos.json"
            arq.write_text(json.dumps(lista, ensure_ascii=False, separators=(",", ":")) + "\n")
            print("enviada:", envia(arq, f"{DESTINO}/videos.json", "application/json"))
        estado["lista"] = lista
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
