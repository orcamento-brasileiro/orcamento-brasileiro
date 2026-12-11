"""Leitor dos captchas de imagem com letras pretas sobre letras cinza (ex.: Indaiatuba/SP).

O captcha desses portais desenha os caracteres de verdade em preto e um monte de letras cinza de enfeite em volta,
todos girados e espalhados. Um OCR de imagem inteira (CapSolver, Vision) costuma pular os caracteres estreitos nas
bordas ("i", "j") e confundir letras parecidas. Aqui os glifos pretos são separados por componentes conexos e cada
um é lido isolado pelo `ddddocr` (a leitura de um caractere por vez é bem mais firme); o texto é a concatenação da
esquerda para a direita.

É um script de apoio (o nome começa com "_", então `robos.carregar()` não o trata como robô): recebe o caminho de
uma imagem e imprime o texto. Precisa de `ddddocr`, `numpy` e `Pillow` — no ambiente principal do pipeline (Python
3.15) o `onnxruntime` do ddddocr ainda não tem roda, por isso o indaiatuba.py o chama num Python 3.13 via `uv run`.
"""

from __future__ import annotations

import io
import sys
from collections import deque

import numpy as np
from PIL import Image


def _componentes(mascara: np.ndarray) -> list[list[int]]:
    """As caixas dos componentes conexos pretos (8-vizinhos), já juntando o pingo ao "i"/"j"."""
    altura, largura = mascara.shape
    rotulos = np.zeros((altura, largura), np.int32)
    atual = 0
    for y in range(altura):
        for x in range(largura):
            if not mascara[y, x] or rotulos[y, x]:
                continue
            atual += 1
            fila = deque([(y, x)])
            rotulos[y, x] = atual
            while fila:
                cy, cx = fila.popleft()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < altura and 0 <= nx < largura and mascara[ny, nx] and not rotulos[ny, nx]:
                            rotulos[ny, nx] = atual
                            fila.append((ny, nx))
    caixas = []
    for i in range(1, atual + 1):
        ys, xs = np.where(rotulos == i)
        if len(xs) < 6:   # ruído
            continue
        caixas.append([int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())])
    caixas.sort()
    grupos: list[list[int]] = []
    for caixa in caixas:
        if grupos and caixa[0] <= grupos[-1][1] - 1:   # pingo em cima do "i"/"j": mesma coluna
            g = grupos[-1]
            grupos[-1] = [min(g[0], caixa[0]), max(g[1], caixa[1]), min(g[2], caixa[2]), max(g[3], caixa[3])]
        else:
            grupos.append(caixa[:])
    return grupos


def ler(caminho: str) -> str:
    import ddddocr

    original = Image.open(caminho).convert("L")
    cinza = np.array(original)[2:-2, 2:-2]   # fora a moldura preta de 1px
    grupos = _componentes(cinza < 110)        # só os glifos pretos; os cinza (175) ficam de fora
    if not grupos:
        return ""
    ocr = ddddocr.DdddOcr(show_ad=False)
    texto = []
    for x0, x1, y0, y1 in grupos:
        glifo = Image.fromarray(cinza[y0:y1 + 1, x0:x1 + 1])
        escala = min(32 / glifo.width, 32 / glifo.height, 8)
        glifo = glifo.resize((max(1, int(glifo.width * escala)), max(1, int(glifo.height * escala))),
                             Image.LANCZOS)
        quadro = Image.new("L", (64, 64), 255)
        quadro.paste(glifo, ((64 - glifo.width) // 2, (64 - glifo.height) // 2))
        buf = io.BytesIO()
        quadro.save(buf, format="PNG")
        texto.append(ocr.classification(buf.getvalue()))
    return "".join(texto).strip().lower()


if __name__ == "__main__":
    print(ler(sys.argv[1]))
