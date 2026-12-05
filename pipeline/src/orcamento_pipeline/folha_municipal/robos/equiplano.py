"""Robô da Equiplano (Paraná): dois portais, os dois sem captcha.

1. Portal antigo, `https://<cidade>pr.equiplano.com.br:<porta>/transparencia/...` (quase todos). A página
   "Relação de Servidores / Salários Detalhado" lista as entidades (prefeitura, Câmara, fundos) num <select> e, por
   baixo, chama `srhRelacaoDeServidoresSalariosDetalhado/srhRelacaoDeServidoresSalariosDetalhadoAjax` (POST de
   formulário: entidade, exercício, mês, nome, start/length) que devolve JSON com nome, cargo, vantagens e descontos.
   O portal não filtra por cargo, então: num mês pequeno (até alguns milhares de linhas) lemos a folha inteira e
   guardamos só os eleitos; numa prefeitura grande (Toledo tem ~5 mil por mês), lemos a folha inteira só no mês mais
   recente e, nos outros meses, buscamos pelo nome de cada eleito achado (o filtro de nome é por trecho).
   Alguns servidores mandam o certificado sem o intermediário; buscamos o intermediário no endereço que o próprio
   certificado indica (o mesmo que o navegador faz) e a verificação continua ligada.
2. Portal novo, `https://portal-<prefeitura|legislativo|camara>-<cidade>.equiplano.cloud` (Angular), API
   `https://api.equiplano.cloud/transparencia/`: `dominio/check/<domínio>` dá os códigos do cliente;
   `pre_carregamento_relatorio/entidade_por_exercicio` as entidades; `pes_relacao_servidores_salarios_detalhado/
   listMes` os meses com folha e `.../listServidores` a folha do mês (inteira, sem paginar).

Quando o link do PNTP é o site da prefeitura ou da Câmara, procuramos nele o link do portal da Equiplano; se não
houver, usamos o portal da Equiplano do outro órgão da mesma cidade (o portal antigo serve prefeitura e Câmara).
O portal antigo também roda no servidor da própria prefeitura (`<host>:<porta>/transparencia`, sem "equiplano" no
endereço): ele é reconhecido pela página (logo e estilos da Equiplano).
Nenhum dos dois portais mostra CPF.
"""

from __future__ import annotations

import html as _html
import json
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date

from ..comum import ORGAOS, UA, Http, Linha, SemConsulta, ler_csv, mandato, sem_acento

EMPRESAS = ("equiplano", "outra:metajuris.com.br")   # metajuris: o portal antigo em abatia.metajuris.com.br (05/12/2026)
API_NOVA = "https://api.equiplano.cloud/transparencia"
DETALHADO = "srhRelacaoDeServidoresSalariosDetalhado"
SIMPLES = "srhRelacaoDeServidoresSalarios"   # reserva: quando o detalhado não está configurado para a entidade
MESES = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
         "NOVEMBRO", "DEZEMBRO"]
GRANDE = 1500        # acima disso (linhas num mês), os meses antigos são buscados pelo nome de cada eleito
POR_PAGINA = 1000
VOLTA_MAX = 12       # meses vazios a mais que aceitamos olhar para trás antes de desistir

# Cargos que comum.mandato não reconhece: "PRESIDENTE DE CAMARA" (Cafeara) e, em Inácio Martins, "Subsidio de
# Vereador" e "Subsidio Presidente Camara".
_PRESIDENTE = re.compile(r"^\s*PRESIDENTE\s+(?:D[AEO]\s+)?CAMARA\b", re.I)
_SUBSIDIO = re.compile(r"^\s*SUBSIDIO\s+(?:D[AEO]\s+)?", re.I)


def mandato_local(cargo: str) -> str | None:
    c = _SUBSIDIO.sub("", sem_acento(cargo))
    return mandato(cargo) or mandato(c) or ("vereador" if _PRESIDENTE.search(c) else None)


# --- HTTP: uma chamada por vez em cada servidor, com o intermediário do certificado quando faltar ---

_SSL = ssl.create_default_context()
_SSL_TRAVA = threading.Lock()
_INTERMEDIARIOS: set[str] = set()
_SERVIDORES: dict[str, list] = defaultdict(lambda: [threading.Lock(), 0.0])
_SERVIDORES_TRAVA = threading.Lock()
_AIA = re.compile(rb"(https?://[\x21-\x7e]+?\.(?:crt|cer|der))")


