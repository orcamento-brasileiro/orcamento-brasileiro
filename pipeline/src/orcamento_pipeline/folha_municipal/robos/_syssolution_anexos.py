"""Os sites de Câmara da Syssolution em MG (`cm<cidade>.mg.gov.br/transparencia/<id>`), para o robô `syssolution`.

Visto em 06/12/2026 em Felixlândia e Presidente Juscelino: a página "Gestão de Pessoas" do portal (um aplicativo)
lista anexos que vêm de `api.syssolution.com.br/portal/transparencia/recuperar/<id>` ({processo, arquivo, data,
arq_ext}); a API só responde à própria página, então a lista é lida num Chromium headless (Playwright, grupo
opcional `atende`), da resposta que a página recebe. O PDF de cada anexo fica em
`cdn.syssolution.com.br/<cliente>/Transparencia/arqui_painel_<arquivo com 4 dígitos>?download=1`, sem login (o número
do cliente está nos endereços do CDN da página).

O nome do anexo nem sempre diz o mês ("Folha de Pagamento - Fevereiro"; "Registro de Remuneração e Subsídio"): o mês
vem do cabeçalho do PDF. Dois relatórios, ambos texto e sem CPF:
1. "Folha de Pagamento Sintético (Modelo I)", "Referência: 10/2026" (Felixlândia): Matrícula, Nome, Função,
   Grupo/Nível/Padrão, Conta corrente (não lida), Proventos, Descontos e Líquido;
2. "Detalhamento da Folha de Pagamento de Pessoal", "Mês/Ano Referência: agosto/2026" (Presidente Juscelino): Nome,
   Lotação e Cargo juntos ("... PESS. CIVIL FICHA 001VEREADOR"), admissão e doze colunas de valor: a 7ª é o total dos
   rendimentos (o bruto) e o último, o líquido.
"""

from __future__ import annotations

import io
import re
from datetime import date

from ..comum import UA, SemConsulta, mandato, sem_acento
from ._mensal import Sessao, num

CDN = "https://cdn.syssolution.com.br/{cliente}/Transparencia/arqui_painel_{arquivo:04d}?download=1"
_DA_FOLHA = re.compile(r"FOLHA|REMUNERA|SUBSIDIO")
_NAO = re.compile(r"13|DECIMO|FERIAS|DEMONSTRATIVO|GASTO|RESUMO|ENCARGO|PROVISAO")
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_V = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_SINTETICO = re.compile(rf"^\s*\d+\s+(.+?)\s+\d+/\d+/\d+\s+.*?({_V})\s+({_V})\s+({_V})\s*$")
_DETALHADO = re.compile(rf"^(.+?)\s+\d{{2}}/\d{{2}}/\d{{4}}\s+((?:{_V}\s+){{11}}{_V})\s*$")


def e_link(link: str) -> bool:
    return bool(re.match(r"https?://[^/]+/transparencia/\d{6,}\b", (link or "").strip())) \
        and not re.search(r"/transparencia/\d{6}/", link)


def itens(processos: list[dict], hoje: date | None = None) -> list[tuple[int, str]]:
    """[(arquivo, nome)] dos anexos que parecem a folha mensal, publicados nos últimos 30 meses."""
    hoje = hoje or date.today()
    out = []
    for p in processos or []:
        nome = sem_acento(str(p.get("processo") or ""))
        d = re.match(r"(\d{2})/(\d{2})/(\d{4})", str(p.get("data") or ""))
        if not _DA_FOLHA.search(nome) or _NAO.search(nome) or str(p.get("arq_ext", "pdf")).lower() != "pdf":
            continue
        if d and (hoje.year * 12 + hoje.month) - (int(d.group(3)) * 12 + int(d.group(2))) > 30:
            continue
        if isinstance(p.get("arquivo"), int) or str(p.get("arquivo", "")).isdigit():
            out.append((int(p["arquivo"]), str(p.get("processo"))))
    return out


def mes_do_pdf(texto: str) -> tuple[int, int] | None:
    t = sem_acento(texto or "")
    m = re.search(r"REFERENCIA:\s*(\d{1,2})/(\d{4})", t)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r"REFERENCIA:\s*(" + "|".join(MESES) + r")\s*/\s*(\d{4})", t)
    if m:
        return int(m.group(2)), MESES.index(m.group(1)) + 1
    return None


def _separar(texto: str) -> tuple[str, str]:
    p = texto.split()
    for k in range(1, len(p)):
        if p[k][0].isdigit():   # o número da ficha ("001 VEREADOR") fica com o nome
            continue
        if mandato(" ".join(p[k:])):
            return " ".join(p[:k]), " ".join(p[k:])
    return "", ""


