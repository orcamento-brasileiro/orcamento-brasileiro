"""Robô da TC Gestão Pública (portal<cidade>.tcgestaopublica.com.br): prefeituras e Câmaras de Alagoas.

Cada órgão tem o seu subdomínio (portalanadia, portalcmestrela...) com o mesmo portal ASP.NET MVC + DevExpress.
A página `/Folha` tem um formulário (Ano, Mês por extenso sem acento, Nome, Cargo) e uma grade de 10 linhas por
página. A grade guarda o filtro na sessão: pedir `/Folha` (cookie de sessão), mandar o formulário com o mês por
POST e então `/Folha/ExportToCSV` devolve em CSV (cp1252, separado por `;`) todas as linhas do mês que passam no
filtro, sem paginação. Sem login nem captcha.

O campo Cargo filtra por trecho do nome (sem diferença de maiúscula): o robô pede só os trechos de
comum.BUSCA_CARGOS (PREFEIT, VEREAD...), um de cada vez, junta as respostas e guarda só os cargos de mandato
(comum.mandato). Um mês conta como publicado se algum trecho trouxe linhas.

Colunas do CSV: Órgão; Nome; CPF; Vínculo; Cargo; Salário; Benefícios/Outras Vantagens/Comissão; Previdência;
I.R.R.F.; Outros Descontos; Total dos Proventos; Total dos Descontos; Salário Líquido. Bruto = Total dos
Proventos; líquido = Salário Líquido. Alguns portais (Canapi, desde 06/2025) deixam o Total dos Proventos em zero e
põem o valor só em Salário e Outras Vantagens; nesse caso o bruto é a soma dessas duas (Salário menos Previdência e
I.R.R.F. dá o líquido publicado). O CPF vem mascarado e não é lido nem guardado.
"""

from __future__ import annotations

import csv
import http.cookiejar
import io
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from collections import Counter

from ..comum import BUSCA_CARGOS, UA, Linha, SemConsulta, mandato, sem_acento

EMPRESAS = ("outra:tcgestaopublica.com.br",)   # valores da coluna `empresa` do orgaos.csv
# Até quantos meses para trás procurar o último mês publicado: há portais com a folha parada desde 2025.
PROCURA = 36
MESES = ["Janeiro", "Fevereiro", "Marco", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro",
         "Novembro", "Dezembro"]


