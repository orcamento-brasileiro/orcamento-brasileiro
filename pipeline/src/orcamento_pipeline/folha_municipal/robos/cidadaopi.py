"""Robô dos portais Laravel `transparencia.<cidade>.pi.leg.br/cidadao/` de Câmaras do Piauí (Parnaguá, Palmeira do
Piauí, Santa Filomena, Sebastião Barros, Redenção do Gurguéia). Achado em 06/12/2026; a empresa não se identifica.

Sem captcha nem login. `/cidadao/folhapagamento?mes=&ano=AAAA` lista os meses publicados do ano (Mês/Ano, total de
matrículas, proventos, descontos, líquido) e, em "Detalhes", o PDF da folha do mês, enviado pela Câmara com nome
livre (`/uploads/N/<data>-<nome>.pdf`). O PDF é o relatório do sistema de folha da Câmara, que traz CPF e conta
bancária: o robô lê o PDF só na memória, fica com nome, cargo, proventos e líquido, e não guarda o arquivo.

Há dois relatórios:
- "Folha de Pagamento" (Parnaguá, Santa Filomena, Sebastião Barros): "Mês/Ano ... MM/AAAA", "Data Pagamento: ... -
  Folha Mensal"; por pessoa, a linha "<matrícula> <NOME> <admissão> <código> - <CARGO>" e, depois do cabeçalho
  "Base FGTS ... Proventos Descontos Líquido", a linha de valores (os três últimos são proventos, descontos e líquido).
- "Folha de Pagamento Analítica (Mensal)" (Palmeira do Piauí): "MÊS/AAAA" no topo; por pessoa, "<NOME> <banco> AG:
  ... C/C: ... <grupo>", "ADM: <data> <CARGO> CPF: ...", "9003 TOTAL DE PROVENTOS" e "9005 LIQUIDO A RECEBER". O
  texto do nome às vezes sai embaralhado com o do banco: quando o começo bate com o nome de um eleito de 2024 (TSE),
  vale o nome do TSE.

O mês vem do próprio PDF (a lista às vezes põe o PDF de um mês na linha de outro). Folha que não é a mensal (13º,
férias) fica de fora.
"""

from __future__ import annotations

import html as html_mod
import io
import re
import urllib.parse
from datetime import date

from ..comum import SemConsulta, eleitos_2024, sem_acento, so_letras
from ._mensal import Sessao, percorrer

EMPRESAS = ("cidadaopi",)
CAMINHO = "/cidadao/folhapagamento"
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
BANCOS = re.compile(r"\s*(BANCO|ITAU|ITAÚ|BRADESCO|CAIXA|SANTANDER|SICOOB|SICREDI|NUBANK|NU PAGAMENTOS|C6|INTER\b|"
                    r"AG:)")
VALOR = r"-?[\d.]+,\d{2}"


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def base(link: str) -> str:
    u = urllib.parse.urlsplit(link.strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}"


def lista(pagina: str, url: str) -> list[tuple[int | None, int | None, str]]:
    """[(ano, mês, endereço do PDF)] da tabela de meses publicados."""
    i = pagina.find("<tbody")
    if i < 0:
        return []
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina[i:pagina.find("</tbody>", i)], re.S | re.I):
        cels = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        link = re.search(r'href="([^"]+\.pdf)"', tr, re.I)
        if not cels or not link:
            continue
        m = re.match(r"([A-Z]+)\s*/\s*(\d{4})", sem_acento(cels[0]).upper())
        mes = MESES.get(m.group(1)) if m else None
        ano = int(m.group(2)) if m else None
        u = urllib.parse.urlsplit(urllib.parse.urljoin(url, html_mod.unescape(link.group(1))))
        out.append((ano, mes, u._replace(path=urllib.parse.quote(urllib.parse.unquote(u.path), safe="/")).geturl()))
    return out


def anos(pagina: str) -> list[int]:
    sel = re.search(r'<select[^>]*name="ano".*?</select>', pagina, re.S | re.I)
    return sorted({int(x) for x in re.findall(r'value="(\d{4})"', sel.group(0))}, reverse=True) if sel else []


def texto_pdf(conteudo: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def competencia(texto: str) -> tuple[int, int] | None:
    m = re.search(r"M[êe]s/Ano\s*\n.*?\b(\d{2})/(\d{4})\s*$", texto, re.M)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"^([A-ZÇ]+)/(\d{4}) Folha de Pagamento", texto, re.M)
    if m and so_letras(m.group(1)) in MESES:
        return int(m.group(2)), MESES[so_letras(m.group(1))]
    return None


