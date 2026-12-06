"""Robô do portal da Diretório Digital (transparencia.diretoriodigital.inf.br), visto em 06/12/2026 em prefeituras e
Câmaras do Amazonas. O site do órgão (WordPress, em /folha-de-pagamento/) embute a página do portal:
`/transparencia/<cliente>/<categoria>/<subcategoria>`.

Sem captcha nem login no portal (o captcha que alguns sites WordPress mostram é do e-SIC, não da folha). A página traz
`var entity`, `var subcategory` e o `_token` do formulário (Laravel), e a lista de publicações vem do DataTables:
`POST /transparencia/editions` com {_token, entity_id, subcategory_id, start, length} → `{"recordsTotal", "data": [...]}`;
cada publicação tem `competence` (ano), `number_month`, `description` ("Folha de Pagamento - Setembro de 2026",
às vezes com "- Vereadores", "- Educação"...) e, em `action`, os anexos com URL assinada (PDF e, quase sempre, o mesmo
arquivo convertido em TXT).

A folha é o relatório do sistema de folha de cada órgão, e o leiaute muda de um para outro. O robô lê o TXT (ou o PDF,
com pdfplumber, quando só há PDF) linha a linha:
- a linha da pessoa é a que tem um cargo de mandato do órgão (comum.mandato, procurado a cada palavra da linha, sem
  contar "GABINETE DO PREFEITO" nem "SECRETÁRIO DO ...") e o nome: o de um eleito de 2024 no TSE que esteja na linha
  ou, se não houver, as palavras entre a matrícula e a data de admissão ou o cargo;
- com dois valores ou mais na linha, o bruto é o maior e o líquido o último (Benjamin Constant: bruto, descontos,
  líquido; Urucará: base, bruto, líquido; Tabatinga: "R$ 12,490.00 R$ 5,605.12");
- com um valor só, vale o cabeçalho de colunas acima: se ele só fala em líquido (Careiro), é o líquido; senão o bruto;
- sem valor na linha (holerite da Fator e de outros), o bloco abaixo até a próxima pessoa: a linha depois do cabeçalho
  "... Proventos Descontos Líquido" dá o bruto (antepenúltimo) e o líquido (último).
Publicações de resumo, 13º, férias e rescisão ficam de fora. CPF e PIS, que alguns relatórios trazem, nunca são lidos:
só nome, cargo e valores saem da linha. Os arquivos não são gravados.
"""

from __future__ import annotations

import html as html_mod
import io
import json
import re
import urllib.parse

from datetime import date

from ..comum import SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import DO_ORGAO, Sessao, percorrer

EMPRESAS = ("diretoriodigital",)
PORTAL = "https://transparencia.diretoriodigital.inf.br"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
FORA = re.compile(r"RESUMO|13|DECIMO|FERIAS|RESCIS|ADIANTAMENTO|ESTAGI|APOSENTAD|PENSION|INATIV|CONTRACHEQUE|PADRAO|"
                  r"TABELA|PLANO DE CARGO|CONSOLIDAD|ANUAL|ENCARGOS", re.I)
_DINHEIRO_BR = re.compile(r"(?<![\d/.,])\d{1,3}(?:\.\d{3})*,\d{2}(?![\d/])")
_DINHEIRO_US = re.compile(r"(?<![\d/.,])\d{1,3}(?:,\d{3})*\.\d{2}(?![\d/,])")
_RS_QUEBRADO = re.compile(r"(R\$\s*\d{1,2}) (?=[\d.,])")         # "R$ 2 3.760,00" (o PDF quebrou o número)
_ANTES = re.compile(r"(?:\bD[OAE]S?|\bAO|\bGABINETE|\bSECRETARI[OA]|\bASSESSOR(?:IA)?|\bCHEFE|\bSUB|\bASSIST\w*)"
                    r"[\s\-]*$")
_NAO_NOME = re.compile(r"SECRETARIA|GABINETE|PREFEITURA|CAMARA|UNIDADE|LOTACAO|SUBDIVIS|VINCULO|FUNDO|DEPARTAMENTO|"
                       r"COORDENA|DIRETORIA|PODER|AGENTE|POLITICO")


def valores(linha: str) -> list[float]:
    """Os valores em reais da linha, na ordem (formato brasileiro ou, se a linha só tiver esse, o americano)."""
    t = _RS_QUEBRADO.sub(r"\1", linha)
    br = _DINHEIRO_BR.findall(t)
    if br:
        return [float(v.replace(".", "").replace(",", ".")) for v in br]
    return [float(v.replace(",", "")) for v in _DINHEIRO_US.findall(t)]


