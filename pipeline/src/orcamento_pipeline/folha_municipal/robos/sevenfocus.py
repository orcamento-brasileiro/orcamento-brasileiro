"""Robô da 7Focus (7focus.inf.br): prefeituras e Câmaras do Tocantins e do Amapá.

(O nome do arquivo é `sevenfocus` porque um módulo Python não pode começar com dígito.)

Cada órgão tem um subdomínio e uma pasta: `https://<pasta>.7focus.inf.br/<pasta>/#/portal-folha-pagamento`. A página
é Angular e busca tudo numa API JSON, sem captcha nem login:
1. `<pasta>/assets/config.json` diz o endereço da API (`API_ENDPOINT`, hoje sempre `https://<host>/sfapi<pasta>`).
2. `<API>/portal-transparencia-orgaos/lista-para-filtro?sistema=15` lista os órgãos internos da folha
   (PREFEITURA, FMS, FME, FMAS...; num portal de prefeitura pode vir também a CAMARA, ex.: Rio Sono).
3. `<API>/portal-transparencia-folha-pagamento/get-mes-ano-liberado-portal` dá o último mês liberado.
4. `<API>/portal-transparencia-folha-pagamento/listaPaginada?pagina=0&registrosPorPagina=N&ordem=3&nomeSecao=&
   nomeCargo=<trecho>&exercicio=AAAA&mes=M&orgao=<código>` traz as pessoas do mês com nome, cargo (`nomeCargo`),
   tipo de admissão (`nomeTipoAdmissao`: "Prefeito", "Vereador", "Presidente da Camara", "Comissionado"...),
   salário-base (`salario`) e proventos do mês (`valorProventos`). A busca por cargo é por trecho.

O bruto é `valorProventos` (a coluna "Proventos" da tela e da exportação CSV do portal; quando o órgão marca
"somente salário-base", a tela mostra o salário-base no lugar, mas a API continua mandando os proventos). Num mês
liberado em que a folha ainda não foi calculada, os proventos vêm 0 e o salário-base é o do cadastro: esse mês conta
como não publicado. Não há líquido na consulta.

A resposta traz o CPF completo e outros campos de cadastro: o robô lê só nome, cargo, tipo de admissão e proventos.

O certificado dos portais (Let's Encrypt) vem sem o intermediário "YR1"; o robô junta esse intermediário (público,
de https://letsencrypt.org/certificates/) à lista do certifi e a verificação continua ligada.
"""

from __future__ import annotations

import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import certifi

from ..comum import BUSCA_CARGOS, UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:7focus.inf.br",)
DOMINIO = "7focus.inf.br"
SISTEMA_FOLHA = 15        # o código do sistema de folha na lista de órgãos (o que a página pede)
POR_PAGINA = 100
MESES_VAZIOS = 24         # meses seguidos sem folha antes de desistir

