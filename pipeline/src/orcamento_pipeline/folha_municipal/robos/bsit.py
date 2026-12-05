"""Robô do "Gestão Pública" da BSIT (bsit-br.com.br e sigep.com.br): prefeituras e Câmaras de Goiás.

Os dois domínios servem o mesmo sistema (mesmo servidor, mesma tela `/portal/employee-transparency.jsf`, JSF com
RichFaces/A4J). Cada portal atende várias instituições do município (prefeitura, Câmara, fundos), escolhidas num
select; o robô consulta só a do órgão da linha do orgaos.csv.

Como a página faz, sem captcha nem login (o menu tem um "Portal do Servidor" com login, que o robô não usa):
1. `GET /portal/employee-transparency.jsf` abre a sessão (cookie JSESSIONID) e traz o formulário `employeeSearchForm`:
   instituição, mês de referência (MM/AAAA, já preenchido com o último publicado), cargo, tipo de admissão e tipo de
   folha. O estado da página vai em `javax.faces.ViewState`.
2. "Consultar" é um POST A4J (`AJAXREQUEST=_viewRoot`) que devolve a tabela (10 por página): matrícula, nome,
   cargo, lotação, folha, datas, carga horária e "Proventos" e/ou "Vencimento Base", conforme o órgão.
   As páginas seguintes vêm do `employeeTransparencyDTOsDatascroller`.
3. O botão "Detalhes" de cada linha (quando o órgão o publica) preenche o `employeeTransparencyModalForm` com
   proventos, descontos e líquido. Não há CPF na tela; o robô lê só nome, cargo, mês, proventos e líquido.

O robô filtra pelos cargos de mandato (select "Cargo") e também pelos tipos de admissão de mandato ("Vereador",
"Presidente da Câmara", "Prefeito", "Vice-Prefeito"), para achar quem tem um cargo de nome diferente.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:bsit-br.com.br", "outra:sigep.com.br")
DOMINIOS = ("bsit-br.com.br", "sigep.com.br")
PAGINA = "/portal/employee-transparency.jsf"
F = "employeeSearchForm"
TABELA = F + ":employeeTransparencyDTOs"
ROLAGEM = TABELA + "Datascroller"
MODAL = "employeeTransparencyModalForm"
MESES_VAZIOS = 12   # meses seguidos sem folha antes de desistir
PAGINAS_MAX = 30    # trava contra laço na paginação (10 por página)
# Quem o órgão paga: a prefeitura paga prefeito e vice; a Câmara, os vereadores.
OUTRAS_FOLHAS = re.compile(r"13|DECIMO|COMPLEMENT|RESCIS|RECIS|ADIANT|DIFEREN|ANTECIP")
MANDATOS = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário (o JSF precisa dos dois)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 90):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/xml,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace")
                erro = e
            except urllib.error.URLError as e:
                if "CERTIFICATE_VERIFY_FAILED" in str(e.reason):
                    # Não se ignora certificado: o portal fica como erro até o órgão renovar.
                    raise ConnectionError(f"{url}: o certificado HTTPS do portal não é válido ({e.reason})") from e
                erro = e
            except (TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def ler_link(link: str) -> str:
    """O endereço da consulta de servidores do órgão (a tela completa, não a "simplified")."""
    u = urllib.parse.urlsplit((link or "").strip())
    host = (u.hostname or "").lower()
    if not any(host == d or host.endswith("." + d) for d in DOMINIOS):
        raise SemConsulta(f"link fora da BSIT/SIGEP: {link}")
    return f"{u.scheme or 'https'}://{u.netloc}{PAGINA}"


def _select(pagina: str, nome: str) -> list[tuple[str, str]]:
    m = re.search(r'<select id="' + re.escape(f"{F}:{nome}") + r'"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    return [(v, _texto(t)) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S)]


def _viewstate(texto: str) -> str | None:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]+)"', texto)
    return html.unescape(m.group(1)) if m else None


def _cabecalho(texto: str) -> list[str]:
    i = texto.find(f'id="{TABELA}"')
    if i < 0:
        return []
    j = texto.find("</thead>", i)
    return [_texto(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", texto[i:j if j > 0 else i + 30000], re.S)]


def _linhas_tabela(texto: str, cab: list[str]) -> list[dict]:
    """As linhas da tabela: {coluna do cabeçalho: texto} e o id do botão "Detalhes"."""
    i = texto.find(f'id="{TABELA}:tb"')
    if i < 0:
        return []
    out = []
    for corpo in re.findall(r'<tr class="rich-table-row[^"]*"[^>]*>(.*?)</tr>', texto[i:], re.S):
        tds = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", corpo, re.S)]
        if len(tds) < len(cab) - 1:
            continue
        ln = dict(zip(cab, tds))
        botao = re.search(r"'(" + re.escape(TABELA) + r":\d+:j_id\d+)'", corpo)
        ln["_botao"] = botao.group(1) if botao else None
        out.append(ln)
    return out


def _modal(texto: str) -> dict:
    """Só os campos usados do diálogo de detalhe (o resto, como a data de admissão, não é lido)."""
    quer = ("name", "reference", "occupation", "salaryValue", "salaryLiquidValue")
    out = {}
    for campo in quer:
        m = re.search(r'id="' + re.escape(f"{MODAL}:{campo}") + r'"[^>]*?value="([^"]*)"', texto)
        out[campo] = html.unescape(m.group(1)).strip() if m else ""
    return out


def _cargo(s: str) -> str:
    """"VEREADOR /" -> "VEREADOR"; "PREFEITO / GABINETE" fica como está."""
    return re.sub(r"\s*/\s*$", "", s or "").strip()


def _sem_codigo(rotulo: str) -> str:
    """"998 - PREFEITO MUNICIPAL" -> "PREFEITO MUNICIPAL"."""
    return re.sub(r"^\s*\d+\s*-\s*", "", rotulo)


def _instituicoes(opcoes: list[tuple[str, str]], orgao: str) -> list[tuple[str, str]]:
    """As instituições do select que são o órgão: a Câmara, ou a prefeitura/município (sem fundos).

    Goiânia lista ~120 instituições (cada secretaria, fundo e companhia) e paga prefeito e vice na "01 - SECRETARIA
    MUNICIPAL DE GOVERNO" (lotação "GABINETE DO PREFEITO"): por isso a prefeitura também pega Governo, Gabinete e
    Casa Civil, e deixa de fora companhias, procuradoria e controladoria (que nunca pagam o prefeito)."""
    out = []
    for v, t in opcoes:
        n = sem_acento(_sem_codigo(t))
        if not v:
            continue
        if orgao == "camara" and re.search(r"\bCAMARA\b", n):
            out.append((v, t))
        elif orgao == "prefeitura" and re.search(
                r"\b(PREFEITURA|MUNICIPIO)\b|SECRETARIA MUNICIPAL DE GOVERNO$|\bGABINETE\b|\bCASA CIVIL\b", n
        ) and not re.search(r"\b(CAMARA|FUNDO|FUNDEB|PREV)|\b(COMPANHIA|CIA|PROCURADORIA|CONTROLADORIA)\b", n):
            out.append((v, t))
    return out


class Portal:
    """Uma sessão aberta na consulta de servidores de um portal."""

    def __init__(self, url: str, s: Sessao | None = None):
        self.url, self.s = url, s or Sessao()
        st, pag = self.s.pedir(url)
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        if f'<form id="{F}"' not in pag:
            raise SemConsulta("a página não tem o formulário de consulta de servidores")
        acao = re.search(r'<form id="' + F + r'"[^>]*action="([^"]+)"', pag)
        self.acao = urllib.parse.urljoin(url, html.unescape(acao.group(1))) if acao else url
        self.vs = _viewstate(pag) or ""
        self.instituicoes = _select(pag, "institutions")
        self.cargos = _select(pag, "position")
        self.admissoes = _select(pag, "admissionTypeInput")
        folhas = _select(pag, "payrollTypeId")
        ref = re.search(r'name="' + F + r':reference"[^>]*value="(\d{2})/(\d{4})"', pag)
        self.referencia = (int(ref.group(2)), int(ref.group(1))) if ref else None
        self.cab = _cabecalho(pag)
        if not self.cab or not ({"Proventos", "Vencimento Base"} & set(self.cab)):
            raise SemConsulta("a tabela de servidores não tem coluna de valor (Proventos ou Vencimento Base)")
        # A folha mensal (sem 13º, férias, complementar, rescisão); sem essa opção, todas. O nome muda de órgão
        # para órgão: "FOLHA MENSAL", "MENSAL", "Vencimento Mensal" (Indiara), "Salarios" (Palminópolis).
        self.folha = next((v for v, t in folhas if v and re.fullmatch(
            r"(FOLHA\s+|VENCIMENTO\s+)?MENSAL|SALARIOS?", sem_acento(t).strip())), "")

    def _form(self, inst: str, ano: int, mes: int, cargo: str = "", admissao: str = "") -> dict:
        return {"AJAXREQUEST": "_viewRoot", F: F, f"{F}:institutions": inst, f"{F}:reference": f"{mes:02d}/{ano}",
                f"{F}:registration": "", f"{F}:name": "", f"{F}:position": cargo,
                f"{F}:admissionTypeInput": admissao, f"{F}:payrollTypeId": self.folha,
                f"{F}:generateFile": "false", "javax.faces.ViewState": self.vs}

    def _post(self, form: dict) -> str:
        st, r = self.s.pedir(self.acao, form)
        if st != 200:
            raise ConnectionError(f"{self.acao}: {st} {r[:150]!r}")
        self.vs = _viewstate(r) or self.vs
        return r

    def consultar(self, inst: str, ano: int, mes: int, cargo: str = "", admissao: str = "",
                  detalhar=None) -> list[dict]:
        """As linhas da consulta (todas as páginas). `detalhar(linha)` diz quais pedem o diálogo de detalhe,
        que precisa ser aberto com a página da linha ainda na tela."""
        base = self._form(inst, ano, mes, cargo, admissao)
        r = self._post(base | {f"{F}:employeeTransparencyFind": f"{F}:employeeTransparencyFind"})
        linhas = _linhas_tabela(r, self.cab)
        if linhas and linhas[0].get("N.", "1") != "1":
            # A tabela guarda a página da consulta anterior: uma busca nova depois de ir à página 2 já abre na 2.
            r = self._post(base | {ROLAGEM: "1", "ajaxSingle": ROLAGEM})
            linhas = _linhas_tabela(r, self.cab)
        out, vistos, pagina = [], set(), 1
        while linhas:
            novas = [ln for ln in linhas if ln.get("N.", id(ln)) not in vistos]
            if not novas:
                break
            for ln in novas:
                vistos.add(ln.get("N.", id(ln)))
                if detalhar and ln["_botao"] and detalhar(ln):
                    d = _modal(self._post(base | {ln["_botao"]: ln["_botao"]}))
                    # O diálogo tem de ser da mesma pessoa e do mesmo mês; senão, fica sem detalhe.
                    if d["name"] == ln.get("Nome") and d["reference"] == f"{mes:02d}/{ano}":
                        ln["_detalhe"] = d
                out.append(ln)
            if f'id="{ROLAGEM}"' not in r or pagina >= PAGINAS_MAX:
                break
            pagina += 1
            r = self._post(base | {ROLAGEM: str(pagina), "ajaxSingle": ROLAGEM})
            linhas = _linhas_tabela(r, self.cab)
        return out


def _anterior(ano: int, mes: int) -> tuple[int, int]:
    return (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    url = ler_link(orgao["link"])
    p = portal or Portal(url)
    hoje = hoje or date.today()
    tipo = orgao.get("orgao", "")
    quer = MANDATOS.get(tipo)
    if not quer:
        raise SemConsulta(f"órgão desconhecido: {tipo}")
    insts = _instituicoes(p.instituicoes, tipo)
    if not insts:
        raise SemConsulta(f"o portal não lista a {'Câmara' if tipo == 'camara' else 'prefeitura'} entre as "
                          f"instituições ({'; '.join(t for v, t in p.instituicoes if v)[:150]})")
    cargos = [v for v, t in p.cargos if v and mandato(_sem_codigo(t)) in quer]
    admissoes = [(v, mandato(_sem_codigo(t))) for v, t in p.admissoes if v and mandato(_sem_codigo(t)) in quer]
    tem_detalhe = "Detalhes" in p.cab
    so_base = "Proventos" not in p.cab and not tem_detalhe

    ano, mes = p.referencia or (hoje.year, hoje.month)
    if (ano, mes) > (hoje.year, hoje.month):
        ano, mes = hoje.year, hoje.month
    publicados, vazios = [], 0
    out: list[Linha] = []
    achados_cargos: set[str] = set()
    while len(publicados) < meses and vazios < MESES_VAZIOS:
        achou: dict = {}
        publicado = False

        def buscar(folha_ok):
            nonlocal publicado

            def detalhar(ln, quem=None):
                m = mandato(_cargo(ln.get("Cargo/Função", ""))) or quem
                return (m in quer and folha_ok(ln.get("Folha", ""))
                        and (ln.get("Matrícula"), ln.get("Nome")) not in achou)

            for inst, _ in insts:
                buscas = [(c, "", None) for c in cargos] + [("", a, m) for a, m in admissoes]
                for cargo, adm, quem in buscas:
                    for ln in p.consultar(inst, ano, mes, cargo, adm,
                                          detalhar=(lambda x, q=quem: detalhar(x, q)) if tem_detalhe else None):
                        publicado = True
                        m = mandato(_cargo(ln.get("Cargo/Função", ""))) or quem
                        chave = (ln.get("Matrícula"), ln.get("Nome"))
                        if m in quer and folha_ok(ln.get("Folha", "")) and chave not in achou:
                            achou[chave] = (m, ln)
                if not publicado:
                    publicado = bool(p.consultar(inst, ano, mes))   # só a 1ª página: há folha neste mês?

        try:
            buscar(lambda folha: True)
        except ConnectionError:
            # O servidor é lento e às vezes deixa um pedido sem resposta no meio da sessão: abre outra sessão e
            # refaz o mês uma vez (só quando a sessão é do robô; nos testes o portal vem pronto).
            if portal is not None:
                raise
            p = Portal(url)
            achou.clear()
            publicado = False
            buscar(lambda folha: True)
        if publicado and not achou and p.folha:
            # Mês com folha, mas nenhum eleito na mensal: há Câmara que paga o subsídio do recesso de julho na
            # folha de "Férias" (Palminópolis, 07/2026). Procura nas outras folhas, menos 13º, complementar,
            # rescisão e adiantamento; a `situacao` diz em qual folha estava.
            p.folha, guardada = "", p.folha
            try:
                buscar(lambda folha: not OUTRAS_FOLHAS.search(sem_acento(folha)))
            finally:
                p.folha = guardada
        if not publicado:
            vazios += 1
            ano, mes = _anterior(ano, mes)
            continue
        vazios = 0
        publicados.append((ano, mes))
        for (_, nome), (m, ln) in sorted(achou.items(), key=lambda x: x[0][1] or ""):
            d = ln.get("_detalhe") or {}
            if "Proventos" in ln:
                bruto = _num(ln["Proventos"])
            elif d:
                bruto = _num(d["salaryValue"])
            else:
                bruto = _num(ln.get("Vencimento Base", ""))
            cargo = _cargo(ln.get("Cargo/Função", ""))
            achados_cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=tipo, empresa="bsit", mandato=m, nome=nome, cargo=cargo,
                competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=_num(d.get("salaryLiquidValue", "")),
                situacao=(ln.get("Folha", "") + (" (só vencimento base)" if so_base else "")).strip(),
                fonte=url, coletado_em=date.today().isoformat()))
        ano, mes = _anterior(ano, mes)
    resumo = {"consulta": url, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(achados_cargos))}
    return out, resumo