def cargo_na_linha(linha: str, quero: set[str]) -> tuple[int, str] | None:
    """(posição, mandato) do primeiro cargo de mandato do órgão que começa numa palavra da linha."""
    t = sem_acento(linha)
    for m in re.finditer(r"(?:(?<=^)|(?<=[\s\-]))[A-Z0-9]", t):
        k = m.start()
        md = mandato(t[k:])
        if md and md in quero and not _ANTES.search(t[:k]):
            return k, md
    return None


def nome_da_linha(linha: str, k: int, eleitos: list[str]) -> str | None:
    t = so_letras(linha)
    achados = [e for e in eleitos if f" {e} " in f" {t} "]
    if achados:
        return max(achados, key=len)
    antes = sem_acento(linha[:k])
    if not re.match(r"\s*\d", antes):     # sem a matrícula no começo, pode ser o pedaço de uma coluna quebrada
        return None
    antes = re.sub(r"^\s*[\d][\d.\-/]*\s+", "", antes)              # a matrícula
    antes = re.split(r"\s\d", antes)[0]                              # até a data ou o código do cargo
    antes = re.sub(r"[^A-Z' ]", " ", antes)
    palavras = antes.split()
    if 2 <= len(palavras) <= 7 and not _NAO_NOME.search(" ".join(palavras)):
        nome = " ".join(palavras)
        # o nome que o PDF quebrou em duas linhas ("MARIA DE NAZARE DA" / "SILVA ROCHA"): o do eleito que começa assim
        inteiros = [e for e in eleitos if e.startswith(nome + " ")]
        return inteiros[0] if len(inteiros) == 1 else nome
    return None


def _bloco(linhas: list[str], i: int, fim: int) -> tuple[float | None, float | None]:
    """Bruto e líquido no bloco abaixo da linha da pessoa (holerite): a linha de valores depois do cabeçalho
    "... Proventos Descontos Líquido" ou, se não houver, a última linha de totais ("Base Prev: ... 8.590,55 2.013,61
    6.576,94", Juruá) com três valores ou mais."""
    for j in range(i + 1, fim):
        c = sem_acento(linhas[j])
        if "PROVENTOS" in c and "LIQUIDO" in c:
            for x in linhas[j + 1:min(fim, j + 4)]:
                w = valores(x)
                if len(w) >= 3:
                    return w[-3], w[-1]
            return None, None
    for j in range(fim - 1, i, -1):
        c = sem_acento(linhas[j])
        w = valores(linhas[j])
        if len(w) >= 3 and re.search(r"\bBASE\b|\bTOTA(L|IS)\b|QTDE", c):
            return w[-3], w[-1]
    return None, None


def ler_texto(texto: str, orgao: dict, eleitos: list[tuple[str, str]] | None = None) -> list[dict]:
    """As linhas de mandato do órgão no texto da folha. `eleitos`: [(cargo do TSE, nome)] do órgão."""
    quero = DO_ORGAO[orgao["orgao"]]
    if eleitos is None:
        eleitos = [(c, so_letras(n)) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
                   if mandato(c) in quero]
    nomes = [n for _, n in eleitos]
    linhas = texto.splitlines()
    pessoas: list[tuple[int, str, str]] = []
    for i, l in enumerate(linhas):
        achou = cargo_na_linha(l, quero)
        if achou:
            nome = nome_da_linha(l, achou[0], nomes)
            if nome:
                cargo = re.sub(r"^(?:\d{1,2}/\d{1,2}/\d{2,4}|\d+)\s+(?=[A-Z])", "", sem_acento(l)[achou[0]:].strip())
                cargo = re.split(r"\s{2,}|\t|\s(?=\d)|\s(?=R\$)|\s(?=CH\b)", cargo)[0].strip(" -")
                pessoas.append((i, nome, cargo))
                continue
        # sem o cargo na linha (Carauari, Boca do Acre, Nhamundá): o nome de um eleito e dois valores ou mais
        t = f" {so_letras(l)} "
        achados = [(c, n) for c, n in eleitos if f" {n} " in t]
        if achados and len(valores(l)) >= 2:
            c, n = max(achados, key=lambda x: len(x[1]))
            pessoas.append((i, n, c))
    out, vistos = [], set()
    for n, (i, nome, cargo) in enumerate(pessoas):
        fim = pessoas[n + 1][0] if n + 1 < len(pessoas) else min(len(linhas), i + 30)
        fim = min(fim, i + 30)
        v = valores(linhas[i])
        bruto = liquido = None
        if len(v) >= 2:
            bruto, liquido = max(v), v[-1]
        elif len(v) == 1:
            cab = next((sem_acento(x) for x in reversed(linhas[max(0, i - 400):i]) if "LIQUIDO" in sem_acento(x)
                        or "BRUTO" in sem_acento(x) or "PROVENTOS" in sem_acento(x)), "")
            if "LIQUIDO" in cab and not re.search(r"BRUTO|PROVENTO|VENCIMENTO|REMUNERA|SALARIO", cab):
                liquido = v[0]
            else:
                bruto = v[0]
        else:
            bruto, liquido = _bloco(linhas, i, fim)
        if not bruto and not liquido:       # sem valor, ou zerado (o "PREFEITO EM EXERCÍCIO" sem pagamento)
            continue
        if nome in vistos:
            continue
        vistos.add(nome)
        out.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liquido})
    return out


