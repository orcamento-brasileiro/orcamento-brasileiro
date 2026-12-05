"""Robô dos sites de Câmara da Sino Informática (sinoinformatica.com.br): "Contas Públicas" em duas versões.

1. `ContaPublica` (Câmara de São José do Rio Preto/SP, versão 1.0.0.x): `/ContaPublica/Listar/<tipo>` lista os anos e
   `/ContaPublica/Visualizar?idtipo=<tipo>&ano=AAAA` lista os arquivos do ano, um PDF por mês e grupo ("Outubro 2026
   - Servidores Efetivos, Vereadores e Comissionados", "... - Estagiários"). O PDF tem, para cada pessoa, uma linha
   com matrícula (mascarada), nome, cargo, admissão e lotação, e logo abaixo os valores: remuneração bruta, férias,
   verbas eventuais e indenizatórias, total bruto, redutor do teto, IR, INSS/RPP e total líquido. Sem CPF.
   Os vereadores têm a lotação "VEREADORES"; o presidente vem com o cargo "PRESIDENTE DA CAMARA MUNICIPAL". Quem
   está nessa lotação com outro cargo da Mesa entra como "VEREADOR (<cargo>)".
2. `ContasPublicas` (Câmara de Franca/SP): `/ContasPublicas/File?tipoId=<tipo>&ano=AAAA` mostra itens com textos e
   anexos. O item "Salário dos Servidores" só aponta para o portal novo da Eddydata (eddydata.franca.sp.gov.br), cuja
   API só responde a pedidos assinados pelo navegador (cabeçalho `codigo`, um hash calculado pelo script da página).
   O robô não reproduz essa assinatura: o órgão fica sem consulta, com o endereço do destino no motivo.
"""

from __future__ import annotations

import html
import io
import re
import urllib.parse

from ..comum import SemConsulta, mandato, sem_acento
from ._mensal import Sessao, percorrer

EMPRESAS = ("outra:sinoinformatica.com.br",)
EMPRESA = "sino"
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_PESSOA = re.compile(r"^\S+\s+(?P<resto>.+?)\s+\d{2}/\d{2}/\d{2,4}\s+(?P<lotacao>.+?)\s*(?:-\s*)?$")
_CARGO = re.compile(r"^(?P<nome>.+?)\s+(?P<cargo>(?:VICE[- ]?)?PRESIDENTE DA CAMARA MUNICIPAL|"
                    r"(?:\d+\s*[ºO°]?\s*)?(?:VICE[- ]?)?PRESIDENTE|(?:\d+\s*[ºO°]?\s*)?SECRETARI[OA]|VEREADORA?)$")
_VALOR = re.compile(r"-?\d{1,3}(?:\.\d{3})*,\d{2}")


def ler_pdf_texto(texto: str) -> list[dict]:
    """As pessoas da lotação VEREADORES no texto do PDF: nome, cargo, total bruto e total líquido."""
    out, atual = [], None
    for linha in texto.splitlines():
        linha = linha.strip()
        valores = _VALOR.findall(linha)
        if atual is not None and len(valores) >= 8 and _VALOR.sub("", linha).strip() == "":
            atual["bruto"], atual["liquido"] = valores[3], valores[7]
            out.append(atual)
            atual = None
            continue
        m = _PESSOA.match(linha)
        if not m or not sem_acento(m.group("lotacao")).startswith("VEREADORES"):
            if m:
                atual = None
            continue
        c = _CARGO.match(m.group("resto"))
        if not c:
            atual = None
            continue
        cargo = c.group("cargo")
        if mandato(cargo) != "vereador":
            cargo = f"VEREADOR ({cargo})"
        atual = {"nome": c.group("nome"), "cargo": cargo}
    return out


def ler_pdf(corpo: bytes) -> list[dict]:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return ler_pdf_texto("\n".join(p.extract_text() or "" for p in pdf.pages))


def arquivos_do_ano(pagina: str, base: str) -> list[tuple[str, str]]:
    """[(título, endereço do PDF)] da página do ano."""
    out = []
    for href, texto in re.findall(r'<a[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', pagina, re.S | re.I):
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texto))).strip()
        if t:
            out.append((t, urllib.parse.urljoin(base, html.unescape(href))))
    return out


def pdf_do_mes(arquivos: list[tuple[str, str]], ano: int, mes: int) -> str | None:
    """O PDF dos vereadores do mês: título "<Mês> <ano> - ... Vereadores ..." (13º, férias e estagiários fora)."""
    for titulo, url in arquivos:
        t = sem_acento(titulo)
        if re.match(rf"^{MESES[mes - 1]}\s*(?:DE\s*)?/?\s*{ano}\b", t) and "VEREADOR" in t \
                and not re.search(r"13|DECIMO|FERIAS|COMPLEMENTAR", t):
            return url
    return None


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o Contas Públicas da Sino é de site de Câmara")
    link = (orgao.get("link") or "").strip()
    u = urllib.parse.urlsplit(link)
    raiz = f"{u.scheme or 'https'}://{u.netloc}"
    s = s or Sessao()
    m = re.search(r"/ContaPublica/(?:Listar/|Visualizar\?idtipo=)(\d+)", link, re.I)
    if not m:
        if "/ContasPublicas" in link:
            pagina = s.texto(link)
            destino = re.search(r'href="(https?://[^"]*eddydata[^"]*folha[^"]*)"', pagina)
            if destino:
                raise SemConsulta(
                    "a página da Câmara só aponta a folha no portal novo da Eddydata "
                    f"({html.unescape(destino.group(1))}), cuja API exige um código de assinatura calculado no "
                    "navegador")
            raise SemConsulta("a página de Contas Públicas não tem a folha mensal com valores por pessoa")
        raise SemConsulta(f"link fora do Contas Públicas da Sino: {link}")
    tipo = m.group(1)
    anos: dict[int, list[tuple[str, str]]] = {}

    def buscar(ano: int, mes: int) -> list[dict]:
        if ano not in anos:
            url = f"{raiz}/ContaPublica/Visualizar?idtipo={tipo}&ano={ano}"
            anos[ano] = arquivos_do_ano(s.texto(url), url)
        pdf = pdf_do_mes(anos[ano], ano, mes)
        if not pdf:
            return []
        st, _, corpo = s.pedir(pdf)
        if st >= 400:
            raise ConnectionError(f"{pdf}: {st}")
        return ler_pdf(corpo)

    linhas, resumo = percorrer(orgao, EMPRESA, f"{raiz}/ContaPublica/Listar/{tipo}", meses, buscar)
    return linhas, {**resumo, "consulta": f"PDF mensal da Sino: {resumo['consulta']}"}
