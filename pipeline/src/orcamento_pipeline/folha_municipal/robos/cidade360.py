"""Robô da cidade360 (Pronim TB, da GovBR: webapp1-<cidade>.cidade360.cloud/pronimtb/): 313 órgãos no PNTP 2026.

O portal é ASP antigo, sem API JSON para a folha, e guarda o filtro na sessão (cookie ASPSESSIONID). Como a página
faz, sem captcha (o reCAPTCHA do botão "Gerar" só liga em endereços govbr.cloud, não nos cidade360.cloud):

1. `GET <app>/index.asp?acao=4&item=5` ("Salários por Colaborador") abre a sessão e traz a lista das entidades
   (`<select id="cmbUnidadeGP">`: "MUNICIPIO DE X", "CÂMARA MUNICIPAL DE X", fundos...).
2. `GET <app>/acao.asp?acao=ConsultarDataGP&param1=<entidade>&param6=2011` devolve os meses publicados em JSON
   ({"Dados": [{"id": "20261001", "text": "10/2026"}, ...]}) e, de quebra, grava a entidade na sessão: a busca do
   passo 3 usa a entidade da sessão, não a do formulário.
3. `POST <app>/acao.asp?acao=LimparHistoricos` e `POST <app>/index.asp?acao=4&item=5` com hndvisao=1, a data
   (cmbDataGP=AAAAMM01) e um trecho do cargo (txtCargoFuncionario, busca "contém", sem diferença de maiúsculas)
   devolvem a tabela: Matrícula | Tipo da Folha | Nome | Cargo | Vínculo | Salário Base | Proventos | Vantagens |
   Vencimentos Totais | Descontos | Líquido. Mais páginas: `GET index.asp?acao=4&item=5&visao=1&numpag=N`.

Só se pedem trechos de cargo de mandato ("PREFEIT", "VEREAD"...), então os outros servidores quase não chegam aqui;
comum.mandato tira o resto ("CHEFE DE GABINETE DO PREFEITO", "SUBPREFEITO..."). A tabela não tem CPF.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ...fontes import CONTEXTO_TLS
from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento, ver_colunas

EMPRESAS = ("outra:cidade360.cloud",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
CONSULTA = "index.asp?acao=4&item=5"    # Gestão de Pessoas > Salários por Colaborador
# O comum.UA tem acento ("públicos"); o urllib manda o cabeçalho em latin-1 e o portal novo responde 400 a isso.
UA_ASCII = unicodedata.normalize("NFKD", UA).encode("ascii", "ignore").decode()

_CAMARA = re.compile(r"CAMARA|LEGISLATIV|VEREAD")
# "GAB GABINETE DA PREF MUN", "GABINETE DO VICE PREFEITO": cidades grandes separam a folha por secretaria.
_PREFEITURA = re.compile(r"MUNICIPIO|PREFEIT|\bPREF\b|^PM\b|PODER EXECUTIVO|ADMINISTRACAO DIRETA")
_VELHA = re.compile(r"^\W*ATE\s+\w+/\d{4}")   # "*ATÉ DEZ/2017 - PREFEITURA MUNICIPAL DE ...": não publica mais
_OUTRA = re.compile(r"ESTAGI|FUNDO|PREVID|INSTITUTO|AUTARQ|SAAE|DAE\b|CONSORCIO|HOSPITAL|FUNDACAO|RPPS|IPREM|"
                    r"SERVICO|\bAGUA|ESGOTO|COMPANHIA|EMPRESA|PENSION|INATIV|APOSENT")


class Sessao(Http):
    """comum.Http com cookies e formulário (o Pronim guarda o filtro na sessão ASP)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        # Lista de raízes da Mozilla (certifi): o Pronim de Santa Maria (gestaodepessoal.santamaria.rs.gov.br) usa a
        # raiz GlobalSign R46, que a lista padrão do Python não tem (CERTIFICATE_VERIFY_FAILED); o navegador abre.
        self._abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                                    urllib.request.HTTPSHandler(context=CONTEXTO_TLS))

    def pedir(self, url: str, form: dict | None = None, corpo=None) -> tuple[int, str]:
        """GET; POST de formulário (`form`, em cp1252 como o Pronim) ou de JSON (`corpo`, portal novo)."""
        h = {"User-Agent": UA_ASCII, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form, encoding="cp1252").encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        elif corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode(r.headers.get_content_charset() or "cp1252", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode(e.headers.get_content_charset() or "cp1252", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


class PortalNovo(Exception):
    """O Pronim redirecionou para o portal novo (<cidade>.cidade360.cloud/portal-transparencia)."""

    def __init__(self, publicacao: dict):
        super().__init__(publicacao.get("tenantId"))
        self.publicacao = publicacao


class Cidade360:
    def __init__(self, app: str, sessao: Sessao | None = None):
        self.app = app.rstrip("/")   # https://webapp1-x.cidade360.cloud/pronimtb
        self.s = sessao or Sessao()

    def _pedir(self, caminho: str, form: dict | None = None) -> str:
        st, texto = self.s.pedir(f"{self.app}/{caminho}", form)
        if st >= 400:
            raise ConnectionError(f"cidade360 {caminho}: {st} {texto[:150]!r}")
        return texto

    def entidades(self) -> list[tuple[str, str]]:
        """(código, nome) das entidades da consulta de salários; abre a sessão."""
        st, pagina = self.s.pedir(f"{self.app}/{CONSULTA}")
        if st == 404:   # Pronim sem o item 5 (Echaporã, 07/12/2026): o coletar tenta "Servidores/Empregados Ativos"
            raise SemConsulta("portal sem a consulta 'Salários por Colaborador' (acao=4&item=5 responde 404)")
        if st >= 400:
            raise ConnectionError(f"cidade360 {CONSULTA}: {st} {pagina[:150]!r}")
        novo = publicacao_do_portal_novo(pagina)
        if novo:   # o Pronim redireciona para o portal novo
            raise PortalNovo(novo)
        m = re.search(r'<select[^>]*id="cmbUnidadeGP"[^>]*>(.*?)</select>', pagina, re.S | re.I)
        if not m or 'id="txtCargoFuncionario"' not in pagina:
            raise SemConsulta("portal sem a consulta 'Salários por Colaborador' (acao=4&item=5)")
        return [(v, _texto(t)) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1),
                                                       re.S) if v]

    def meses(self, entidade: str) -> list[tuple[int, int]]:
        """Os meses publicados da entidade, do mais novo para o mais velho; grava a entidade na sessão."""
        texto = self._pedir(f"acao.asp?acao=ConsultarDataGP&param1={urllib.parse.quote(entidade)}&param6=2011")
        try:
            dados = json.loads(texto).get("Dados") or []
        except ValueError:
            return []
        out = set()
        for d in dados:
            m = re.fullmatch(r"(\d{4})(\d{2})\d{2}", str(d.get("id", "")))
            if m:
                out.add((int(m.group(1)), int(m.group(2))))
        return sorted(out, reverse=True)

    def buscar(self, entidade: str, ano: int, mes: int, cargo: str) -> list[dict]:
        """As linhas da folha do mês cujo cargo contém `cargo` (a entidade vem da sessão, ver meses())."""
        self._pedir("acao.asp?acao=LimparHistoricos", {})
        pagina = self._pedir(CONSULTA, {
            "hndAcao": "4", "hndItem": "5", "hndvisao": "1", "cmbUnidadeGP": entidade, "hndUnidadeGP": entidade,
            "cmbDataGP": f"{ano}{mes:02d}01", "txtNomeFuncionario": "", "txtCargoFuncionario": cargo,
            "txtLotacaoFuncionario": ""})
        linhas, vistas = ler_tabela(pagina), {1}
        while True:
            prox = [int(n) for n in re.findall(r"acao=4&(?:amp;)?item=5&(?:amp;)?visao=1&(?:amp;)?numpag=(\d+)", pagina)
                    if int(n) not in vistas]
            if not prox:
                return linhas
            n = min(prox)
            vistas.add(n)
            pagina = self._pedir(f"{CONSULTA}&visao=1&numpag={n}")
            linhas += ler_tabela(pagina)


