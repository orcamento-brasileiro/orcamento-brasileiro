"""Robô do GW Transparência (<órgão>.gwtransparencia.com.br): Câmaras e prefeituras do leste de Minas Gerais.

Cada órgão tem o seu subdomínio (cmalvarenga, pmcoroaci...). O portal é PHP com tabelas DataTables que pedem os dados
a uma API JSON, sem captcha nem login para a consulta (o "Login" do cabeçalho é a área do servidor, que não usamos):

1. `GET /folha-pagamento` abre a sessão (cookie) e traz o filtro de cargo (`<select name="cargo">`, com todos os
   cargos da folha) e o exercício em consulta (`<select id="exercicio">`).
2. `POST /api/Orgao` com `metodo=SETAR_EXERCICIO&ano=AAAA` troca o exercício da sessão (é o que o seletor do
   cabeçalho faz). A folha só mostra os meses do exercício da sessão.
3. `POST /api/SicomFolhaPagamento` com `metodo=CRUD_DT`, os parâmetros do DataTables (start, length, order) e
   `filtro[cargo]`, `filtro[tipo]=M` (folha mensal; D é o 13º) devolve as linhas da folha do SICOM-TCE/MG: mês
   (`dataReferencia`), nome, cargo, bruto, descontos e líquido. O CPF vem mascarado (`pessoa.docTxt`) e não é lido.
   Sem as colunas `columns[i][data]` que a tela manda, a API responde 500; mandamos só as duas primeiras.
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

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:gwtransparencia.com.br",)
DOMINIO = "gwtransparencia.com.br"
POR_PAGINA = 500
ANOS_ATRAS = 3   # exercícios antes do atual que ainda tentamos, se faltarem meses


class Sessao(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie de sessão (o exercício escolhido fica na sessão)."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/json,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h |= {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"}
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
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def raiz(link: str) -> str:
    """https://<órgão>.gwtransparencia.com.br a partir do link do PNTP (/servidores, /, /folha-pagamento...)."""
    host = urllib.parse.urlsplit((link or "").strip()).netloc.lower()
    if not host.endswith("." + DOMINIO):
        raise SemConsulta(f"link fora do GW Transparência: {link}")
    return "https://" + host


