"""Robô do portal de transparência "rhsysportaltransp" (ADMRH/Thema), em servidores próprios dos órgãos.

Achado em 05/12/2026 na Câmara de Porto Alegre (cmpoatransparencia.admrh.inf.br) e na Prefeitura (:9090) e na Câmara
(:9091) de Santo Antônio da Patrulha (admrh.pmsap.thema.cloud). É um app AngularJS que lê uma API JSON com cookie de
sessão (JSESSIONID), sem login; o robô só segue se `api/tracking/check-config` disser `exigeCaptcha: "N"`.
1. `GET <base>/` e `GET api/tracking/check-config` abrem a sessão (sem ela a API responde "Sessão Inválida").
2. `api/lov/referencia` lista os meses ({codigo: "2026-11-01T03:00:00Z[UTC]", descricao: "11/2026"}).
3. `api/lov/cargo?busca=VEREAD` (ou PREFEIT) dá os códigos dos cargos.
4. `api/relacaoservidores?cargo=<código>&referencia=<codigo>&page=N`: as pessoas do cargo (matrícula, nome, cargo,
   órgão), em páginas.
5. `api/relacaoservidores/folha?matricula=&referencia=&tipofolha=1`: a folha da pessoa no mês; `valoresColunas` traz
   vlremuneracaobasica, vlrendimentoliquido e as deduções. Onde `tipofolha` dá erro 500 (Santo Antônio), sem ele.
O bruto é o líquido mais as deduções (obrigatórias, teto e eventuais). A busca por nome/CPF do portal não é usada.

A Prefeitura de Rio Grande (transparencia.riogrande.rs.gov.br) põe a prefeita e o vice no mesmo cargo,
"PREFEITO/VICE-PREFEITO": aí o mandato vem do nome idêntico na lista de eleitos de 2024 do TSE, e quem não está nela
fica de fora (não dá para saber se é prefeito ou vice).
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.parse

import certifi

from ..comum import SemConsulta, eleitos_2024, mandato, so_letras
from ._mensal import DO_ORGAO, Sessao, num, percorrer

EMPRESAS = ("outra:admrh.inf.br", "outra:thema.cloud")
# A lista de raízes da Mozilla (certifi): a raiz Sectigo R46 (Câmara de Caxias do Sul) não está na do macOS. Com as
# mesmas opções do contexto padrão do urllib (ALPN http/1.1 e autenticação pós-handshake): o WAF da Prefeitura de Passo
# Fundo (SafeLine) responde 403 a um ClientHello sem a extensão de pós-handshake, e 200 ao do urllib comum.
TLS = ssl.create_default_context(cafile=certifi.where())
TLS.set_alpn_protocols(["http/1.1"])
TLS.post_handshake_auth = True
BUSCA = {"prefeitura": ("PREFEIT",), "camara": ("VEREAD",)}


def base(link: str) -> str:
    m = re.match(r"(https?://[^/#?]+/rhsysportaltransp/)", (link or "").strip())
    if not m:
        raise SemConsulta(f"o link não é do rhsysportaltransp: {link}")
    return m.group(1)


_CARGO_DUPLO = re.compile(r"PREFEIT[OA]\s*/\s*VICE")


def cargo_pelo_nome(cargo: str, nome: str, eleitos: list[tuple[str, str]]) -> str | None:
    """O cargo a usar: o do portal, ou, se ele junta prefeito e vice ("PREFEITO/VICE-PREFEITO"), o do TSE pelo nome
    idêntico ("VICE-PREFEITO (pelo nome, TSE 2024)"); None se o nome não está entre os eleitos."""
    if not _CARGO_DUPLO.search(str(cargo or "").upper()):
        return cargo
    tse = {so_letras(n): c for c, n in eleitos if c in ("PREFEITO", "VICE-PREFEITO")}
    c = tse.get(so_letras(nome))
    return f"{c} (pelo nome, TSE 2024)" if c else None


def bruto_liquido(valores: dict) -> tuple[float | None, float | None]:
    liquido = num(valores.get("vlrendimentoliquido"))
    if liquido is None:
        return None, None
    chaves = ("vldeducoesobrigatorias", "vldeducoesteto", "vldeducoeseventuais")
    if not any(k in valores for k in chaves) and num(valores.get("vltotalcreditos")) is not None:
        # outro modelo de colunas (Câmara de Caxias do Sul): "Total Créditos", "Total Débitos", "Total Líquido"
        return num(valores.get("vltotalcreditos")), liquido
    ded = sum(num(valores.get(k)) or 0 for k in chaves)
    return round(liquido + ded, 2), liquido


class Portal:
    def __init__(self, base_url: str, s: Sessao | None = None):
        self.base, self.s = base_url, s or Sessao(cabecalhos={"Accept": "application/json"}, tls=TLS)
        self.com_tipo = True

    def api(self, caminho: str, params: dict | None = None):
        url = self.base + caminho + ("?" + urllib.parse.urlencode(params) if params else "")
        st, _, corpo = self.s.pedir(url)
        if st >= 400 or not corpo.strip():
            return st, None
        return st, json.loads(corpo)

    def abrir(self) -> None:
        self.s.pedir(self.base)
        st, conf = self.api("api/tracking/check-config")
        if not conf:
            raise SemConsulta(f"sem a API do portal em {self.base} ({st})")
        if str(conf.get("exigeCaptcha", "N")).upper() != "N":
            raise SemConsulta(f"o portal {self.base} pede captcha para ver a folha")

    def referencias(self) -> dict[tuple[int, int], str]:
        _, d = self.api("api/lov/referencia")
        out = {}
        for r in (d or {}).get("dados") or []:
            m = re.fullmatch(r"(\d{2})/(\d{4})", str(r.get("descricao", "")).strip())
            if m:
                out[(int(m.group(2)), int(m.group(1)))] = r["codigo"]
        return out

    def cargos(self, orgao: str) -> list[int]:
        out = []
        for busca in BUSCA[orgao]:
            _, d = self.api("api/lov/cargo", {"busca": busca})
            out += [c["codigo"] for c in (d or {}).get("dados") or [] if mandato(c.get("descricao", "")) in DO_ORGAO[orgao]]
        return out

    def pessoas(self, cargo: int, ref: str) -> list[dict]:
        out, page = [], 1
        while page < 50:
            _, d = self.api("api/relacaoservidores", {"cargo": cargo, "referencia": ref, "page": page})
            dados = (d or {}).get("dados") or []
            out += dados
            if not dados or len(out) >= int((d or {}).get("count") or 0):
                break
            page += 1
        return out

    def folha(self, matricula, ref: str) -> dict | None:
        p = {"matricula": matricula, "referencia": ref}
        if self.com_tipo:
            st, d = self.api("api/relacaoservidores/folha", p | {"tipofolha": 1})
            if st >= 500:
                self.com_tipo = False
            else:
                return ((d or {}).get("dados") or {}).get("valoresColunas") or None
        _, d = self.api("api/relacaoservidores/folha", p)
        return ((d or {}).get("dados") or {}).get("valoresColunas") or None


def coletar(orgao: dict, meses: int, p: Portal | None = None) -> tuple[list, dict]:
    p = p or Portal(base(orgao["link"]))
    p.abrir()
    refs = p.referencias()
    cargos = p.cargos(orgao["orgao"])
    if not cargos:
        raise SemConsulta(f"a lista de cargos de {p.base} não tem os cargos de mandato")
    eleitos = eleitos_2024(orgao["uf"], orgao["municipio"]) if orgao["orgao"] == "prefeitura" else []

    def buscar(ano, mes):
        ref = refs.get((ano, mes))
        if not ref:
            return []
        out = []
        for c in cargos:
            for pe in p.pessoas(c, ref):
                v = p.folha(pe["matricula"], ref)
                if not v:
                    continue
                bruto, liquido = bruto_liquido(v)
                if not bruto and not liquido:
                    continue
                nome = str(pe.get("nmfuncionario") or "")
                nome = nome.split(" - ", 1)[1] if re.match(r"^\d+ - ", nome) else nome
                cargo = cargo_pelo_nome(pe.get("nmcargo") or "", nome, eleitos)
                if cargo is None:
                    continue
                out.append({"nome": nome, "cargo": cargo, "bruto": bruto, "liquido": liquido,
                            "situacao": pe.get("nmvinculo") or ""})
        return out

    empresa = orgao.get("empresa") or EMPRESAS[0]
    return percorrer(orgao, empresa, p.base, meses, buscar)
