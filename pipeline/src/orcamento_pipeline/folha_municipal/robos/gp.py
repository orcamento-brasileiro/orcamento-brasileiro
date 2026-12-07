"""Robô da GP (www.gp.srv.br/transparencia_<cidade>): portal em GeneXus Java, quase todo em Mato Grosso.

Como a página faz, sem captcha nem login:
1. `GET servlet/folha_pagamento_v2?<UG>` abre a folha de uma unidade gestora (1 = prefeitura; a Câmara e os outros
   órgãos da cidade têm outros números, listados no seletor do topo). A página traz, no campo oculto GXState (JSON),
   a lista dos meses (`vCOMPETENCIA_ID_Values`: [[id, "MM/AAAA"], ...]) e os tokens da sessão.
2. O botão "Pesquisar" faz um POST do formulário inteiro para o mesmo endereço, com o GXState devolvido e
   `_EventName = E'CONFIRMAR'.`; a resposta traz de volta a página com a tabela em `TB_GRID_Caption` (HTML: nome,
   cargo, total de proventos, descontos, líquido e situação). O filtro de cargo busca por trecho: "PREFEIT" traz
   prefeito e vice. A tabela vem inteira, sem paginação.
3. Quando a pessoa tem duas folhas no mesmo mês (13º, complementar), a tabela mostra duas linhas iguais, sem dizer qual
   é qual. O detalhe (`folha_pagamento_detalhe_v2?<mês>,<id>,<id>,<id>`, link na última coluna) diz o
   "Tipo de Folha": o robô guarda a FOLHA MENSAL e conta as outras como deixadas de fora.

Todos os órgãos estão no mesmo servidor: o robô faz uma chamada por vez, com pausa, mesmo com --paralelo.
"""

from __future__ import annotations

import html as html_lib
import http.cookiejar
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from statistics import median

from ..comum import UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:gp.srv.br",)
HOST = "https://www.gp.srv.br"
PAUSA = 2.0   # segundos entre duas chamadas ao servidor (um só servidor para todos os órgãos)
TERMOS = {"prefeitura": ["PREFEIT"], "camara": ["VEREAD", "PRESIDENTE"]}
MANDATOS = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}
# Em algumas Câmaras o presidente vem só como "PRESIDENTE" (Sinop). Dentro da Câmara, é vereador.
_PRESIDENTE_CAMARA = re.compile(r"^\s*(VICE[\s\-]*)?PRESIDENTE(\s+(DA\s+MESA|DO\s+LEGISLATIVO|DA\s+CAMARA.*))?\s*$")
_CAMARA = re.compile(r"CAMARA|LEGISLATIV")


class Recusado(ConnectionError):
    """O portal recusou o robô (403, 429): parar e perguntar, não insistir."""


_TRAVA = threading.Lock()
_ULTIMA = [0.0]