class Portal:
    """Uma sessão (com cookie) num portal da TC Gestão. Pausa entre chamadas e novas tentativas em erro de rede."""

    def __init__(self, base: str, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        self.base = base.rstrip("/")
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self._aberto = False

    def chamar(self, caminho: str, form: dict | None = None) -> tuple[int, str, bytes]:
        dados = urllib.parse.urlencode(form).encode() if form is not None else None
        req = urllib.request.Request(self.base + caminho, data=dados, headers={"User-Agent": UA})
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(req, timeout=self.tempo) as r:
                    return r.status, r.headers.get("Content-Type", ""), r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.headers.get("Content-Type", ""), e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{self.base}{caminho}: {erro}")

    def abrir(self) -> str:
        """A página da folha (abre a sessão). SemConsulta se não for o formulário da folha."""
        st, _, corpo = self.chamar("/Folha")
        if st >= 400:
            raise SemConsulta(f"{self.base}/Folha respondeu {st}")
        pagina = corpo.decode("utf-8", "replace")
        if "ExportToCSV" not in pagina or 'name="Ano"' not in pagina:
            raise SemConsulta(f"{self.base}/Folha não tem a consulta da folha com exportação")
        self._aberto = True
        return pagina

    def folha(self, ano: int, mes: int, cargo: str = "") -> list[dict]:
        """As linhas do mês cujo cargo contém `cargo` (todas as colunas menos o CPF)."""
        if not self._aberto:
            self.abrir()
        m = MESES[mes - 1]
        form = {"Ano_VI": str(ano), "Ano": str(ano), "Ano$DDD$L": str(ano),
                "Mes_VI": m, "Mes": m, "Mes$DDD$L": m, "Nome": "", "Cargo": cargo}
        # A exportação lê o filtro da sessão e às vezes responde 500 (servidor instável): manda o formulário de novo.
        for i in range(self.tentativas):
            st, _, _ = self.chamar("/Folha", form)
            if st >= 400:
                raise ConnectionError(f"{self.base}/Folha (POST {m}/{ano}): {st}")
            st, tipo, corpo = self.chamar("/Folha/ExportToCSV", form)
            if st < 500:
                break
            time.sleep(3 * (i + 1))
        if st >= 400:
            raise ConnectionError(f"{self.base}/Folha/ExportToCSV ({m}/{ano}): {st}")
        return ler_csv_folha(corpo, tipo)


def _texto(corpo: bytes, tipo: str) -> str:
    cs = re.search(r"charset=([\w-]+)", tipo or "", re.I)
    if corpo.startswith(b"\xef\xbb\xbf"):
        return corpo[3:].decode("utf-8", "replace")
    if cs:
        try:
            return corpo.decode(cs.group(1), "replace")
        except LookupError:
            pass
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("cp1252", "replace")


# Cabeçalho do CSV (sem acento, maiúsculo) -> nome do campo. O CPF fica de fora de propósito.
_COLUNAS = {"ORGAO": "orgao", "NOME": "nome", "VINCULO": "vinculo", "CARGO": "cargo", "SALARIO": "salario",
            "BENEFICIOS/OUTRAS VANTAGENS/COMISSAO": "vantagens", "TOTAL DOS PROVENTOS": "bruto",
            "SALARIO LIQUIDO": "liquido"}


def ler_csv_folha(corpo: bytes, tipo: str = "") -> list[dict]:
    """As linhas do CSV exportado, só com órgão, nome, vínculo, cargo e valores (sem CPF)."""
    linhas = list(csv.reader(io.StringIO(_texto(corpo, tipo)), delimiter=";"))
    if not linhas:
        return []
    cab = [_COLUNAS.get(sem_acento(c).strip()) for c in linhas[0]]
    if "cargo" not in cab or "bruto" not in cab:
        raise ValueError(f"CSV da folha sem as colunas esperadas: {len(linhas[0])} colunas")
    out = []
    for lin in linhas[1:]:
        if not any(x.strip() for x in lin):
            continue
        out.append({c: v.strip() for c, v in zip(cab, lin) if c})
    return out


def _num(s) -> float | None:
    s = str(s or "").replace("R$", "").replace("\xa0", "").strip()
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def folha_eleitos(p: Portal, ano: int, mes: int) -> list[dict]:
    """As linhas do mês que casam com algum trecho de BUSCA_CARGOS. Uma linha que casa com dois trechos
    ("VEREADOR PRESIDENTE") vem uma vez só; linhas iguais dentro da mesma resposta ficam todas."""
    vezes: Counter = Counter()
    por_chave: dict = {}
    for termo in BUSCA_CARGOS:
        cont = Counter()
        for r in p.folha(ano, mes, termo):
            k = tuple(sorted(r.items()))
            cont[k] += 1
            por_chave[k] = r
        vezes |= cont   # o maior número de vezes que a linha apareceu numa mesma resposta
    return [por_chave[k] for k, n in vezes.items() for _ in range(n)]


def bruto(r: dict) -> float | None:
    """O Total dos Proventos ou, se vier zerado, Salário + Outras Vantagens."""
    total = _num(r.get("bruto"))
    if total:
        return total
    soma = (_num(r.get("salario")) or 0) + (_num(r.get("vantagens")) or 0)
    return soma or total


def _antes(ano: int, mes: int, n: int) -> tuple[int, int]:
    i = ano * 12 + (mes - 1) - n
    return i // 12, i % 12 + 1


def base_do_link(link: str) -> str:
    """'http://portalcmroteiro.tcgestaopublica.com.br/Folha' -> 'https://portalcmroteiro.tcgestaopublica.com.br'."""
    host = urllib.parse.urlsplit(link if "://" in link else "https://" + link).hostname or ""
    if not host.endswith("tcgestaopublica.com.br"):
        raise SemConsulta(f"o link {link} não é de um portal da TC Gestão")
    return "https://" + host


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = base_do_link(orgao["link"])
    p = p or Portal(base)
    p.abrir()
    hoje = hoje or date.today()
    resumo = {"consulta": base + "/Folha", "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}

    # O último mês publicado: do mês corrente para trás, até PROCURA meses.
    ultimo, por_mes = None, {}
    for n in range(PROCURA):
        a, m = _antes(hoje.year, hoje.month, n)
        linhas = folha_eleitos(p, a, m)
        if linhas:
            ultimo, por_mes[(a, m)] = (a, m), linhas
            break
    if not ultimo:
        return [], resumo
    for n in range(1, meses):
        a, m = _antes(*ultimo, n)
        por_mes[(a, m)] = folha_eleitos(p, a, m)

    publicados = sorted((k for k, v in por_mes.items() if v), reverse=True)
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"
    resumo["meses_publicados"] = len(publicados)
    fonte = base + "/Folha"
    coletado = date.today().isoformat()
    out, cargos = [], set()
    for ano, mes in publicados:
        for r in por_mes[(ano, mes)]:
            cargo = r.get("cargo", "")
            mand = mandato(cargo)
            if not mand:
                continue
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="tcgestao", mandato=mand,
                nome=r.get("nome", ""), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=bruto(r), liquido=_num(r.get("liquido")),
                situacao=r.get("vinculo", ""), fonte=fonte, coletado_em=coletado))
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
