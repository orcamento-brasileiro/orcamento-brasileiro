"""Robô do portaltransparencia.app.br (Grupo IT Soluções, it-solucoes.com): prefeituras e Câmaras de PE e uma do RS.

Não há API utilizável (a "API de Dados Aberto" `/api/apiDados.ashx?metodo=retornaServidores` responde 500). A
página `servidoresMunicipal.aspx?t=<vínculo>&p_i=<órgão>&p_t=<0 prefeitura, 1 Câmara>` é um formulário ASP.NET e o
robô faz o mesmo que o navegador, sem captcha nem login:
1. `GET` da página (guarda a sessão num cookie e traz os campos escondidos do formulário).
2. `POST` com `cboAno`, `cboReferencia` (o mês, 1 a 12), `cboInvestidura` = "07" ("Admissão p/ cargo Eletivo") e o
   botão `btnConsultar`. Assim o portal já devolve só os eleitos.
3. A tabela vem em um de dois formatos:
   - grade do DevExpress (`..._grid`), com colunas NOME, VENC_BASE, OUTRAS_VANT, DESCONTOS, VENC_LIQUIDO, FUNCAO,
     CARGO EXERCIDO e INVESTIDURA (algumas páginas têm menos colunas);
   - tabela simples (`..._gdvGrade`), uma célula por assunto: servidor, cargo, função/vínculo e "Vencimentos /
     Desconto / Líquido".
   O bruto é VENC_BASE + OUTRAS_VANT (na tabela simples, "Vencimentos"); o líquido é VENC_LIQUIDO ("Líquido").
   Na tabela simples o filtro de vínculo é ignorado: vem a folha inteira e o robô fica só com os cargos de mandato.
4. Algumas prefeituras cadastram o prefeito com outro vínculo ("Efetivo / Vitalício" em Brejão e Lagoa do Ouro). Quando
   o mês vem sem prefeito ou sem vice, o robô procura nas lotações do gabinete do prefeito (filtro `cboFundoMunicipal`),
   sem filtro de vínculo. O vínculo que o portal mostra vai para a coluna `situacao`.

Não há lista dos meses publicados: o robô pede mês a mês, do atual para trás. Um mês sem nenhum eleito pode ser um mês
ainda não publicado: o robô pergunta de novo sem o filtro de vínculo para saber se há folha naquele mês.

CPF: a grade mostra o CPF mascarado ("420.8**.***-**") e a tabela simples mostra metade dele; nesta, o link
"Detalhar os lançamentos" (`carregaDescritivoVencimento.aspx?p=...`) leva o CPF completo. O robô só lê o texto das
células de nome, cargo e valores: nunca lê a coluna de CPF nem os links.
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
from html.parser import HTMLParser

from ..comum import UA, Http, Linha, SemConsulta, mandato

EMPRESAS = ("outra:portaltransparencia.app.br",)
ELETIVO = "07"            # "Admissão p/ cargo Eletivo" no filtro de vínculo (cboInvestidura)
OLHAR_PARA_TRAS = 24      # quantos meses, a partir do atual, procurar folha publicada
HOST = re.compile(r"((?:[a-z0-9-]+\.)?portaltransparencia\.app\.br)", re.I)
# Sempre a página com os valores e no endereço principal: `servidoresMunicipaljc.aspx` só tem o vencimento base,
# `servidoresMunicipalLista.aspx` só os nomes, `frmServidores.aspx` é o menu; `drive.portaltransparencia.app.br`
# recusa a conexão, e o mesmo p_i no endereço principal abre o mesmo órgão.
CONSULTA = "https://portaltransparencia.app.br/servidoresMunicipal.aspx?t={t}&p_i={pi}&p_t={pt}"
REPRESENTACAO = re.compile(r"^\s*VERBA\s+DE\s+REPRESENTA", re.I)
# Lotações do gabinete ("GABINETE DO PREFEITO", "SECRETARIA DE GOVERNO GAB. DO PREFEITO", "... - GAB.DA PREFEI"), mas
# não "PREFEITURA MUNICIPAL DE ...": é onde procurar o prefeito cadastrado com outro vínculo.
GABINETE = re.compile(r"PREFEIT[OA]|GAB[^A-Z]*D[AO]\s*PREFEI", re.I)
# Na prefeitura só valem prefeito e vice; na Câmara, só vereador (cada órgão tem a sua linha no orgaos.csv).
MANDATOS = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão e formulário (o ASP.NET precisa dos dois)."""

    def __init__(self, pausa: float = 1.0, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        if dados is not None:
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
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e  # o servidor às vezes fecha a conexão ("connection reset"): esperar e tentar de novo
            time.sleep(5 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- ler o HTML ---

class _Escondidos(HTMLParser):
    """Os campos escondidos do formulário (__VIEWSTATE e cia.) e os nomes completos dos filtros e do botão."""

    def __init__(self):
        super().__init__()
        self.campos: dict[str, str] = {}
        self.nomes: dict[str, str] = {}   # "cboAno" -> "ctl00$ContentPlaceHolder1$cboAno"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        nome = a.get("name") or ""
        if tag == "input" and (a.get("type") or "").lower() == "hidden" and nome:
            self.campos[nome] = a.get("value") or ""
        for curto in ("cboAno", "cboReferencia", "cboFundoMunicipal", "cboInvestidura", "btnConsultar"):
            if nome.endswith("$" + curto) or nome == curto:
                self.nomes[curto] = nome


def formulario(pagina: str) -> tuple[dict[str, str], dict[str, str]]:
    p = _Escondidos()
    p.feed(pagina)
    return p.campos, p.nomes


def anos(pagina: str) -> list[int]:
    m = re.search(r"<select[^>]*cboAno.*?</select>", pagina, re.S)
    return sorted({int(a) for a in re.findall(r'value="(\d{4})"', m.group(0))}, reverse=True) if m else []


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(v: str | None) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _soma(*vs: float | None) -> float | None:
    vs = [v for v in vs if v is not None]
    return round(sum(vs), 2) if vs else None


def _grade(pagina: str) -> list[dict] | None:
    """A grade do DevExpress: uma linha por pessoa. None se a página não tiver a grade."""
    if 'id="ctl00_ContentPlaceHolder1_grid"' not in pagina:
        return None
    cabecalho = []
    for c in re.findall(r'id="ctl00_ContentPlaceHolder1_grid_col(\d+)"[^>]*>(.*?)</td>', pagina, re.S):
        cabecalho.append(_texto(c[1]).upper())
    out = []
    for linha in re.findall(r'<tr[^>]*class="dxgvDataRow[^"]*"[^>]*>(.*?)</tr>', pagina, re.S):
        celulas = [c for cls, c in re.findall(r'<td([^>]*)>(.*?)</td>', linha, re.S)
                   if "dxgvIndentCell" not in cls and "dxgvHEC" not in cls]
        r = {}
        for titulo, c in zip(cabecalho, celulas):
            if titulo in ("CPF", "MATRICULA", "#"):
                continue   # o CPF (mascarado) nunca é lido
            r[titulo] = _texto(c)
        cargo = r.get("FUNCAO") or r.get("CARGO EXERCIDO") or r.get("CARGO") or ""
        out.append({"nome": r.get("NOME", ""), "cargo": cargo, "cargo_exercido": r.get("CARGO EXERCIDO", ""),
                    "vinculo": r.get("INVESTIDURA", ""),
                    "bruto": _soma(_num(r.get("VENC_BASE")), _num(r.get("OUTRAS_VANT"))),
                    "liquido": _num(r.get("VENC_LIQUIDO"))})
    return out


def _sem_jornada(cargo: str) -> str:
    """Tira a jornada do fim ("PREFEITO / 30") e o código da folha grudado no começo ("001PREFEITO", Iguaracy)."""
    cargo = re.sub(r"\s*/\s*\d+\s*$", "", cargo).strip()
    return re.sub(r"^\d{2,}(?=[A-Za-z])", "", cargo)


def _letra(matricula: str) -> str:
    m = re.search(r"[A-Z]", matricula or "")
    return m.group(0) if m else ""


def _cargo_da_tabela(cargo: str, matricula: str, com_letra: bool = True) -> str:
    """Na tabela simples o cargo vem como "PPREFEITO / 30": a letra da folha (a mesma da matrícula, "P21140") grudada
    na frente e a jornada atrás; em outros portais, um código de números ("001PREFEITO"). `com_letra` diz se a página
    usa a letra (ver _tabela)."""
    cargo = _sem_jornada(cargo)
    letra = _letra(matricula)
    if com_letra and letra and len(cargo) > 1 and cargo[0] == letra and cargo[1].isalpha():
        cargo = cargo[1:]
    return cargo


def _tabela(pagina: str) -> list[dict] | None:
    """A tabela simples (gdvGrade): servidor | cargo/jornada | função/vínculo | vencimentos, desconto, líquido.
    Só o texto das células é lido; os links (que levam o CPF completo) e o CPF parcial ficam de fora."""
    m = re.search(r'<table[^>]*id="ctl00_ContentPlaceHolder1_gdvGrade".*?</table>', pagina, re.S)
    if not m:
        return None
    brutas = []
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S):
        celulas = re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)
        if len(celulas) < 5:
            continue
        nome = re.search(r'_Label3"[^>]*>(.*?)</span>', celulas[1], re.S)
        matricula = re.search(r'_Label1"[^>]*>(.*?)</span>', celulas[1], re.S)
        funcao = [_texto(x) for x in re.findall(r"<span[^>]*>(.*?)</span>", celulas[3], re.S)]
        cargo_jornada = re.search(r"<span[^>]*>(.*?)</span>", celulas[2], re.S)
        rem = {}
        for rotulo, valor in re.findall(r'rem-label">([^<:]*):?</span>(.*?)</div>', celulas[4], re.S):
            rem[_texto(rotulo).lower()] = _texto(valor)
        brutas.append((_texto(nome.group(1)) if nome else "", _texto(matricula.group(1)) if matricula else "",
                       _texto(cargo_jornada.group(1)) if cargo_jornada else "", funcao, rem))
    # A letra só sai quando toda linha com letra na matrícula tem o cargo começando por ela: assim um "PREFEITO" de
    # matrícula "P123" numa página sem a letra não vira "REFEITO".
    com_letra = [(_letra(mat), _sem_jornada(cj)) for _, mat, cj, _, _ in brutas if _letra(mat)]
    com_letra = bool(com_letra) and all(cj.startswith(letra) for letra, cj in com_letra)
    out = []
    for nome, mat, cj, funcao, rem in brutas:
        cargo_exercido = _cargo_da_tabela(cj, mat, com_letra)
        out.append({"nome": nome,
                    "cargo": _cargo_da_tabela(funcao[0], mat, com_letra) if funcao else cargo_exercido,
                    "cargo_exercido": cargo_exercido,
                    "vinculo": funcao[1] if len(funcao) > 1 else "",
                    "bruto": _num(rem.get("vencimentos")), "liquido": _num(rem.get("líquido"))})
    return out