def _completar_cadeia(host: str, porta: int) -> bool:
    """Busca o certificado intermediário que o servidor não mandou (pelo endereço "CA Issuers" do próprio
    certificado, como faz o navegador) e o junta aos confiáveis. A verificação continua: só aceitamos o
    intermediário se ele for assinado por uma raiz que já é confiável."""
    sem = ssl.create_default_context()
    sem.check_hostname, sem.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection((host, porta), timeout=30) as s, sem.wrap_socket(s, server_hostname=host) as t:
        der = t.getpeercert(binary_form=True)
    novos = False
    for _ in range(3):  # o intermediário pode precisar de outro
        urls = [u.decode() for u in _AIA.findall(der or b"")]
        url = next((u for u in urls if u not in _INTERMEDIARIOS), None)
        if not url:
            break
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            der = r.read()
        with _SSL_TRAVA:
            _SSL.load_verify_locations(cadata=der if der[:1] == b"\x30" else der.decode())
            _INTERMEDIARIOS.add(url)
        novos = True
    return novos


class Cliente(Http):
    """Como comum.Http, mas com corpo de formulário, cabeçalhos livres, uma chamada por vez em cada servidor e a
    cadeia do certificado completada quando o servidor manda só o certificado final."""

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None, form: dict | None = None
               ) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json, text/html"} | (cabecalhos or {})
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        elif corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        p = urllib.parse.urlsplit(url)
        with _SERVIDORES_TRAVA:
            trava = _SERVIDORES[p.netloc]
        erro = None
        with trava[0]:
            for i in range(self.tentativas):
                espera = self.pausa - (time.monotonic() - trava[1])
                if espera > 0:
                    time.sleep(espera)
                trava[1] = time.monotonic()
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
                                                timeout=self.tempo, context=_SSL) as r:
                        return r.status, r.read()
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == self.tentativas - 1:
                        return e.code, e.read()
                    erro = e
                except urllib.error.URLError as e:
                    erro = e
                    if isinstance(e.reason, ssl.SSLCertVerificationError) and "issuer" in str(e.reason):
                        if _completar_cadeia(p.hostname, p.port or 443):
                            continue
                        break
                except (TimeoutError, ConnectionError) as e:
                    erro = e
                time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def json(self, url: str, **kw):
        st, corpo = self.chamar(url, **kw)
        if st >= 400:
            raise ConnectionError(f"{st} {url}: {corpo[:150]!r}")
        return json.loads(corpo or b"null")


# --- números e nomes ---

def _num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").strip()
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _eh_orgao(nome: str, orgao: str) -> int:
    """Nota da entidade para o órgão (0 = não serve; maior = melhor)."""
    n = sem_acento(nome).upper()
    if re.search(r"NAO USAR", n):  # Foz do Jordão: "*** NÂO USAR *** CÂMARA MUNICIPAL"
        return 0
    if orgao == "camara":
        return 2 * bool(re.search(r"\bCAMARA\b|LEGISLATIV", n))
    if re.search(r"\bCAMARA\b|LEGISLATIV|FUNDO|\bPREV|REGIME PROPRIO|RPPS|AUTARQ|SAAE|SERVICO|CONSORC|FUNDAC|INSTITUTO|CAIXA|INSS", n):
        return 0
    return 3 if re.search(r"PREFEITURA|PODER EXECUTIVO", n) else 2 if re.search(r"\bMUNICIPIO\b", n) else 0


# --- de onde vem o portal ---

def _portal(link: str) -> tuple[str, str] | None:
    """('antigo', base .../transparencia) ou ('novo', domínio) a partir de um endereço da Equiplano."""
    link = _html.unescape(link or "")
    m = re.match(r"(https?://portal-([^./]+)\.equiplano\.cloud)", link)
    if m:
        return "novo", m.group(2)
    m = re.match(r"(https?://[^/?#]*equiplano[^/?#]*)(?:/+|$)", link)
    if m:
        return "antigo", m.group(1) + "/transparencia"
    # O portal antigo em servidor do órgão (http://187.95.103.124:7474/transparencia/srhRelacaoDeServidores...):
    # o caminho /transparencia/srh... é só da Equiplano.
    m = re.match(r"(https?://[^/?#]+)/+transparencia/+srh", link, re.I)
    if m:
        return "antigo", m.group(1) + "/transparencia"
    return None