def mensal(texto: str) -> bool:
    m = re.search(r"Data Pagamento:.*? - (.+)", texto) or re.search(r"Folha de Pagamento Anal[íi]tica \((.+?)\)", texto)
    return not m or "MENSAL" in so_letras(m.group(1))


def _nome_a(trecho: str, eleitos: list[str]) -> str:
    chave = so_letras(trecho)
    for n in sorted(eleitos, key=len, reverse=True):
        if chave.startswith(n + " ") or chave == n:
            return n
    return BANCOS.split(trecho, maxsplit=1)[0].strip()


def ler(texto: str, eleitos: list[str] = ()) -> list[dict]:
    """As pessoas do PDF: {nome, cargo, bruto, liquido}. Nunca lê CPF nem conta."""
    linhas = texto.split("\n")
    out = []
    if "Nome do Trabalhador" in texto:   # relatório "Folha de Pagamento"
        atual = None
        for i, l in enumerate(linhas):
            if l.startswith("Matrícula Nome do Trabalhador") and i + 1 < len(linhas):
                m = re.match(r"^\S+ (.+?) \d{2}/\d{2}/\d{4} (?:\d+ - )?(.+)$", linhas[i + 1].strip())
                atual = {"nome": m.group(1).strip(), "cargo": m.group(2).strip()} if m else None
            elif atual and l.startswith("Base FGTS") and i + 1 < len(linhas):
                v = re.findall(VALOR, linhas[i + 1])
                if len(v) >= 3:
                    out.append({**atual, "bruto": v[-3], "liquido": v[-1]})
                atual = None
        return out
    for i, l in enumerate(linhas):   # relatório "Folha de Pagamento Analítica"
        if not l.startswith("ADM:") or i == 0:
            continue
        m = re.match(r"ADM: \d{2}/\d{2}/\d{4} (.+?) CPF:", l)
        if not m:
            continue
        trecho = linhas[i - 1].split(" AG:")[0]
        p = {"nome": _nome_a(trecho, list(eleitos)), "cargo": m.group(1).strip(), "bruto": None, "liquido": None}
        for x in linhas[i + 1:i + 12]:
            if x.startswith("ADM:"):
                break
            b = re.search(rf"TOTAL DE PROVENTOS ({VALOR})", x)
            q = re.search(rf"LIQUIDO A RECEBER ({VALOR})", x)
            p["bruto"] = b.group(1) if b else p["bruto"]
            p["liquido"] = q.group(1) if q else p["liquido"]
        out.append(p)
    return out


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    url = base(orgao.get("link") or "") + CAMINHO
    s = s or Sessao(pausa=0.5, tempo=60)
    primeira = s.texto(url)
    if 'name="ano"' not in primeira:
        raise SemConsulta(f"sem a lista de meses da folha em {url}")
    anos_lista = anos(primeira)
    eleitos = [so_letras(n) for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])]
    pdfs: dict[str, tuple[tuple[int, int] | None, list[dict]]] = {}
    lidos: set[int] = set()
    por_mes: dict[tuple[int, int], list[dict]] = {}

    def ler_ano(ano: int) -> None:
        if ano in lidos:
            return
        lidos.add(ano)
        if ano not in anos_lista:
            return
        for a, m, pdf in lista(s.texto(f"{url}?mes=&ano={ano}"), url):
            if pdf in pdfs:
                continue
            st, _, corpo = s.pedir(pdf)
            if st >= 400 or not corpo.startswith(b"%PDF"):
                pdfs[pdf] = (None, [])
                continue
            t = texto_pdf(corpo)
            comp = competencia(t) or ((a, m) if a and m else None)
            regs = ler(t, eleitos) if mensal(t) else []
            pdfs[pdf] = (comp, regs)
            if comp and regs:
                por_mes.setdefault(comp, []).extend(regs)

    def buscar(ano: int, mes: int) -> list[dict]:
        ler_ano(ano)
        if mes == 1:
            ler_ano(ano - 1)   # o PDF de dezembro pode estar na lista do ano seguinte, e vice-versa
        return por_mes.get((ano, mes), [])

    return percorrer(orgao, "cidadaopi", url, meses, buscar, hoje=hoje)