def pessoas(pagina: str) -> list[dict]:
    g = _grade(pagina)
    if g is None:
        g = _tabela(pagina)
    if g is None:
        if "btnConsultar" in pagina:
            return []   # a tabela simples some quando o mês não tem folha
        raise ConnectionError("a página não tem a tabela de servidores")
    return g


def total_da_grade(pagina: str) -> int | None:
    """'Page 1 of 141 (5606 items)': quantas linhas a consulta achou (só na grade, quando há mais de uma página)."""
    m = re.search(r"dxp-summary\">[^<]*\((\d+) items?\)", pagina)
    return int(m.group(1)) if m else None


# --- o portal ---

def ler_link(link: str) -> tuple[str, str]:
    """(p_i, p_t) do link do PNTP: o número do órgão no portal e 0 (prefeitura) ou 1 (Câmara)."""
    pi = re.search(r"p_i=(\d+)", link or "")
    pt = re.search(r"p_t=(\d+)", link or "")
    if not HOST.search(link or "") or not pi:
        raise SemConsulta(f"link fora do portaltransparencia.app.br: {link}")
    return pi.group(1), pt.group(1) if pt else "0"


def _sem_acento(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


class Portal:
    def __init__(self, link: str, http: Sessao | None = None, municipio: str = ""):
        self.pi, self.pt = ler_link(link)
        self.http = http or Sessao()
        self.url = CONSULTA.format(t=ELETIVO, pi=self.pi, pt=self.pt)
        self.municipio = municipio
        self._inicio: str | None = None

    def inicio(self) -> str:
        if self._inicio is None:
            st, pag = self.http.pedir(self.url)
            if st >= 400:
                raise ConnectionError(f"{self.url}: {st}")
            _, nomes = formulario(pag)
            if "btnConsultar" not in nomes or "cboReferencia" not in nomes:
                raise SemConsulta(f"{self.url}: a página não tem o formulário de consulta da folha")
            # Conferir que o p_i é deste órgão: o nome do município aparece no rodapé ("Câmara Municipal de Brejão").
            if self.municipio and _sem_acento(self.municipio) not in _sem_acento(_texto(pag)):
                raise SemConsulta(f"{self.url}: a página não é de {self.municipio}")
            self._inicio = pag
        return self._inicio

    def anos(self) -> list[int]:
        return anos(self.inicio())

    def gabinetes(self) -> list[str]:
        """Os códigos das lotações do gabinete do prefeito no filtro de lotação (cboFundoMunicipal)."""
        m = re.search(r"<select[^>]*cboFundoMunicipal.*?</select>", self.inicio(), re.S)
        if not m:
            return []
        return [v for v, t in re.findall(r'<option[^>]*value="([^"]+)"[^>]*>([^<]*)', m.group(0))
                if GABINETE.search(html.unescape(t))]

    def consultar(self, ano: int, mes: int, vinculo: str = ELETIVO, lotacao: str = "") -> list[dict]:
        """As pessoas da folha de mes/ano com o vínculo pedido ("" = todos), numa lotação ("" = todas)."""
        campos, nomes = formulario(self.inicio())
        form = dict(campos)
        form[nomes["cboAno"]] = str(ano)
        form[nomes["cboReferencia"]] = str(mes)
        if "cboFundoMunicipal" in nomes:
            form[nomes["cboFundoMunicipal"]] = lotacao
        if "cboInvestidura" in nomes:
            form[nomes["cboInvestidura"]] = vinculo
        form[nomes["btnConsultar"]] = "CONSULTAR"
        st, pag = self.http.pedir(self.url, form)
        if st >= 400:
            raise ConnectionError(f"{self.url} {ano}-{mes:02d}: {st}")
        r = pessoas(pag)
        total = total_da_grade(pag)
        if vinculo and total and total > len(r):
            raise ConnectionError(f"{self.url} {ano}-{mes:02d}: {total} eleitos em mais de uma página")
        return r


def _meses_para_tras(hoje: date, n: int):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def _mandato(r: dict) -> str | None:
    return mandato(r["cargo"]) or mandato(r["cargo_exercido"])


def _completar(p: Portal, ano: int, mes: int, regs: list[dict], aceitos: set[str], gabinetes: list[str]) -> None:
    """Na prefeitura, quando o filtro de cargo eletivo não traz o prefeito ou o vice (há portais que o cadastram como
    "Efetivo / Vitalício"), procura nas lotações do gabinete, sem filtro de vínculo. Uma lotação que achou alguém
    vai para o começo da lista (os próximos meses começam por ela)."""
    faltam = aceitos - {_mandato(r) for r in regs}
    for g in list(gabinetes):
        if not faltam:
            return
        achou = [r for r in p.consultar(ano, mes, "", g) if _mandato(r) in faltam]
        if achou:
            regs += achou
            faltam -= {_mandato(r) for r in achou}
            gabinetes.remove(g)
            gabinetes.insert(0, g)


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal(orgao["link"], municipio=orgao.get("municipio", ""))
    hoje = hoje or date.today()
    aceitos = MANDATOS.get(orgao.get("orgao", ""), {"prefeito", "vice-prefeito", "vereador"})
    anos_do_portal = set(p.anos())
    gabinetes = p.gabinetes() if orgao.get("orgao") == "prefeitura" else []
    publicados: list[tuple[int, int]] = []
    out: list[Linha] = []
    cargos: set[str] = set()
    for ano, mes in _meses_para_tras(hoje, OLHAR_PARA_TRAS):
        if anos_do_portal and ano not in anos_do_portal:
            continue
        regs = p.consultar(ano, mes)
        if not regs and not p.consultar(ano, mes, ""):
            continue   # mês sem folha publicada
        publicados.append((ano, mes))
        if gabinetes:
            _completar(p, ano, mes, regs, aceitos, gabinetes)
        eleitos = {r["nome"]: m for r in regs if (m := _mandato(r)) in aceitos}
        for r in regs:
            cargo = r["cargo"]
            m = _mandato(r)
            if REPRESENTACAO.search(cargo):
                # O presidente da Câmara recebe a verba de representação numa linha à parte, com o mesmo nome. Ela
                # entra como outra linha do mesmo eleito (cargo "VERBA DE REPRESENTACAO"), sem somar ao subsídio.
                m = eleitos.get(r["nome"])
            if m not in aceitos:
                continue
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or EMPRESAS[0],
                mandato=m, nome=r["nome"], cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=r["bruto"], liquido=r["liquido"], situacao=r["vinculo"], fonte=p.url,
                coletado_em=hoje.isoformat()))
        if len(publicados) >= meses:
            break
    if not publicados:
        raise SemConsulta(f"{p.url}: nenhuma folha publicada nos últimos {OLHAR_PARA_TRAS} meses")
    resumo = {"consulta": p.url, "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}", "cargos": "; ".join(sorted(cargos))}
    return out, resumo
