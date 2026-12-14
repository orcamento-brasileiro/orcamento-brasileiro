"""Robô da Câmara Municipal do Rio de Janeiro (RJ): a folha mensal do "Remuneração do Servidor" (Scriptcase).

A Câmara publica a folha em `aplicsc.camara.rj.gov.br/scriptcase/sistemas/contracheque/Ctrl_Pesquisa/`, sem captcha
nem login. A tela tem ano, mês, folha ("Normal") e vínculo; ao escolher o mês, o Scriptcase responde por AJAX
(`rs=ajax_Ctrl_Pesquisa_event_cmp_tipo_folha_onchange`) com um iframe da consulta `Cons_ExportarServidoresFolha`
cujo parâmetro `glo_idFolha` é o número da folha daquele mês (11/2026 = 202, 10/2026 = 201, 12/2025 = 189). Mês
ainda não publicado responde "Por favor selecione a folha que deseja exibir", sem iframe.

A consulta lista todo mundo (~2.200 linhas): Nome, Vinculo, Simbolo, Cargo e "Remuneracao Liquida". O robô pede a
exportação CSV da própria tela (`Cons_ExportarServidoresFolha_export_ctrl.php`, que gera o arquivo em
`/scriptcase/tmp/` e avisa por um arquivo de progresso `sc_pb_<md5>.txt`) e guarda só as linhas de vínculo VEREADOR
(51 por mês). Só há o líquido: o bruto fica None. A folha pedida é sempre a "Normal" (código 1): 13º e outras folhas
ficam de fora. A busca por nome leva a `Ctrl_Cpf/` (pede CPF) e não é usada; a exportação não tem CPF.

O servidor não manda o certificado intermediário (Sectigo Public Server Authentication CA OV R36, do
`http://crt.sectigo.com/SectigoPublicServerAuthenticationCAOVR36.crt`, válido até 21/03/2036): a sessão usa o
certifi mais esse intermediário, guardado aqui.

Em 13/12/2026 (domingo) o servidor não respondia em porta nenhuma; em 14/12/2026 voltou.
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import ssl
import time
from datetime import date

from ..comum import SemConsulta, sem_acento
from ._mensal import Sessao, num, percorrer

EMPRESAS = ("cmrio",)
BASE = "https://aplicsc.camara.rj.gov.br/scriptcase/sistemas/contracheque/"
TELA = BASE + "Ctrl_Pesquisa/"
GRADE = BASE + "Cons_ExportarServidoresFolha/"
FOLHA_NORMAL = "1"
VINCULO_TODOS = "1"

SECTIGO_OV_R36 = """
-----BEGIN CERTIFICATE-----
MIIGTDCCBDSgAwIBAgIQLBo8dulD3d3/GRsxiQrtcTANBgkqhkiG9w0BAQwFADBf
MQswCQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQD
Ey1TZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBSNDYw
HhcNMjEwMzIyMDAwMDAwWhcNMzYwMzIxMjM1OTU5WjBgMQswCQYDVQQGEwJHQjEY
MBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTcwNQYDVQQDEy5TZWN0aWdvIFB1Ymxp
YyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gQ0EgT1YgUjM2MIIBojANBgkqhkiG9w0B
AQEFAAOCAY8AMIIBigKCAYEApkMtJ3R06jo0fceI0M52B7K+TyMeGcv2BQ5AVc3j
lYt76TvHIu/nNe22W/RJXX9rWUD/2GE6GF5x0V4bsY7K3IeJ8E7+KzG/TGboySfD
u+F52jqQBbY62ofhYjMeiAbLI02+FqwHeM8uIrUtcX8b2RCxF358TB0NHVccAXZc
FYgZndZCeXxjuca7pJJ20LLUnXtgXcjAE1vY4WvbReW0W6mkeZyNGdmpTcFs5Y+s
yy6LtE5Zocji9J9NlNnReox2RWVyEXpA1ChZ4gqN+ZpVSIQ0HBorVFbBKyhdZyEX
gZgNSNtBRwxqwIzJePJhYd4ZUhO1vk+/uP3nwDk0p95q/j7naXNCSvESnrHPypaB
WRK066nKfPRPi9m9kIOhMdYfS8giFRTcdgL24Ycilj7ecAK9Trh0VbjwouJ4WH+x
bt47u68ZFCD/ac55I0DNHkCpaPruj6e9Rmr7K46wZDAYXuEAqB7tGG/jd6JAA+H2
O44CV98NRsU213f1kScIZntNAgMBAAGjggGBMIIBfTAfBgNVHSMEGDAWgBRWc1hk
lfmSGrASKgRieaFAFYghSTAdBgNVHQ4EFgQU42Z0u3BojSxdTg6mSo+bNyKcgpIw
DgYDVR0PAQH/BAQDAgGGMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0lBBYwFAYI
KwYBBQUHAwEGCCsGAQUFBwMCMBsGA1UdIAQUMBIwBgYEVR0gADAIBgZngQwBAgIw
VAYDVR0fBE0wSzBJoEegRYZDaHR0cDovL2NybC5zZWN0aWdvLmNvbS9TZWN0aWdv
UHVibGljU2VydmVyQXV0aGVudGljYXRpb25Sb290UjQ2LmNybDCBhAYIKwYBBQUH
AQEEeDB2ME8GCCsGAQUFBzAChkNodHRwOi8vY3J0LnNlY3RpZ28uY29tL1NlY3Rp
Z29QdWJsaWNTZXJ2ZXJBdXRoZW50aWNhdGlvblJvb3RSNDYucDdjMCMGCCsGAQUF
BzABhhdodHRwOi8vb2NzcC5zZWN0aWdvLmNvbTANBgkqhkiG9w0BAQwFAAOCAgEA
BZXWDHWC3cubb/e1I1kzi8lPFiK/ZUoH09ufmVOrc5ObYH/XKkWUexSPqRkwKFKr
7r8OuG+p7VNB8rifX6uopqKAgsvZtZsq7iAFw04To6vNcxeBt1Eush3cQ4b8nbQR
MQLChgEAqwhuXp9P48T4QEBSksYav7+aFjNySsLYlPzNqVM3RNwvBdvp6vgDtGwc
xlKQZVuuNVIaoYyls8swhxDeSHKpRdxRauTLZ+pl+wGvy0pnrLEJGSz9mOEmfbod
e/XopR2NGqaHJ6bIjyxPu6UtyQGI26En7UAEozACrHz06Nx2jTAY9E6NeB6XuobE
wLK025ZRmvglcURG1BrV24tGHHTgxCe8M3oGlpUSMTKQ2dkgljZVYt+gKdFtWELZ
MuRdi+X3XsrR8LFz+aLUiDRfQqhmw3RxjIyVKvvu9UPYY1nsvxYmFnUSeM+2q1z/
iPUry+xDY9MC6+IhleKT094VKdFVp7LXH42+wvU+17lRolQ2mK2N/nBLVBwaIhib
QXw4VYKwB86Bc6eS6iqsc94KEgD/U4VsjmgfhK+Xp4NM+VYzTTa3QeV3p8xOM0cw
q1p8oZFA+OBcz3FYWpDIe5j0NWKlw9hXsTyPY/HeZUV59akskSOSRSmDfe8wJDPX
58uB9/7lud0G3x0pxQAcffP0ayKavNwDTw4UfJ34cEw=
-----END CERTIFICATE-----
"""


def contexto_tls() -> ssl.SSLContext:
    import certifi

    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cadata=SECTIGO_OV_R36.strip())
    return ctx


def script_case_init(pagina: str) -> str:
    m = re.search(r'name="script_case_init"\s+value="(\d+)"', pagina)
    if not m:
        raise SemConsulta("a tela do contracheque da Câmara do Rio mudou (sem script_case_init)")
    return m.group(1)


def id_folha(resposta_ajax: str) -> str | None:
    """O glo_idFolha do iframe que a resposta AJAX do Scriptcase monta; None se o mês não tem folha."""
    m = re.search(r"glo_idFolha\*scin(\d+)\*scout", resposta_ajax)
    return m.group(1) if m else None


def arquivo_de_progresso(pagina_exportacao: str) -> tuple[str, str]:
    """(endereço do iframe que gera o CSV, md5 do arquivo de progresso) da página de exportação."""
    m = re.search(r'<iframe[^>]*src="([^"]*pbmd5=(\w+)[^"]*)"', pagina_exportacao)
    if not m:
        raise ValueError("a página de exportação não trouxe o iframe do CSV")
    return html.unescape(m.group(1)), m.group(2)


def ler_csv(texto: str) -> list[dict]:
    """As linhas de vereador da exportação CSV (Nome;Vinculo;Simbolo;Cargo;Remuneracao Liquida)."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    cab = [re.sub(r"\s+", " ", sem_acento(c)).strip() for c in next(leitor, [])]
    try:
        i_nome, i_vinc, i_cargo = cab.index("NOME"), cab.index("VINCULO"), cab.index("CARGO")
        i_liq = cab.index("REMUNERACAO LIQUIDA")
    except ValueError as e:
        raise SemConsulta(f"a exportação da Câmara do Rio mudou de colunas: {cab}") from e
    out = []
    for r in leitor:
        if len(r) <= max(i_nome, i_vinc, i_cargo, i_liq):
            continue
        vinculo, cargo = r[i_vinc].strip(), r[i_cargo].strip()
        # o vereador vem com vínculo VEREADOR e cargo vazio; os servidores têm o cargo na outra coluna
        if sem_acento(vinculo) != "VEREADOR":
            continue
        out.append({"nome": r[i_nome].strip(), "cargo": cargo or vinculo, "bruto": None,
                    "liquido": num(r[i_liq])})
    return out


