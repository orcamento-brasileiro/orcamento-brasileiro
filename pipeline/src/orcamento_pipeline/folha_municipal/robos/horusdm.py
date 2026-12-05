"""Robô da Horus (horusdm.com.br / horusdm.com): prefeituras e Câmaras do Triângulo Mineiro.

Cada órgão tem um subdomínio (`pmcverde.horusdm.com.br`, `cmguimarania.horusdm.com`) com o mesmo portal em Laravel.
A folha do mês está em `/despesasPessoal?FANO=AAAA&FMES=M`, sem captcha nem login: uma tabela HTML
(`#dataTableExample`) com a folha inteira do mês, sem paginação no servidor (só no navegador), e as colunas
Matrícula, Nome, CPF (mascarado), Cargo, Unidade, Proventos, Descontos e Valor Líquido. Em alguns portais vem antes
uma coluna "+" (o botão do detalhamento). Não há filtro de cargo: a página traz todo mundo e só os cargos de mandato
são guardados. O robô lê só nome, cargo, unidade e valores; a matrícula e o CPF mascarado ficam de fora.

O endereço que o PNTP guardou (`/pagina/despesas-com-pessoal?...`) hoje dá erro 500; o robô usa sempre
`/despesasPessoal`. Um mês ainda sem folha vem com a tabela vazia.

Os servidores mandam o certificado sem o intermediário do Let's Encrypt (YE1, YE2 ou E7). O robô junta esses
intermediários públicos à lista do certifi e a verificação continua ligada. Um órgão (São Francisco de Sales, Câmara)
tem o certificado só para `.horusdm.com`, embora o link seja `.horusdm.com.br`: o robô tenta o outro domínio quando
o primeiro falha.
"""

from __future__ import annotations

import html
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import certifi

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:horusdm.com.br", "outra:horusdm.com")
CONSULTA = "{base}/despesasPessoal?FANO={ano}&FMES={mes}"
MESES_VAZIOS = 24         # meses seguidos sem folha (contando de hoje para trás) antes de desistir

