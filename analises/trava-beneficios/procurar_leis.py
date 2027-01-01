"""Procura, no texto de todas as leis federais de 2026, as que podem dar, aumentar ou esticar benefício de imposto.

    python3 analises/trava-beneficios/procurar_leis.py

Baixa do site do Planalto o índice e o texto de cada lei (menos de um minuto; guarda em data/, fora do git) e mostra:

- as leis que citam o art. 6º-A da Lei Complementar 200 (a trava);
- as leis com palavras de imposto ou de benefício, e quais palavras.

É só a peneira. Quem decide se a lei dá benefício é a leitura do texto: o resultado está em insumos.json
(leis_2026_nossa), com as que ficaram de fora e o motivo. Não usa nada além do Python.
"""

from __future__ import annotations

import html
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

PASTA = Path(__file__).resolve().parents[2] / "data" / "analises" / "trava-beneficios" / "leis-2026"
PLANALTO = "https://www.planalto.gov.br/ccivil_03/"
INDICE = PLANALTO + "_ato2023-2026/2026/lei/_leis2026.htm"
COMPLEMENTARES = range(225, 244)  # as de 2026: da 225 (8/1) à 243 (30/12)
AGENTE = {"User-Agent": "Mozilla/5.0 (compatible; leis-federais/1.0)"}
IMPOSTO = re.compile(
    r"PIS/Pasep|Cofins|\bCSLL\b|\bIRPJ\b|\bIRPF\b|imposto (?:sobre|de)|\bIPI\b|\bIOF\b|\bITR\b|\bIBS\b|\bCBS\b|AFRMM|Condecine"
    r"|contribuiç(?:ão|ões) (?:social|previdenciária|patronal)|(?:benefícios?|incentivos?) (?:fisca|tribut)|isen[çt]|alíquota"
    r"|crédito (?:presumido|fiscal)|renúncia de receita|regime especial|desoner|remissão|anistia", re.I)
TRAVA = re.compile(r"art\. 6º ?-A.{0,90}?Lei Complementar n[º°] 200", re.I)


def baixar(url: str) -> bytes:
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENTE), timeout=30) as r:
                return r.read()
        except OSError:
            if tentativa == 2:
                raise
            time.sleep(2)
    raise AssertionError


def texto(pagina: bytes) -> str:
    try:
        t = pagina.decode("utf-8")
    except UnicodeDecodeError:
        t = pagina.decode("cp1252", "replace")
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def enderecos() -> dict[str, str]:
    saida = {f"LC {n}": f"{PLANALTO}leis/lcp/Lcp{n}.htm" for n in COMPLEMENTARES}
    for link in re.findall(r'href="([^"]+)"', baixar(INDICE).decode("cp1252", "replace"), re.I):
        m = re.search(r"/?L(15)\.?(\d{3})\.htm$", link, re.I)
        if m:
            saida[f"Lei {m[1]}.{m[2]}"] = urljoin(INDICE, link)
    return saida


def ler(nome: str, url: str) -> str:
    arq = PASTA / (nome.replace(" ", "-") + ".htm")
    if not arq.exists():
        arq.write_bytes(baixar(url))
    return texto(arq.read_bytes())


def main() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    urls = enderecos()
    with ThreadPoolExecutor(8) as ex:
        textos = dict(zip(urls, ex.map(lambda x: ler(*x), urls.items())))
    comuns = sum(n.startswith("Lei") for n in textos)
    print(f"{len(textos)} leis de 2026: {comuns} comuns e {len(textos) - comuns} complementares\n")
    print("Citam a trava (LC 200, art. 6º-A):", ", ".join(n for n, t in sorted(textos.items()) if TRAVA.search(t)), "\n")
    for nome, t in sorted(textos.items()):
        achados = [m[0].lower() for m in IMPOSTO.finditer(t)]
        if achados:
            print(f"{nome}: {len(achados)} ({', '.join(sorted(set(achados))[:6])})")


if __name__ == "__main__":
    main()