# Let's Encrypt YR1 (emitido por ISRG Root YR, válido até 02/09/2028), baixado de http://yr1.i.lencr.org/ em 05/12/2026.
YR1 = """-----BEGIN CERTIFICATE-----
MIIE2zCCAsOgAwIBAgIRAKICU/FfJpHAXcHOE7m8yk4wDQYJKoZIhvcNAQELBQAw
LjELMAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWVIw
HhcNMjUwOTAzMDAwMDAwWhcNMjgwOTAyMjM1OTU5WjAzMQswCQYDVQQGEwJVUzEW
MBQGA1UEChMNTGV0J3MgRW5jcnlwdDEMMAoGA1UEAxMDWVIxMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAoVi8X2xCYgMXvJxNPKp/oF13UMgmPABB07VC
LNDtoXmt9luEZNJSBV10VyT1Pz6LD8Zq1d2gc43WNl1AdRrj4sEnazbOiz0nPpmG
Bp2hui49oZtDIY6wdKeZAi5BbNU20CH6RSBBMLSQ9cXrH8dxdv4PAJ45ssGML68U
SE3BsjC2a6cAN9L5CgXVIQi5tfNiTPoFZZ3S0OlXqLmmtdV95udWAb5b6e/F49Di
CsH0Y00Ag72BVIb1hzynmKe+X0mERBTtsb3BwmpV9ipeBjMLoR/D9cHxHQCWoi5l
TmXwY015J5rGelz1nZjJuxc2kioaX29XJBnhMkP531rSdG5uMwIDAQABo4HuMIHr
MA4GA1UdDwEB/wQEAwIBhjATBgNVHSUEDDAKBggrBgEFBQcDATASBgNVHRMBAf8E
CDAGAQH/AgEAMB0GA1UdDgQWBBQfLzW+RhSCzUCxrnksVXj699Ro+zAfBgNVHSME
GDAWgBTe51tg0CJtQCh9Pw0B/qS1UrRRlDAyBggrBgEFBQcBAQQmMCQwIgYIKwYB
BQUHMAKGFmh0dHA6Ly95ci5pLmxlbmNyLm9yZy8wEwYDVR0gBAwwCjAIBgZngQwB
AgEwJwYDVR0fBCAwHjAcoBqgGIYWaHR0cDovL3lyLmMubGVuY3Iub3JnLzANBgkq
hkiG9w0BAQsFAAOCAgEA0+zvMq3kHig1ddTmmm+RibTr9/RpX7k4buanMMRqbV/y
IvP82zAHN3mvaw+cASuVsdpd0ikjhr4hnhJQLQOzOp2ccKrsdGOAgo0vddeISFAq
EWEV4lmUM3vFF796up+bSgmJ1u6RupDCMxDgF8M3eLvGuj6L0lu3zkQ0KuQLnKxL
tB0oQqn1Idg5CuuGpMvQzk29Pa3D/qHurc0EIM9SxukQuJqq63lxsYyRQFU8yMBO
hq1w5LbfaWNRrz1uklOfI/pYkAb2E2MTZrAMQkBIE2S8Jt1F8gRc96o/xOsrgvSk
a84AisX6xq1lz1Z7jGvrnXc4TMcjxZTjiTaihcYI1JIXZiLtEMSCa5l3cu8YWd6z
dLRQlqRdclVjuQfNHawRJ6GWlkK0QJosivTKwdBw3KxEtzGo8yMHERbsy57gP1UX
HOMcmZYQC0gtyR3SxfenIM/MxC3Ia2Ypab/kQ/CTnlIn2KQ5JUC6NYrGCbhFN9bp
5lKJStEwCUnLpntcrXk5XVDCNv/5RyWpRThkGOV7GetKkQ0qAY8hCzWK6oqnAhDZ
cjlYVdWfqOw3DIOX6EDNBgAqHarRVxyF9QZdOaXSyPJ0ueD2BYJEBgaCGQ8rAaU/
Qc123V5LTXDZW4CcsPBDyhy4v+c8hClAyw/IkJlfBqxB9D+/wvIMHgECZ4ptP6o=
-----END CERTIFICATE-----
"""


def _tls() -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cadata=YR1)
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN   # a raiz ISRG Root YR ainda não está em toda lista
    return ctx


