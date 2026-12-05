"""Robô dos portais "?serv=NNNN" do Rio de Janeiro: o sistema LAI feito no Webrun (Softwell Maker).

Prefeituras e Câmaras da Baixada e da Região dos Lagos (Duque de Caxias, Belford Roxo, São João de Meriti, Magé, Cabo
Frio...) usam o mesmo portal: a página inicial (`/?serv=94`) abre, numa moldura, uma tela do Webrun
(`/webrun/form.jsp?sys=LAI&action=openform&formID=...`, que redireciona para a pasta da versão, `/ver20230623/`). A
folha nominal é a tela "Folha de Pagamento - Bruto e Líquido (Completo)", formID 464569513, com filtros de ano, mês,
unidade, cargo, tipo de folha, regime... A tela existe também nas instalações cujo menu manda para outra (a Câmara de
Belford Roxo abre a "M3", só por nome; Magé abre uma tela de projetos da educação; Cabo Frio abre a cópia "- CF",
500001221, cuja grade só tem o salário contratual, sem bruto nem líquido): o robô usa sempre a 464569513, pelo link do
correcoes.csv.

A tela tem dois botões:
- "Pesquisar" passa pelo reCAPTCHA ("L2S - reCAPTCHA - Validar Captcha") antes de montar a grade. O robô não usa.
- "Relatório" (Tipo Relatório: LISTAGEM, o padrão da tela, ou JSON, HTML, XML...) roda, sem captcha, a regra de
  servidor "Atualizar GRID Captcha Correto - ServidoresxBrutoxLiquido(Completo)" e mostra a lista na mesma grade. É o
  caminho que o robô segue, com os mesmos parâmetros que a página manda (P_0..P_12: ano, mês, cargo, unidade, 'S',
  servidor, só servidor, o formulário, tipo de folha, regime, afastado, tipo de relatório e órgão).

Como o navegador faz, sem login (tudo em ISO-8859-1):
1. `GET form.jsp` e `GET openform.do` abrem a sessão (cookie) e trazem os componentes e o botão "Relatório":
   `executeJSRule('LAI', <form>, 'AbrirRelatorioPorTipo...Completo', [ano, mês, cargo, relatório, ..., '{GUID}', ...])`.
2. `GET search.do?...&componentID=<cargo>&q=PREFEIT` lista os cargos da folha com esse trecho (`<d v="Prefeito">`).
3. `POST executeRule.do` com a regra do relatório e o cargo monta a grade no servidor e diz o total (`setTotalRows(n)`).
4. `GET navigate.do?...&componentID=<grade>&param=first` (e `param=next`) devolve as linhas em JavaScript:
   `cols_<grade>` (os títulos) e `data_<grade> = [{'field905577':'NOME', 'field905582':24500.00, ...}]`.

A grade tem o CPF (mascarado), que o robô nunca lê: só nome, cargo, regime, entidade, tipo de folha, ano, mês, valor
bruto e líquido. Só entra a folha "1 - Normal" (a mensal); 13º, complementar, retroativos e rescisão ficam de fora, e
um mês só conta como publicado quando tem folha normal (em dezembro a Câmara de Duque de Caxias já tinha só o 13º).
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento
from .webrun import Sessao, _js, _texto, grade

EMPRESAS = ("webrunlai",)
# A regra de servidor que o botão "Relatório" de cada cópia da tela chama (a regra JS → a regra Java).
REGRAS = {
    "AbrirRelatorioPorTipoServidoresxbrutoxliquidoCompleto":
        "Atualizar GRID Captcha Correto - ServidoresxBrutoxLiquido(Completo)",
}
LISTAGEM = "12"          # "Tipo Relatório (Dados Abertos)": LISTAGEM, o padrão da tela (a lista na grade)
MESES_VAZIOS = 6         # meses seguidos sem folha antes de parar (12 se ainda não achou nenhum)
MAX_PAGINAS = 50
TERMOS = {"prefeitura": ["PREF"], "camara": ["VEREAD", "EDIL", "PRESIDENTE"]}
# Belford Roxo abrevia: "VICE-PREF.MUNICIPAL".
_PREF_ABREV = re.compile(r"^\s*(VICE[\s\-_.]*)?PREF\b\.?\s*MUNICIPAL")
# Na Câmara, a Mesa às vezes tem cargo próprio ("PRESIDENTE"): entra se o regime for de agente político ou eletivo.
_MESA = re.compile(r"^\s*(VICE[\s-]*)?PRESIDENTE(\s+DA\s+(MESA|CAMARA))?\s*$")

_STR = r"'((?:[^'\\]|\\.)*)'"


def ler_link(link: str) -> dict:
    """{url, host, form}: o endereço da tela de folha no Webrun do portal."""
    u = urllib.parse.urlsplit((link or "").strip())
    q = urllib.parse.parse_qs(u.query)
    if not u.path.endswith("form.jsp") or q.get("sys", [""])[0] != "LAI" or not q.get("formID"):
        raise SemConsulta(f"link sem a tela do Webrun (form.jsp?sys=LAI&formID=...): {link}")
    return {"url": urllib.parse.urlunsplit(("https", u.netloc, u.path, u.query, "")), "host": u.netloc,
            "form": q["formID"][0]}


def botao_relatorio(pagina: str) -> tuple[str, list[str]] | None:
    """(regra JS, [parâmetros]) do botão "Relatório" da folha completa."""
    m = re.search(r"executeJSRule\('LAI', \d+, '(AbrirRelatorioPorTipoServidoresxbrutoxliquidoCompleto\w*)', "
                  r"\[([^\]]*)\]", pagina)
    if not m:
        return None
    return m.group(1), [p.strip().strip("'") for p in m.group(2).split(",")]


def ler_cargos(xml: str) -> list[str]:
    return [html.unescape(v) for v in re.findall(r'<d v="([^"]*)"', xml) if v.strip()]


def ler_grade(texto: str, gid: str) -> list[dict]:
    """As linhas da grade, {título da coluna: texto}. Os números vêm sem aspas (24500.00)."""
    cols = re.search(r"cols_" + gid + r" = \[(.*?)\];", texto, re.S)
    dados = re.search(r"data_" + gid + r" = \[(.*?)\n\];", texto, re.S)
    if not cols or not dados:
        return []
    titulos = {}
    for c in re.findall(r"\{(.*?)\}", cols.group(1)):
        nome, titulo = re.search(r"'name':" + _STR, c), re.search(r"'title':" + _STR, c)
        if nome and titulo:
            titulos[_js(nome.group(1))] = _texto(_js(titulo.group(1)))
    out = []
    for corpo in re.findall(r"\{(.*?),row:\d+\}", dados.group(1), re.S):
        campos = {}
        for k, s, n in re.findall(r"'(\w+)':(?:" + _STR + r"|(-?\d+(?:\.\d+)?|null))", corpo):
            titulo = titulos.get(k, k)
            if sem_acento(titulo).startswith("CPF"):
                continue        # nunca lido
            campos[titulo] = _texto(_js(s)) if s or not n else ("" if n == "null" else n)
        out.append(campos)
    return out


def _col(ln: dict, *nomes: str) -> str:
    for n in nomes:
        for k, v in ln.items():
            if sem_acento(k).strip() == n:
                return v
    return ""


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return float(s)
    if re.fullmatch(r"-?[\d.]*,\d+", s):
        return float(s.replace(".", "").replace(",", "."))
    return None


def mandato_cargo(cargo: str) -> str | None:
    """comum.mandato, mais as abreviações do portal ("VICE-PREF.MUNICIPAL")."""
    m = mandato(cargo)
    if m is None:
        a = _PREF_ABREV.match(sem_acento(cargo))
        if a:
            return "vice-prefeito" if a.group(1) else "prefeito"
    return m


def _tipo_mensal(tipo: str) -> bool:
    t = sem_acento(tipo)
    return bool(re.match(r"\s*1\s*-", t)) or "NORMAL" in t or "MENSAL" in t


def _mensal(ln: dict) -> bool:
    tipo = _col(ln, "TIPO")
    return not tipo.strip() or _tipo_mensal(tipo)


def _mandato(ln: dict, orgao: str) -> str | None:
    """Na prefeitura, prefeito e vice pelo cargo. Na Câmara, vereador pelo cargo; a Mesa ("PRESIDENTE") conta quando o
    regime é de agente político, eletivo ou vereador."""
    cargo = _col(ln, "CARGO")
    m = mandato_cargo(cargo)
    if orgao == "camara":
        if m == "vereador":
            return m
        if m is None and re.search(r"POLITIC|ELETIV|VEREAD", sem_acento(_col(ln, "REGIME"))) \
                and re.search(r"PRESIDENTE|SECRETARIO|VICE", sem_acento(cargo)):
            return "vereador"
        return None
    return m if m in ("prefeito", "vice-prefeito") else None


def _entidade_ok(ln: dict, orgao: str) -> bool:
    """Quando a grade diz a entidade, a da Câmara não entra na prefeitura e vice-versa."""
    ent = sem_acento(_col(ln, "ENTIDADE"))
    if not ent:
        return True
    return ("CAMARA" in ent) == (orgao == "camara")


class Portal:
    """Uma sessão aberta na tela da folha completa."""

    def __init__(self, link: str, s: Sessao | None = None):
        org = ler_link(link)
        self.s = s or SessaoWebrun()
        self.form = org["form"]
        self.url = org["url"]
        st, _ = self.s.pedir(self.url)
        if st != 200:
            raise ConnectionError(f"{self.url}: {st}")
        # form.jsp redireciona para a pasta da versão (/ver20230623/); o openform.do vem de lá.
        self.base = (getattr(self.s, "final", None) or self.url).split("?", 1)[0].rsplit("/", 1)[0] + "/"
        st, pag = self.s.pedir(self.base + "openform.do?" + self.url.split("?", 1)[1])
        if st != 200:
            raise ConnectionError(f"openform.do: {st}")
        if re.search(r"isLoginForm\s*=\s*true", pag):
            raise SemConsulta("a tela da folha pede login")
        self.grade = grade(pag)
        botao = botao_relatorio(pag)
        if not self.grade or not botao:
            raise SemConsulta("a tela do Webrun não é a da folha completa (sem a grade ou sem o botão Relatório)")
        nome, params = botao
        if nome not in REGRAS:
            raise SemConsulta(f"a tela não é a folha completa (464569513): o botão Relatório chama {nome}")
        self.regra = REGRAS[nome]
        # [ano, mês, cargo, relatório, unidade, servidor, só servidor, '{formulário}', tipo de folha, regime, ...]
        self.c_cargo, self.c_tipo = params[2], params[8]
        self.guid = next((p for p in params if p.startswith("{")), "")
        # O tipo de folha mensal ("1 - Normal"), para saber se o mês já tem a folha mensal (dezembro pode ter só o 13º).
        self.tipo_mensal = next((t for t in self.busca(self.c_tipo, "") if _tipo_mensal(t)), "")

    def busca(self, componente: str, termo: str) -> list[str]:
        """Os valores de uma lista do formulário que contêm o termo (a busca da caixa de cargo, de tipo de folha...)."""
        q = urllib.parse.urlencode({"inputRetornoName": f"WFRInput{componente}Show", "sys": "LAI",
                                    "action": "search", "formID": self.form, "componentID": componente,
                                    "xml": "true", "type": "2", "q": termo})
        st, x = self.s.pedir(self.base + "search.do?" + q)
        if st != 200:
            raise ConnectionError(f"search.do: {st}")
        return ler_cargos(x)

    def cargos(self, termo: str) -> list[str]:
        return self.busca(self.c_cargo, termo)

    def consultar(self, ano: int, mes: int, cargo: str = "", linhas: bool = True, tipo: str = ""
                  ) -> tuple[int, list[dict]]:
        """(total, linhas) da folha do mês com o cargo e o tipo de folha ('' = todos; sem linhas, só o total)."""
        p = [str(ano), str(mes), cargo, "", "S", "", "", self.guid, tipo, "", "", LISTAGEM, ""]
        form = {"sys": "LAI", "formID": self.form, "ruleName": self.regra, "pType": "2", "action": "executeRule"}
        form |= {f"P_{i}": v for i, v in enumerate(p)}
        st, r = self.s.pedir(self.base + "executeRule.do", form)
        if st != 200:
            raise ConnectionError(f"executeRule.do: {st}")
        if "interactionError(" in r or "Exceção Gerada" in r or "não pode ser executado externamente" in r:
            raise ConnectionError(f"a regra da folha falhou no portal: {_texto(r)[:200]!r}")
        m = re.search(r"setTotalRows\((\d+)\)", r)
        if not m:
            raise ConnectionError(f"a regra da folha não disse o total: {_texto(r)[:200]!r}")
        total = int(m.group(1))
        if not linhas or total == 0:
            return total, []
        out, vistos = [], set()
        for i in range(MAX_PAGINAS):
            q = urllib.parse.urlencode({"sys": "LAI", "formID": self.form, "componentID": self.grade,
                                        "action": "navigate", "param": "first" if i == 0 else "next",
                                        "inner": "true", "gt": "0"})
            st, g = self.s.pedir(self.base + "navigate.do?" + q)
            if st != 200:
                raise ConnectionError(f"navigate.do: {st}")
            novas = [ln for ln in ler_grade(g, self.grade) if tuple(ln.items()) not in vistos]
            if not novas:
                break
            for ln in novas:
                vistos.add(tuple(ln.items()))
            out += novas
            if len(out) >= total:
                break
        if len(out) < total:
            raise ConnectionError(f"a grade veio com {len(out)} de {total} linhas")
        return total, out


class SessaoWebrun(Sessao):
    """A Sessao do robô webrun que guarda o endereço final de cada pedido (form.jsp redireciona para a pasta da
    versão, /ver20230623/, e o openform.do e as regras vêm de lá)."""

    final: str | None = None

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,application/javascript,*/*;q=0.9"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form, encoding="latin-1", errors="replace").encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    self.final = r.geturl()
                    return r.status, r.read().decode("latin-1")
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read().decode("latin-1", "replace")
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _meses_para_tras(hoje: date):
    a, m = hoje.year, hoje.month
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def _competencia(ln: dict) -> tuple[int, int] | None:
    a, m = _col(ln, "ANO"), _col(ln, "MES")
    return (int(a), int(m)) if a.isdigit() and m.isdigit() else None


def escolher_cargos(lista: list[str], orgao: str) -> list[str]:
    """Os cargos da busca que interessam: prefeito e vice na prefeitura; vereador e a Mesa na Câmara."""
    if orgao == "camara":
        ok = [c for c in lista if mandato(c) == "vereador" or _MESA.match(sem_acento(c))]
    else:
        ok = [c for c in lista if mandato_cargo(c) in ("prefeito", "vice-prefeito")]
    return list(dict.fromkeys(ok))


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    org = orgao.get("orgao", "")
    p = portal or Portal(orgao["link"])
    cargos = escolher_cargos([c for t in TERMOS.get(org, []) for c in p.cargos(t)], org)
    if not cargos:
        raise SemConsulta("a lista de cargos da folha não tem " +
                          ("prefeito nem vice-prefeito" if org == "prefeitura" else "vereador"))
    hoje = hoje or date.today()
    publicados, vazios, out = [], 0, []
    for ano, mes in _meses_para_tras(hoje):
        if len(publicados) >= meses or vazios >= (MESES_VAZIOS if publicados else 2 * MESES_VAZIOS):
            break
        achados, vistos = [], set()
        for c in cargos:
            _, linhas = p.consultar(ano, mes, c)
            for ln in linhas:
                if _competencia(ln) not in (None, (ano, mes)):
                    continue
                m = _mandato(ln, org)
                if not m or not _mensal(ln) or not _entidade_ok(ln, org):
                    continue
                chave = (_col(ln, "MATRICULA"), _col(ln, "NOME"), _col(ln, "CARGO"))
                if chave in vistos:
                    continue
                vistos.add(chave)
                achados.append((m, ln))
        if not achados:
            total, _ = p.consultar(ano, mes, "", linhas=False, tipo=p.tipo_mensal)
            if total == 0:
                vazios += 1
                continue
        vazios = 0
        publicados.append(f"{ano}-{mes:02d}")
        for m, ln in achados:
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=org, empresa="webrunlai", mandato=m,
                nome=_col(ln, "NOME"), cargo=_col(ln, "CARGO"), competencia=f"{ano}-{mes:02d}",
                bruto=_num(_col(ln, "VALOR BRUTO")), liquido=_num(_col(ln, "LIQUIDO")),
                situacao=_col(ln, "REGIME"), fonte=p.url, coletado_em=date.today().isoformat()))
    if not publicados:
        raise SemConsulta(f"a tela da folha não tem nenhum mês publicado nos últimos {2 * MESES_VAZIOS} meses")
    return out, {"consulta": p.url, "ultimo_mes": publicados[0], "meses_publicados": len(publicados),
                 "cargos": "; ".join(sorted({x.cargo for x in out}))}
