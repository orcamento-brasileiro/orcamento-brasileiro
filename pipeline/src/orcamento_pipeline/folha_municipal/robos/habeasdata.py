"""Robô da Habeas Data (apps.habeasdata.com.br → transparencia-hd.com.br): prefeituras e Câmaras de Minas Gerais.

O link do PNTP (`apps.habeasdata.com.br/t_cam_abd_remun`) redireciona para o portal com o código do órgão:
`transparencia-hd.com.br/consulta/remuneracao/?cod_empre=100`. O portal é um só para todos os órgãos e guarda o
órgão escolhido na sessão (cookie), sem captcha e sem login:
1. `GET /consulta/remuneracao?cod_empre=N` abre a sessão do órgão e traz o formulário: anos, meses, departamentos,
   vínculos (texto livre de cada órgão: "AG.POLITICO", "CARGO ELETIVO", "Prefeito/Vice"...) e tipo de folha.
2. `GET /consulta/remuneracao/resultado?ano=AAAA&mes=&vinculo=V&folha=1` devolve a tabela (10 por página, `&page=N`)
   com Data Referência, Matrícula, Nome, Cargo, Admissão, Desligamento, Vínculo, Lotação, Carga Horária, Tipo de
   folha, Valor Bruto e (quase sempre) Valor Líquido. Com o mês "Sem Filtro" vem o ano todo, do mês mais novo ao
   mais velho.

O robô pede só os vínculos de agente político (os que têm POLITIC, ELETIV — não "SELETIVO" —, PREFEIT, VEREAD ou
PRESIDENTE no nome, menos os de conselheiro tutelar) e só a "Folha Mensal" (folha=1), para não somar 13º e férias ao
mês. Dentro deles guarda só prefeito, vice e vereadores (comum.mandato): "AG.POLITICO" também tem chefe de gabinete
e secretários. A janela é de `meses` meses corridos até o último mês publicado: mês sem folha no portal fica de fora
(a Câmara de Pedra Bonita não tem 2025 nem jan/2026). Em alguns órgãos (Guidoval) a coluna do líquido não aparece.
A tela não mostra CPF; matrícula e datas de admissão e desligamento não são guardadas.
"""

from __future__ import annotations

import difflib
import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:habeasdata.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

BASE = "https://transparencia-hd.com.br"
FORMULARIO = BASE + "/consulta/remuneracao?cod_empre={cod}"
RESULTADO = BASE + "/consulta/remuneracao/resultado"
FOLHA_MENSAL = "1"
MAX_PAGINAS = 150   # por ano e vínculo (10 linhas por página)

_VINCULO_POLITICO = re.compile(r"POLITIC|\bELETIV|PREFEIT|VEREAD|PRESIDENTE")   # \b: "SELETIVO" não
_NAO_POLITICO = re.compile(r"CONSELH|TUTELAR")
# Na Câmara, o vice-presidente da Mesa é vereador, mas "VICE PRESIDENTE CÂMARA" (Aguanil) não começa pelo nome do
# mandato e o comum.mandato não o reconhece. Só vale dentro dos vínculos de agente político, que são os pedidos.
_VICE_PRESIDENTE = re.compile(r"^\s*VICE[\s\-_.]*PRESIDENTE\b")


def mandato_hd(cargo: str, camara: bool) -> str | None:
    m = mandato(cargo)
    if not m and camara and _VICE_PRESIDENTE.search(sem_acento(cargo)):
        return "vereador"
    return m