CONSULTA3 = "index.asp?acao=4&item=3"   # Gestão de Pessoas > Servidores/Empregados Ativos
_MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
          "NOVEMBRO", "DEZEMBRO"]


class Ativos(Cidade360):
    """A consulta 'Servidores/Empregados Ativos' (item 3), nos portais sem 'Salários por Colaborador'.

    Não filtra por cargo, mas filtra por nome e aceita um ano inteiro de uma vez; o valor de cada linha está num
    balão ("Vencimentos Totais : R$ ... Líquido : R$ ..."). A entidade vai para a sessão por ConsultarAnosGP.
    """

    def entidades(self) -> list[tuple[str, str]]:
        pagina = self._pedir(CONSULTA3)
        m = re.search(r'<select[^>]*id="cmbUnidadeGP"[^>]*>(.*?)</select>', pagina, re.S | re.I)
        if not m or 'id="cmbMesInicialGP"' not in pagina or 'id="txtNomeFuncionario"' not in pagina:
            raise SemConsulta("nem 'Servidores/Empregados Ativos' (acao=4&item=3)")
        return [(v, _texto(t)) for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', m.group(1),
                                                       re.S) if v]

    def fixar(self, entidade: str) -> None:
        self._pedir(f"acao.asp?acao=ConsultarAnosGP&param1={urllib.parse.quote(entidade)}&param6=2011")

    def listar(self, entidade: str, ano: int, de: int, ate: int, nome: str = "") -> list[dict]:
        """As linhas de `de` a `ate` (meses) do ano; com `nome`, só quem tem esse trecho no nome."""
        self._pedir("acao.asp?acao=LimparHistoricos", {})
        pagina = self._pedir(CONSULTA3, {
            "hndAcao": "4", "hndItem": "3", "hndvisao": "1", "cmbUnidadeGP": entidade, "hndUnidadeGP": entidade,
            "cmbVinculoGP": "0", "hndVinculoGP": "TODOS", "cmbAnoGP": str(ano), "hndAnoGP": str(ano),
            "cmbMesInicialGP": str(de), "cmbMesFinalGP": str(ate), "hndMesInicialGP": _MESES[de - 1],
            "hndMesFinalGP": _MESES[ate - 1], "txtNomeFuncionario": nome})
        linhas, vistas = ler_ativos(pagina), {1}
        while True:
            prox = [int(n) for n in re.findall(r"acao=4&(?:amp;)?item=3&(?:amp;)?visao=1&(?:amp;)?numpag=(\d+)", pagina)
                    if int(n) not in vistas]
            if not prox:
                return linhas
            n = min(prox)
            vistas.add(n)
            pagina = self._pedir(f"{CONSULTA3}&visao=1&numpag={n}")
            linhas += ler_ativos(pagina)