def _portal_do_link(link: str, cli: Cliente) -> tuple[str, str] | None:
    p = _portal(link)
    if p or not link.startswith("http"):
        return p
    # o link é o site do órgão: procurar nele o link do portal da Equiplano
    try:
        st, corpo = cli.chamar(link, cabecalhos={"Accept": "text/html"})
    except ConnectionError:
        return None
    texto = corpo.decode("utf-8", "replace") if st < 400 else ""
    achados = [_portal(u) for u in re.findall(r"""https?://[^"'\s<>]*equiplano[^"'\s<>]*""", texto)]
    achados = [a for a in achados if a]
    if achados:
        return max(achados, key=achados.count)
    return portal_proprio(link, texto)


def portal_proprio(link: str, pagina: str) -> tuple[str, str] | None:
    """O portal antigo instalado no servidor da própria prefeitura (Campina do Simão:
    `http://sistema.campinadosimao.com:7474/transparencia/`): a página é a da Equiplano (logo e estilos dela), mas o
    endereço não tem "equiplano"."""
    m = re.match(r"(https?://[^/?#]+/transparencia)(?:[/?#]|$)", link or "", re.I)
    if m and re.search(r"equiplano_logo|/equiplano/css/", pagina or ""):
        return "antigo", m.group(1)
    return None


def achar_portal(orgao: dict, cli: Cliente) -> tuple[str, str]:
    if p := _portal_do_link(orgao.get("link", ""), cli):
        return p
    # o outro órgão da mesma cidade usa um portal da Equiplano (que costuma listar a prefeitura e a Câmara)
    for o in ler_csv(ORGAOS):
        if (o["ibge"] == orgao.get("ibge") and o["empresa"] == "equiplano" and o["orgao"] != orgao["orgao"]
                and (p := _portal_do_link(o["link"], cli))):
            return p
    raise SemConsulta(f"link não é da Equiplano e o site não aponta para o portal: {orgao.get('link')}")


# --- portal antigo ---

class SemDetalhado(Exception):
    """O portal não tem a relação detalhada para a entidade (ex.: "Não existe configuração de Vinculação verbas")."""


