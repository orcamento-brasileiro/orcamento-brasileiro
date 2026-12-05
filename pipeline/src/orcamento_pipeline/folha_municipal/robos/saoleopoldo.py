"""Robô dos portais próprios de São Leopoldo (RS): a Prefeitura (consfolha.saoleopoldo.rs.gov.br) e a Câmara
(www.camarasaoleopoldo.rs.gov.br/arquivos/196). Sem captcha nem login nos dois.

Prefeitura — página "Remuneração dos Servidores" (DataTables com `serverSide`):
1. `GET /post_ano?filter_exercicio=AAAA&ajax=true` → os meses publicados do ano ([{value: 10, ...}]);
2. `GET /post_cargo?filter_exercicio=AAAA&ajax=true` → os cargos do ano ("PREFEITO", "VICE PREFEITO",
   "VICE PREFEITO / SECRETARIO MUNICIPAL ..."); ficam os de mandato (`comum.mandato`);
3. `POST /externa/fetchJson` com filter_exercicio, filter_mes, filter_cargo e draw/start/length →
   `{"data": [[matrícula, nome, cargo, departamento, secretaria, ano, mês, "R$ proventos", "R$ descontos",
   "R$ líquido", vínculo]]}`. Proventos viram o bruto. Não há CPF.

Câmara — app do Legislativo (Govsys/Legiflow) que lê `api.camarasaoleopoldo.rs.gov.br`:
1. `GET /arquivos/search?id_categoria=196&ano_referencia=AAAA&offset=0&limit=50` → os arquivos de
   "Subsídios, Salários e Proventos Pagos por Mês" (nome "10-OUTUBRO", mes_referencia, file_url do PDF);
   o de 13º ("06-JUNHO - 13°SALÁRIO") fica fora;
2. o PDF "Resumo de Cálculo da Folha" (5 páginas): Cadastro, Nome, Cargo/Função, Proventos, Descontos, Líquido.
   O texto corrido do PDF mistura o fim de um nome comprido com o cargo ("SILVVAEREADOR"), então as linhas são
   montadas pelas letras na ordem em que o PDF as desenha: cada campo é um bloco de letras seguidas, e o bloco cai
   na coluna pela posição x em que começa. Ficam só os vereadores. O PDF não é guardado.
"""

from __future__ import annotations

import io
import json
import re
from collections import defaultdict
from datetime import date

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("saoleopoldo",)
PREFEITURA = "https://consfolha.saoleopoldo.rs.gov.br/"
CAMARA_API = "https://api.camarasaoleopoldo.rs.gov.br/"
CAMARA = "https://www.camarasaoleopoldo.rs.gov.br/arquivos/196"
POR_PAGINA = 100
# colunas do PDF da Câmara (x em pontos, do cabeçalho "Cadastro Nome Cargo/Função Proventos Descontos Líquido")
X_NOME, X_CARGO, X_PROVENTOS, X_DESCONTOS, X_LIQUIDO = 50, 166, 295, 380, 455


# --- Prefeitura ---

def coletar_prefeitura(orgao: dict, meses: int, s: Sessao) -> tuple[list, dict]:
    s.texto(PREFEITURA)   # a sessão (cookie), como o navegador
    quero = DO_ORGAO["prefeitura"]
    por_ano: dict[int, tuple[set[int], list[str]]] = {}

    def do_ano(ano: int):
        if ano not in por_ano:
            q = f"?search=&filter_exercicio={ano}&ajax=true"
            ms = {int(x["value"]) for x in json.loads(s.texto(PREFEITURA + "post_ano" + q) or "[]")}
            cs = [x["value"] for x in json.loads(s.texto(PREFEITURA + "post_cargo" + q) or "[]")
                  if mandato(str(x.get("value") or "")) in quero]
            por_ano[ano] = (ms, cs)
        return por_ano[ano]

    def buscar(ano: int, mes: int):
        ms, cargos = do_ano(ano)
        if mes not in ms:
            return []
        out = []
        for cargo in cargos:
            inicio = 0
            while True:
                r = json.loads(s.texto(PREFEITURA + "externa/fetchJson", {
                    "filter_exercicio": ano, "filter_mes": mes, "filter_cargo": cargo, "filter_vinculo": "",
                    "draw": 1, "start": inicio, "length": POR_PAGINA}, cabecalhos={"X-Requested-With": "XMLHttpRequest"}))
                dados = r.get("data") or []
                out += [{"nome": d[1], "cargo": d[2], "bruto": d[7], "liquido": d[9], "situacao": d[10]}
                        for d in dados if len(d) >= 11]
                inicio += POR_PAGINA
                if not dados or inicio >= int(r.get("recordsFiltered") or 0):
                    break
        return out

    return percorrer(orgao, "saoleopoldo", PREFEITURA, meses, buscar)


