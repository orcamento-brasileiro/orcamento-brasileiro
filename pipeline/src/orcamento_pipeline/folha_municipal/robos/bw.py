"""Robô dos portais da transparência da BW Informática (SP): `http://<IP>:6565/G1...` (prefeitura) e `:6767` (Câmara).

Visto em 06/12/2026 em General Salgado, Aspásia, Mesópolis, Neves Paulista, Guarani d'Oeste, Paranapuã, Turmalina e
outros, sem captcha nem login. O menu "Gestão Pessoal" (`/G1?IDMENU=7`) tem várias listas (`/G1/GA?idMenu=7&
idSubMenu=N&tipo=T`, ou `/G1/RevelaTipoGestao?...`, que mostra a mesma lista): a da folha mensal é quase sempre a de
`tipo=GDP` ("Gestão de Pessoal"), mas há clientes que a põem em outra (Guarani d'Oeste: `tipo=237`; Ipiguá:
`tipo=330`; Paranapuã: `tipo=328` "Remuneração de Servidores"). O robô abre todas e fica com a que tem mais meses de
folha publicados; mas quando há uma lista separada por vínculo, com itens "ELETIVOS" (Palestina: `tipo=301`, ao lado
de EFETIVOS, TEMPORÁRIOS, COMISSIONADOS...), é essa que vale. Cada linha da lista é Exercício, Mês, Descrição e o link de um PDF (`\\Content\\Arquivos\\...pdf`).

O PDF é o relatório "BW Folha Pagamento", com texto (não é imagem) e sem CPF. O cabeçalho diz o tipo
("Portal da Transparência - Folha Mensal" ou "- 13º Salário": só a Folha Mensal entra) e há dois leiautes:
1. `Funcionário Cargo/Emprego/Função Salário Bruto [Indenizações|Vantagens|1/3 Férias|Redutor Salárial|Descontos...]
   Salário Líquido [Referência Salarial]`, com linhas "497 - ALEX ROCHA PIMENTEL PREFEITO 16.577,80 0,00 0,00 4.366,51
   12.211,29 16.577,80". As colunas de valor mudam de cliente para cliente: o robô as lê no título. "Salário Bruto" é o
   salário; o bruto do mês é ele mais Indenizações, Vantagens e 1/3 de férias (o líquido fecha com essa soma menos os
   descontos e o redutor). O nome e o cargo vêm juntos no texto: o cargo é o fim da linha que `comum.mandato` reconhece.
2. `Funcionário Orgão Cargo Situação Total Bruto Total Mês Total Líquido`, com o órgão ("100 - PREFEITURA MUNICIPAL
   DE PARANAPUÃ") colado ao cargo, e às vezes por cima dele (em São João de Iracema as letras dos dois se misturam).
   O órgão é o começo comum dessas colunas em todo o PDF; quando o cargo não sai limpo, vale o nome idêntico ao de um
   eleito de 2024 (TSE).
Dois clientes usam outro relatório na mesma lista:
3. Câmara de Ipiguá: "Folha de Pagamento" por funcionário (holerite), com blocos "FUNCIONÁRIO: 72025 - NOME",
   "LÍQUIDO A RECEBER: 1.449,35 VENCIMENTOS: 2.543,98 DESCONTOS: 1.094,63" e "FUNÇÃO: 1 - VEREADOR". O bloco também
   traz a data de nascimento: o robô não a lê. O bruto é o VENCIMENTOS; o líquido, o LÍQUIDO A RECEBER.
4. Câmara de General Salgado: "Relação de Pagamento da Folha Ordinária" (cabeçalho "Gera XML"), uma linha por pessoa
   com CPF, nome, o código da função (sem o nome do cargo), aposentado S/N, Vencimento, Desconto e Líquido. O robô não
   lê o CPF; como não há cargo, valem só os nomes idênticos aos dos eleitos de 2024 (TSE).
Mês cujo PDF é imagem (sem texto: Paranapuã de janeiro a março de 2026, Câmara de Turmalina de setembro a dezembro de
2025) conta como publicado, sem linha de mandato, com essa nota; o robô não lê imagem.
Planalto (SP) põe o mesmo relatório no site da prefeitura, na página de contas públicas
(`/portal/contas_publicas/1/98/...`), com um link "CARGOS E REMUNERAÇÕES - OUTUBRO DE 2026" por mês que leva ao PDF
por um `<meta http-equiv="refresh">` (o portal BW dela, `:6565`, não respondia em 06/12/2026). Quando o link do órgão
não é de um portal `/G1`, o robô lê essa página. Em Nova Luzitânia (o portal BW tem as listas vazias) o link diz só
"30/11/2026 Remuneração Individualizada (Arquivo I)": o mês vem do cabeçalho do PDF ("Ano: 2026 / Mês: 11").
Em União Paulista (site da Instar) o link diz só "Julho (Arquivo I)": o mês e o ano vêm do título do bloco
("JULHO de 2026 Remuneração Individualizada").
Os outros relatórios do sistema de folha da BW ("Relação de Líquido do Mês" de Três Fronteiras, a "Folha Mensal"
com "Total Bruto", o holerite) são lidos pelo `bwsistemas.ler`, que veio do lote G2; os órgãos dele passaram a este
robô em 06/12/2026, para a BW ter um robô só.
Na Câmara, o cargo "PRESIDENTE" sozinho é o vereador presidente (Paranapuã), e "AGENTE POLITICO" é o vereador
(Dolcinópolis).
"""