class Antigo:
    def __init__(self, base: str, cli: Cliente, relatorio: str = DETALHADO):
        self.base, self.cli, self.rel = base, cli, relatorio

    def entidades_e_anos(self) -> tuple[list[tuple[str, str]], list[int]]:
        st, corpo = self.cli.chamar(f"{self.base}/{self.rel}", cabecalhos={"Accept": "text/html"})
        s = corpo.decode("utf-8", "replace")
        sel = re.search(r'name="formulario\.codEntidade".*?</select>', s, re.S)
        if st >= 400 or not sel:
            erro = SemDetalhado if self.rel == DETALHADO else SemConsulta
            raise erro(f"portal sem a relação de salários ({st}): {self.base}/{self.rel}")
        ents = [(c, _html.unescape(n).strip()) for c, n in re.findall(r'<option value="(\d+)"[^>]*>([^<]+)',
                                                                       sel.group(0))]
        anos = re.search(r'name="formulario\.ano".*?</select>', s, re.S)
        anos = sorted({int(a) for a in re.findall(r'value="(\d{4})"', anos.group(0) if anos else "")}, reverse=True)
        # a relação simples não tem ano no formulário: olhamos os últimos anos, do mais novo para trás
        return ents, anos or list(range(date.today().year, date.today().year - 3, -1))

    def pagina(self, ent: str, ano: int, mes: int, inicio: int = 0, tamanho: int = POR_PAGINA,
               nome: str = "") -> tuple[int, list[dict]]:
        form = {"draw": 1, "start": inicio, "length": tamanho, "formulario.codEntidade": ent,
                "formulario.exercicio": ano, "formulario.mes": mes if self.rel == DETALHADO else MESES[mes - 1],
                "formulario.nomeServidor": nome}
        url = f"{self.base}/{self.rel}/{self.rel}Ajax"
        st, corpo = self.cli.chamar(url, form=form, cabecalhos={"X-Requested-With": "XMLHttpRequest"})
        s = corpo.decode("utf-8", "replace")
        if st >= 400:
            raise ConnectionError(f"{st} {url}: {corpo[:200]!r}")
        if not s.lstrip().startswith("{"):  # o portal devolve a página com um aviso em vez do JSON
            aviso = re.search(r"alert-danger.*?<p>(.*?)</p>", s, re.S)
            aviso = _html.unescape(re.sub(r"<[^>]+>", " ", aviso.group(1))).strip() if aviso else "resposta sem JSON"
            if self.rel == DETALHADO:
                raise SemDetalhado(f"{aviso} ({url}, entidade {ent})")
            raise ConnectionError(f"{aviso} ({url}, entidade {ent})")
        p = (json.loads(s) or {}).get("paginacao") or {}
        return int(p.get("quantidadeTotal") or 0), p.get("registros") or []

    def folha(self, ent: str, ano: int, mes: int, nome: str = "") -> list[dict]:
        total, regs = self.pagina(ent, ano, mes, nome=nome)
        while len(regs) < total:
            _, mais = self.pagina(ent, ano, mes, inicio=len(regs), nome=nome)
            if not mais:
                break
            regs += mais
        return regs

    def fonte(self, ent: str, ano: int, mes: int) -> str:
        if self.rel == SIMPLES:
            return (f"{self.base}/{SIMPLES}/listData?formulario.codEntidade={ent}&formulario.exercicio={ano}"
                    f"&formulario.mes={MESES[mes - 1]}")
        return (f"{self.base}/{DETALHADO}/listServidores?formulario.codEntidade={ent}&formulario.exercicio={ano}"
                f"&formulario.mes={mes}")


def _valores_antigo(r: dict) -> tuple[float | None, float | None]:
    if "vlSalarioBruto" in r:  # relação simples: bruto e líquido prontos
        liquido = _num(r.get("vlLiquido"))
        return _num(r.get("vlSalarioBruto")), (round(liquido, 2) if liquido is not None else None)
    bruto = next((_num(v) for k, v in r.items() if k.startswith("totalVantagensCol")), None)
    if bruto is None:  # soma dos grupos de vantagem
        grupos = [k[len("tpGrupo"):] for k, v in r.items() if k.startswith("tpGrupo") and v == "V"]
        bruto = round(sum(_num(r.get("codigoValor" + g)) or 0 for g in grupos), 2) if grupos else None
    desc = _num(r.get("valorTotalDesconto"))
    return bruto, (round(bruto - desc, 2) if bruto is not None and desc is not None else None)


def coletar_antigo(orgao: dict, meses: int, base: str, cli: Cliente) -> tuple[list[Linha], dict]:
    """Pela relação detalhada; se ela não existir para a entidade ou não tiver eleitos, pela relação simples (mesmos
    nomes e cargos, com bruto, descontos e líquido já somados)."""
    resumo = None
    try:
        linhas, resumo = _coletar_antigo(orgao, meses, base, cli, DETALHADO)
        if linhas:
            return linhas, resumo
        motivo = "a relação detalhada não tem eleitos"  # Porto Barreiro: a detalhada parou em 12/2025
    except SemDetalhado as e:
        linhas, motivo = [], str(e)
    try:
        simples, resumo_s = _coletar_antigo(orgao, meses, base, cli, SIMPLES)
    except (SemConsulta, ConnectionError):
        if resumo is not None:
            return linhas, resumo
        raise
    if not simples and resumo is not None:
        return linhas, resumo
    resumo_s["consulta"] += f" (pela relação simples: {motivo[:120]})"
    return simples, resumo_s