def ler_ativos(pagina: str) -> list[dict]:
    """Competência | Nome | Matrícula | Cargo/Função | Lotação | Situação | Vínculo | Salário (com o balão)."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        cel = [_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(cel) < 8 or not re.fullmatch(r"\d{2}/\d{4}", cel[0]):
            continue
        balao = " ".join(cel[7:])
        bruto = re.search(r"Vencimentos Totais\s*:\s*(R\$\s*[\d.,]+)", balao)
        liq = re.search(r"L[ií]quido\s*:\s*(R\$\s*[\d.,]+)", balao)
        out.append({"competencia": f"{cel[0][3:]}-{cel[0][:2]}", "nome": cel[1], "cargo": cel[3], "vinculo": cel[6],
                    "bruto": bruto.group(1) if bruto else "", "liquido": liq.group(1) if liq else ""})
    return out


def coletar_ativos(orgao: dict, meses: int, c: Cidade360, app: str) -> tuple[list[Linha], dict]:
    a = Ativos(app, c.s)
    todas = a.entidades()
    entidades = escolher_entidades(todas, orgao["orgao"], app, orgao.get("municipio", ""))
    if not entidades:
        raise SemConsulta(f"Servidores Ativos: nenhuma entidade de {orgao['orgao']}: {'; '.join(n for _, n in todas)}")
    hoje, fonte = date.today().isoformat(), f"{app}/{CONSULTA3}"
    out, publicados = [], set()
    for codigo, _nome in entidades:
        lista = a.meses(codigo)[:meses]   # o ConsultarDataGP responde aqui também
        publicados.update(lista)
        if not lista:
            continue
        a.fixar(codigo)
        # 1) os nomes dos eleitos: a folha inteira do mês mais novo (ou do anterior, se vier sem eleitos);
        # 2) cada eleito pelo nome, um ano de cada vez (uma chamada traz todos os meses do ano).
        nomes = set()
        for ano, mes in lista[:2]:
            nomes = {r["nome"] for r in a.listar(codigo, ano, mes, mes) if _do_orgao(r["cargo"], orgao)}
            if nomes:
                break
        janela = {f"{ano}-{mes:02d}" for ano, mes in lista}
        anos = sorted({ano for ano, _ in lista}, reverse=True)
        for nome in sorted(nomes):
            for ano in anos:
                ms = [m for y, m in lista if y == ano]
                for r in a.listar(codigo, ano, min(ms), max(ms), nome):
                    if r["competencia"] in janela and r["nome"] == nome and _do_orgao(r["cargo"], orgao):
                        ano_r, mes_r = int(r["competencia"][:4]), int(r["competencia"][5:])
                        novas = _linhas([r | {"folha": ""}], orgao, ano_r, mes_r, fonte, hoje)
                        out += [n for n in novas if not _repetida(n, out)]
    ultimos = sorted(publicados, reverse=True)
    resumo = {"consulta": "Servidores Ativos: " + "; ".join(n for _, n in entidades),
              "meses_publicados": len(ultimos[:meses]),
              "ultimo_mes": f"{ultimos[0][0]}-{ultimos[0][1]:02d}" if ultimos else "",
              "cargos": "; ".join(sorted({n.cargo.upper() for n in out}))}
    return out, resumo


def _do_orgao(cargo: str, orgao: dict) -> bool:
    m = mandato(cargo)
    return bool(m) and (m == "vereador") == (orgao["orgao"] == "camara")


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


_COLUNAS = {  # nome da coluna no portal (sem acento, maiúsculas) -> campo
    "NOME": "nome", "CARGO": "cargo", "TIPO DA FOLHA": "folha", "VINCULO EMPREGATICIO": "vinculo",
    "VINCULO": "vinculo", "VENCIMENTOS TOTAIS": "bruto", "TOTAL DE VENCIMENTOS": "bruto", "REMUNERACAO BRUTA": "bruto",
    "LIQUIDO": "liquido", "VALOR LIQUIDO": "liquido", "PROVENTOS": "proventos", "SALARIO BASE": "base",
}


def ler_tabela(pagina: str) -> list[dict]:
    """As linhas da tabela 'Salários por Colaborador' ({nome, cargo, folha, vinculo, bruto, liquido...})."""
    for tabela in re.findall(r"<table.*?</table>", pagina, re.S | re.I):
        linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", tabela, re.S | re.I)
        cab, out = None, []
        for tr in linhas:
            cel = [_texto(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
            chaves = [_COLUNAS.get(sem_acento(c)) for c in cel]
            if cab is None:
                if "nome" in chaves and "cargo" in chaves and ("bruto" in chaves or "liquido" in chaves):
                    cab = chaves
                    ver_colunas(cel, completo=True)   # o cabeçalho inteiro da tabela
                continue
            if len(cel) != len(cab) or sem_acento(cel[0]).startswith("TOTA"):
                continue
            out.append({k: v for k, v in zip(cab, cel) if k})
        if cab is not None:
            return out
    return []


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def app_do_link(link: str) -> str:
    """https://webapp1-x.cidade360.cloud/pronimtb/index.asp?... -> https://webapp1-x.cidade360.cloud/pronimtb

    Também aceita o Pronim TB em domínio próprio: http://177.72.80.6/pronimtb/index.asp -> http://177.72.80.6/pronimtb."""
    u = urllib.parse.urlsplit((link or "").strip())
    # O portal novo (transparenciabrasil-cidadao) mostra o Pronim antigo dentro de uma moldura: ?urlMenu=<endereço>.
    dentro = urllib.parse.parse_qs(u.query).get("urlMenu")
    if dentro and "cidade360.cloud" in dentro[0]:
        return app_do_link(dentro[0])
    pasta = u.path.strip("/").split("/")[0] if u.path.strip("/") else ""
    if not u.netloc.endswith("cidade360.cloud"):
        # O mesmo Pronim TB em servidor da prefeitura ou da Câmara (transparenciapm.montesclaros.mg.gov.br/pronimtb,
        # 177.72.80.6/pronimtb). O reCAPTCHA do "Gerar" também fica desligado nesses endereços (só liga em govbr.cloud).
        if u.netloc and pasta.lower().startswith("pronimtb"):
            return f"{u.scheme or 'http'}://{u.netloc}/{pasta}"
        raise SemConsulta(f"link fora da cidade360: {link}")
    if not pasta or pasta.lower().startswith("transparenciabrasil"):
        raise SemConsulta(f"portal cidade360 novo (sem Pronim TB), ainda sem robô: {link}")
    return f"https://{u.netloc}/{pasta}"


def escolher_entidades(entidades: list[tuple[str, str]], orgao: str, app: str,
                       municipio: str = "") -> list[tuple[str, str]]:
    """As entidades do órgão: a Câmara para 'camara'; a prefeitura (administração direta) para 'prefeitura'.

    O nome da cidade sai do nome da entidade antes de procurar "CÂMARA" ("PREFEITURA DE GENERAL CÂMARA")."""
    cidade = sem_acento(municipio).strip()
    nomes = [(c, n, sem_acento(n).replace(cidade, " ") if cidade else sem_acento(n)) for c, n in entidades
             if not _VELHA.search(sem_acento(n))]
    if orgao == "camara":
        achadas = [(c, n) for c, n, s in nomes if _CAMARA.search(s) and not re.search(r"ESTAGI", s)]
        if not achadas and re.search(r"_cm|(^|/)cm-", app, re.I):
            achadas = [(c, n) for c, n, s in nomes if not re.search(r"ESTAGI", s)]
        return achadas
    achadas = [(c, n) for c, n, s in nomes if _PREFEITURA.search(s) and not _CAMARA.search(s) and not _OUTRA.search(s)]
    return achadas or [(c, n) for c, n, s in nomes if not _CAMARA.search(s) and not _OUTRA.search(s)]


# Trechos de cargo pedidos ao portal, em grupos: o segundo grupo só se o primeiro não achar ninguém.
# [prefeitura, câmara]; "PRESIDENTE" acha o "PRESIDENTE DA CAMARA" que não traz "VEREADOR" no cargo.
_TERMOS = (
    (("PREFEIT",), ("POLITIC",)),
    (("VEREAD", "PRESIDENTE"), ("EDIL", "POLITIC")),
)