# Intermediários do Let's Encrypt que os servidores da Horus não mandam (públicos, de https://letsencrypt.org/certificates/,
# baixados de http://<nome>.i.lencr.org/ em 05/12/2026): YE1 e YE2 (emitidos pela Root YE, válidos até 02/09/2028), a
# Root YE com a assinatura cruzada da ISRG Root X2 (que está no certifi; válida até 02/09/2032) e E7 (da ISRG Root X1,
# válido até 12/03/2027).
CADEIA = """
-----BEGIN CERTIFICATE-----
MIICizCCAhGgAwIBAgIQXd1w3TH4AchcGGp6BLgK/jAKBggqhkjOPQQDAzAuMQsw
CQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0y
NTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYD
VQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTEwdjAQBgcqhkjOPQIBBgUr
gQQAIgNiAAQHZVB1/mimla2hfSurylScjPMZaOJXLz/NnAc2sylm8WDyhU9Ccp+z
ASQi5vSwGGJjSGklkD9fdPR8GpyDIOIjCEfrnbt/v+ZSEPLLEGbaM6EccDbN7p9x
teIm2Avf+ryjge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUF
BwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFLsgykcL/tflnPmPCSqj
jDdFsbzYMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUF
BwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNV
HSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5s
ZW5jci5vcmcvMAoGCCqGSM49BAMDA2gAMGUCMQDgjUEahFT/h3DRakqiPZpLvPgf
Zwkt6K2EOMmh1nvEzl83eMLYcod4GCl3b0J1Nn0CMBNYmEQJb4CEG5WoOe7aRn/L
VKu6saHmHEynI7ysIPd8zQsK1HdmhlHKlw9Z5GpGvA==
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICjDCCAhGgAwIBAgIQTfOxXdbAeExQfNN7WObxFTAKBggqhkjOPQQDAzAuMQsw
CQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0y
NTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYD
VQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTIwdjAQBgcqhkjOPQIBBgUr
gQQAIgNiAARxmrQzkdbEEL3MqXt3dJQttYc47axkdDTHud5TPqM2z5uSD5cmk0Wr
HlWXvnlvqBLqiB34kluxIbmMyAiq3/YD6e80/vV259K8XQIdjFXloYOa0mIU71f7
HQ09PvYDlw+jge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUF
BwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFLlZ8o7PIvCG0zdI/3YU
GLqC2FWHMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUF
BwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNV
HSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5s
ZW5jci5vcmcvMAoGCCqGSM49BAMDA2kAMGYCMQDIcnw5dcZLN9ffynXnnkLD/itS
JEycJPb3sRkzeqBowup7vOsAwaqoCnNn/jh9wycCMQCJM6CPlaOC4pQYYbJtVPYb
DKrIb2EKk5NpOpE6/XttQYZV/3gilB9l+Cc/DOVwmyg=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIICpjCCAiugAwIBAgIRAIchZfw0tuX7qK3Vs3BftTowCgYIKoZIzj0EAwMwTzEL
MAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2VhcmNo
IEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDIwHhcNMjYwNTEzMDAwMDAwWhcN
MzIwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4G
A1UEAxMHUm9vdCBZRTB2MBAGByqGSM49AgEGBSuBBAAiA2IABDwS/6vhrcVqcbBo
+wgdI3fwn9x7DNJJOY/lTOti0vkwuRN87RhEhTH17E7XyFjWsPYhIPt/wzOqxTd2
b+4ZJNy9ID04YywF9U5zasDVyGSNErVNtz8uSGh5izW87j77GaOB6zCB6DAOBgNV
HQ8BAf8EBAMCAQYwEwYDVR0lBAwwCgYIKwYBBQUHAwEwDwYDVR0TAQH/BAUwAwEB
/zAdBgNVHQ4EFgQUo8gmWo6hTNA1Y/ybI8g6rlbzT1YwHwYDVR0jBBgwFoAUfEKW
rt5LSDv6kviejM9ti6lyN5UwMgYIKwYBBQUHAQEEJjAkMCIGCCsGAQUFBzAChhZo
dHRwOi8veDIuaS5sZW5jci5vcmcvMBMGA1UdIAQMMAowCAYGZ4EMAQIBMCcGA1Ud
HwQgMB4wHKAaoBiGFmh0dHA6Ly94Mi5jLmxlbmNyLm9yZy8wCgYIKoZIzj0EAwMD
aQAwZgIxAMU19WCtmxVND8UHBZRoma49Z7jPs64Dma0eTu1OChVbB/2J7GV3nvYK
Ax54uk1G9QIxAO0miLVJu8PLNiXXXkiE/gsK3CTRTF/aeo4bMX42Zw40csRU6AC2
6hSW1/IWaas6dg==
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIEVzCCAj+gAwIBAgIRAKp18eYrjwoiCWbTi7/UuqEwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMjQwMzEzMDAwMDAw
WhcNMjcwMzEyMjM1OTU5WjAyMQswCQYDVQQGEwJVUzEWMBQGA1UEChMNTGV0J3Mg
RW5jcnlwdDELMAkGA1UEAxMCRTcwdjAQBgcqhkjOPQIBBgUrgQQAIgNiAARB6AST
CFh/vjcwDMCgQer+VtqEkz7JANurZxLP+U9TCeioL6sp5Z8VRvRbYk4P1INBmbef
QHJFHCxcSjKmwtvGBWpl/9ra8HW0QDsUaJW2qOJqceJ0ZVFT3hbUHifBM/2jgfgw
gfUwDgYDVR0PAQH/BAQDAgGGMB0GA1UdJQQWMBQGCCsGAQUFBwMCBggrBgEFBQcD
ATASBgNVHRMBAf8ECDAGAQH/AgEAMB0GA1UdDgQWBBSuSJ7chx1EoG/aouVgdAR4
wpwAgDAfBgNVHSMEGDAWgBR5tFnme7bl5AFzgAiIyBpY9umbbjAyBggrBgEFBQcB
AQQmMCQwIgYIKwYBBQUHMAKGFmh0dHA6Ly94MS5pLmxlbmNyLm9yZy8wEwYDVR0g
BAwwCjAIBgZngQwBAgEwJwYDVR0fBCAwHjAcoBqgGIYWaHR0cDovL3gxLmMubGVu
Y3Iub3JnLzANBgkqhkiG9w0BAQsFAAOCAgEAjx66fDdLk5ywFn3CzA1w1qfylHUD
aEf0QZpXcJseddJGSfbUUOvbNR9N/QQ16K1lXl4VFyhmGXDT5Kdfcr0RvIIVrNxF
h4lqHtRRCP6RBRstqbZ2zURgqakn/Xip0iaQL0IdfHBZr396FgknniRYFckKORPG
yM3QKnd66gtMst8I5nkRQlAg/Jb+Gc3egIvuGKWboE1G89NTsN9LTDD3PLj0dUMr
OIuqVjLB8pEC6yk9enrlrqjXQgkLEYhXzq7dLafv5Vkig6Gl0nuuqjqfp0Q1bi1o
yVNAlXe6aUXw92CcghC9bNsKEO1+M52YY5+ofIXlS/SEQbvVYYBLZ5yeiglV6t3S
M6H+vTG0aP9YHzLn/KVOHzGQfXDP7qM5tkf+7diZe7o2fw6O7IvN6fsQXEQQj8TJ
UXJxv2/uJhcuy/tSDgXwHM8Uk34WNbRT7zGTGkQRX0gsbjAea/jYAoWv0ZvQRwpq
Pe79D/i7Cep8qWnA+7AE/3B3S/3dEEYmc0lpe1366A/6GEgk3ktr9PEoQrLChs6I
tu3wnNLB2euC8IKGLQFpGtOO/2/hiAKjyajaBP25w1jF0Wl8Bbqne3uZ2q1GyPFJ
YRmT7/OXpmOH/FVLtwS+8ng1cAmpCujPwteJZNcDG0sF2n/sc0+SQf49fdyUK0ty
+VUwFj9tmWxyR/M=
-----END CERTIFICATE-----
"""