def _coletar_antigo(orgao: dict, meses: int, base: str, cli: Cliente, relatorio: str) -> tuple[list[Linha], dict]:
    a = Antigo(base, cli, relatorio)
    ents, anos = a.entidades_e_anos()
    notas = sorted(((_eh_orgao(n, orgao["orgao"]), c, n) for c, n in ents), reverse=True)
    if not notas or notas[0][0] == 0:
        raise SemConsulta(f"entidade '{orgao['orgao']}' não está no portal {base} ({'; '.join(n for _, n in ents)})")
    _, ent, nome_ent = notas[0]
    hoje = date.today()
    resumo = {"consulta": f"{base}/{relatorio} entidade {ent} ({nome_ent})", "meses_publicados": 0,
              "ultimo_mes": "", "cargos": ""}
    out, cargos, eleitos, vistos, olhados = [], set(), set(), 0, 0
    grande = False
    for ano in [x for x in anos if x <= hoje.year] or [hoje.year]:
        for mes in range(12 if ano < hoje.year else hoje.month, 0, -1):
            if vistos >= meses or olhados >= meses + VOLTA_MAX:
                break
            olhados += 1
            if grande:  # só os eleitos já achados, pelo nome
                total, _ = a.pagina(ent, ano, mes, tamanho=1)
                regs = [r for n in sorted(eleitos) for r in a.folha(ent, ano, mes, nome=n)] if total else []
            else:
                total, regs = a.pagina(ent, ano, mes)
                if total > GRANDE and not vistos:
                    grande = True
                while len(regs) < total:
                    _, mais = a.pagina(ent, ano, mes, inicio=len(regs))
                    if not mais:
                        break
                    regs += mais
            if not total:
                continue
            vistos += 1
            if not resumo["ultimo_mes"]:
                resumo["ultimo_mes"] = f"{ano}-{mes:02d}"
            vistos_mes = set()
            for r in regs:
                cargo = str(r.get("nmCargoServidor") or "").strip()
                m = mandato_local(cargo)
                nome = str(r.get("nmServidor") or "").strip()
                chave = (r.get("matriculaServidor"), nome, cargo)  # a busca por nome pode trazer a mesma linha 2x
                if not m or chave in vistos_mes:
                    continue
                vistos_mes.add(chave)
                cargos.add(cargo)
                eleitos.add(nome)
                bruto, liquido = _valores_antigo(r)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="equiplano", mandato=m,
                    nome=nome, cargo=cargo, competencia=f"{ano}-{mes:02d}", bruto=bruto, liquido=liquido,
                    situacao=str(r.get("dsSituacao") or ""), fonte=a.fonte(ent, ano, mes),
                    coletado_em=hoje.isoformat()))
    resumo["meses_publicados"] = vistos
    resumo["cargos"] = "; ".join(sorted(cargos))
    if grande:
        resumo["consulta"] += " (grande: meses antigos pelo nome dos eleitos)"
    return out, resumo


# --- portal novo ---

class Novo:
    def __init__(self, dominio: str, cli: Cliente):
        self.dominio, self.cli = dominio, cli
        base = {"x-encryption": "false", "x-validate": "false", "x-permission": "false", "x-is-logged": "false"}
        r = cli.json(f"{API_NOVA}/dominio/check/{dominio}", cabecalhos=base | {"x-dominio": dominio})
        d = (r or {}).get("dados") or {}
        if not (r or {}).get("sucesso") or not d.get("valido"):
            raise SemConsulta(f"portal-{dominio}.equiplano.cloud: domínio não reconhecido pela API")
        self.h = base | {"x-entity-uuid": (d.get("entidade") or {}).get("uuid", ""),
                         "x-county-client-uuid": d.get("municipioClienteUuid", ""),
                         "x-client-uuid": d.get("clienteUuid", "")}

    def get(self, caminho: str, **params):
        # a API responde pela entidade do cabeçalho x-entity-uuid, não pelo parâmetro entidadeUuid: sem trocar o
        # cabeçalho, a Câmara pedida no portal da prefeitura (Capanema) devolve a folha da prefeitura
        h = self.h | ({"x-entity-uuid": params["entidadeUuid"]} if params.get("entidadeUuid") else {})
        return self.cli.json(f"{API_NOVA}/{caminho}?{urllib.parse.urlencode(params)}", cabecalhos=h)

    def entidades(self, ano: int) -> list[dict]:
        return (self.get("pre_carregamento_relatorio/entidade_por_exercicio", exercicio=ano) or {}).get("dados") or []

    def meses(self, ent: str, ano: int) -> list[str]:
        r = self.get("pes_relacao_servidores_salarios_detalhado/listMes", exercicio=ano, entidadeUuid=ent)
        return [d["mes"] for d in (r or {}).get("data") or [] if d.get("mes") in MESES]

    def folha(self, ent: str, ano: int, mes: str) -> tuple[list[dict], dict]:
        r = self.get("pes_relacao_servidores_salarios_detalhado/listServidores", exercicio=ano, mes=mes,
                     entidadeUuid=ent) or {}
        dados = r.get("data") or []
        if r.get("totalCount") and len(dados) < int(r["totalCount"]):
            raise ConnectionError(f"listServidores devolveu {len(dados)} de {r['totalCount']} linhas")
        return dados, r.get("fields") or {}

    def fonte(self, ent: str, ano: int, mes: str) -> str:
        return (f"https://portal-{self.dominio}.equiplano.cloud/relatorio/pessoal/salarios/"
                f"relacao-servidores-salarios-detalhado/lista-de-servidores?entidadeUuid={ent}&exercicio={ano}"
                f"&mes={mes}")


