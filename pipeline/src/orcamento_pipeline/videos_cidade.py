"""Os vídeos da série "Sua Cidade" já publicados, para a página de cada cidade (aba "A prefeitura").

    uv run videos-cidade

O robô da série, na caixa do servidor de casa (docs/video-vox/caixa/videos_site.py, de 2 em 2 horas), monta
a lista a partir do próprio registro, confere no YouTube se cada Short está público e a sobe para o bucket em
social/sua-cidade/videos.json, com as capas em jpg ao lado. Aqui ela é baixada, conferida campo a campo (só
passam os endereços que têm a forma esperada) e gravada em site/public/data/cidades/videos.json:

    {"gerado": "...", "cidades": {"<ibge>": {"instagram": "https://www.instagram.com/reel/…/",
                                            "youtube": "<id do Short>" (só se público),
                                            "capa": "https://dados.orcamentobrasileiro.com.br/…/capas/<ibge>-<hash>.jpg",
                                            "data": "AAAA-MM-DD"}}}

Baixa direto do Backblaze, e não pelo dados.orcamentobrasileiro.com.br: a Cloudflare guarda o espelho por 30
dias e a lista muda todo dia. Se o download falhar, a publicação usa a versão no ar ou a cópia em
pipeline/referencia/videos-cidade.json (dados.sh, com_referencia).
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request

from . import cidades as c

URL = "https://f005.backblazeb2.com/file/orcamento-brasileiro-dados/social/sua-cidade/videos.json"
SAIDA = c.RAIZ / "site" / "public" / "data" / "cidades" / "videos.json"
REEL = re.compile(r"^https://www\.instagram\.com/reel/[A-Za-z0-9_-]{5,40}/$")
SHORT = re.compile(r"^[A-Za-z0-9_-]{11}$")
CAPA = re.compile(
    r"^https://dados\.orcamentobrasileiro\.com\.br/file/orcamento-brasileiro-dados/social/sua-cidade/capas/\d{7}-[0-9a-f]{6,40}\.jpg$"
)
DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def limpa(doc: dict) -> dict:
    """Só as cidades com código do IBGE e link do Reel na forma certa; dos outros campos, só os que conferem."""
    cidades = {}
    for ibge, v in (doc.get("cidades") or {}).items():
        if not re.fullmatch(r"\d{7}", str(ibge)) or not isinstance(v, dict):
            continue
        reel = str(v.get("instagram", "")).rstrip("/") + "/"
        if not REEL.match(reel):
            continue
        item = {"instagram": reel}
        if SHORT.match(str(v.get("youtube", ""))):
            item["youtube"] = v["youtube"]
        if CAPA.match(str(v.get("capa", ""))):
            item["capa"] = v["capa"]
        if DATA.match(str(v.get("data", ""))):
            item["data"] = v["data"]
        cidades[str(ibge)] = item
    return {"gerado": str(doc.get("gerado", ""))[:25], "cidades": dict(sorted(cidades.items()))}


def main() -> None:
    req = urllib.request.Request(URL, headers={"User-Agent": "orcamento-brasileiro", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        doc = limpa(json.load(r))
    if not doc["cidades"]:
        sys.exit("A lista dos vídeos veio vazia ou sem nenhuma cidade válida")
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    n_yt = sum(1 for v in doc["cidades"].values() if "youtube" in v)
    print(f"{len(doc['cidades'])} cidades com vídeo ({n_yt} com o Short no YouTube) → {SAIDA.relative_to(c.RAIZ)}")


if __name__ == "__main__":
    main()
