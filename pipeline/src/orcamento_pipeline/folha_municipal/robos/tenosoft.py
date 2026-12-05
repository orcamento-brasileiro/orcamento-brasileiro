"""Robô da Tenosoft (cloud.tenosoft.com.br/portal): prefeituras e Câmaras de Pernambuco.

O portal é um sistema Scriptcase com sessão (cookie PHPSESSID), sem captcha e sem login:
1. `pt_conexao/pt_conexao.php?appURL=fol2_RemuneracaoNominalServidor&entidade=<código>` põe o órgão na sessão.
   O código vem do link do PNTP (`entidade=482`), do site do órgão ou da lista de órgãos da cidade
   (`cloud.tenosoft.com.br/transparencia/pe/<cidade>/`, que mostra um cartão por órgão ou leva direto a um só).
2. `fol2_RemuneracaoNominalServidor.php` (GET) mostra o filtro: anos, meses do ano mais novo, tipo de folha
   (Normal, 13º, Extra) e a lista de cargos com código ("00155001 - PREFEITO").
3. Os meses de outro ano vêm de `nmgp_opcao=ajax_refresh_field` (JSON), como o navegador faz ao trocar o ano.
4. A busca é um POST do formulário (`nmgp_opcao=busca`, ano, mês, tipo de folha, cargo) seguido de
   `nmgp_opcao=pesq`, que devolve a tabela em HTML (20 linhas por página; `muda_qt_linhas` mostra todas).

Só os cargos de mandato são pedidos (um pedido por cargo e mês) e só a folha "Normal" (a mensal): o 13º e a folha
"Extra" ficam de fora. A tabela traz uma chave com o CPF do servidor (atributo `data-chave-servidor`): o robô lê só os
campos de nome, cargo e valores e nunca guarda essa chave.
"""

from __future__ import annotations

import difflib
import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:tenosoft.com.br",)   # valores da coluna `empresa` do orgaos.csv que este robô atende
PORTAL = "https://cloudlet.tenosoft.com.br/portal/"
APP = "fol2_RemuneracaoNominalServidor"
CIDADE = "https://cloud.tenosoft.com.br/transparencia/{uf}/{cidade}/"
FONTE = "https://cloud.tenosoft.com.br/portal/pt_conexao/pt_conexao.php?appURL=" + APP + "&entidade={entidade}"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