class Api(Http):
    """comum.Http com o contexto TLS acima. `json(url)` devolve o JSON ou levanta ConnectionError."""

    def __init__(self, pausa: float = 0.3, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._abridor = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_tls()))

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._abridor.open(urllib.request.Request(url, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def json(self, url: str):
        st, corpo = self.chamar(url)
        if st != 200:
            raise ConnectionError(f"{url}: HTTP {st}")
        try:
            return json.loads(corpo)
        except ValueError as e:
            raise ConnectionError(f"{url}: resposta não é JSON ({corpo[:80]!r})") from e


def ler_link(link: str) -> tuple[str, str]:
    """(host, pasta) do link do PNTP: https://cmjau.7focus.inf.br/cmjau/#/portal-folha-pagamento → (cmjau.7focus.inf.br,
    cmjau)."""
    u = urllib.parse.urlsplit((link or "").strip())
    host = u.netloc.lower()
    if not (host == DOMINIO or host.endswith("." + DOMINIO)):
        raise SemConsulta(f"link fora da 7Focus: {link}")
    pasta = u.path.strip("/").split("/")[0] if u.path.strip("/") else host.split(".")[0]
    return host, pasta


def _num(v) -> float | None:
    try:
        return round(float(v), 2) if v is not None else None
    except (TypeError, ValueError):
        return None


def _eh_camara(o: dict) -> bool:
    """O órgão interno é a Câmara: "CAMARA", "CÂMARA MUNICIPAL", "LEGISLATIVO" ou a sigla "CM"/"CMV" (Oliveira de
    Fátima chama a Câmara de "CM" e a prefeitura de "PM")."""
    resumido = sem_acento(o.get("nomeResumido") or "").strip()
    if re.fullmatch(r"C\.?\s*M\.?\s*V?\.?", resumido):
        return True
    return bool(re.search(r"\bCAMARA\b|LEGISLATIV", f"{resumido} {sem_acento(o.get('nome') or '')}"))


class Portal:
    """A API de um órgão: endereço, órgãos internos da folha e o último mês liberado."""

    def __init__(self, link: str, api: Api | None = None):
        self.http = api or Api()
        host, pasta = ler_link(link)
        self.pagina = f"https://{host}/{pasta}/#/portal-folha-pagamento"
        try:
            cfg = self.http.json(f"https://{host}/{pasta}/assets/config.json")
            self.base = (cfg.get("API_ENDPOINT_PORTALTRANSPARENCIA") or cfg.get("API_ENDPOINT") or "").rstrip("/")
        except ConnectionError:
            self.base = ""
        self.base = self.base or f"https://{host}/sfapi{pasta}"

    def orgaos(self) -> list[dict]:
        q = urllib.parse.urlencode({"ordem": 1, "nome": "", "sistema": SISTEMA_FOLHA})
        r = self.http.json(f"{self.base}/portal-transparencia-orgaos/lista-para-filtro?{q}")
        return [{"codigo": o["codigo"], "nomeResumido": o.get("nomeResumido") or "", "nome": o.get("nome") or ""}
                for o in (r or []) if isinstance(o, dict) and o.get("codigo") is not None]

    def liberado(self) -> tuple[int, int] | None:
        r = self.http.json(f"{self.base}/portal-transparencia-folha-pagamento/get-mes-ano-liberado-portal")
        try:
            ano, mes = int(r["ano"]), int(r["mes"])
        except (TypeError, KeyError, ValueError):
            return None
        return (ano, mes) if ano > 0 and 1 <= mes <= 12 else None

    def lista(self, ano: int, mes: int, orgao: int, cargo: str) -> list[dict]:
        """As pessoas do mês no órgão interno cujo cargo contém `cargo`, só com os campos que o robô usa."""
        out, pagina = [], 0
        while True:
            q = urllib.parse.urlencode({"pagina": pagina, "registrosPorPagina": POR_PAGINA, "ordem": 3,
                                        "nomeSecao": "", "nomeCargo": cargo, "exercicio": ano, "mes": mes,
                                        "orgao": orgao})
            r = self.http.json(f"{self.base}/portal-transparencia-folha-pagamento/listaPaginada?{q}")
            if not isinstance(r, list):
                raise ConnectionError(f"listaPaginada não devolveu uma lista: {str(r)[:80]}")
            # Descarta CPF e o resto do cadastro já aqui.
            out += [{"matricula": x.get("matricula"), "nome": (x.get("nome") or "").strip(),
                     "cargo": (x.get("nomeCargo") or "").strip(), "tipo": (x.get("nomeTipoAdmissao") or "").strip(),
                     "proventos": _num(x.get("valorProventos"))} for x in r if isinstance(x, dict)]
            if len(r) < POR_PAGINA or pagina >= 50:
                return out
            pagina += 1


def mandato_da_linha(x: dict) -> str | None:
    """Pelo cargo; se o cargo não disser (ex.: "PRESIDENTE"), pelo tipo de admissão ("Vereador", "Prefeito")."""
    return mandato(x["cargo"]) or mandato(x["tipo"])


def _meses_para_tras(inicio: tuple[int, int]):
    a, m = inicio
    while True:
        yield a, m
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)


def coletar(orgao: dict, meses: int, portal: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = portal or Portal(orgao["link"])
    hoje = hoje or date.today()
    try:
        internos = p.orgaos()
        lib = p.liberado()
    except ConnectionError as e:
        if "HTTP 404" in str(e):
            raise SemConsulta(f"o portal não tem a consulta de folha ({p.base})") from e
        raise
    if not internos:
        raise SemConsulta("a consulta de folha não lista nenhum órgão")
    # Na Câmara, só o órgão da Câmara; na prefeitura, os outros (o portal de Rio Sono traz a Câmara junto).
    camara = orgao.get("orgao") == "camara"
    escolhidos = [o for o in internos if _eh_camara(o) == camara] or internos
    inicio = min(lib or (hoje.year, hoje.month), (hoje.year, hoje.month))

    publicados, vazios = [], 0
    out: list[Linha] = []
    cargos: set[str] = set()
    com_eleitos: list[dict] = []   # depois do primeiro mês com eleitos, só os órgãos internos em que eles estavam
    for ano, mes in _meses_para_tras(inicio):
        if len(publicados) >= meses or vazios >= MESES_VAZIOS:
            break
        achados: dict = {}
        for o in com_eleitos or escolhidos:
            for termo in BUSCA_CARGOS:
                for x in p.lista(ano, mes, o["codigo"], termo):
                    m = mandato_da_linha(x)
                    if m and x["proventos"]:
                        achados[(o["codigo"], x["matricula"], x["nome"])] = (o, x, m)
        if not achados:
            vazios += 1
            continue
        vazios = 0
        publicados.append((ano, mes))
        if not com_eleitos:
            com_eleitos = [o for o in escolhidos if any(o is a for a, _, _ in achados.values())]
        for o, x, m in achados.values():
            cargos.add(x["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sevenfocus",
                mandato=m, nome=x["nome"], cargo=x["cargo"], competencia=f"{ano}-{mes:02d}",
                bruto=x["proventos"], liquido=None, situacao=x["tipo"], fonte=p.pagina,
                coletado_em=date.today().isoformat()))
    resumo = {"consulta": p.base + "/portal-transparencia-folha-pagamento/listaPaginada",
              "meses_publicados": len(publicados),
              "ultimo_mes": f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else "",
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo
