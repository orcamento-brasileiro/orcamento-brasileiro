"""Robô do SIG da Prodata (<cidade>.prodataweb.inf.br): prefeituras de GO, RJ e TO e a Câmara de Castelândia/GO.
O mesmo SIG também roda em <cidade>.gdc.net.br (Prefeitura de Mineiros/GO; o usuário autorizou em 07/12/2026).

A tela (`/sig/app.html#/transparencia/transparencia-folha-pagamento/<gestão>`) é AngularJS e pede tudo a uma API JSON
em `/sig/rest/<controlador>/<método>` (POST com corpo JSON). Não há captcha nem login de pessoa, mas a API só responde
ao que a página faz para todo visitante (o usuário autorizou o robô a fazer o mesmo, em 05/12/2026):

1. **Sessão pública.** `loginController/validarLoginParaModuloPublico` com `{"modulo": "TRANSPARENCIA", "token": <código
   fixo do app/source.js>}` devolve o `token` da sessão do usuário público `$TRANSPARENCIA`, que vai no cabeçalho
   `x-auth-token`. A resposta também traz o nome do órgão e outras coisas que não lemos.
2. **Carimbo.** Todo pedido leva `x-client-id: sig-frontend`, `x-timestamp` (ms) e `x-request-signature` = HMAC-SHA256
   em Base64 de `"sig-frontend|<timestamp>"` com a chave fixa do arquitetura/source.js (sem ele: 401 "Assinatura inválida").
3. `folhaContratoController/getUltimoAnoMesDaFolhaFechada` diz o último mês fechado (às vezes ainda sem linhas).
4. `cargoController/autoComplete` com `{"tabela": {"descricao": <trecho>}}` lista os cargos (id_cargo, descricao).
   Os mesmos ids servem para o filtro de função da folha.
5. `folhaContratoController/getDadosDoPortal` com gestão, mês, situação (A ativos, I exonerados) e cargo **ou** função
   devolve as linhas da folha: matrícula, nome, cargo, função, vínculo, lotação, rendimentos (normal, 13º, férias,
   rescisão e a soma), descontos e líquido. Não vem CPF nem conta. Em Catalão o cargo vem "-" e o mandato está na
   função; por isso pedimos pelos dois filtros.

A gestão vem do link do PNTP (`.../transparencia-folha-pagamento/1` = Câmara de Castelândia). Sem gestão a folha traz o
município inteiro, Câmara inclusive (Luziânia, Porto Nacional): na prefeitura ficam só prefeito e vice.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import urllib.parse
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:prodataweb.inf.br", "outra:gdc.net.br")
DOMINIOS = ("prodataweb.inf.br", "gdc.net.br")
# Os dois valores fixos que a página usa para todo visitante (app/source.js e arquitetura/source.js).
TOKEN_MODULO_PUBLICO = "d5e5f85abdcfc21cddfc97e1fc6372db0445629f86b1a22a772a58d753bb40f8"
CHAVE_ASSINATURA = b"request-prodata-hash-code"
CLIENTE = "sig-frontend"
MESES_A_MAIS = 12   # meses além de `meses` que ainda voltamos procurando meses publicados
# "PREFEITO PENSAO VITALICIA" (Catalão) é pensão de ex-prefeito, não mandato.
_NAO_MANDATO = re.compile(r"PENS[AI]O|PENSIONIST|APOSENT|INATIV")


def raiz(link: str) -> tuple[str, int | None]:
    """(https://<cidade>.prodataweb.inf.br/sig, gestão do link ou None); também <cidade>.gdc.net.br."""
    partes = urllib.parse.urlsplit((link or "").strip())
    host = partes.netloc.lower()
    if not any(host.endswith("." + d) for d in DOMINIOS):
        raise SemConsulta(f"link fora do SIG da Prodata: {link}")
    m = re.search(r"transparencia-folha-pagamento/(\d+)", partes.fragment or "")
    return f"https://{host}/sig", (int(m.group(1)) if m else None)


def assinatura(ts: str) -> str:
    return base64.b64encode(hmac.new(CHAVE_ASSINATURA, f"{CLIENTE}|{ts}".encode(), hashlib.sha256).digest()).decode()


def _num(v) -> float | None:
    try:
        return round(float(str(v).replace(",", ".")), 2) if v not in (None, "", "-") else None
    except (TypeError, ValueError):
        return None


def mandato_do_cargo(cargo: str, camara: bool) -> str | None:
    """O mandato pelo nome do cargo (ou da função). Na Câmara, como no GW: a Mesa às vezes vem sem a palavra vereador
    ("PRESIDENTE DA CAMARA" já é do comum; aqui também "PRESIDENTE", "VICE PRESIDENTE"), e só vereadores têm esses
    cargos lá. Na prefeitura só prefeito e vice: a folha sem gestão traz também a Câmara, que é outro órgão."""
    c = sem_acento(cargo or "")
    if not c.strip() or _NAO_MANDATO.search(c):
        return None
    m = mandato(c)
    if camara:
        if m == "vereador":
            return m
        if not m and re.match(r"\s*(VICE[\s\-_.]*)?PRESIDENTE\s*(DA\s+CAMARA|DO\s+LEGISLATIVO)?\s*$", c):
            return "vereador"
        return None
    return m if m in ("prefeito", "vice-prefeito") else None


class Portal:
    """A sessão pública num SIG. `http` é o comum.Http (pausa e novas tentativas); os testes trocam por um falso."""

    def __init__(self, base: str, http: Http | None = None):
        self.base, self.http = base, http or Http(pausa=0.4, tempo=60)
        self.host = urllib.parse.urlsplit(base).netloc
        self.token: str | None = None
        self.entrar()

    def _cabecalhos(self) -> dict:
        ts = str(int(time.time() * 1000))
        h = {"x-id": "sig", "x-origin": f"https://{self.host}", "x-modulo": "transparencia", "method": "POST",
             "x-url": f"https://{self.host}/sig/app.html#/transparencia/transparencia-folha-pagamento/",
             "x-client-id": CLIENTE, "x-timestamp": ts, "x-request-signature": assinatura(ts)}
        if self.token:
            h["x-auth-token"] = self.token
        return h

    def _post(self, metodo: str, corpo: dict):
        st, b = self.http.chamar(f"{self.base}/rest/{metodo}", corpo, self._cabecalhos())
        return st, b.decode("utf-8", "replace") if isinstance(b, bytes) else b

    def entrar(self) -> None:
        st, r = self._post("loginController/validarLoginParaModuloPublico",
                           {"modulo": "TRANSPARENCIA", "token": TOKEN_MODULO_PUBLICO})
        try:
            tok = json.loads(r).get("token") if st == 200 else None
        except ValueError:
            tok = None
        if not tok:
            raise ConnectionError(f"{self.base}: a sessão pública da transparência não abriu ({st} {r[:120]!r})")
        self.token = tok

    def pedir(self, metodo: str, corpo: dict):
        """POST com a sessão; se ela expirar no meio da coleta, abre outra e tenta de novo uma vez."""
        st, r = self._post(metodo, corpo)
        if st == 401 and "SESSAO_EXP" in r:
            self.entrar()
            st, r = self._post(metodo, corpo)
        if st != 200:
            raise ConnectionError(f"{self.base}/rest/{metodo}: {st} {r[:160]!r}")
        return json.loads(r) if r.strip() else None

    def ultimo_mes(self) -> tuple[int, int]:
        r = self.pedir("folhaContratoController/getUltimoAnoMesDaFolhaFechada", {}) or {}
        if r.get("ano") and r.get("mes"):
            return int(r["ano"]), int(r["mes"])
        hoje = date.today()
        return hoje.year, hoje.month

    def cargos(self, trecho: str) -> list[tuple[int, str]]:
        r = self.pedir("cargoController/autoComplete",
                       {"tabela": {"descricao": trecho}, "remove_cargo_11": True, "propriedadeValor": "id_cargo",
                        "propriedadeDescricao": "descricao", "moduloAtual": "TRANSPARENCIA"}) or []
        return [(int(c["id_cargo"]), (c.get("descricao") or "").strip()) for c in r if c.get("id_cargo") is not None]

    def folha(self, gestao: int | None, ano: int, mes: int, situacao: str, cargo: int | None = None,
              funcao: int | None = None) -> list[dict]:
        p = {"gestao": gestao, "anoProventos": ano, "mesProventos": mes, "situacao": situacao, "exercicio": ano,
             "mes": mes, "ano": ano, "tipo": "A", "tipo_pesquisa": 3, "id_afast": None, "setor": None, "vinculo": None,
             "cargo": cargo, "funcao": funcao, "cedido_recebido": None, "matricula": None, "tabela": {},
             "moduloAtual": "TRANSPARENCIA", "descricaoModuloAtual": "transparencia"}
        r = self.pedir("folhaContratoController/getDadosDoPortal", p)
        return r if isinstance(r, list) else []


def _linha_util(r: dict) -> dict:
    """Só o que guardamos: nome, cargo/função, vínculo, mês e valores. A matrícula fica só para separar pessoas."""
    cargo = (r.get("cargo") or "").strip()
    funcao = (r.get("funcao") or "").strip()
    soma = [_num(r.get(k)) for k in ("proventos", "proventos_13", "proventos_ferias", "proventos_rescisao")]
    bruto = _num(r.get("proventos_agrupados"))
    if bruto is None and any(v is not None for v in soma):
        bruto = round(sum(v or 0 for v in soma), 2)
    return {"nome": (r.get("nome_servidor") or "").strip(), "cargo": cargo, "funcao": funcao,
            "vinculo": (r.get("vinculo") or "").strip(), "matricula": str(r.get("matricula") or ""),
            "bruto": bruto, "liquido": _num(r.get("liquido"))}


def _meses_para_tras(ano: int, mes: int, n: int):
    for _ in range(n):
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base, gestao = raiz(orgao["link"])
    p = portal or Portal(base)
    camara = orgao.get("orgao") == "camara"
    trechos = ["VEREAD", "EDIL", "PRESIDENTE", "POLITIC"] if camara else ["PREFEIT"]
    ids: dict[int, str] = {}
    for t in trechos:
        for cid, desc in p.cargos(t):
            if mandato_do_cargo(desc, camara):
                ids[cid] = desc
    if not ids:
        raise SemConsulta("o cadastro de cargos do portal não tem cargo de prefeito, vice ou vereador")
    fonte = base + "/app.html#/transparencia/transparencia-folha-pagamento/" + (str(gestao) if gestao else "")
    achados: list[dict] = []
    vistos: set = set()
    publicados: list[str] = []
    for ano, mes in _meses_para_tras(*p.ultimo_mes(), meses + MESES_A_MAIS):
        if len(publicados) >= meses:
            break
        comp = f"{ano:04d}-{mes:02d}"
        do_mes = []
        for cid in ids:
            for sit in ("A", "I"):
                for filtro in ({"cargo": cid}, {"funcao": cid}):
                    for r in p.folha(gestao, ano, mes, sit, **filtro):
                        ln = _linha_util(r)
                        # O cargo da linha decide; quando vem vazio ou "-" (Catalão), a função.
                        nome_cargo = ln["cargo"] if ln["cargo"] not in ("", "-") else ln["funcao"]
                        m = mandato_do_cargo(nome_cargo, camara)
                        chave = (ln["matricula"], ln["nome"], comp)
                        if not m or not ln["nome"] or chave in vistos:
                            continue
                        if not ln["bruto"] and not ln["liquido"]:
                            continue   # exonerado listado com tudo zero no mês
                        vistos.add(chave)
                        do_mes.append(ln | {"mandato": m, "cargo_portal": nome_cargo, "competencia": comp})
        if do_mes:
            publicados.append(comp)
            achados += do_mes
    hoje = date.today().isoformat()
    out = [Linha(ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"], municipio=orgao["municipio"],
                 orgao=orgao["orgao"], empresa="prodataweb", mandato=ln["mandato"], nome=ln["nome"],
                 cargo=ln["cargo_portal"], competencia=ln["competencia"], bruto=ln["bruto"], liquido=ln["liquido"],
                 situacao=ln["vinculo"], fonte=fonte, coletado_em=hoje)
           for ln in achados]
    resumo = {"consulta": fonte, "meses_publicados": len(publicados),
              "ultimo_mes": publicados[0] if publicados else "",
              "cargos": "; ".join(sorted({ln.cargo for ln in out}))}
    return out, resumo