def _texto_pdf(conteudo: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def anexos(pub: dict) -> dict[str, str]:
    m = re.search(r"data-attachments='([^']+)'", pub.get("action") or "")
    if not m:
        return {}
    return {a.get("label"): a.get("url") for a in json.loads(html_mod.unescape(m.group(1))) if a.get("url")}


def e_folha_mensal(pub: dict) -> bool:
    d = sem_acento(pub.get("description") or "")
    return "FOLHA" in d and not FORA.search(d.replace(str(pub.get("competence") or ""), ""))


def ordem(pub: dict) -> int:
    d = sem_acento(pub.get("description") or "")
    if re.search(r"VEREAD|AGENTE|POLITIC|PREFEIT|EFETIVOS E COMISS|GERAL", d):
        return 0
    if re.fullmatch(r"FOLHA DE PAGAMENTO\s*-\s*\w+ DE \d{4}", d.strip()):
        return 1
    return 2


def pagina_do_link(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if u.netloc != urllib.parse.urlsplit(PORTAL).netloc or not u.path.startswith("/transparencia/"):
        raise SemConsulta(f"o link não é uma página de folha do portal da Diretório Digital: {link}")
    return PORTAL + u.path


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    fonte = pagina_do_link(orgao.get("link", ""))
    s = s or Sessao(pausa=0.6, tempo=120)
    pagina = s.texto(fonte)
    ent = re.search(r"var entity = '(\d+)'", pagina)
    sub = re.search(r"var subcategory = '(\d+)'", pagina)
    tok = re.search(r'name="_token" value="([^"]+)"', pagina)
    if not (ent and sub and tok):
        raise SemConsulta(f"a página não tem a lista de publicações da folha ({fonte})")
    pubs, inicio = [], 0
    while True:
        st, _, corpo = s.pedir(PORTAL + "/transparencia/editions", {
            "draw": "1", "start": str(inicio), "length": "100", "_token": tok.group(1),
            "entity_id": ent.group(1), "subcategory_id": sub.group(1)},
            cabecalhos={"X-Requested-With": "XMLHttpRequest", "X-CSRF-TOKEN": tok.group(1), "Referer": fonte})
        if st >= 400:
            raise ConnectionError(f"{PORTAL}/transparencia/editions: {st}")
        j = json.loads(corpo)
        pubs += j.get("data") or []
        inicio += 100
        if inicio >= int(j.get("recordsFiltered") or j.get("recordsTotal") or 0) or not j.get("data") or inicio >= 600:
            break
    por_mes: dict[tuple[int, int], list[dict]] = {}
    for p in pubs:
        try:
            chave = (int(p.get("competence")), int(p.get("number_month")))
        except (TypeError, ValueError):
            continue
        if e_folha_mensal(p):
            por_mes.setdefault(chave, []).append(p)
    if not por_mes:
        raise SemConsulta(f"o portal não tem folha mensal publicada ({len(pubs)} publicações na página)")
    quero = DO_ORGAO[orgao["orgao"]]
    eleitos = [(c, so_letras(n)) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in quero]

    def buscar(ano: int, mes: int) -> list[dict]:
        out, vistos, lido = [], set(), False
        for p in sorted(por_mes.get((ano, mes), []), key=ordem)[:6]:
            arq = anexos(p)
            if arq.get("Texto"):
                st, _, corpo = s.pedir(arq["Texto"])
                texto = corpo.decode("utf-8", "replace") if st < 400 else ""
            elif arq.get("PDF"):
                st, _, corpo = s.pedir(arq["PDF"])
                texto = _texto_pdf(corpo) if st < 400 and corpo[:4] == b"%PDF" else ""
            else:
                continue
            lido = lido or bool(texto.strip())
            for r in ler_texto(texto, orgao, eleitos):
                if r["nome"] not in vistos:
                    vistos.add(r["nome"])
                    out.append(r)
        # a folha do mês existe, mas sem cargo de mandato (Uarini, São Paulo de Olivença): o mês conta como publicado,
        # com uma linha vazia que o percorrer descarta, e o órgão fica sem-eleitos, não sem-consulta
        return out or ([{"nome": "", "cargo": ""}] if lido else [])

    return percorrer(orgao, "diretoriodigital", fonte, meses, buscar, hoje=hoje)
