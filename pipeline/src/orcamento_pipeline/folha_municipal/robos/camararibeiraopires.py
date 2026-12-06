"""Robô do site da Câmara de Ribeirão Pires (SP): www.camararp.sp.gov.br, Transparência > Cargos e Salários.

O site (feito pela Softcam) não tem consulta de folha: a Câmara publica um item por mês, "Cargos e Salários - Novembro
2026", com o "Relatório de transparência - por servidor" do sistema de folha (CECAM) anexado. Sem captcha nem login:
1. A lista `.../Cargos-e-Salarios/<página>/0` traz os itens, do mais novo ao mais velho (links `.../1/0/<id>`). Ficam
   fora os itens "Publicação Cargos e Salários" e "Diário Oficial - ..." (a tabela da lei, não a folha do mês).
2. A página de cada item tem os anexos em `www.cloudsoftcam.com.br/SP/RIBEIRAOPIRES/upload/...`: sempre um PDF; de
   abril/2026 em diante também uma planilha (XLS até junho, XLSX depois). O robô lê o PDF, que existe em todos os meses.
3. O PDF diz o mês ("REF.: 11/2026") e traz uma linha por pessoa: matrícula, nome (cortado em 25 letras), cargo,
   admissão, vencimentos, eventuais, benefícios, INSS e IR, total líquido. Não há CPF de servidor; o cabeçalho mostra o
   CPF mascarado de quem gerou o relatório, que o robô não lê.

Ficam os vereadores ("VEREADORES") e o presidente da Câmara ("PRESIDENTE"), este só quando o nome é de um vereador eleito
em 2024 (lista do TSE). O nome cortado é completado pelo nome do TSE quando um único eleito começa com ele.

Os valores: bruto = vencimentos + benefícios; líquido = total líquido. "Eventuais" (em nov/2026, metade do subsídio: o
adiantamento do 13º) não é folha mensal: fica fora do bruto, é tirado do líquido, e o valor vai na `situacao`.
"""

from __future__ import annotations

import html
import io
import re
from datetime import date

from ..comum import Linha, SemConsulta, eleitos_2024, so_letras
from ._mensal import Sessao, num

EMPRESAS = ("camararibeiraopires",)
BASE = "https://www.camararp.sp.gov.br/imprensa/transparencia/Cargos-e-Salarios"
PAGINAS = 4   # páginas da lista (25 itens cada) olhadas no máximo
CORTE = 25    # o PDF corta o nome nesta largura

_ITEM = re.compile(r'<a[^>]*href="([^"]*/Cargos-e-Salarios/\d+/0/(\d+))"[^>]*>(.*?)</a>', re.S | re.I)
_TITULO = re.compile(r"^Cargos e Sal[aá]rios\s*-\s*[A-Za-zçÇ]+(?:\s+de)?\s+\d{4}", re.I)
_PDF = re.compile(r'href="(https?://[^"]*cloudsoftcam[^"]*\.pdf)"', re.I)
_REF = re.compile(r"REF\.?:\s*(\d{2})/(\d{4})")
_V = r"(-?[\d.]+,\d{2})"
_LINHA = re.compile(r"^\s*(\d+)\s+(.+?)\s+(VEREADOR(?:A|ES|AS)?|PRESIDENTE)\s+\d{2}/\d{2}/\d{4}\s+"
                    + r"\s+".join([_V] * 5) + r"\s*$")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def itens(pagina: str) -> list[tuple[str, str]]:
    """[(link, título)] dos itens mensais "Cargos e Salários - <mês> <ano>" da lista, na ordem da página."""
    out, vistos = [], set()
    for href, ident, rotulo in _ITEM.findall(pagina):
        t = _texto(rotulo)
        if ident in vistos or not _TITULO.match(t):
            continue
        vistos.add(ident)
        out.append((html.unescape(href), t))
    return out


def ler_pdf_texto(texto: str) -> tuple[str | None, list[dict]]:
    """(competência AAAA-MM, linhas de vereador e presidente) do texto do relatório."""
    m = _REF.search(texto)
    comp = f"{m.group(2)}-{m.group(1)}" if m else None
    out = []
    for ln in texto.splitlines():
        r = _LINHA.match(ln)
        if not r:
            continue
        venc, event, benef, desc, liq = (num(x) for x in r.groups()[3:])
        out.append({"nome": r.group(2).strip(), "cargo": r.group(3), "vencimentos": venc, "eventuais": event,
                    "beneficios": benef, "descontos": desc, "liquido": liq})
    return comp, out


def ler_pdf(corpo: bytes) -> tuple[str | None, list[dict]]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return ler_pdf_texto("\n".join(p.extract_text() or "" for p in pdf.pages))


def completar(nome: str, vereadores: list[str]) -> tuple[str, bool]:
    """(nome, é eleito): o nome do TSE quando o do PDF é igual a ele ou é o começo cortado de um único eleito."""
    n = so_letras(nome)
    iguais = [v for v in vereadores if so_letras(v) == n]
    if iguais:
        return iguais[0], True
    if len(nome) >= CORTE - 1:
        comeco = [v for v in vereadores if so_letras(v).startswith(n)]
        if len(comeco) == 1:
            return comeco[0], True
    return nome, False


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o site da Câmara de Ribeirão Pires só tem a folha da Câmara")
    s = s or Sessao(tempo=60)
    base = BASE
    link = (orgao.get("link") or "").strip()
    if "Cargos-e-Salarios" in link:
        base = link.split("Cargos-e-Salarios")[0] + "Cargos-e-Salarios"
    vereadores = [n for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if c == "VEREADOR"]
    hoje = date.today().isoformat()
    out, publicados = [], []
    for p in range(1, PAGINAS + 1):
        lista = itens(s.texto(f"{base}/{p}/0"))
        if not lista:
            break
        for url, titulo in lista:
            if len(publicados) >= meses:
                break
            pdfs = _PDF.findall(s.texto(url))
            if not pdfs:
                continue
            st, _, corpo = s.pedir(pdfs[0])
            if st >= 400:
                raise ConnectionError(f"{pdfs[0]}: {st}")
            comp, linhas = ler_pdf(corpo)
            if not comp or comp in publicados:
                continue
            achou = False
            for x in linhas:
                nome, eleito = completar(x["nome"], vereadores)
                if x["cargo"] == "PRESIDENTE" and not eleito:
                    continue
                event = x["eventuais"] or 0.0
                bruto = (x["vencimentos"] or 0.0) + (x["beneficios"] or 0.0)
                liq = x["liquido"] - event if x["liquido"] is not None else None
                situacao = f"eventuais fora do bruto: {event:.2f}".replace(".", ",") if event else ""
                cargo = "PRESIDENTE (vereador)" if x["cargo"] == "PRESIDENTE" else x["cargo"]
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao="camara", empresa="camararibeiraopires", mandato="vereador",
                    nome=nome, cargo=cargo, competencia=comp, bruto=round(bruto, 2),
                    liquido=round(liq, 2) if liq is not None else None, situacao=situacao, fonte=pdfs[0],
                    coletado_em=hoje))
                achou = True
            if achou:
                publicados.append(comp)
        if len(publicados) >= meses:
            break
    if not publicados:
        raise SemConsulta("nenhum relatório mensal de Cargos e Salários com vereadores")
    publicados.sort(reverse=True)
    return out, {"consulta": base, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
