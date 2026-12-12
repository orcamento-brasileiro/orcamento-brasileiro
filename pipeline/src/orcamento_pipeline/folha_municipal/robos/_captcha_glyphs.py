"""Leitor dos captchas de imagem com letras pretas sobre letras cinza (ex.: Indaiatuba/SP).

O captcha desses portais desenha os caracteres de verdade em preto e um monte de letras cinza de enfeite em volta,
todos girados e espalhados. Um OCR de imagem inteira (CapSolver, Vision) costuma pular os caracteres estreitos nas
bordas ("i", "j") e confundir letras parecidas. Aqui os glifos pretos são separados por componentes conexos e cada
um é lido isolado pelo `ddddocr` (a leitura de um caractere por vez é bem mais firme); o texto é a concatenação da
esquerda para a direita.

Dois detalhes fazem a diferença na taxa de acerto: (1) o pingo de "i"/"j" é um componente solto, então ele é grudado
ao corpo vizinho **somente quando é de fato um ponto** (pequeno) — nunca se fundem duas letras inteiras que se
sobrepõem no eixo x; (2) cada recorte é binarizado antes de ir para o `ddddocr`, porque o redimensionamento pode
apagar traços finos (um "m" virava vazio sem isso).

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

_PRETO = 110          # os glifos de verdade são pretos; os de enfeite são cinza (~175)
_BINARIO = 128        # limiar do recorte antes do OCR
_PONTO_AREA = 40      # um pingo de "i"/"j" tem poucos pixels
_PONTO_LADO = 10      # ... e nenhuma dimensão grande


def _componentes(mascara: np.ndarray) -> list[list[int]]:
    """As caixas dos componentes conexos pretos (8-vizinhos), em ordem da esquerda para a direita."""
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
        caixas.append([int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()), int(xs.size)])
    caixas.sort()
    return caixas


def _agrupar(caixas: list[list[int]]) -> list[list[int]]:
    """Junta só os pingos ao corpo da letra; deixa as letras que se sobrepõem como glifos separados."""
    pontos = [c for c in caixas if c[4] <= _PONTO_AREA and max(c[1] - c[0], c[3] - c[2]) <= _PONTO_LADO]
    corpos = [c for c in caixas if c not in pontos]
    for p in pontos:
        alvo, melhor = None, None
        for b in corpos:
            sobre_x = min(b[1], p[1]) - max(b[0], p[0])
            sobre_y = min(b[3], p[3]) - max(b[2], p[2])
            vao_y = max(b[2], p[2]) - min(b[3], p[3])
            vao_x = max(b[0], p[0]) - min(b[1], p[1])
            if sobre_x >= -3 and vao_y <= 6:      # ponto logo acima/abaixo do corpo
                distancia = max(vao_y, 0) + abs((p[0] + p[1]) - (b[0] + b[1])) * 0.1
            elif sobre_y >= -3 and vao_x <= 6:    # ponto ao lado (letra bem girada)
                distancia = max(vao_x, 0) + abs((p[2] + p[3]) - (b[2] + b[3])) * 0.1
            else:
                continue
            if melhor is None or distancia < melhor:
                alvo, melhor = b, distancia
        if alvo is None:
            corpos.append(p)
            continue
        alvo[0], alvo[1] = min(alvo[0], p[0]), max(alvo[1], p[1])
        alvo[2], alvo[3] = min(alvo[2], p[2]), max(alvo[3], p[3])
        alvo[4] += p[4]
    corpos.sort()
    return corpos


def _ler_glifo(cinza: np.ndarray, caixa: list[int], ocr) -> str:
    x0, x1, y0, y1, _area = caixa
    glifo = Image.fromarray(cinza[y0:y1 + 1, x0:x1 + 1]).point(lambda p: 0 if p < _BINARIO else 255)
    escala = min(32 / max(1, glifo.width), 32 / max(1, glifo.height), 8)
    glifo = glifo.resize((max(1, int(glifo.width * escala)), max(1, int(glifo.height * escala))), Image.LANCZOS)
    quadro = Image.new("L", (64, 64), 255)
    quadro.paste(glifo, ((64 - glifo.width) // 2, (64 - glifo.height) // 2))
    buf = io.BytesIO()
    quadro.save(buf, format="PNG")
    return ocr.classification(buf.getvalue())


def ler(caminho: str) -> str:
    import ddddocr

    original = Image.open(caminho).convert("L")
    cinza = np.array(original)[2:-2, 2:-2]   # fora a moldura preta de 1px
    grupos = _agrupar(_componentes(cinza < _PRETO))   # só os glifos pretos; os cinza (175) ficam de fora
    if not grupos:
        return ""
    ocr = ddddocr.DdddOcr(show_ad=False)
    return "".join(_ler_glifo(cinza, caixa, ocr) for caixa in grupos).strip().lower()


if __name__ == "__main__":
    print(ler(sys.argv[1]))
