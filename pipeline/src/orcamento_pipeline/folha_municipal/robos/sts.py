"""Robô da STS Informática (portais de prefeituras e Câmaras do Piauí, como alagoinha.pi.gov.br/alagoinha/servidores).

Como a página faz, sem captcha nem login (Laravel):
1. `GET <base>/servidores?situacao_status=A` abre o formulário `form_servidores`, com o `_token` da sessão (cookie),
   os anos e os tipos de vínculo. `<base>` é o endereço até o nome do portal (ex.: https://alagoinha.pi.gov.br/alagoinha).
2. `POST <base>/servidores` com ano, mês, o vínculo "Eletivos" (o valor é o texto ou um código), `offset` (o tamanho
   da página) e `page` devolve a lista (nome, cargo, lotação) e "Total: N". O filtro por cargo do portal não funciona; o
   de vínculo funciona, e
   "Eletivos" traz prefeito, vice e vereadores (e às vezes conselheiros tutelares, que ficam de fora aqui).
   Mês sem folha publicada dá "Total: 0".
3. O valor só aparece no "Detalhe" de cada pessoa: `GET <base>/servidores/detalhe?cpf=&matricula=&mes=&ano=`, com os
   códigos que a própria página põe no botão. A tabela "Tipo folha" separa Normal, 13º Salário, férias etc.

CPF: a página põe o CPF (em base64) no botão "Detalhe", e o detalhe só abre com ele (só com a matrícula dá erro 500).
Não há outro caminho com o valor: a exportação XLS traz só CPF mascarado, nome, cargo e lotação, sem valor; não há
consulta de "agentes políticos" à parte. Por isso o robô devolve esse código ao mesmo portal, como o navegador faz,
e o usuário autorizou isso em 04/12/2026 ("pode usar e descartar"), com estas condições, que o código segue:
- o Detalhe só é pedido para prefeito, vice e vereador (`mandato` do cargo da lista); nunca para os outros servidores;
- o código fica só na memória durante a chamada: não é decodificado nem gravado (arquivo, estado, cache, log) e não vai
  para mensagens de erro (ver `_sem_consulta_url`); o teste usa códigos inventados.
A exportação "JSON" do portal traz o CPF completo de todos os servidores e não é usada.

Quase todas as prefeituras STS (49 órgãos, mais 3 Câmaras) ficam num mesmo servidor (107.190.141.98), que deixou de
responder a este endereço por uns 20 minutos depois de ~40 visitas em um minuto (04/12/2026), e de novo no meio da
coleta completa, mesmo com uma chamada a cada 3 s. Por isso: uma trava por servidor (uma chamada por vez, com pausa,
mesmo com --paralelo); a pausa daquele servidor dobra a cada falha (até 30 s); e, depois de alguns órgãos seguidos sem
resposta, o servidor é dado como fora e os órgãos seguintes nem tentam.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato

# valores da coluna `empresa` do orgaos.csv que este robô atende. acessoainformacao.org e appm.org.br são o mesmo
# sistema ("Portal de Transparência - APPM"), no mesmo servidor 107.190.141.98: num robô só, uma trava só para ele.
EMPRESAS = ("sts", "outra:acessoainformacao.org", "outra:appm.org.br")
LIMITE_MESES = 24     # quantos meses para trás procurar folha publicada, a partir do mês de hoje
POR_PAGINA = 50
PAUSA_SERVIDOR = 3.0  # segundos entre duas chamadas ao mesmo servidor (todos os órgãos dele somados)
PAUSA_MAXIMA = 30.0   # a pausa dobra a cada falha de rede no servidor, até aqui, e cai 20% a cada resposta
TEMPO_MAXIMO_ORGAO = 30 * 60  # segundos: um órgão que passa disso vira erro, em vez de prender a rodada
FALHAS_PARA_DESISTIR = 3
# Cada órgão só com os seus mandatos: a Câmara de Cristalândia do Piauí lista um "VICE PREFEITO MUNICIPAL".
DO_ORGAO = {"prefeitura": {"prefeito", "vice-prefeito"}, "camara": {"vereador"}}


class ErroDoPortal(ConnectionError):
    """Erro 500 do portal num mês ou num Detalhe (acontece em dezembro): pula aquilo e segue o órgão."""


def _sem_consulta_url(url: str) -> str:
    """O endereço sem a parte depois de '?': o detalhe leva o CPF ali, e isso não pode ir para o estado nem para o log."""
    return url.split("?", 1)[0]


class _Servidor:
    """Uma trava e a hora da última chamada para cada servidor (pelo IP), compartilhadas entre as threads."""

    _todos: dict[str, "_Servidor"] = {}
    _trava_geral = threading.Lock()

    def __init__(self):
        self.trava = threading.Lock()
        self.ultima = 0.0
        self.falhas_seguidas = 0   # órgãos seguidos que não abriram
        self.pausa = PAUSA_SERVIDOR

    _ip: dict[str, str] = {}   # o IP de cada site, guardado: uma falha de DNS no meio não separa o servidor em dois

    @classmethod
    def de(cls, url: str) -> "_Servidor":
        host = urllib.parse.urlsplit(url).hostname or ""
        chave = cls._ip.get(host)
        if not chave:
            try:
                chave = cls._ip[host] = socket.gethostbyname(host)
            except OSError:
                chave = host
        with cls._trava_geral:
            return cls._todos.setdefault(chave, cls())

    def falhou(self) -> None:
        self.pausa = min(self.pausa * 2, PAUSA_MAXIMA)

    def respondeu(self) -> None:
        """Volta aos poucos à pausa normal (na rodada de 05/12 a pausa ficou em 30 s e cada órgão levou 20 min)."""
        self.pausa = max(PAUSA_SERVIDOR, self.pausa * 0.8)


class Sessao(Http):
    """O `comum.Http` com cookie (o formulário do Laravel pede a sessão), corpo de formulário e trava por servidor."""

    def __init__(self, pausa: float = PAUSA_SERVIDOR, tentativas: int = 2, tempo: int = 30):
        super().__init__(pausa=pausa, tentativas=tentativas, tempo=tempo)
        self.abridor = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"} | (cabecalhos or {})
        dados = urllib.parse.urlencode(corpo).encode() if corpo is not None else None
        srv = _Servidor.de(url)
        erro = None
        for i in range(self.tentativas):
            with srv.trava:
                espera = max(self.pausa, srv.pausa) - (time.monotonic() - srv.ultima)
                if espera > 0:
                    time.sleep(espera)
                try:
                    with self.abridor.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                        corpo_r = r.read()
                        srv.respondeu()
                        return r.status, corpo_r
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == self.tentativas - 1:
                        return e.code, e.read()
                    erro = f"HTTP {e.code}"
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                    erro = type(e).__name__ + (f" {e.reason}" if isinstance(e, urllib.error.URLError) else "")
                    srv.falhou()
                finally:
                    srv.ultima = time.monotonic()
            time.sleep(max(2.0, srv.pausa) * (i + 1))
        raise ConnectionError(f"{_sem_consulta_url(url)}: {erro}")


# --- ler o HTML ---

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _opcoes(pagina: str, campo: str) -> dict[str, str]:
    """{texto: valor} das opções de um <select>. O valor às vezes é o próprio texto, às vezes um código ("3")."""
    m = re.search(r"<select[^>]*\bid=[\"']%s[\"'][^>]*>(.*?)</select>" % campo, pagina, re.S)
    if not m:
        return {}
    return {_texto(txt): html.unescape(v).strip()
            for v, txt in re.findall(r"<option[^>]*value=[\"']([^\"']*)[\"'][^>]*>(.*?)</option>", m.group(1), re.S)}


def _token(pagina: str) -> str | None:
    m = re.search(r"name=[\"']_token[\"']\s+value=[\"']([^\"']+)", pagina)
    return m.group(1) if m else None


def _total(pagina: str) -> int | None:
    m = re.search(r"Total:\s*<b>\s*([\d.]+)", pagina)
    return int(m.group(1).replace(".", "")) if m else None


def _lista(pagina: str) -> list[dict]:
    """As pessoas da página: nome, cargo e os códigos do botão Detalhe (que ficam só na memória)."""
    m = re.search(r"<thead>(.*?)</thead>(.*?)</tbody>", pagina, re.S)
    if not m:
        return []
    titulos = [_texto(t).lower() for t in re.findall(r"<th[^>]*>(.*?)</th>", m.group(1), re.S)]
    i_nome = next((i for i, t in enumerate(titulos) if t.startswith("nome")), 1)
    i_cargo = next((i for i, t in enumerate(titulos) if t.startswith("cargo")), 2)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(2), re.S):
        botao = re.search(r"detalheServidor\(([^)]*)\)", tr)
        celulas = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if not botao or len(celulas) <= max(i_nome, i_cargo):
            continue
        args = [a.strip().strip("'\"") for a in botao.group(1).split(",")]
        if len(args) < 4:
            continue
        out.append({"nome": _texto(celulas[i_nome]), "cargo": _texto(celulas[i_cargo]),
                    "detalhe": {"cpf": args[0], "matricula": args[1], "mes": args[2], "ano": args[3]}})
    return out


def _num(s: str) -> float | None:
    s = re.sub(r"[^\d,.\-]", "", s or "")
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def _folhas(pagina: str) -> list[dict]:
    """A tabela "Tipo folha" do detalhe: [{"tipo", "bruto", "descontos", "liquido"}], uma por folha do mês."""
    # a tabela é a que começa por "Tipo folha" (nas Câmaras tem a classe tabela-folha; nas prefeituras, não)
    tabela = next((x for x in re.findall(r"<table[^>]*>(.*?)</table>", pagina, re.S) if "Tipo folha" in x), None)
    if not tabela:
        return []
    linhas = [[_texto(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
              for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabela, re.S)]
    linhas = [x for x in linhas if x]
    if not linhas:
        return []
    cab = [c.lower() for c in linhas[0]]

    def col(rx):
        return next((i for i, c in enumerate(cab) if re.search(rx, c)), None)

    i_bruto, i_desc, i_liq = col(r"remunera|bruto|proventos"), col(r"desconto"), col(r"l[ií]quido")
    out = []
    for x in linhas[1:]:
        def v(i):
            return _num(x[i]) if i is not None and i < len(x) else None
        out.append({"tipo": x[0], "bruto": v(i_bruto), "descontos": v(i_desc), "liquido": v(i_liq)})
    return out


def _mensal(folhas: list[dict]) -> tuple[dict | None, str]:
    """A folha mensal ("Normal") e uma nota com as outras folhas do mês que têm valor (13º, férias...)."""
    normal = next((f for f in folhas if re.search(r"normal|mensal", f["tipo"], re.I)), None)
    outras = [f for f in folhas if f is not normal and (f["bruto"] or 0) > 0]
    if normal is None and outras:
        normal, outras = outras[0], outras[1:]
        nota = f"sem folha normal; valor da folha {normal['tipo']}"
    else:
        nota = ""
    if outras:
        extra = "; ".join(f"{f['tipo']} R$ {f['bruto']:.2f}" for f in outras)
        nota = (nota + "; " if nota else "") + "fora: " + extra
    return normal, nota


# --- o portal ---

class Sts:
    def __init__(self, base: str, http: Http | None = None):
        self.base = base.rstrip("/")
        self.http = http or Sessao()
        self.token: str | None = None

    def _get(self, url: str) -> str:
        st, corpo = self.http.chamar(url)
        if st in (401, 403, 429):
            raise ConnectionError(f"portal recusou ({st}) {_sem_consulta_url(url)}")
        if st >= 400:
            raise ConnectionError(f"{st} {_sem_consulta_url(url)}")
        return corpo.decode("utf-8", "replace")

    def abrir(self) -> dict:
        """A página inicial: o token da sessão, os anos e os tipos de vínculo. Levanta SemConsulta se não for STS."""
        pagina = self._get(self.base + "/servidores?situacao_status=A")
        if "form_servidores" not in pagina:
            raise SemConsulta(f"{self.base}/servidores não tem a consulta de servidores da STS")
        self.token = _token(pagina)
        anos = [int(a) for a in _opcoes(pagina, "ano").values() if a.isdigit()]
        return {"anos": anos, "vinculos": _opcoes(pagina, "tipo_vinculo")}

    def listar(self, ano: int, mes: int, vinculo: str) -> tuple[int, list[dict]]:
        """Todas as pessoas do mês com o vínculo (todas as páginas): (total, pessoas)."""
        pessoas, pagina_n, total, reaberto = [], 1, 0, False
        while True:
            corpo = {"_token": self.token or "", "display": "0", "tipo_form": "busca", "situacao_status": "A",
                     "ano": str(ano), "mes": str(mes), "mes_referencia": f"{mes:02d}/{ano}", "nome_servidor": "",
                     "tipo_vinculo": vinculo, "cargo": "Todos", "lotacao": "Todos", "offset": str(POR_PAGINA),
                     "page": str(pagina_n)}
            st, dados = self.http.chamar(self.base + "/servidores", corpo)
            if st == 419 and not reaberto:  # sessão vencida: abre de novo e repete
                self.abrir()
                reaberto = True
                continue
            if st >= 500:
                raise ErroDoPortal(f"({st}) busca {ano}-{mes:02d}")
            if st >= 400:
                raise ConnectionError(f"{'portal recusou ' if st in (401, 403, 429) else ''}({st}) busca {ano}-{mes:02d}")
            pagina = dados.decode("utf-8", "replace")
            total = _total(pagina) or 0
            novas = _lista(pagina)
            pessoas += novas
            if not novas or len(pessoas) >= total or pagina_n >= 40:
                return total, pessoas
            pagina_n += 1

    def detalhe(self, codigos: dict) -> list[dict]:
        url = self.base + "/servidores/detalhe?" + urllib.parse.urlencode(codigos | {"detalhamento": ""})
        st, dados = self.http.chamar(url)
        # sem o endereço nas mensagens: ele leva o CPF
        if st >= 500:
            raise ErroDoPortal(f"({st}) detalhe")
        if st >= 400:
            raise ConnectionError(f"{'portal recusou ' if st in (401, 403, 429) else ''}({st}) detalhe")
        return _folhas(dados.decode("utf-8", "replace"))


def base_do_link(link: str) -> str:
    m = re.match(r"(https?://[^/?#]+/[^/?#]+)", (link or "").strip())
    if not m:
        raise SemConsulta(f"link sem o nome do portal: {link}")
    return m.group(1)


def _meses_para_tras(hoje: date, n: int, primeiro_ano: int | None):
    ano, mes = hoje.year, hoje.month
    for _ in range(n):
        if primeiro_ano and ano < primeiro_ano:
            return
        yield ano, mes
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def coletar(orgao: dict, meses: int, s: Sts | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    base = base_do_link(orgao["link"])
    s = s or Sts(base)
    hoje = hoje or date.today()
    comeco = time.monotonic()

    def no_prazo():
        if time.monotonic() - comeco > TEMPO_MAXIMO_ORGAO:
            raise TimeoutError(f"o portal passou de {TEMPO_MAXIMO_ORGAO // 60} min (lento); parei este órgão")

    srv = _Servidor.de(base) if isinstance(s.http, Sessao) else None
    if srv and srv.falhas_seguidas >= FALHAS_PARA_DESISTIR:
        raise ConnectionError(f"{urllib.parse.urlsplit(base).hostname}: o servidor não respondeu aos últimos "
                              f"{srv.falhas_seguidas} órgãos (bloqueio ou fora do ar); não tentei")
    try:
        inicio = s.abrir()  # primeira visita com tempo curto: um portal fora do ar não prende a coleta
    except ConnectionError:
        if srv:
            srv.falhas_seguidas += 1
        raise
    if srv:
        srv.falhas_seguidas = 0
    if isinstance(s.http, Sessao):
        s.http.tempo, s.http.tentativas = 60, 3
    eletivos = [v for txt, v in inicio["vinculos"].items() if txt.lower() == "eletivos"]
    vinculo = eletivos[0] if eletivos else "Todos"
    primeiro_ano = min(inicio["anos"]) if inicio["anos"] else None
    fonte = base + "/servidores"
    resumo = {"consulta": fonte + (" (sem o filtro Eletivos)" if not eletivos else ""),
              "ultimo_mes": "", "meses_publicados": 0, "cargos": ""}
    do_orgao = DO_ORGAO.get(orgao["orgao"])
    publicados, out, cargos, meses_com_erro = [], [], set(), []
    coletado_em = date.today().isoformat()
    for ano, mes in _meses_para_tras(hoje, LIMITE_MESES, primeiro_ano):
        if len(publicados) >= meses:
            break
        no_prazo()
        try:
            total, pessoas = s.listar(ano, mes, vinculo)
        except ErroDoPortal:
            meses_com_erro.append(f"{ano}-{mes:02d}")
            continue
        if not total and not pessoas:
            continue
        publicados.append((ano, mes))
        vistos = set()  # em dezembro o portal lista a pessoa uma vez por folha (Normal, 13º), com o mesmo Detalhe
        for p in pessoas:
            m = mandato(p["cargo"])
            if not m or (do_orgao and m not in do_orgao):
                continue
            chave = tuple(sorted(p["detalhe"].items()))
            if chave in vistos:
                continue
            vistos.add(chave)
            no_prazo()
            try:
                normal, nota = _mensal(s.detalhe(p["detalhe"]))
            except ErroDoPortal as e:
                normal, nota = None, f"o Detalhe deu erro no portal {e}"
            cargos.add(p["cargo"])
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa=orgao.get("empresa") or "sts", mandato=m,
                nome=p["nome"], cargo=p["cargo"], competencia=f"{ano}-{mes:02d}",
                bruto=normal["bruto"] if normal else None, liquido=normal["liquido"] if normal else None,
                situacao=nota, fonte=fonte, coletado_em=coletado_em))
    if not publicados:
        raise SemConsulta(f"ninguém {'com vínculo Eletivos' if eletivos else 'na folha'} nos últimos "
                          f"{LIMITE_MESES} meses")
    resumo.update(ultimo_mes=f"{publicados[0][0]}-{publicados[0][1]:02d}", meses_publicados=len(publicados),
                  cargos="; ".join(sorted(cargos)))
    if meses_com_erro:
        resumo["consulta"] += f" (meses com erro 500 no portal, pulados: {', '.join(meses_com_erro)})"
    return out, resumo