class Gp:
    """Uma sessão (cookies e GXState) numa unidade gestora do portal."""

    def __init__(self, base: str, ug: str, pausa: float = PAUSA):
        self.base, self.ug, self.pausa = base, ug, pausa
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.estado: dict = {}
        self.primeira = True

    @property
    def url(self) -> str:
        return f"{HOST}/{self.base}/servlet/folha_pagamento_v2?{self.ug}"

    def chamar(self, url: str, form: dict | None = None) -> str:
        # Na primeira visita, tempo curto: um portal fora do ar não prende a coleta.
        tempo, tentativas = (20, 2) if self.primeira else (60, 5)
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        erro = None
        for i in range(tentativas):
            with _TRAVA:
                espera = self.pausa - (time.monotonic() - _ULTIMA[0])
                if espera > 0:
                    time.sleep(espera)
                try:
                    req = urllib.request.Request(url, data=dados, headers={"User-Agent": UA})
                    with self.opener.open(req, timeout=tempo) as r:
                        corpo = r.read().decode("utf-8", "replace")
                    self.primeira = False
                    return corpo
                except urllib.error.HTTPError as e:
                    if e.code in (403, 429):
                        raise Recusado(f"gp.srv.br recusou o robô ({e.code}) em {url}") from e
                    if e.code < 500:
                        raise ConnectionError(f"{url}: HTTP {e.code}") from e
                    erro = e
                except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                    erro = e
                finally:
                    _ULTIMA[0] = time.monotonic()
            time.sleep(5 * 2 ** i)   # 5, 10, 20, 40 s: falhas de rede passageiras (DNS, SSL)
        raise ConnectionError(f"{url}: {erro}")

    def abrir(self) -> str:
        h = self.chamar(self.url)
        self.estado = ler_gxstate(h)
        if not self.estado:
            raise SemConsulta(f"{self.url}: página sem a folha de pagamento")
        return h

    def buscar(self, competencia_id: str, cargo: str) -> list[dict]:
        for tentativa in range(2):
            if not self.estado:
                self.abrir()
            st = dict(self.estado, _EventName="E'CONFIRMAR'.", _EventGridId="", _EventRowId="")
            form = {"vCOMPETENCIA_ID": competencia_id, "vSERVIDOR_CARGO_DESC": cargo,
                    "vFOLHA_MENSAL_SERVIDOR_NOME": "", "vSERVIDOR_FORMA_CONT_ID_FILTRO": "0",
                    "vSERVIDOR_SECRETARIA_COD": "", "vSERVIDOR_DEPARTAMENTO_COD": "", "vSERVIDOR_LOTACAO_COD": "",
                    "vMOSTRA_PROVENTOS_DESCONTOS": "", "vUNIDADE_GESTORA_ID_MPAGE": self.ug,
                    "GXState": json.dumps(st, ensure_ascii=False)}
            novo = ler_gxstate(self.chamar(self.url, form))
            if novo and "TB_GRID_Caption" in novo:
                self.estado = novo
                return ler_grade(novo["TB_GRID_Caption"])
            self.estado = {}  # sessão vencida: abre de novo e tenta mais uma vez
        raise ConnectionError(f"{self.url}: a busca não devolveu a tabela")

    def tipos_folha(self, detalhe: str) -> list[str]:
        h = self.chamar(f"{HOST}/{self.base}/servlet/folha_pagamento_detalhe_v2?{detalhe}")
        return ler_tipos_folha(h)


# --- leitura das páginas (sem rede, testadas) ---

def ler_gxstate(h: str) -> dict:
    m = re.search(r"name=\"GXState\" value='([^']*)'", h)
    if not m:
        return {}
    try:
        return json.loads(html_lib.unescape(m.group(1)))
    except json.JSONDecodeError:
        return {}


def ler_competencias(estado: dict) -> list[tuple[str, int, int]]:
    """[(id, ano, mês)], do mais novo ao mais velho."""
    v = estado.get("vCOMPETENCIA_ID_Values") or {}
    if isinstance(v, str):
        v = json.loads(v)
    out = []
    for cid, rotulo in v.get("v", []):
        m = re.fullmatch(r"\s*(\d{1,2})/(\d{4})\s*", str(rotulo))
        if m and 1 <= int(m.group(1)) <= 12:
            out.append((str(cid), int(m.group(2)), int(m.group(1))))
    return sorted(out, key=lambda x: (x[1], x[2]), reverse=True)


def ler_unidades(h: str) -> dict[str, str]:
    """{número da UG: nome}, do seletor do topo da página."""
    m = re.search(r'<select id="UG".*?</select>', h, re.S)
    if not m:
        return {}
    return {u: html_lib.unescape(n).strip()
            for u, n in re.findall(r'value="[^"]*\?(\d+)"[^>]*>([^<]*)', m.group(0))}


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def ler_grade(tabela: str) -> list[dict]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 6:
            continue
        det = re.search(r"folha_pagamento_detalhe_v2\?([0-9,]+)", tr)
        nome, cargo, prov, desc, liq, sit = (_texto(t) for t in tds[:6])
        out.append({"nome": nome, "cargo": cargo, "bruto": _num(prov), "descontos": _num(desc),
                    "liquido": _num(liq), "situacao": sit, "detalhe": det.group(1) if det else ""})
    return out


def ler_tipos_folha(h: str) -> list[str]:
    """Os tipos de folha ("FOLHA MENSAL", "DÉCIMO TERCEIRO"...) da tabela de proventos do detalhe."""
    st = ler_gxstate(h)
    t = _texto(st.get("TB_GRID_REMUNERACAO_Caption", "")) if st else ""
    if not t:
        i = h.find("Tipo de Folha")
        t = _texto(h[i:i + 3000]) if i >= 0 else ""
    t = re.sub(r"^.*?Tipo de Folha\s+Valor\s*", "", t)
    return [x.strip() for x in re.findall(r"(?:Proventos\s+)?([A-ZÀ-Ü][A-ZÀ-Ü0-9 .º°/\-]+?)\s+[\d.]+,\d{2}", t)]