from __future__ import annotations

import html
import io
import re
from datetime import date
from urllib.parse import urljoin, urlsplit

from ..comum import SemConsulta, eleitos_2024, mandato, sem_acento, so_letras
from ._mensal import Sessao, num, percorrer
from . import bwsistemas

EMPRESAS = ("bw",)
MENU = "/G1?IDMENU=7"
_LISTA = re.compile(r"/G1/(?:GA|RevelaTipoGestao)\?[^\"'\s<>]*idMenu=7[^\"'\s<>]*", re.I)
_NAO_FOLHA = re.compile(r"CARGO|EFETIV|ELETIV|ESTAG|TERCEIR|VINCUL|13|DECIMO|FERIAS|ADIANT|APOSENT|PENSION|CONCURS|"
                        r"EDITA|DIARIA|PLANO|LEI|ESTRUTURA|ORGANOGRAMA|QUADRO|CONTRAT|RGF|RREO|LRF|GESTAO FISCAL|HORAS? EXTRA|FICHA|"
                        r"PLANTA|SOBREAVISO")
_VALOR = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_LINHA_1 = re.compile(rf"^\s*(\d+)\s*-\s*(.+?)\s+((?:{_VALOR}\s*)+)$")
_LINHA_2 = re.compile(rf"^\s*(\d+)\s*-\s*(.+?)\s*(\d+)\s*-\s*(.+?)\s+(?:(\S+)\s+)?R\$\s*({_VALOR})\s+R\$\s*({_VALOR})"
                      rf"\s+R\$\s*({_VALOR})\s*$")
# os títulos das colunas de valor do leiaute 1, na ordem do relatório
_COLUNAS = [("SALARIO BRUTO", "bruto"), ("SALARIO LIQUIDO", "liquido"), ("REFERENCIA SALARIAL", "ref"),
            ("DESCONTOS OBRIGATORIOS", "desc"), ("DESCONTOS FACULTATIVOS", "desc"), ("DESCONTOS", "desc"),
            ("REDUTOR SALARIAL", "desc"), ("INDENIZACOES", "mais"), ("VANTAGENS", "mais"), ("1/3 FERIAS", "mais")]
_TITULO = re.compile("|".join(re.escape(t) for t, _ in _COLUNAS))
_ELETIVOS = re.compile(r"^ELETIVOS?$")
_NAO_FOLHA_SITE = re.compile(r"13|DECIMO|FERIAS|ADIANT|HORAS? EXTRA")
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
_MES_ANO = re.compile(r"\b(" + "|".join(MESES) + r")\b\s*(?:DE\s*|/\s*)?(\d{4})")
QUERO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# Na folha da Câmara, cargos que são o vereador com outro nome (Paranapuã, Dolcinópolis)
NA_CAMARA = {"PRESIDENTE": "PRESIDENTE DA CAMARA", "AGENTE POLITICO": "VEREADOR",
             "PRES. DA CAMARA": "PRESIDENTE DA CAMARA"}
_HOLERITE = re.compile(rf"FUNCION[AÁ]RIO:\s*\d+\s*-\s*(?P<nome>.+?)\s+Data Nascimento.*?"
                       rf"L[IÍ]QUIDO A RECEBER:\s*(?P<liq>{_VALOR}).*?VENCIMENTOS:\s*(?P<venc>{_VALOR}).*?"
                       rf"FUN[CÇ][AÃ]O:\s*\d+\s*-\s*(?P<cargo>.+?)\s+FAIXA SALARIAL", re.S)
_ORDINARIA = re.compile(rf"^\s*\S+\s+(.+?)\s+\d+\s+[SN]\s+({_VALOR})\s+({_VALOR})\s+({_VALOR})\s+[\d.,]+\s*$")
MES_SEM_MANDATO = {"nome": "-", "cargo": "(folha publicada sem cargo de mandato)", "bruto": None, "liquido": None}
MES_IMAGEM = {"nome": "-", "cargo": "(PDF da folha do mês é imagem, sem texto: não lido)", "bruto": None,
              "liquido": None}


class PdfImagem(SemConsulta):
    """O PDF não tem texto (é a folha escaneada)."""


def base(link: str) -> str:
    u = urlsplit((link or "").strip())
    if not u.netloc:
        raise SemConsulta(f"link sem endereço: {link}")
    return f"{u.scheme or 'http'}://{u.netloc}"


def listas_do_menu(pagina: str, raiz: str) -> list[str]:
    """Os endereços das listas do menu "Gestão Pessoal", sem repetir (o RevelaTipoGestao vira GA)."""
    out = []
    for m in _LISTA.findall(html.unescape(pagina or "").replace("\\u0026", "&")):
        u = urljoin(raiz + "/", m.lstrip("/")).replace("/RevelaTipoGestao?", "/GA?")
        u = re.sub(r"&nomeTipoGestao=[^&]*", "", u)
        if u not in out:
            out.append(u)
    return out