# --- Câmara ---

def arquivos_do_ano(resposta: dict) -> dict[int, str]:
    """{mês: url do PDF} da folha mensal (sem os de 13º)."""
    out: dict[int, str] = {}
    for a in (resposta or {}).get("arquivos") or []:
        nome = sem_acento(a.get("nome") or "")
        if "13" in re.sub(r"^\d+\s*-", "", nome) or str(a.get("extensao") or "").lower() != "pdf":
            continue
        if a.get("mes_referencia") and a.get("file_url"):
            out.setdefault(int(a["mes_referencia"]), a["file_url"])
    return out


def blocos(letras: list[dict]) -> list[tuple[float, str]]:
    """Junta as letras de uma linha, na ordem em que o PDF as desenha, em blocos (x inicial, texto). Um bloco termina
    quando a letra seguinte volta para trás (outro campo, desenhado por cima) ou salta para longe."""
    out, atual = [], []
    for c in letras:
        if atual and (c["x0"] < atual[-1]["x1"] - 1 or c["x0"] > atual[-1]["x1"] + 8):
            out.append(atual)
            atual = []
        atual.append(c)
    if atual:
        out.append(atual)
    # o x do bloco é o da primeira letra que não é espaço (os números vêm com espaços desenhados antes da coluna)
    return [(next((c["x0"] for c in b if c["text"].strip()), b[0]["x0"]), "".join(c["text"] for c in b).strip())
            for b in out]


def linhas_do_pdf(letras_por_pagina: list[list[dict]]) -> list[dict]:
    out = []
    for letras in letras_por_pagina:
        por_linha: dict[int, list[dict]] = defaultdict(list)
        for c in letras:
            por_linha[round(c["top"])].append(c)
        for top in sorted(por_linha):
            bs = [b for b in blocos(por_linha[top]) if b[1]]

            def col(a, b):
                return " ".join(t for x, t in bs if a <= x < b).strip()
            nome, cargo = col(X_NOME, X_CARGO), col(X_CARGO, X_PROVENTOS)
            prov, desc, liq = col(X_PROVENTOS, X_DESCONTOS), col(X_DESCONTOS, X_LIQUIDO), col(X_LIQUIDO, 10_000)
            if nome and cargo and re.fullmatch(r"[\d.]+,\d{2}", prov) and re.fullmatch(r"[\d.]+,\d{2}", liq):
                out.append({"nome": nome, "cargo": cargo, "bruto": prov, "liquido": liq, "descontos": desc})
    return out


def ler_pdf(corpo: bytes) -> list[dict]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return linhas_do_pdf([[{"text": c["text"], "x0": c["x0"], "x1": c["x1"], "top": c["top"]} for c in p.chars]
                              for p in pdf.pages])


def coletar_camara(orgao: dict, meses: int, s: Sessao) -> tuple[list, dict]:
    h = {"Origin": "https://www.camarasaoleopoldo.rs.gov.br", "Referer": "https://www.camarasaoleopoldo.rs.gov.br/",
         "Accept": "application/json"}
    anos: dict[int, dict[int, str]] = {}

    def buscar(ano: int, mes: int):
        if ano not in anos:
            anos[ano] = arquivos_do_ano(json.loads(s.texto(
                f"{CAMARA_API}arquivos/search?id_categoria=196&ano_referencia={ano}&offset=0&limit=50", cabecalhos=h)))
        url = anos[ano].get(mes)
        if not url:
            return []
        st, _, corpo = s.pedir(url)
        if st >= 400 or not corpo.startswith(b"%PDF"):
            return []
        return ler_pdf(corpo)

    return percorrer(orgao, "saoleopoldo", CAMARA, meses, buscar)


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    s = s or Sessao()
    if orgao.get("orgao") == "prefeitura":
        return coletar_prefeitura(orgao, meses, s)
    return coletar_camara(orgao, meses, s)