class Camara:
    """Uma sessão no Scriptcase da Câmara: a tela dá o script_case_init; cada mês vira um idFolha e um CSV."""

    def __init__(self, s: Sessao):
        self.s = s
        self.init: str | None = None

    def _texto(self, url: str, form=None) -> str:
        st, _, corpo = self.s.pedir(url, form)
        if st >= 400:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("latin-1", "replace")

    def id_do_mes(self, ano: int, mes: int) -> str | None:
        if self.init is None:
            self.init = script_case_init(self._texto(TELA))
        args = [str(ano), f"{mes:02d}", FOLHA_NORMAL, "", self.init]
        form = [("rs", "ajax_Ctrl_Pesquisa_event_cmp_tipo_folha_onchange"), ("rst", ""),
                ("rsrnd", str(int(time.time() * 1000)))] + [("rsargs[]", a) for a in args]
        return id_folha(self._texto(TELA, form))

    def csv_do_mes(self, idf: str) -> str:
        grade = self._texto(f"{GRADE}?script_case_init={self.init}&nmgp_url_saida=/scriptcase/sistemas/contracheque/"
                            f"Ctrl_Pesquisa/&nmgp_parms=glo_idFolha*scin{idf}*scoutopcao*scininicio*scoutglo_filtro"
                            f"*scin{VINCULO_TODOS}*scout")
        init = script_case_init(grade)
        exp = self._texto(GRADE + "Cons_ExportarServidoresFolha_export_ctrl.php", {
            "nmgp_opcao": "csv", "nm_delim_line": "1", "nm_delim_col": "1", "nm_delim_dados": "1",
            "nm_label_csv": "S", "SC_module_export": "grid", "nmgp_password": "", "script_case_init": init})
        src, md5 = arquivo_de_progresso(exp)
        self._texto(GRADE + src)   # gera o arquivo (a resposta volta quando termina)
        progresso = BASE.split("/scriptcase/")[0] + f"/scriptcase/tmp/sc_pb_{md5}.txt"
        for _ in range(60):
            st, _, corpo = self.s.pedir(progresso)
            if st == 200:
                try:
                    p = json.loads(corpo)
                except ValueError:
                    p = {}
                if p.get("complete") and p.get("link"):
                    return self._texto(BASE.split("/scriptcase/")[0] + p["link"])
            time.sleep(1)
        raise ConnectionError(f"a exportação da folha {idf} não terminou")

    def vereadores(self, ano: int, mes: int) -> list[dict]:
        idf = self.id_do_mes(ano, mes)
        if not idf:
            return []
        regs = ler_csv(self.csv_do_mes(idf))
        if not regs:
            raise ValueError(f"a folha {mes:02d}/{ano} (id {idf}) veio sem nenhum vereador")
        return regs


def coletar(orgao: dict, meses: int, s: Sessao | None = None, hoje: date | None = None) -> tuple[list, dict]:
    if orgao.get("orgao") != "camara":
        raise SemConsulta("o contracheque da Câmara do Rio só tem a folha da Câmara")
    cam = Camara(s or Sessao(pausa=0.8, tempo=180, tls=contexto_tls()))
    return percorrer(orgao, EMPRESAS[0], TELA, meses, cam.vereadores, hoje=hoje)
