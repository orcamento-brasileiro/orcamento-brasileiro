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
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:cidade360.cloud",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
CONSULTA = "index.asp?acao=4&item=5"    # Gestão de Pessoas > Salários por Colaborador

_CAMARA = re.compile(r"CAMARA|LEGISLATIV")
_PREFEITURA = re.compile(r"MUNICIPIO|PREFEITURA|^PM\b|PODER EXECUTIVO|ADMINISTRACAO DIRETA")
_OUTRA = re.compile(r"ESTAGI|FUNDO|PREVID|INSTITUTO|AUTARQ|SAAE|DAE\b|CONSORCIO|HOSPITAL|FUNDACAO|RPPS|IPREM|"
                    r"SERVICO|AGUA|ESGOTO|COMPANHIA|EMPRESA|PENSION|INATIV|APOSENT")


class Sessao(Http):
    """comum.Http com cookies e formulário (o Pronim guarda o filtro na sessão ASP)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        self._abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        dados = urllib.parse.urlencode(form, encoding="cp1252").encode() if form is not None else None
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        if dados is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("cp1252", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("cp1252", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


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
        pagina = self._pedir(CONSULTA)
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
                continue
            if len(cel) != len(cab) or sem_acento(cel[0]).startswith("TOTA"):
                continue
            out.append({k: v for k, v in zip(cab, cel) if k})
        if cab is not None:
            return out
    return []


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def app_do_link(link: str) -> str:
    """https://webapp1-x.cidade360.cloud/pronimtb/index.asp?... -> https://webapp1-x.cidade360.cloud/pronimtb"""
    u = urllib.parse.urlsplit((link or "").strip())
    # O portal novo (transparenciabrasil-cidadao) mostra o Pronim antigo dentro de uma moldura: ?urlMenu=<endereço>.
    dentro = urllib.parse.parse_qs(u.query).get("urlMenu")
    if dentro and "cidade360.cloud" in dentro[0]:
        return app_do_link(dentro[0])
    if not u.netloc.endswith("cidade360.cloud"):
        raise SemConsulta(f"link fora da cidade360: {link}")
    pasta = u.path.strip("/").split("/")[0] if u.path.strip("/") else ""
    if not pasta or pasta.lower().startswith("transparenciabrasil"):
        raise SemConsulta(f"portal cidade360 novo (sem Pronim TB), ainda sem robô: {link}")
    return f"https://{u.netloc}/{pasta}"


def escolher_entidades(entidades: list[tuple[str, str]], orgao: str, app: str) -> list[tuple[str, str]]:
    """As entidades do órgão: a Câmara para 'camara'; a prefeitura (administração direta) para 'prefeitura'."""
    nomes = [(c, n, sem_acento(n)) for c, n in entidades]
    if orgao == "camara":
        achadas = [(c, n) for c, n, s in nomes if _CAMARA.search(s) and not re.search(r"ESTAGI", s)]
        if not achadas and re.search(r"_cm", app, re.I):
            achadas = [(c, n) for c, n, s in nomes if not re.search(r"ESTAGI", s)]
        return achadas
    achadas = [(c, n) for c, n, s in nomes if _PREFEITURA.search(s) and not _CAMARA.search(s) and not _OUTRA.search(s)]
    return achadas or [(c, n) for c, n, s in nomes if not _CAMARA.search(s) and not _OUTRA.search(s)]


def _folha_mensal(folha: str) -> bool:
    """Fica a folha do mês; saem 13º, férias, rescisão e complementares (um eleito por mês)."""
    f = sem_acento(folha)
    return not f or bool(re.search(r"MENSAL|NORMAL", f)) and not re.search(r"COMPLEMENT|13|FERIAS|RESCIS", f)


def coletar(orgao: dict, meses: int, c: Cidade360 | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    app = app_do_link(orgao["link"])
    c = c or Cidade360(app)   # uma sessão por órgão: o filtro fica guardado nela
    todas = c.entidades()
    entidades = escolher_entidades(todas, orgao["orgao"], app)
    if not entidades:
        raise SemConsulta(f"nenhuma entidade de {orgao['orgao']} na consulta: {'; '.join(n for _, n in todas)}")
    hoje = date.today().isoformat()
    fonte = f"{app}/{CONSULTA}"
    out, cargos, publicados = [], set(), set()
    for codigo, _nome in entidades:
        lista = c.meses(codigo)   # também grava a entidade na sessão
        publicados.update(lista)
        lista = lista[:meses]
        # Quais trechos de cargo trazem eleitos: testa todos no mês mais novo (ou no seguinte, se vier vazio) e usa
        # só os que deram certo nos outros meses.
        termos, inicio = [], 0
        for i, (ano, mes) in enumerate(lista[:2]):
            for termo in BUSCA_CARGOS:
                rs = c.buscar(codigo, ano, mes, termo)
                novas = _linhas(rs, orgao, ano, mes, fonte, hoje)
                if novas:
                    termos.append(termo)
                    out += [n for n in novas if not _repetida(n, out)]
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
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
            orgao=orgao["orgao"], empresa="cidade360", mandato=m, nome=(r.get("nome") or "").strip(), cargo=cargo,
            competencia=f"{ano}-{mes:02d}", bruto=_num(r.get("bruto")), liquido=_num(r.get("liquido")),
            situacao=(r.get("vinculo") or "").strip(), fonte=fonte, coletado_em=hoje))
    return out