def itens(pagina: str, url: str) -> list[tuple[int, int, str, str]]:
    """[(ano, mês, descrição, link do PDF)] das linhas da lista."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina or "", re.S | re.I):
        cel = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
               for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        pdf = re.search(r"href=[\"']([^\"']+\.pdf)[\"']", tr, re.I)
        if len(cel) >= 3 and cel[0].isdigit() and cel[1].isdigit() and pdf:
            link = urljoin(url, html.unescape(pdf.group(1)).replace("\\", "/"))
            out.append((int(cel[0]), int(cel[1]), cel[2], link))
    return out


def itens_do_site(pagina: str, url: str) -> list[tuple[int, int, str, str]]:
    """[(ano, mês, descrição, link)] dos links de remuneração ou folha com "MÊS DE ANO" no texto (site de Planalto).

    No site da Instar de União Paulista o link diz só "Julho (Arquivo I)": o mês e o ano estão no título do bloco, no
    texto logo antes do link ("JULHO de 2026 Remuneração Individualizada Julho DOWNLOADS Arquivos"), e valem esses.
    """
    out = []
    fim = 0
    for a in re.finditer(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", pagina or "", re.S | re.I):
        href, tx = a.group(1), a.group(2)
        antes = sem_acento(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", (pagina or "")[fim:a.start()]))))
        fim = a.end()
        tx = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tx))).strip()
        t = sem_acento(tx)
        if not re.search(r"REMUNERA|FOLHA", t):
            titulo = _MES_ANO.findall(antes)
            if not (titulo and re.search(r"\bARQUIVO\b", t) and re.search(r"REMUNERA|FOLHA", antes)):
                continue
            ano, mes = int(titulo[-1][1]), MESES.index(titulo[-1][0]) + 1
            out.append((ano, mes, f"{titulo[-1][0]} DE {ano} {tx}", urljoin(url, html.unescape(href))))
            continue
        link = urljoin(url, html.unescape(href))
        m = _MES_ANO.search(t)
        d = re.search(r"\b\d{2}/(\d{2})/(\d{4})\b", t)
        if m:
            out.append((int(m.group(2)), MESES.index(m.group(1)) + 1, tx, link))
        elif d:   # só a data da publicação: o mês (0) sai do cabeçalho do PDF
            out.append((int(d.group(2)), 0, tx, link))
    return out


def mes_do_pdf(texto: str) -> tuple[int, int] | None:
    m = re.search(r"Ano:\s*(\d{4})\s*/\s*M[eê]s:\s*(\d{1,2})\b", texto or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def da_folha(itens_: list[tuple[int, int, str, str]], hoje: date | None = None,
             fora: re.Pattern = _NAO_FOLHA) -> list[tuple[int, int, str, str]]:
    """Os itens que parecem a folha mensal (sem 13º, férias, cargos e salários...), dos últimos 30 meses."""
    hoje = hoje or date.today()
    limite = (hoje.year * 12 + hoje.month) - 30
    return [i for i in itens_ if 1 <= i[1] <= 12 and i[0] * 12 + i[1] >= limite
            and not fora.search(sem_acento(i[2]))]


def tipo_do_pdf(texto: str) -> str:
    m = re.search(r"Portal da Transpar[eê]ncia\s*-\s*([^\n]+)", texto or "")
    return sem_acento(m.group(1)).strip() if m else ""


def colunas(titulo: str) -> list[str]:
    """Os papéis (bruto, mais, desc, liquido, ref) das colunas de valor do título do leiaute 1."""
    t = sem_acento(titulo).split("FUNCAO", 1)[-1]
    papel = dict(_COLUNAS)
    return [papel[m] for m in _TITULO.findall(t)]


def valores(vs: list[float], papeis: list[str]) -> tuple[float | None, float | None]:
    if len(vs) == len(papeis) and "bruto" in papeis:
        bruto = round(sum(v for v, p in zip(vs, papeis) if p in ("bruto", "mais")), 2)
        liq = next((v for v, p in zip(vs, papeis) if p == "liquido"), None)
        return bruto, liq
    return (vs[0] if vs else None), None


def separar(texto: str, orgao: str) -> tuple[str, str]:
    """("nome", "cargo de mandato") de "ALEX ROCHA PIMENTEL PREFEITO"; ("", "") se o fim não é cargo de mandato."""
    p = texto.split()
    for k in range(1, len(p)):
        cargo = " ".join(p[k:])
        if mandato(cargo):
            return " ".join(p[:k]), cargo
        if orgao == "camara" and sem_acento(cargo) in NA_CAMARA:
            return " ".join(p[:k]), f"{NA_CAMARA[sem_acento(cargo)]} (no relatório: {cargo})"
    return "", ""


def _prefixo_comum(textos: list[str]) -> str:
    if len(textos) < 2:
        return ""
    p = textos[0]
    for x in textos[1:]:
        while not x.startswith(p):
            p = p[:-1]
    return p if len(p) >= 10 else ""


def ler_pdf(texto: str, orgao: dict) -> list[dict] | None:
    """As linhas de mandato do relatório ({nome, cargo, bruto, liquido}); None se não é a folha mensal."""
    if not (texto or "").strip():
        raise PdfImagem("o PDF da folha é imagem (sem texto)")
    tipo = tipo_do_pdf(texto)
    if not tipo and "BW Folha Pagamento" in texto and _HOLERITE.search(texto):
        return _holerite(texto, orgao)
    if not tipo and "Folha Ordin" in texto:
        return _ordinaria(texto, orgao)
    if not tipo:
        regs = bwsistemas.ler(texto, orgao["orgao"])   # "Relação de Líquido do Mês" e outros (Três Fronteiras)
        if regs:
            return regs
        raise SemConsulta("o PDF da folha não é o relatório BW Folha Pagamento (outro formato)")
    if "FOLHA MENSAL" not in tipo:
        return None
    linhas = [ln.strip() for ln in (texto or "").splitlines() if ln.strip()]
    o = orgao["orgao"]
    titulo = next((ln for ln in linhas if "Funcion" in ln and ("Cargo" in ln or "Função" in ln)), "")
    out, contadas = [], 0
    if "Orgão" in titulo or "Órgão" in titulo or "Orgao" in titulo:   # leiaute 2
        achadas = [m for m in map(_LINHA_2.match, linhas) if m]
        contadas = len(achadas)
        resto = _prefixo_comum([m.group(4) for m in achadas])
        eleitos = {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"])
                   if mandato(c) in QUERO[o]}
        for m in achadas:
            nome, cargo = m.group(2).strip(), m.group(4)[len(resto):].strip()
            if not mandato(cargo) and so_letras(nome) in eleitos:
                cargo = f"{eleitos[so_letras(nome)]} (pelo nome, TSE 2024)"
            if o == "camara" and sem_acento(cargo) in NA_CAMARA:
                cargo = f"{NA_CAMARA[sem_acento(cargo)]} (no relatório: {cargo})"
            if mandato(cargo):
                out.append({"nome": nome, "cargo": cargo, "bruto": num(m.group(6)), "liquido": num(m.group(8)),
                            "situacao": (m.group(5) or "").strip()})
    else:   # leiaute 1
        papeis = colunas(titulo)
        for ln in linhas:
            m = _LINHA_1.match(ln)
            if not m:
                continue
            contadas += 1
            nome, cargo = separar(m.group(2), o)
            if not cargo:
                continue
            bruto, liq = valores([num(v) for v in re.findall(_VALOR, m.group(3))], papeis)
            out.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liq, "situacao": ""})
    if not contadas:
        raise SemConsulta("o PDF da folha não tem as linhas no leiaute conhecido do BW Folha Pagamento")
    return out


def _cargo_na_camara(cargo: str, orgao: str) -> str:
    c = sem_acento(cargo).strip()
    if orgao == "camara" and c in NA_CAMARA:
        return f"{NA_CAMARA[c]} (no relatório: {cargo})"
    return cargo


def _holerite(texto: str, orgao: dict) -> list[dict]:
    """Leiaute 3 (Câmara de Ipiguá): um bloco por funcionário."""
    blocos = re.split(r"(?=FUNCION[AÁ]RIO:)", texto)
    out = []
    for b in blocos:
        m = _HOLERITE.search(b)
        if not m:
            continue
        cargo = _cargo_na_camara(re.sub(r"\s+", " ", m.group("cargo")), orgao["orgao"])
        if mandato(cargo):
            out.append({"nome": m.group("nome").strip(), "cargo": cargo, "bruto": num(m.group("venc")),
                        "liquido": num(m.group("liq")), "situacao": ""})
    if not any(_HOLERITE.search(b) for b in blocos):
        raise SemConsulta("o PDF da folha não tem os blocos do holerite BW (FUNCIONÁRIO, VENCIMENTOS, FUNÇÃO)")
    return out


def _ordinaria(texto: str, orgao: dict) -> list[dict]:
    """Leiaute 4 (Câmara de General Salgado): sem cargo; valem os nomes idênticos aos dos eleitos de 2024."""
    o = orgao["orgao"]
    eleitos = {so_letras(n): c for c, n in eleitos_2024(orgao["uf"], orgao["municipio"]) if mandato(c) in QUERO[o]}
    out, contadas = [], 0
    for ln in (texto or "").splitlines():
        m = _ORDINARIA.match(ln)
        if not m:
            continue
        contadas += 1
        nome = m.group(1).strip()
        if so_letras(nome) in eleitos:
            out.append({"nome": nome, "cargo": f"{eleitos[so_letras(nome)]} (pelo nome, TSE 2024; o relatório só "
                                              f"traz o código da função)",
                        "bruto": num(m.group(2)), "liquido": num(m.group(4)), "situacao": ""})
    if not contadas:
        raise SemConsulta("o PDF da folha ordinária não tem as linhas no leiaute conhecido")
    return out


def _texto_pdf(corpo: bytes) -> str:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(corpo)) as pdf:
        return "\n".join((pg.extract_text() or "") for pg in pdf.pages)


class Portal:
    def __init__(self, link: str, s: Sessao | None = None):
        self.base = base(link)
        self.link = link
        self.s = s or Sessao(tempo=60)
        self.lista = ""
        self.meses: dict[tuple[int, int], list[str]] = {}
        self._textos: dict[str, str] = {}

    def abrir(self) -> None:
        """Acha a lista da folha mensal: a do menu com mais meses de folha nos últimos 30 meses."""
        if "/G1" not in urlsplit(self.link).path:   # o relatório no site do órgão (Planalto)
            its = []
            for a, m, d, link in itens_do_site(self.s.texto(self.link), self.link):
                if not m and a >= date.today().year - 2 and not _NAO_FOLHA_SITE.search(sem_acento(d)):
                    try:
                        a, m = mes_do_pdf(self._texto(link)) or (a, 0)
                    except ConnectionError:
                        continue
                its.append((a, m, d, link))
            its = da_folha(its, fora=_NAO_FOLHA_SITE)
            if not its:
                raise SemConsulta(f"a página {self.link} não tem link de remuneração por mês nos últimos 30 meses")
            self.lista = self.link
            for a, m, _, link in its:
                self.meses.setdefault((a, m), []).append(link)
            return
        candidatas = []
        for u in (self.base + MENU, self.link):
            try:
                candidatas += [x for x in listas_do_menu(self.s.texto(u), self.base) if x not in candidatas]
            except ConnectionError:
                continue
        melhor: tuple[int, str, list] = (0, "", [])
        for u in candidatas:
            try:
                todos = itens(self.s.texto(u), u)
            except ConnectionError:
                continue
            eletivos = [i for i in da_folha(todos, fora=_NAO_FOLHA_SITE) if _ELETIVOS.match(sem_acento(i[2]).strip())]
            its = eletivos or da_folha(todos)
            n = len({(a, m) for a, m, _, _ in its}) + (1000 if eletivos else 0)   # a lista dos eletivos vem antes
            if n > melhor[0]:
                melhor = (n, u, its)
        if not melhor[0]:
            raise SemConsulta(f"o menu Gestão Pessoal do portal BW ({self.base}{MENU}) não tem lista de folha "
                              f"mensal com PDF nos últimos 30 meses")
        self.lista = melhor[1]
        for a, m, _, link in melhor[2]:
            self.meses.setdefault((a, m), []).append(link)

    def _texto(self, link: str) -> str:
        if link not in self._textos:
            self._textos[link] = self.pdf(link)
        return self._textos[link]

    def pdf(self, link: str) -> str:
        st, _, corpo = self.s.pedir(link)
        ref = re.search(rb"http-equiv=[\"']refresh[\"'][^>]*url=([^\"'>]+)", corpo[:2000], re.I)
        if st == 200 and not corpo.startswith(b"%PDF") and ref:   # o download do site leva ao PDF pelo refresh
            st, _, corpo = self.s.pedir(urljoin(link, html.unescape(ref.group(1).decode().strip())))
        if st != 200 or not corpo.startswith(b"%PDF"):
            raise ConnectionError(f"{link}: {st}, não é PDF")
        return _texto_pdf(corpo)

    def folha(self, ano: int, mes: int, orgao: dict) -> list[dict]:
        out, achou, erro, imagem = [], False, None, False
        for link in self.meses.get((ano, mes), []):
            try:
                regs = ler_pdf(self._texto(link), orgao)
            except PdfImagem:
                imagem = True
                continue
            except SemConsulta as e:   # outro relatório na mesma lista (Turmalina: "Horas Extras" por evento)
                erro = erro or e
                continue
            if regs is None:   # 13º, férias...
                continue
            achou = True
            out += regs
        if not achou:
            if imagem:
                return [MES_IMAGEM]
            if erro:
                raise erro
            return []
        unicos = {(r["nome"], r["cargo"], r["bruto"], r["liquido"]): r for r in out}   # o mesmo PDF duas vezes
        return list(unicos.values()) or [MES_SEM_MANDATO]


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list, dict]:
    p = p or Portal(orgao["link"])
    p.abrir()
    empresa = orgao.get("empresa") or EMPRESAS[0]
    linhas, resumo = percorrer(orgao, empresa, p.lista, meses, lambda a, m: p.folha(a, m, orgao))
    return linhas, resumo