def _num(v) -> float | None:
    try:
        return round(float(v), 2) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _opcoes(pagina: str, nome: str, por: str = "name") -> list[tuple[str, bool]]:
    """[(valor, selecionado)] de um <select name=... > (ou id=...) da página."""
    m = re.search(rf'<select[^>]*\b{por}="{nome}"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return []
    return [(html.unescape(v).strip(), "selected" in resto)
            for v, resto in re.findall(r'<option value="([^"]*)"([^>]*)>', m.group(1)) if v.strip()]


def mandato_do_cargo(cargo: str, camara: bool) -> str | None:
    """O mandato pelo nome do cargo. Na Câmara, a Mesa às vezes vem sem a palavra vereador ("PRESIDENTE DO
    LEGISLATIVO", "VICE PRESIDENTE", "PRESIDENTE - VEREADOR", "PRESIDENTE DA CAM") e "AGENTE POLITICO" sozinho:
    lá só os vereadores têm esses cargos. Na prefeitura não vale (presidente de autarquia, de conselho...)."""
    m = mandato(cargo)
    if m or not camara:
        return m
    c = sem_acento(cargo)
    if re.match(r"\s*(VICE[\s\-_.]*)?PRESIDENTE\b|\s*AGENTE\s+POLITICO\b", c):
        return "vereador"
    return None


def _form_folha(cargo: str, inicio: int, tamanho: int) -> dict:
    d = {"draw": "1", "metodo": "CRUD_DT", "start": str(inicio), "length": str(tamanho),
         "search[value]": "", "search[regex]": "false",
         "order[0][column]": "1", "order[0][dir]": "desc", "order[0][name]": ""}
    for i, c in enumerate(["codVinculoPessoa", "dataReferencia"]):
        d |= {f"columns[{i}][data]": c, f"columns[{i}][name]": "", f"columns[{i}][searchable]": "true",
              f"columns[{i}][orderable]": "true", f"columns[{i}][search][value]": "",
              f"columns[{i}][search][regex]": "false"}
    for k, v in (("codVinculoPessoa", ""), ("tipo", "M"), ("nomeServidor", ""), ("cargo", cargo), ("faixaSalarial", "")):
        d[f"filtro[{k}]"] = v
    return d


class Portal:
    """Uma sessão aberta no portal de um órgão."""

    def __init__(self, base: str, s: Sessao | None = None):
        self.base, self.s = base, s or Sessao()
        self.pagina = self._abrir()
        if 'name="cargo"' not in self.pagina:
            raise SemConsulta("a página da folha de pagamento não tem o filtro de cargo")
        anos = _opcoes(self.pagina, "exercicio", "id")
        self.anos = sorted({int(v) for v, _ in anos if v.isdigit()}, reverse=True)
        self.ano = next((int(v) for v, sel in anos if sel and v.isdigit()), self.anos[0] if self.anos else None)

    def _abrir(self) -> str:
        st, pag = self.s.pedir(self.base + "/folha-pagamento")
        if st != 200:
            raise ConnectionError(f"{self.base}/folha-pagamento: {st}")
        return pag

    def cargos(self) -> list[str]:
        return [v for v, _ in _opcoes(self.pagina, "cargo")]

    def exercicio(self, ano: int) -> None:
        """Troca o exercício da sessão e relê a página (a lista de cargos pode mudar com o ano)."""
        if ano == self.ano:
            return
        st, r = self.s.pedir(self.base + "/api/Orgao", {"ano": str(ano), "metodo": "SETAR_EXERCICIO"})
        try:
            ok = st == 200 and json.loads(r).get("status")
        except ValueError:
            ok = False
        if not ok:
            raise ConnectionError(f"{self.base}/api/Orgao: não trocou o exercício para {ano} ({st} {r[:120]!r})")
        self.ano = ano
        self.pagina = self._abrir()

    def folha(self, cargo: str) -> list[dict]:
        """As linhas da folha mensal do exercício da sessão com esse cargo, todas as páginas."""
        out, inicio = [], 0
        while True:
            st, r = self.s.pedir(self.base + "/api/SicomFolhaPagamento", _form_folha(cargo, inicio, POR_PAGINA))
            if st != 200:
                raise ConnectionError(f"{self.base}/api/SicomFolhaPagamento: {st} {r[:120]!r}")
            j = json.loads(r)
            dados = j.get("data") or []
            out += dados
            inicio += len(dados)
            if not dados or inicio >= int(j.get("recordsFiltered") or 0):
                return out


def _linha_util(r: dict, cargo_filtro: str) -> dict:
    """Só o que guardamos: nada de CPF (pessoa.docTxt), matrícula ou data de admissão."""
    pessoa = r.get("pessoa") or {}
    vinculo = str(r.get("codVinculoPessoa") or "")
    # Às vezes a linha da folha vem sem o cadastro da pessoa (o portal também mostra sem nome): fica a matrícula,
    # para dois sem nome no mesmo mês não parecerem a mesma pessoa.
    nome = (pessoa.get("nome") or r.get("pessoaNome") or "").strip() or f"(sem nome no portal, matrícula {vinculo})"
    return {"nome": nome,
            "cargo": (r.get("dscCargo") or cargo_filtro or "").strip(),
            "competencia": str(r.get("dataReferencia") or "")[:7],
            "tipo": r.get("txtIndTipoPagamento") or r.get("indTipoPagamento") or "",
            "bruto": _num(r.get("vlrRemuneracaoBruta")), "liquido": _num(r.get("vlrRemuneracaoLiquida")),
            "vinculo": vinculo}


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = raiz(orgao["link"])
    p = portal or Portal(base)
    camara = orgao.get("orgao") == "camara"
    achados: list[dict] = []
    vistos: set = set()
    meses_vistos: set[str] = set()
    inicio = p.ano or date.today().year
    for ano in range(inicio, inicio - ANOS_ATRAS - 1, -1):
        if len(meses_vistos) >= meses:
            break
        if p.anos and ano not in p.anos:
            continue
        p.exercicio(ano)
        for cargo in p.cargos():
            m = mandato_do_cargo(cargo, camara)
            if not m:
                continue
            for r in p.folha(cargo):
                ln = _linha_util(r, cargo)
                # O cargo da linha decide; o do filtro só quando a linha vem sem cargo (o filtro pode ser por
                # trecho: "VEREADOR" traria "VIGIA CAMARA DOS VEREADORES").
                m2 = mandato_do_cargo(ln["cargo"], camara)
                if not m2:
                    continue
                # "VEREADOR" também traz "VEREADOR PRESIDENTE": a mesma linha só uma vez.
                chave = (ln["vinculo"], ln["nome"], ln["competencia"], ln["tipo"], ln["bruto"], ln["liquido"])
                if not re.fullmatch(r"\d{4}-\d{2}", ln["competencia"]) or chave in vistos:
                    continue
                vistos.add(chave)
                meses_vistos.add(ln["competencia"])
                achados.append(ln | {"mandato": m2})
    # Sem cargo de mandato na lista ou sem linhas deles, `out` fica vazio e o estado vira "sem-eleitos".
    ultimos = sorted(meses_vistos, reverse=True)[:meses]
    quero = set(ultimos)
    hoje = date.today().isoformat()
    out = [Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="gwtransparencia", mandato=ln["mandato"], nome=ln["nome"],
                 cargo=ln["cargo"], competencia=ln["competencia"], bruto=ln["bruto"], liquido=ln["liquido"],
                 situacao=ln["tipo"], fonte=base + "/folha-pagamento", coletado_em=hoje)
           for ln in achados if ln["competencia"] in quero]
    resumo = {"consulta": base + "/folha-pagamento", "meses_publicados": len(ultimos),
              "ultimo_mes": ultimos[0] if ultimos else "",
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