def _sufixo_comum(textos: list[str]) -> str:
    if len(textos) < 2:
        return ""
    s = textos[0]
    for x in textos[1:]:
        while not x.endswith(s):
            s = s[1:]
    return s if len(s.strip()) >= 8 else ""


def ler_pdf(texto: str) -> list[dict]:
    """As linhas de mandato ({nome, cargo, bruto, liquido}) de um dos dois relatórios."""
    linhas = [ln.strip() for ln in (texto or "").splitlines() if ln.strip()]
    t = sem_acento(texto or "")
    out = []
    if "FOLHA DE PAGAMENTO SINTETICO" in t:
        for ln in linhas:
            m = _SINTETICO.match(ln)
            if m:
                nome, cargo = _separar(m.group(1))
                if cargo:
                    out.append({"nome": nome, "cargo": cargo, "bruto": num(m.group(2)), "liquido": num(m.group(4))})
        return out
    if "DETALHAMENTO DA FOLHA DE PAGAMENTO" in t:
        achadas = []
        for ln in linhas:
            m = _DETALHADO.match(ln)
            if not m:
                continue
            # o cargo vem colado ao fim da lotação ("FICHA 001VEREADOR"): separa o número do nome do cargo
            antes = re.sub(r"(\d)([A-Za-zÀ-ú])", r"\1 \2", m.group(1))
            resto, cargo = _separar(antes)
            if cargo:
                achadas.append((resto, cargo, re.findall(_V, m.group(2))))
        lotacao = _sufixo_comum([r for r, _, _ in achadas])
        for resto, cargo, vs in achadas:
            nome = resto[: len(resto) - len(lotacao)] if lotacao else resto
            nome = re.sub(r"\s+\S*\d\S*$", "", nome.strip()).strip()   # o número da ficha, se sobrou
            out.append({"nome": nome, "cargo": cargo, "bruto": num(vs[6]), "liquido": num(vs[-1])})
        return out
    if not t.strip():
        raise SemConsulta("o PDF da folha é imagem (sem texto)")
    raise SemConsulta("o PDF da folha não é um dos relatórios conhecidos (Sintético Modelo I ou Detalhamento)")


def _texto_pdf(corpo: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return "\n".join((pg.extract_text() or "") for pg in pdf.pages)


def lista(link: str, tempo_ms: int = 90_000) -> tuple[str, list[dict]]:
    """(número do cliente no CDN, anexos) da página, lidos num Chromium headless."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:   # o grupo opcional não foi instalado
        raise SemConsulta("o robô syssolution precisa do Playwright: uv run --extra atende ...") from e
    with sync_playwright() as pw:
        nav = pw.chromium.launch(headless=True)
        try:
            p = nav.new_page(user_agent=UA)
            p.set_default_timeout(tempo_ms)
            with p.expect_response(lambda r: "/portal/transparencia/recuperar/" in r.url) as r:
                p.goto(link, wait_until="domcontentloaded")
            if r.value.status != 200:
                raise ConnectionError(f"{r.value.url}: {r.value.status}")
            dados = r.value.json()
            p.wait_for_load_state("networkidle")
            clientes = re.findall(r"cdn\.syssolution\.com\.br/(\d+)/", p.content())
        finally:
            nav.close()
    if not clientes:
        raise SemConsulta(f"{link}: a página não diz o número do cliente no CDN da Syssolution")
    return max(set(clientes), key=clientes.count), dados.get("processos") or []


class Anexos:
    """Os PDFs da folha de uma página "Gestão de Pessoas", por mês (o do cabeçalho)."""

    def __init__(self, link: str, s: Sessao | None = None, lido: tuple[str, list[dict]] | None = None):
        self.link = link
        self.s = s or Sessao(tempo=60)
        cliente, processos = lido or lista(link)
        self.meses: dict[tuple[int, int], list[str]] = {}
        self.textos: dict[str, str] = {}
        its = itens(processos)
        if not its:
            raise SemConsulta(f"a página {link} não tem anexo de folha ou remuneração nos últimos 30 meses")
        for arquivo, _ in its:
            url = CDN.format(cliente=cliente, arquivo=arquivo)
            st, _, corpo = self.s.pedir(url)
            if st != 200 or not corpo.startswith(b"%PDF"):
                continue
            self.textos[url] = _texto_pdf(corpo)
            am = mes_do_pdf(self.textos[url])
            if am:
                self.meses.setdefault(am, []).append(url)

    def folha(self, ano: int, mes: int) -> list[dict] | None:
        urls = self.meses.get((ano, mes))
        if not urls:
            return None
        out = []
        for u in urls:
            out += ler_pdf(self.textos[u])
        return out