_NAO_MENSAL = re.compile(r"DECIMO|13|FERIAS|COMPLEMENT|INDENIZ|INDE IZ|VERBA|AUXILIO|RESCIS|ADIANT|ABONO|EXTRA|"
                         r"DIFEREN|RETROAT|RESTABELEC|PARCELA")


def nota_folha(tipos: list[str]) -> int:
    """0 = a folha do mês ("FOLHA MENSAL 11/2026"), 1 = outra folha principal ("FOLHA VEREADORES", "NORMAL",
    "HORAS NORMAIS FOLHA NORMAL"), 2 = um nome qualquer sem sinal de folha à parte ("SETEMBRO", "VEREADORES",
    "SALÁRIO": em Nortelândia a folha do mês leva o nome do mês), 5 = não se sabe (detalhe sem tipo),
    9 = 13º, férias, complementar, verba indenizatória, adiantamento, parcela final etc."""
    if not tipos:
        return 5
    # a data sai (o "13" de 2013 não é 13º); "NORMAL E FÉRIAS" (Prefeitura de Barra Mansa) e "FOLHA NORMAL/FÉRIAS"
    # (São José do Rio Claro) são a folha do mês
    t = [re.sub(r"NORMAL\s*(E|/)\s*FERIAS", "NORMAL", re.sub(r"\d{1,2}/\d{4}", "", sem_acento(x))) for x in tipos]
    if any("MENSAL" in x and not _NAO_MENSAL.search(x) for x in t):
        return 0
    if any((x.startswith("FOLHA") or re.search(r"\bNORMA(L|IS)\b", x)) and not _NAO_MENSAL.search(x) for x in t):
        return 1
    if any(not _NAO_MENSAL.search(x) for x in t):
        return 2
    return 9


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").strip()
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def mandato_gp(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    agente = re.match(r"\s*AGENTE\s+POLITICO\W*(.*)", sem_acento(cargo))   # "AGENTE POLITICO (PREFEITO)"
    if not m and agente:
        m = mandato(agente.group(1))
    if not m and orgao == "camara" and _PRESIDENTE_CAMARA.search(sem_acento(cargo)):
        m = "vereador"
    return m if m in MANDATOS.get(orgao, {"prefeito", "vice-prefeito", "vereador"}) else None


def ler_link(link: str) -> tuple[str, str]:
    m = re.search(r"gp\.srv\.br/(transparencia_[A-Za-z0-9_]+)/servlet/[A-Za-z0-9_]+\?(\d+)", link or "")
    if not m:
        raise SemConsulta(f"link fora do padrão gp.srv.br: {link}")
    return m.group(1), m.group(2)


def escolher_ug(unidades: dict[str, str], ug: str, orgao: str) -> str:
    """A UG do link, se o nome bate com o órgão; senão a que bate (o link do PNTP às vezes aponta outra)."""
    def bate(nome: str) -> bool:
        e_camara = bool(_CAMARA.search(sem_acento(nome)))
        return e_camara if orgao == "camara" else not e_camara and not re.search(
            r"PREVI|INSTITUTO|FUNDO|AGER|AUTARQ|SAAE|AGUA|CONSORC|FUNDAC|SERVICO", sem_acento(nome))
    if not unidades or (ug in unidades and bate(unidades[ug])):
        return ug
    candidatas = [u for u, n in unidades.items() if bate(n)]
    if orgao == "prefeitura" and "1" in candidatas:
        return "1"
    return candidatas[0] if len(candidatas) == 1 else ug


# --- coleta ---

def coletar(orgao: dict, meses: int, g: Gp | None = None) -> tuple[list[Linha], dict]:
    base, ug = ler_link(orgao["link"])
    tipo = orgao["orgao"]
    g = g or Gp(base, ug)
    h = g.abrir()
    nova = escolher_ug(ler_unidades(h), ug, tipo)
    if nova != g.ug:
        g.ug = nova
        h = g.abrir()
    comps = ler_competencias(g.estado)
    resumo = {"consulta": f"{base}/folha_pagamento_v2?{g.ug}", "meses_publicados": len(comps), "ultimo_mes": "",
              "cargos": ""}
    if not comps:
        raise SemConsulta(f"{g.url}: nenhum mês publicado na folha")
    hoje = date.today().isoformat()
    out: list[Linha] = []
    cargos, fora = set(), []
    com_dados = 0
    for i, (cid, ano, mes) in enumerate(comps):
        if com_dados >= meses or i >= meses + 3:   # o mês mais novo pode estar vazio: anda até 3 a mais
            break
        vistos, linhas = set(), []
        for termo in TERMOS.get(tipo, ["PREFEIT", "VEREAD"]):
            for r in g.buscar(cid, termo):
                m = mandato_gp(r["cargo"], tipo)
                chave = (r["nome"], r["cargo"], r["bruto"], r["detalhe"])
                if m and chave not in vistos:
                    vistos.add(chave)
                    linhas.append((m, r))
        # Duas linhas da mesma pessoa no mês = duas folhas (13º, complementar): guarda a mensal.
        por_pessoa = defaultdict(list)
        for m, r in linhas:
            por_pessoa[(r["nome"], m)].append((m, r))
        # Se no mês alguém tem duas folhas, quem tem uma só também pode estar só na outra (ex.: só a verba
        # indenizatória, Câmara de Barra do Garças): nesses meses o detalhe de todos é conferido.
        varias = any(len(rs) > 1 for rs in por_pessoa.values())
        if not varias and linhas and linhas[0][1]["detalhe"]:
            # Uma folha só no mês ainda pode não ser a mensal (Câmara de Barra Mansa, 11/2026: só um adiantamento
            # de R$ 1.500 publicado): confere o detalhe de uma linha; se não for a mensal, confere todas.
            varias = nota_folha(g.tipos_folha(linhas[0][1]["detalhe"])) >= 9
        escolhidas = []
        for (nome, m), rs in por_pessoa.items():
            if not varias:
                escolhidas.append((rs[0][0], rs[0][1], ""))
                continue
            tipos = [(m2, r, g.tipos_folha(r["detalhe"]) if r["detalhe"] else []) for m2, r in rs]
            # linha sem valor (só desconto, como "0,00 / -445,58" em Confresa) perde para qualquer outra
            notas = [nota_folha(t) if r["bruto"] or len(rs) == 1 else 8 for _, r, t in tipos]
            melhor = min(notas)
            boas = [i for i, n in enumerate(notas) if n == melhor and n < 9]
            if len(boas) > 1:
                # Duas folhas com o mesmo tipo no mês (Câmara de Alta Floresta, 12/2025: "VEREADORES" duas vezes,
                # a do mês e a do 13º; Prefeitura de Nortelândia, 11/2026: a mesma folha publicada duas vezes).
                # Guarda uma só, a mais perto do valor dos outros meses da pessoa (já lidos, do mais novo).
                antes = [x.bruto for x in out if x.nome == nome and x.mandato == m and x.bruto]
                ref = median(antes) if antes else None
                boas = [min(boas, key=lambda i: abs((tipos[i][1]["bruto"] or 0) - ref)) if ref else boas[0]]
            for i, ((m2, r, t), n) in enumerate(zip(tipos, notas)):
                if i in boas:
                    nota = "folha: ?" if not t else ("folha: duas do mesmo tipo" if notas.count(n) > 1 else "")
                    escolhidas.append((m2, r, nota))
                else:
                    fora.append(f"{nome} {mes:02d}/{ano}: {', '.join(t) or '?'}")
        if escolhidas:
            com_dados += 1
            resumo["ultimo_mes"] = resumo["ultimo_mes"] or f"{ano}-{mes:02d}"
        for m, r, nota in escolhidas:
            cargos.add(r["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=tipo, empresa="gp", mandato=m, nome=r["nome"],
                cargo=r["cargo"], competencia=f"{ano}-{mes:02d}", bruto=r["bruto"], liquido=r["liquido"],
                situacao="; ".join(x for x in (r["situacao"], nota) if x), fonte=g.url, coletado_em=hoje))
    resumo["cargos"] = "; ".join(sorted(cargos))
    resumo["fora"] = fora
    if fora:
        quais = Counter(x.split(": ", 1)[1] for x in fora)
        print(f"  gp {orgao['municipio']} ({tipo}): {len(fora)} folhas que não são a mensal ficaram de fora: "
              + "; ".join(f"{k} {n}" for k, n in quais.most_common()), flush=True)
    return out, resumo