def _tls() -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cadata=CADEIA)
    return ctx


class Horus(Http):
    """comum.Http com o contexto TLS acima."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 120):
        super().__init__(pausa, tentativas, tempo)
        self._abridor = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_tls()))

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"} | (cabecalhos or {})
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
                if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    break   # certificado vencido ou de outro nome: tentar de novo não muda nada
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def pagina(self, base: str, ano: int, mes: int) -> str:
        url = CONSULTA.format(base=base, ano=ano, mes=mes)
        st, corpo = self.chamar(url)
        if st != 200:
            raise ConnectionError(f"{url}: HTTP {st}")
        return corpo.decode("utf-8", "replace")


def bases(link: str) -> list[str]:
    """`https://<subdomínio>` do link e, depois, o mesmo subdomínio no outro domínio da Horus (.com ↔ .com.br)."""
    s = (link or "").strip()
    host = urllib.parse.urlsplit(s if "://" in s else "https://" + s).hostname or ""
    m = re.fullmatch(r"([a-z0-9-]+)\.horusdm\.com(\.br)?", host.lower())
    if not m:
        raise SemConsulta(f"o link não é de um portal da Horus: {link}")
    sub, br = m.group(1), bool(m.group(2))
    dominios = ["horusdm.com.br", "horusdm.com"] if br else ["horusdm.com", "horusdm.com.br"]
    return [f"https://{sub}.{d}" for d in dominios]


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _num(s: str) -> float | None:
    s = (s or "").replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


_TABELA = re.compile(r"<table\b[^>]*\bid=[\"']dataTableExample[\"'][^>]*>(.*?)</table>", re.S | re.I)
_COLUNAS = {"NOME": "nome", "CARGO": "cargo", "UNIDADE": "unidade", "PROVENTOS": "bruto", "VALOR LIQUIDO": "liquido",
            "LIQUIDO": "liquido"}


def tabela(pagina: str) -> list[dict] | None:
    """As pessoas da tabela da folha ({nome, cargo, unidade, bruto, liquido}); None se a página não tem a tabela."""
    pagina = re.sub(r"<!--.*?-->", "", pagina, flags=re.S)
    m = _TABELA.search(pagina)
    if not m:
        return None
    corpo = m.group(1)
    cab = re.search(r"<thead\b.*?</thead>", corpo, re.S | re.I)
    nomes = [sem_acento(_texto(x)) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", cab.group(0) if cab else "", re.S)]
    idx = {_COLUNAS[n]: i for i, n in enumerate(nomes) if n in _COLUNAS}
    if not {"nome", "cargo", "bruto"} <= idx.keys():
        return None
    tb = re.search(r"<tbody\b.*?(?:</tbody>|$)", corpo, re.S | re.I)
    out = []
    for linha in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tb.group(0) if tb else "", re.S | re.I):
        cel = [_texto(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", linha, re.S | re.I)]
        if len(cel) != len(nomes):
            continue   # "Nenhum registro encontrado" e afins
        out.append({"nome": cel[idx["nome"]], "cargo": cel[idx["cargo"]],
                    "unidade": cel[idx["unidade"]] if "unidade" in idx else "",
                    "bruto": _num(cel[idx["bruto"]]),
                    "liquido": _num(cel[idx["liquido"]]) if "liquido" in idx else None})
    return out


# Na Câmara, o vice-presidente da Mesa às vezes vem só com o posto ("VICE PRESIDENTE DA CAMARA", Campina Verde).
_VICE_PRESIDENTE = re.compile(r"^\s*VICE[\s\-_.]*PRESIDENTE\s+(DA\s+)?CAMARA\b")


def eleito(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if not m and orgao == "camara" and _VICE_PRESIDENTE.search(sem_acento(cargo)):
        return "vereador"
    return m


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def abrir(h: Horus, link: str, ano: int, mes: int) -> tuple[str, list[dict]]:
    """A base que responde (o domínio do link ou o outro) e a tabela do mês pedido."""
    erros = []
    for base in bases(link):
        try:
            pessoas = tabela(h.pagina(base, ano, mes))
        except ConnectionError as e:
            erros.append(str(e))
            continue
        if pessoas is None:
            raise SemConsulta(f"{base}/despesasPessoal não tem a tabela da folha com nome, cargo e proventos")
        return base, pessoas
    raise ConnectionError(" | ".join(erros))


def coletar(orgao: dict, meses: int, h: Horus | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    h = h or Horus()
    hoje = hoje or date.today()
    base, pessoas = abrir(h, orgao.get("link") or "", hoje.year, hoje.month)
    resumo = {"consulta": base + "/despesasPessoal", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # O último mês com folha: de hoje para trás.
    ultimo, por_mes = None, {}
    for n in range(MESES_VAZIOS):
        a, m = _antes(hoje.year, hoje.month, n)
        if n:
            pessoas = tabela(h.pagina(base, a, m)) or []
        if pessoas:
            ultimo, por_mes[(a, m)] = (a, m), pessoas
            break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = tabela(h.pagina(base, a, m)) or []

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    coletado = date.today().isoformat()
    out, cargos = [], set()
    for ano, mes in publicados:
        for p in por_mes[(ano, mes)]:
            mand = eleito(p["cargo"], orgao["orgao"])
            if not mand:
                continue
            cargos.add(p["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="horusdm", mandato=mand,
                nome=p["nome"], cargo=p["cargo"], competencia=f"{ano}-{mes:02d}", bruto=p["bruto"],
                liquido=p["liquido"], situacao="", fonte=CONSULTA.format(base=base, ano=ano, mes=mes),
                coletado_em=coletado))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
