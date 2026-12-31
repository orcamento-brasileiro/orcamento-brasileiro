"""As fotos de urna dos eleitos de 2022, do TSE, sem baixar os zips inteiros.

O TSE publica um zip por estado com a foto de todos os candidatos (o de São Paulo passa de 150 MB). Aqui só se leem os
pedaços do zip em que estão as fotos pedidas: o índice do fim do arquivo e cada foto. O servidor aceita pedir por faixa.
A foto original fica em data/raw/fotos-tse/<UF>/<número do candidato>.jpg e não é pedida de novo.
"""

from __future__ import annotations

import io
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image

from . import cidades as c
from .fontes import CONTEXTO_TLS, USER_AGENT

URL = "https://cdn.tse.jus.br/estatistica/sead/eleicoes/eleicoes2022/fotos/foto_cand2022_{}_div.zip"
CACHE = c.RAIZ / "data" / "raw" / "fotos-tse"


class ArquivoRemoto(io.RawIOBase):
    """Um arquivo da internet lido aos pedaços, para o zipfile abrir sem baixar tudo."""

    def __init__(self, url: str) -> None:
        self.url, self.pos = url, 0
        with urllib.request.urlopen(self._pedido({}, "HEAD"), timeout=60, context=CONTEXTO_TLS) as r:
            self.tamanho = int(r.headers["Content-Length"])

    def _pedido(self, cabecalhos: dict, metodo: str = "GET") -> urllib.request.Request:
        return urllib.request.Request(self.url, method=metodo, headers={"User-Agent": USER_AGENT, **cabecalhos})

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, n: int, de: int = 0) -> int:
        self.pos = {0: 0, 1: self.pos, 2: self.tamanho}[de] + n
        return self.pos

    def readinto(self, b) -> int:
        fim = min(self.pos + len(b), self.tamanho)
        if fim <= self.pos:
            return 0
        with urllib.request.urlopen(self._pedido({"Range": f"bytes={self.pos}-{fim - 1}"}), timeout=120, context=CONTEXTO_TLS) as r:
            if r.status != 206:      # sem a faixa, viria o zip inteiro
                raise OSError(f"o servidor não respondeu com a faixa pedida ({r.status})")
            dados = r.read()
        b[:len(dados)] = dados
        self.pos += len(dados)
        return len(dados)


def numero_do_arquivo(nome: str) -> str:
    """"FMG130001614920_div.jpg" → "130001614920"."""
    return "".join(ch for ch in Path(nome).stem if ch.isdigit())


def baixar_do_estado(uf: str, numeros: set[str]) -> set[str]:
    """Põe no cache as fotos que faltam destes candidatos. Devolve os que ficaram sem foto."""
    pasta = CACHE / uf
    faltam = {n for n in numeros if not (pasta / f"{n}.jpg").exists()}
    if not faltam:
        return set()
    pasta.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BufferedReader(ArquivoRemoto(URL.format(uf)), 1 << 16)) as z:
        onde = {numero_do_arquivo(n): n for n in z.namelist()}
        for n in sorted(faltam & set(onde)):
            (pasta / f"{n}.jpg").write_bytes(z.read(onde[n]))
        return faltam - set(onde)


def quadrada(origem: Path, destino: Path, lado: int) -> None:
    """A foto de urna é um retrato em pé: um quadrado da largura toda, um pouco abaixo do alto, pega o rosto inteiro."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(origem) as im:
        im = im.convert("RGB")
        n = min(im.size)
        x, y = (im.width - n) // 2, int((im.height - n) * 0.12)
        im.crop((x, y, x + n, y + n)).resize((lado, lado), Image.Resampling.LANCZOS).save(destino, quality=82, optimize=True)