class Sessao:
    """GET e POST de formulário com cookie, pausa entre chamadas e novas tentativas (o comum.Http só manda JSON e
    não guarda cookie, e o Scriptcase precisa dos dois)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 2, tempo: int = 20):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, str]:
        """(status, corpo, endereço final depois dos redirecionamentos)."""
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        h = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read().decode("utf-8", "replace"), r.url
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("utf-8", "replace"), url
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


# --- leitura do HTML do Scriptcase ---

def opcoes(pagina: str, campo: str) -> list[tuple[str, str]] | None:
    """[(valor, rótulo)] de um <select name=campo>; None se o campo não existir."""
    m = re.search(r'<select[^>]*\bname="%s"[^>]*>(.*?)</select>' % re.escape(campo), pagina, re.S | re.I)
    if not m:
        return None
    return [(html.unescape(v), html.unescape(t).strip())
            for v, t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', m.group(1), re.I)]


def nome_do_cargo(rotulo: str) -> str:
    """'00155001 - PREFEITO' -> 'PREFEITO'; '00122176 - 122176 ASSESSOR ...' -> 'ASSESSOR ...'."""
    return re.sub(r"^\s*\w*\d\w*\s+-\s+(\d+\s+)?", "", rotulo).strip()


def limpar_cargo(cargo: str) -> str:
    """Tira o que alguns órgãos põem antes do nome: '01 PREFEITO' (Arcoverde), 'AVICE-PREFEITO' (Bodocó),
    'CVEREADOR' (Câmara de Olinda): uma letra de ordenação colada no nome; '001PREFEITO', '01-PREFEITO'."""
    c = re.sub(r"^\s*\d+[\s\-]*(?=[A-Z])", "", cargo, flags=re.I).strip()
    return re.sub(r"^[A-Z](?=(PREFEIT|VICE|VEREAD))", "", c, flags=re.I)


# Na Câmara, a Mesa pode ter cargo próprio (Buíque: "PRESIDENTE", "1. SECRETARIO", "2. VICE-PRESIDENTE"): são
# vereadores. Só o nome inteiro vale; "SECRETARIO" sozinho ou "SECRETARIO ADMINISTRATIVO" são servidores.
_ORDEM = r"(\d+\s*[\.ºª°O]?\s*|PRIMEIR[OA]\s+|SEGUND[OA]\s+|TERCEIR[OA]\s+|QUART[OA]\s+)"
_MESA = re.compile(r"^(PRESIDENTE|VICE[\s\-]*PRESIDENTE|" + _ORDEM + r"(VICE[\s\-]*PRESIDENTE|SECRETARI[OA]))"
                   r"(\s+DA\s+(CAMARA|MESA)(\s+DIRETORA)?)?\s*(\(A\))?$")


def mandato_do_cargo(cargo: str, camara: bool = False) -> str | None:
    """comum.mandato, aceitando também 'AGENTE POLITICO (PREFEITO)', '01 PREFEITO' e 'AVICE-PREFEITO'; na Câmara,
    também os cargos da Mesa ('PRESIDENTE', '1. SECRETARIO')."""
    c = limpar_cargo(cargo)
    m = mandato(c)
    if m:
        return m
    if camara and (_MESA.match(sem_acento(cargo).strip()) or _MESA.match(sem_acento(c))):
        return "vereador"
    dentro = re.match(r"^\s*AGENTE\s+POLITICO\W+(.*)", sem_acento(c))
    return mandato(dentro.group(1)) if dentro else None


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def cabecalho(pagina: str) -> str:
    """O nome do órgão no topo do filtro ('CÂMARA MUNICIPAL DE VEREADORES DE ARCOVERDE')."""
    m = re.search(r'scFilterHeaderFont"><span>(.*?)(<br|</span>)', pagina, re.S | re.I)
    return _texto(m.group(1)) if m else ""


def linhas_da_tabela(pagina: str) -> tuple[list[dict], int]:
    """As linhas da grade ({campo: texto}, só os campos <span id="id_sc_field_<campo>_<n>">) e o total ('de N')."""
    por_linha: dict[int, dict] = {}
    for campo, n, valor in re.findall(r'<span id="id_sc_field_([a-z0-9_]+?)_(\d+)"[^>]*>(.*?)</span>', pagina,
                                      re.S | re.I):
        por_linha.setdefault(int(n), {})[campo.lower()] = _texto(valor)
    total = re.search(r"\[\s*\d+\s+a\s+\d+\s+de\s+(\d+)\s*\]", _texto(pagina))
    linhas = [por_linha[n] for n in sorted(por_linha)]
    return linhas, int(total.group(1)) if total else len(linhas)


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


# --- achar o código do órgão (entidade) ---

def _eh_camara(nome: str) -> bool:
    return bool(re.search(r"\bCAMARA\b|LEGISLATIV|VEREADORES", sem_acento(nome)))


def confere(orgao: dict, nome: str) -> bool:
    """O órgão da sessão é o do orgaos.csv? (Câmara com Câmara, prefeitura com o resto e a cidade no nome.)"""
    if not nome:
        return False
    cidade = re.sub(r"[^A-Z]", "", sem_acento(orgao["municipio"]))
    if cidade and not _parecido(cidade, re.sub(r"[^A-Z]", "", sem_acento(nome))):
        return False
    return _eh_camara(nome) == (orgao["orgao"] == "camara")


def _parecido(cidade: str, nome: str) -> bool:
    """A cidade está no nome do órgão, aceitando grafia um pouco diferente ('LAGOA DO ITAENGA', 'SAO CAETANO')."""
    if cidade in nome:
        return True
    n = len(cidade)
    return any(difflib.SequenceMatcher(None, cidade, nome[i:i + n]).ratio() >= 0.85
               for i in range(max(1, len(nome) - n + 1)))


def slug(municipio: str) -> str:
    return re.sub(r"[^a-z]", "", sem_acento(municipio).lower())


class Tenosoft:
    def __init__(self, sessao: Sessao | None = None):
        self.s = sessao or Sessao()

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str, str]:
        return self.s.pedir(url, form)

    def _seguir(self, url: str) -> tuple[str, str]:
        """GET seguindo também o redirecionamento por JavaScript (cloud -> cloudlet). (corpo, endereço final)"""
        for _ in range(4):
            st, corpo, final = self.pedir(url)
            if st >= 400:
                return "", final
            m = re.search(r"window\.location\s*=\s*'([^']+)'", corpo)
            if not m or len(corpo) > 3000:
                return corpo, final
            url = m.group(1)
        return corpo, url

    def candidatos(self, orgao: dict) -> list[int]:
        """Códigos de entidade possíveis, na ordem: link do PNTP, site, lista de órgãos da cidade no portal."""
        out: list[int] = []
        for campo in ("link", "site"):
            out += [int(x) for x in re.findall(r"entidade=(\d+)", orgao.get(campo) or "")]
        if out:
            return list(dict.fromkeys(out))
        corpo, final = self._seguir(CIDADE.format(uf=orgao["uf"].lower(), cidade=slug(orgao["municipio"])))
        m = re.search(r"entidade=(\d+)", final)
        if m:  # a cidade tem um órgão só e o portal leva direto a ele
            out.append(int(m.group(1)))
        cartoes = re.findall(r'<a class="entidade-card" href="[^"]*entidade=(\d+)"(.*?)</a>', corpo, re.S)
        bons = [int(e) for e, txt in cartoes if _eh_camara(_texto(txt)) == (orgao["orgao"] == "camara")]
        out += bons
        site = orgao.get("site") or ""
        if not out and site:  # o site do órgão costuma ter um link para o portal com o código
            st, corpo, _ = self.pedir(site if site.startswith("http") else "https://" + site)
            if st < 400:
                out += [int(x) for x in re.findall(r"tenosoft[^\"'<> ]*?entidade=(\d+)", corpo)]
        return list(dict.fromkeys(out))

    def abrir(self, entidade: int) -> str:
        """Põe a entidade na sessão e devolve a página do filtro."""
        self.pedir(PORTAL + f"pt_conexao/pt_conexao.php?appURL={APP}&entidade={entidade}")
        st, pagina, _ = self.pedir(PORTAL + f"{APP}/{APP}.php")
        if st >= 400:
            raise ConnectionError(f"Tenosoft {APP}: {st}")
        if "erro durante a conex" in pagina and "banco de dados" in pagina:
            raise ConnectionError(f"entidade {entidade}: o portal da Tenosoft dá erro de banco de dados")
        return pagina

    def achar(self, orgao: dict) -> tuple[int, str]:
        cands = self.candidatos(orgao)
        if not cands:
            raise SemConsulta("sem código de entidade da Tenosoft (link, site e lista da cidade)")
        vistos = []
        for e in cands:
            pagina = self.abrir(e)
            nome = cabecalho(pagina)
            vistos.append(f"{e}={nome or '?'}")
            if 'name="anof2"' in pagina and confere(orgao, nome):
                return e, pagina
        raise SemConsulta("nenhuma entidade da Tenosoft é este órgão com a remuneração: " + "; ".join(vistos))

    # --- meses e busca ---

    def meses_do_ano(self, init: str, ano_valor: str) -> list[tuple[str, str]]:
        st, corpo, _ = self.pedir(PORTAL + f"{APP}/{APP}.php", {
            "nmgp_opcao": "ajax_refresh_field", "script_case_init": init, "NM_fields_refresh": "mesf2",
            "NM_parms_refresh": f"anof2#NMF#{ano_valor}@NMF@"})
        try:
            r = json.loads(corpo)
        except ValueError:
            return []
        for f in r.get("set_option") or []:
            if f.get("field") == "SC_mesf2":
                return [(o["opt"], o["value"]) for o in f["value"] if o.get("opt")]
        return []

    def buscar(self, init: str, filtro: dict) -> list[dict]:
        url = PORTAL + f"{APP}/{APP}.php"
        form = {"script_case_init": init, "nmgp_opcao": "busca", "NM_operador": "and", "bprocessa": "pesq",
                "form_condicao": "3"}
        for campo, valor in filtro.items():
            form[campo + "_cond"], form[campo] = "eq", valor
        st, corpo, _ = self.pedir(url, form)
        if 'name="form_ok"' in corpo or "form_ok.submit" in corpo:
            st, corpo, _ = self.pedir(url, {"script_case_init": init, "nmgp_opcao": "pesq"})
        if st >= 400:
            raise ConnectionError(f"Tenosoft busca: {st}")
        linhas, total = linhas_da_tabela(corpo)
        if total > len(linhas):  # mais de uma página: pede tudo numa só
            st, corpo, _ = self.pedir(url, {"script_case_init": init, "nmgp_opcao": "muda_qt_linhas",
                                            "nmgp_quant_linhas": str(min(total, 500))})
            linhas, total = linhas_da_tabela(corpo)
        return linhas


def _mes(valor: str) -> int | None:
    m = re.match(r"(\d{1,2})##", valor)
    return int(m.group(1)) if m else None


def _ano(valor: str) -> int | None:
    m = re.match(r"(\d{4})", valor)
    return int(m.group(1)) if m else None


def coletar(orgao: dict, meses: int, t: Tenosoft | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    t = t or Tenosoft()  # uma sessão por órgão
    entidade, pagina = t.achar(orgao)
    init_m = re.search(r'name="script_case_init" value="(\d+)"', pagina)
    if not init_m:
        raise SemConsulta(f"entidade {entidade}: a página da remuneração não abriu o filtro")
    init = init_m.group(1)
    camara = orgao["orgao"] == "camara"
    anos = [(v, a) for v, _ in (opcoes(pagina, "anof2") or []) if (a := _ano(v))]
    folhas = opcoes(pagina, "tipofolha") or []
    normal = next((v for v, r in folhas if sem_acento(r).startswith("NORMAL")), None)
    cargos = [(v, nome_do_cargo(r)) for v, r in (opcoes(pagina, "codigocargo") or [])
              if v and mandato_do_cargo(nome_do_cargo(r), camara)]

    # os meses publicados, do mais novo para trás (os do primeiro ano já vêm na página)
    lista: list[tuple[int, int, str, str]] = []   # (ano, mês, valor do ano, valor do mês)
    for i, (v_ano, ano) in enumerate(sorted(anos, key=lambda x: -x[1])):
        if len(lista) >= meses:
            break
        ms = opcoes(pagina, "mesf2") if i == 0 and v_ano == anos[0][0] else t.meses_do_ano(init, v_ano)
        lista += sorted(((ano, m, v_ano, v) for v, _ in (ms or []) if (m := _mes(v))), reverse=True)
    lista = sorted(lista, reverse=True)[:meses]
    resumo = {"consulta": f"entidade={entidade}", "meses_publicados": len(lista),
              "ultimo_mes": f"{lista[0][0]}-{lista[0][1]:02d}" if lista else "",
              "cargos": "; ".join(sorted({c for _, c in cargos}))}
    if not cargos or not lista:
        return [], resumo

    hoje = date.today().isoformat()
    fonte = FONTE.format(entidade=entidade)
    out = []
    for ano, mes, v_ano, v_mes in lista:
        for v_cargo, _ in cargos:
            filtro = {"anof2": v_ano, "mesf2": v_mes, "codigocargo": v_cargo}
            if normal:
                filtro["tipofolha"] = normal
            for r in t.buscar(init, filtro):
                cargo = r.get("nomecargo") or r.get("cargo") or ""
                m = mandato_do_cargo(cargo, camara)
                if not m:
                    continue
                if (r.get("tipofolha") or "Normal").strip().upper() != "NORMAL":
                    continue
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="tenosoft", mandato=m,
                    nome=(r.get("nomeservidor") or r.get("nome") or "").strip(), cargo=cargo.strip(),
                    competencia=f"{ano}-{mes:02d}",
                    bruto=_num(r.get("detalhe_vencimentos") or r.get("totalbruto") or r.get("valorbruto")),
                    liquido=_num(r.get("valorliquidado") or r.get("valorliquido")),
                    situacao="", fonte=fonte, coletado_em=hoje))
    return out, resumo