class Sessao:
    """GET com cookie (o portal guarda o órgão na sessão), pausa entre chamadas e novas tentativas."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def destino(self, url: str) -> str:
        """Os endereços por onde um link passa até a página final (o código do órgão some no último pulo)."""
        caminho = [url]

        class Anota(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                caminho.append(newurl)
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        abridor = urllib.request.build_opener(Anota())
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
        try:
            with abridor.open(urllib.request.Request(url, headers=h), timeout=self.tempo):
                pass
        except urllib.error.HTTPError:
            pass
        return " ".join(caminho)

    def pedir(self, url: str) -> tuple[int, str, str]:
        """(status, endereço final depois dos redirecionamentos, página)."""
        h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self.abridor.open(urllib.request.Request(url, headers=h), timeout=self.tempo) as r:
                    return r.status, r.geturl(), r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, url, e.read().decode("utf-8", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- leitura do HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def codigo(url: str) -> str | None:
    m = re.search(r"[?&]cod_empre=(\d+)", url or "")
    return m.group(1) if m else None


def opcoes(pagina: str, nome: str) -> list[str]:
    """As opções de um <select name=...> (o valor, ou o texto quando não há valor), sem a "Sem Filtro"."""
    m = re.search(r'<select\b[^>]*\bname="' + re.escape(nome) + r'"[^>]*>(.*?)</select>', pagina, re.S | re.I)
    if not m:
        return []
    out = []
    for attrs, texto in re.findall(r"<option\b([^>]*)>(.*?)</option>", m.group(1), re.S | re.I):
        v = re.search(r'value="([^"]*)"', attrs)
        valor = html.unescape(v.group(1)).strip() if v else _texto(texto)
        if valor and valor not in out:
            out.append(valor)
    return out


def vinculos_politicos(pagina: str) -> list[str]:
    return [v for v in opcoes(pagina, "vinculo")
            if _VINCULO_POLITICO.search(sem_acento(v)) and not _NAO_POLITICO.search(sem_acento(v))]


def nome_do_orgao(pagina: str) -> str:
    m = re.search(r"<h5>(.*?)</h5>", pagina, re.S)
    return _texto(m.group(1)) if m else ""


def _so_letras(s: str) -> str:
    return re.sub(r"[^A-Z]", "", sem_acento(s))


def confere(nome: str, orgao: dict) -> bool:
    """O órgão aberto é o desta linha do orgaos.csv? (Câmara/Prefeitura e o nome da cidade no fim do nome.)"""
    n = sem_acento(nome)
    if not n:
        return True   # sem nome na página: não dá para conferir, segue
    camara = "CAMARA" in n or "LEGISLATIV" in n
    return camara == (orgao["orgao"] == "camara") and _tem_cidade(_so_letras(orgao["municipio"]), _so_letras(n))


def _tem_cidade(cidade: str, nome: str) -> bool:
    """A cidade está no nome, aceitando uma letra trocada, a mais ou a menos (a Prefeitura de Abadia dos Dourados se
    chama "Prefeitura Municipal De Abadias Dos Dourados" no portal)."""
    if cidade in nome:
        return True
    if len(cidade) < 8:
        return False
    for tam in (len(cidade) - 1, len(cidade) + 1):
        for i in range(max(0, len(nome) - tam) + 1):
            if difflib.SequenceMatcher(None, cidade, nome[i:i + tam]).ratio() >= 0.94:
                return True
    return False


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace("\xa0", "").strip()
    if not re.fullmatch(r"-?[\d.]+(,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _chave_coluna(th: str) -> str:
    t = sem_acento(_texto(th))
    for chave, pal in (("referencia", "REFERENCIA"), ("nome", "NOME"), ("cargo", "CARGO"), ("vinculo", "VINCULO"),
                       ("tipo", "TIPO"), ("bruto", "BRUTO"), ("liquido", "LIQUIDO")):
        if pal in t:
            return chave
    return ""


def linhas_da_tabela(pagina: str) -> list[dict]:
    """As linhas da tabela de resultado: competência (AAAA-MM), nome, cargo, vínculo, tipo de folha, bruto e
    líquido. Matrícula, datas, lotação e carga horária são descartadas aqui."""
    m = re.search(r"<thead>(.*?)</thead>", pagina, re.S | re.I)
    if not m:
        return []
    colunas = [_chave_coluna(th) for th in re.findall(r"<th\b[^>]*>(.*?)</th>", m.group(1), re.S | re.I)]
    out = []
    for tr in re.finditer(r"<tr\b([^>]*\bname=['\"]details['\"][^>]*)>(.*?)</tr>", pagina, re.S | re.I):
        tds = [_texto(td) for td in re.findall(r"<td\b[^>]*>(.*?)</td>", tr.group(2), re.S | re.I)]
        d = {c: tds[i] for i, c in enumerate(colunas) if c and i < len(tds)}
        ref = re.search(r'data-data_ref="(\d{4})-(\d{2})', tr.group(1))
        if ref:
            comp = f"{ref.group(1)}-{ref.group(2)}"
        elif (r := re.fullmatch(r"(\d{2})/(\d{4})", d.get("referencia", ""))):
            comp = f"{r.group(2)}-{r.group(1)}"
        else:
            continue
        out.append({"competencia": comp, "nome": d.get("nome", ""), "cargo": d.get("cargo", ""),
                    "vinculo": d.get("vinculo", ""), "tipo": d.get("tipo", ""),
                    "bruto": _num(d.get("bruto", "")), "liquido": _num(d.get("liquido", ""))})
    return out


def _antes(competencia: str, n: int) -> str:
    """O mês `n` meses antes de AAAA-MM."""
    a, m = int(competencia[:4]), int(competencia[5:7])
    i = a * 12 + (m - 1) - n
    return f"{i // 12}-{i % 12 + 1:02d}"


def tem_proxima(pagina: str, n: int) -> bool:
    return bool(re.search(rf"[?&;]page={n + 1}\b", pagina))


# --- coleta ---

def _url_resultado(ano: str, vinculo: str, pagina: int) -> str:
    q = {"ano": ano, "mes": "", "departamento": "", "vinculo": vinculo, "folha": FOLHA_MENSAL, "funcionario": ""}
    if pagina > 1:
        q["page"] = str(pagina)
    return RESULTADO + "?" + urllib.parse.urlencode(q)


def abrir(s: Sessao, orgao: dict) -> tuple[str, str]:
    """Segue o link do PNTP até o código do órgão e abre o formulário (a sessão fica com o órgão). (código, página)"""
    link = (orgao.get("link") or "").strip()
    cod = codigo(link)
    if not cod:
        caminho = s.destino(link)
        cod = codigo(caminho)
        if not cod:
            raise SemConsulta(f"o link {link} não leva a um órgão do portal da Habeas Data ({caminho})")
    st, _, pagina = s.pedir(FORMULARIO.format(cod=cod))
    if st >= 400:
        raise ConnectionError(f"Habeas Data cod_empre={cod}: {st}")
    if 'name="vinculo"' not in pagina:
        raise SemConsulta(f"cod_empre={cod}: a página de remuneração não tem o formulário de consulta")
    nome = nome_do_orgao(pagina)
    if not confere(nome, orgao):
        raise SemConsulta(f"cod_empre={cod} é de outro órgão: {nome}")
    return cod, pagina


def coletar(orgao: dict, meses: int, s: Sessao | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    s = s or Sessao()
    cod, form = abrir(s, orgao)
    vinculos = vinculos_politicos(form)
    if not vinculos:
        raise SemConsulta(f"cod_empre={cod}: nenhum vínculo de agente político no filtro "
                          f"({', '.join(opcoes(form, 'vinculo'))})")
    anos = sorted((a for a in opcoes(form, "ano") if a.isdigit()), reverse=True)[:3]
    resumo = {"consulta": f"cod_empre={cod}; vínculos: {', '.join(vinculos)}", "ultimo_mes": "",
              "meses_publicados": 0, "cargos": ""}

    # Do ano mais novo para trás, até cobrir a janela de `meses` meses que termina no último mês publicado.
    linhas: list[dict] = []
    inicio = None   # o primeiro mês da janela (AAAA-MM)
    for ano in anos:
        if inicio and ano < inicio[:4]:
            break
        for v in vinculos:
            for n in range(1, MAX_PAGINAS + 1):
                st, _, pagina = s.pedir(_url_resultado(ano, v, n))
                if st >= 400:
                    raise ConnectionError(f"Habeas Data cod_empre={cod} {ano} {v} página {n}: {st}")
                linhas += [r for r in linhas_da_tabela(pagina) if r["competencia"].startswith(ano)]
                if not tem_proxima(pagina, n):
                    break
        if linhas and not inicio:
            inicio = _antes(max(r["competencia"] for r in linhas), meses - 1)

    if not linhas:
        return [], resumo
    publicados = sorted({r["competencia"] for r in linhas if r["competencia"] >= inicio}, reverse=True)
    resumo["ultimo_mes"] = publicados[0]
    resumo["meses_publicados"] = len(publicados)
    hoje = date.today().isoformat()
    fonte = FORMULARIO.format(cod=cod)
    out, cargos, vistos = [], set(), set()
    for r in linhas:
        mand = mandato_hd(r["cargo"], orgao["orgao"] == "camara")
        if not mand or r["competencia"] not in publicados:
            continue
        chave = (r["competencia"], r["nome"], r["cargo"], r["bruto"], r["liquido"])
        if chave in vistos:   # a mesma linha em dois vínculos pedidos
            continue
        vistos.add(chave)
        cargos.add(r["cargo"])
        out.append(Linha(
            ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
            municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="habeasdata", mandato=mand,
            nome=r["nome"], cargo=r["cargo"], competencia=r["competencia"], bruto=r["bruto"],
            liquido=r["liquido"], situacao=r["vinculo"], fonte=fonte, coletado_em=hoje))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