def _campo(rotulos: dict, rx: str) -> str | None:
    for k, v in rotulos.items():
        if re.search(rx, sem_acento(v)):
            return "valorFormatadoCampo" + k[len("labelCampo"):]
    return None


def coletar_novo(orgao: dict, meses: int, dominio: str, cli: Cliente) -> tuple[list[Linha], dict]:
    n = Novo(dominio, cli)
    hoje = date.today()
    anos = list(range(hoje.year, hoje.year - 1 - (meses + VOLTA_MAX) // 12 - 1, -1))
    ents = []
    for ano in anos[:2]:
        ents = n.entidades(ano)
        if ents:
            break
    notas = sorted(((max(_eh_orgao(e.get("valor") or "", orgao["orgao"]),
                         3 * (sem_acento((e.get("tipo") or {}).get("nome") or "") ==
                              ("CAMARA" if orgao["orgao"] == "camara" else "PREFEITURA"))),
                     e["chave"], e.get("valor") or "") for e in ents), reverse=True)
    if not notas or notas[0][0] == 0:
        raise SemConsulta(f"entidade '{orgao['orgao']}' não está em portal-{dominio}.equiplano.cloud")
    _, ent, nome_ent = notas[0]
    resumo = {"consulta": f"portal-{dominio}.equiplano.cloud entidade {nome_ent}", "meses_publicados": 0,
              "ultimo_mes": "", "cargos": ""}
    lista = []
    for ano in anos:
        lista += [(ano, m) for m in sorted(n.meses(ent, ano), key=MESES.index, reverse=True)]
        if len(lista) >= meses:
            break
    lista = lista[:meses]
    out, cargos = [], set()
    for ano, mes in lista:
        regs, rotulos = n.folha(ent, ano, mes)
        cb, cl = _campo(rotulos, r"TOTAL VANTAG|BRUT"), _campo(rotulos, r"LIQUID")
        num = MESES.index(mes) + 1
        vistos_mes = set()
        for r in regs:
            cargo = str(r.get("nmCargoServidor") or "").strip()
            m = mandato_local(cargo)
            nome = str(r.get("nmServidor") or "").strip()
            chave = (r.get("matriculaServidor"), nome, cargo)
            if not m or chave in vistos_mes:
                continue
            vistos_mes.add(chave)
            cargos.add(cargo)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="equiplano", mandato=m,
                nome=nome, cargo=cargo, competencia=f"{ano}-{num:02d}",
                bruto=_num(r.get(cb)) if cb else None, liquido=_num(r.get(cl)) if cl else None,
                situacao=str(r.get("dsSituacao") or ""), fonte=n.fonte(ent, ano, mes),
                coletado_em=hoje.isoformat()))
    if lista:
        resumo["ultimo_mes"] = f"{lista[0][0]}-{MESES.index(lista[0][1]) + 1:02d}"
    resumo["meses_publicados"] = len(lista)
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo


def coletar(orgao: dict, meses: int, cli: Cliente | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    cli = cli or Cliente(tempo=120)
    tipo, onde = achar_portal(orgao, cli)
    if tipo == "novo":
        return coletar_novo(orgao, meses, onde, cli)
    return coletar_antigo(orgao, meses, onde, cli)