def _folha_mensal(folha: str) -> bool:
    """Fica a folha do mês; saem 13º, férias, rescisão e complementares (um eleito por mês)."""
    f = sem_acento(folha)
    return not f or bool(re.search(r"MENSAL|NORMAL", f)) and not re.search(r"COMPLEMENT|13|FERIAS|RESCIS", f)


def coletar(orgao: dict, meses: int, c: Cidade360 | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    app = app_do_link(orgao["link"])
    c = c or Cidade360(app)   # uma sessão por órgão: o filtro fica guardado nela
    try:
        todas = c.entidades()
    except PortalNovo as e:
        return coletar_novo(orgao, meses, Novo(e.publicacao, c.s))
    except SemConsulta as e:   # sem "Salários por Colaborador": tenta "Servidores/Empregados Ativos"
        try:
            return coletar_ativos(orgao, meses, c, app)
        except SemConsulta as e3:
            raise SemConsulta(f"{e}; {e3}") from None
    entidades = escolher_entidades(todas, orgao["orgao"], app, orgao.get("municipio", ""))
    if not entidades:
        raise SemConsulta(f"nenhuma entidade de {orgao['orgao']} na consulta: {'; '.join(n for _, n in todas)}")
    hoje = date.today().isoformat()
    fonte = f"{app}/{CONSULTA}"
    out, cargos, publicados = [], set(), set()
    for codigo, _nome in entidades:
        lista = c.meses(codigo)   # também grava a entidade na sessão
        publicados.update(lista)
        lista = lista[:meses]
        # Quais trechos de cargo trazem eleitos: testa no mês mais novo (ou no seguinte, se vier vazio) e usa só os
        # que deram certo nos outros meses. Cada busca leva de 1 a 20 s no portal, então primeiro os trechos de
        # costume e os outros só se nada aparecer.
        termos, inicio = [], 0
        for i, (ano, mes) in enumerate(lista[:2]):
            for grupo in _TERMOS[orgao["orgao"] == "camara"]:
                for termo in grupo:
                    novas = _linhas(c.buscar(codigo, ano, mes, termo), orgao, ano, mes, fonte, hoje)
                    if novas:
                        termos.append(termo)
                        out += [n for n in novas if not _repetida(n, out)]
                if termos:
                    break
            if termos:
                inicio = i + 1
                break
        for ano, mes in lista[inicio:] if termos else []:
            for termo in termos:
                novas = _linhas(c.buscar(codigo, ano, mes, termo), orgao, ano, mes, fonte, hoje)
                out += [n for n in novas if not _repetida(n, out)]
    cargos = sorted({n.cargo.upper() for n in out})
    ultimos = sorted(publicados, reverse=True)
    resumo = {"consulta": "; ".join(n for _, n in entidades), "meses_publicados": len(ultimos[:meses]),
              "ultimo_mes": f"{ultimos[0][0]}-{ultimos[0][1]:02d}" if ultimos else "", "cargos": "; ".join(cargos)}
    return out, resumo


def _repetida(n: Linha, ja: list[Linha]) -> bool:
    # O mesmo eleito pode vir em duas buscas ("VEREAD" e "PRESIDENTE" acham o "VEREADOR PRESIDENTE").
    return any(x.nome == n.nome and x.cargo == n.cargo and x.competencia == n.competencia and x.bruto == n.bruto
               and x.liquido == n.liquido for x in ja)


def _linhas(rs: list[dict], orgao: dict, ano: int, mes: int, fonte: str, hoje: str) -> list[Linha]:
    out = []
    for r in rs:
        cargo = (r.get("cargo") or "").strip()
        m = mandato(cargo)
        if not m or not _folha_mensal(r.get("folha", "")):
            continue
        if (m == "vereador") != (orgao["orgao"] == "camara"):
            continue   # vereador na linha da prefeitura (ou prefeito na da Câmara) é da outra linha do orgaos.csv
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="cidade360", mandato=m, nome=(r.get("nome") or "").strip(), cargo=cargo,
            competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("bruto")), liquido=_num(r.get("liquido")),
            situacao=(r.get("vinculo") or "").strip(), fonte=fonte, coletado_em=hoje))
    return out


# --- portal novo: <cidade>.cidade360.cloud/portal-transparencia (Astro + API REST em JSON) ---
#
# Alguns órgãos já migraram e o endereço do Pronim redireciona para cá. A página traz
# globalThis["__cidade360Publish"] = {"tenantId": "saogoncalo-cidade360", "restDomain": ..., "pathBase": ...}; a API:
#   GET  rest/entidades?consulta=servidores-ativos&tenant=T            -> {"dados": [{"valor", "nome", "padrao"}]}
#   GET  rest/competencia-padrao?consulta=servidores-ativos&tenant=T&entidade=E  -> {"competencia": "2026-10"}
#   POST rest/cargos?tenant=T  {"filtros": [entidade]}                 -> {"dados": [{"valor", "nome"}]}
#   POST rest/servidores-ativos?tenant=T {"pagina", "limite", "filtros": [entidade, competencia entre, cargo]}
#        -> {"totalRegistros", "dados": [{"nome", "cargo", "vinculo", "competencia", "vencimentosTotais",
#            "valorLiquido", "decimoTerceiro", ...}]}   (sem CPF)
# Um intervalo de meses vem numa chamada só, e os cargos vêm em lista (filtro "contidoEm"), então é rápido.


def publicacao_do_portal_novo(pagina: str) -> dict | None:
    m = re.search(r'__cidade360Publish"\]\s*=\s*(\{[^<]*?\})\s*[;<]', pagina)
    if not m:
        return None
    try:
        pub = json.loads(m.group(1))
    except ValueError:
        return None
    return pub if pub.get("tenantId") and pub.get("restDomain") else None


class Novo:
    LIMITE = 100

    def __init__(self, publicacao: dict, sessao: Sessao | None = None):
        self.t = publicacao["tenantId"]
        self.base = publicacao["restDomain"].rstrip("/") + "/" + (publicacao.get("pathBase") or
                                                                  "portal-transparencia").strip("/")
        self.s = sessao or Sessao()

    def api(self, caminho: str, corpo=None, **q):
        url = f"{self.base}/rest/{caminho}?" + urllib.parse.urlencode({**q, "tenant": self.t})
        st, texto = self.s.pedir(url, corpo=corpo)
        if st >= 400:
            raise ConnectionError(f"cidade360 novo {caminho}: {st} {texto[:150]!r}")
        return json.loads(texto or "null")

    def entidades(self) -> list[tuple[str, str]]:
        r = self.api("entidades", consulta="servidores-ativos") or {}
        return [(e["valor"], e.get("nome") or e["valor"]) for e in r.get("dados") or []]

    def competencia(self, entidade: str) -> str:
        r = self.api("competencia-padrao", consulta="servidores-ativos", entidade=entidade) or {}
        return r.get("competencia") or ""

    @staticmethod
    def _corpo(filtros, pagina=0, limite=0):
        return {"pagina": pagina, "limite": limite, "limiteOriginal": str(limite), "filtros": filtros, "ordem": []}

    def cargos(self, entidade: str) -> list[tuple[str, str]]:
        r = self.api("cargos", self._corpo([{"id": "entidade", "operador": "igual", "valor1": entidade}])) or {}
        return [(c["valor"], c.get("nome") or "") for c in r.get("dados") or []]

    def servidores(self, entidade: str, de: str, ate: str, cargos: list[str]) -> list[dict]:
        filtros = [{"id": "entidade", "operador": "igual", "valor1": entidade},
                   {"id": "competencia", "operador": "entre", "valor1": de, "valor2": ate},
                   {"id": "cargo", "operador": "contidoEm", "valor1": ",".join(cargos)}]
        out, pagina = [], 0
        while True:
            r = self.api("servidores-ativos", self._corpo(filtros, pagina, self.LIMITE)) or {}
            dados = r.get("dados") or []
            out += dados
            pagina += 1
            if not dados or len(out) >= (r.get("totalRegistros") or 0):
                return out


def _mes_menos(comp: str, n: int) -> str:
    ano, mes = int(comp[:4]), int(comp[5:7])
    i = ano * 12 + mes - 1 - n
    return f"{i // 12}-{i % 12 + 1:02d}"


def coletar_novo(orgao: dict, meses: int, n: Novo) -> tuple[list[Linha], dict]:
    todas = n.entidades()
    entidades = escolher_entidades(todas, orgao["orgao"], n.t, orgao.get("municipio", ""))
    if not entidades:
        raise SemConsulta(f"portal novo: nenhuma entidade de {orgao['orgao']}: {'; '.join(x for _, x in todas)}")
    hoje, fonte = date.today().isoformat(), f"{n.base}/servidores-ativos/"
    out, ultimo = [], ""
    for codigo, _nome in entidades:
        ate = n.competencia(codigo)
        if not re.fullmatch(r"\d{4}-\d{2}", ate):
            continue
        ultimo = max(ultimo, ate)
        cargos = [v for v, nome in n.cargos(codigo)
                  if (m := mandato(nome)) and (m == "vereador") == (orgao["orgao"] == "camara")]
        if not cargos:
            continue
        for r in n.servidores(codigo, _mes_menos(ate, meses - 1), ate, cargos):
            ver_colunas(r, completo=True)
            cargo = (r.get("cargo") or "").strip()
            m = mandato(cargo)
            comp = str(r.get("competencia") or "")[:7]
            if not m or (m == "vereador") != (orgao["orgao"] == "camara") or not re.fullmatch(r"\d{4}-\d{2}", comp):
                continue
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                orgao=orgao["orgao"], empresa="cidade360", mandato=m, nome=(r.get("nome") or "").strip(), cargo=cargo,
                competencia=comp, bruto=_num(r.get("vencimentosTotais")), liquido=_num(r.get("valorLiquido")),
                situacao=(r.get("vinculo") or "").strip(), fonte=fonte, coletado_em=hoje))
    comps = sorted({x.competencia for x in out}, reverse=True)
    resumo = {"consulta": "portal novo: " + "; ".join(x for _, x in entidades), "meses_publicados": len(comps),
              "ultimo_mes": ultimo, "cargos": "; ".join(sorted({x.cargo.upper() for x in out}))}
    return out, resumo
