"""Robô da SGP Cloud (sgpcloud.net): hospeda portais de prefeituras e Câmaras do sul de Minas, uma porta por órgão.

Dois portais diferentes moram nesse endereço:
1. Quase todos (`portal.sgpcloud.net:<porta>/transparencia/`, `.../transparenciaCamara/`, ou um subdomínio da cidade
   como `santaritasapucaipm.sgpcloud.net:18079/Transparencia/`) são o "Portal da Transparência" da Fiorilli
   (o rodapé diz "Fiorilli Sociedade Civil Ltda."), igual ao dos outros 542 órgãos da Fiorilli. O robô usa o mesmo
   código (`robos/fiorilli.py`): `Servidores.aspx`, troca de mês pelo formulário e filtro da coluna Cargo.
2. A Câmara de Piraí (RJ) usa outro sistema, o "SGP PSE" (`<órgão>.sgpcloud.com.br/sgp/pse/...`): o formulário
   "Demonstrativo de Pagamentos" pede mês, ano, tipo de beneficiário e tipos de folha, e a etapa 2 mostra a tabela
   (matrícula, nome, cargo, lotação, situação, tipo da folha, bruto, líquido). O tipo "Agente Político" traz só os
   eleitos, então o robô pede só esse tipo. Mês sem folha responde "Nenhum pagamento encontrado".

Links de outro portal (ex.: Câmara de Munhoz, `transparencia.sgpcloud.net:9317/portal/...`, feito pela União, que
responde "Nenhum dado encontrado" em todos os meses) ficam `sem-consulta` com o motivo.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato
from . import fiorilli

EMPRESAS = ("outra:sgpcloud.net", "outra:sgpcloud.com.br")   # o .com.br é a Câmara de Piraí (SGP PSE)
PSE_PESQUISA = "/sgp/pse/demonstrativolistapagamentos/pesquisa"


def tipo_de_portal(link: str) -> str:
    """'fiorilli', 'pse' ou levanta SemConsulta (portal que o robô não conhece)."""
    caminho = urllib.parse.urlsplit((link or "").strip()).path
    if re.search(r"(?i)/sgp/pse(/|$)", caminho):
        return "pse"
    if re.match(r"(?i)/transparencia[a-z]*(/|$)", caminho):
        return "fiorilli"
    raise SemConsulta(f"o link não é do portal da Fiorilli nem do SGP PSE: {link}")


# --- 1. portais da Fiorilli hospedados na SGP Cloud ---

# As células de botão da tabela ("Detalhe" no começo, às vezes "Jornada" no meio, como em Poço Fundo) têm
# id="gridPessoal_tccell..." e não têm coluna no cabeçalho. O fiorilli.linhas_da_tabela só corta as do começo; com um
# botão no meio, tudo depois dele escorregaria uma coluna (o cargo viraria a data de admissão).
_BOTAO = re.compile(r'<td[^>]*\bid="gridPessoal_tccell[^"]*"[^>]*>.*?</td>', re.S)


def linhas_da_tabela(trecho: str, cols: list[str]) -> list[dict]:
    return fiorilli.linhas_da_tabela(_BOTAO.sub("", trecho), cols)


class FiorilliSgp(fiorilli.Fiorilli):
    def abrir(self) -> str:
        p = self._abrir()
        if not fiorilli.mes_da_pagina(p) and re.search(r"Refer\S*ncia:\s*\S*\s*Pesquisar", p):
            # "Mês de Referência: à Pesquisar...": a tabela só aparece depois do botão Pesquisar
            self.trocar_mes(date.today().month)
            p = self.pagina
        return p

    def _abrir(self) -> str:
        # Alguns portais (São Sebastião da Bela Vista, Senador José Bento) dão erro 500 em Servidores.aspx sem antes
        # passar pela página inicial e pelo clique em "Servidores" (que grava a entidade e o ano na sessão).
        try:
            return super().abrir()
        except ConnectionError as e:
            if "erro 5" not in str(e):
                raise
        st, d = self.http.pedir(self.base + "Default.aspx")
        ent = re.search(r'id="hfCodigoEntidade"[^>]*value="(\d*)"', d)
        if st == 200 and ent:
            self.http.pedir(self.base + "Default.aspx/RecuperarDados", json_={
                "strLnkButtonID": "LnkServidores", "strExercicio": str(date.today().year), "strEmpresa": ent.group(1)})
        return super().abrir()

    def buscar(self, termo: str, cargo: int, cols: list[str]) -> list[dict]:
        estado, corpo = self.callback(self.estado, "APPLYCOLUMNFILTER", str(cargo), termo)
        out = linhas_da_tabela(corpo, cols)
        for i in range(1, min(fiorilli.paginas(corpo), 50)):
            estado, corpo = self.callback(estado, "GOTOPAGE", str(i))
            out += linhas_da_tabela(corpo, cols)
        return out


# Cargos de vereador que o comum.mandato não reconhece, vistos nestas Câmaras: "VICE PRESIDENTE DA CAMARA"
# (Bom Repouso, Paraisópolis, Carvalhópolis), "VICE-PRESIDENTE DA CÂMARA MUNICIPAL" e "AGENTE PUBLICO - VEREADOR"
# (Jacutinga). Só valem na Câmara.
_VEREADOR_CAMARA = re.compile(r"^\s*VICE[\s\-_.]*PRESIDENTE\s+(DA\s+)?CAMARA\b|^\s*AGENTE\s+PUBLICO\b.*VEREAD")


def eleito(cargo: str, orgao: str) -> str | None:
    m = mandato(cargo)
    if not m and orgao == "camara" and _VEREADOR_CAMARA.search(fiorilli._sem_acento(cargo)):
        return "vereador"
    return m


def coletar_fiorilli(orgao: dict, meses: int, f: fiorilli.Fiorilli | None = None) -> tuple[list[Linha], dict]:
    """O mesmo laço do fiorilli.coletar, com a tabela sem botões (FiorilliSgp) e os cargos de `eleito`."""
    f = f or FiorilliSgp(fiorilli.base(orgao["link"]))
    p = f.abrir()
    atual = fiorilli.mes_da_pagina(p)
    if atual and atual[0] > date.today().year:  # portal aberto no exercício do ano que vem
        f.trocar_exercicio(date.today().year)
        p, atual = f.pagina, fiorilli.mes_da_pagina(f.pagina)
    cc = fiorilli.campo_cargo(p)
    cols = fiorilli.colunas(p)
    if not atual or not cc:
        raise SemConsulta("a consulta de servidores não mostra o mês ou o cargo")
    cargo, campo = cc
    ano, mes = atual
    hoje = date.today().isoformat()
    out: list[Linha] = []
    publicados, cargos, termos = [], set(), list(fiorilli.TERMOS)
    for _ in range(meses + 4):  # alguns meses do fim podem estar vazios (dezembro ainda sem folha)
        if len(publicados) >= meses:
            break
        if mes == 0:  # janeiro feito: o ano anterior, pela troca de exercício
            ano, mes = ano - 1, 12
            f.trocar_exercicio(ano)
            if (fiorilli.mes_da_pagina(f.pagina) or (0, 0))[0] != ano:
                break  # o portal não deixa ver o ano anterior
        if fiorilli.mes_da_pagina(f.pagina) != (ano, mes):
            f.trocar_mes(mes)
            if fiorilli.mes_da_pagina(f.pagina) != (ano, mes):
                mes -= 1
                continue
        if not re.search(r'id="gridPessoal_DXDataRow\d+"', f.pagina):
            mes -= 1
            continue  # mês sem folha
        publicados.append((ano, mes))
        achou, vistos = set(), set()
        for termo in termos:
            for r in f.buscar(termo, cargo, cols):
                c = (r.get(campo) or "").strip()
                m = eleito(c, orgao["orgao"])
                if not m:
                    continue
                achou.add(termo)
                chave = (r.get("NOME"), c, r.get("REFERENCIA_NOME"), fiorilli.bruto(r), r.get("LIQUIDO"))
                if chave in vistos:  # "VEREADOR PRESIDENTE" aparece em VEREAD e em PRESIDENTE
                    continue
                vistos.add(chave)
                cargos.add(c)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sgpcloud", mandato=m,
                    nome=(r.get("NOME") or "").strip(), cargo=c, competencia=f"{ano}-{mes:02d}",
                    bruto=fiorilli.bruto(r), liquido=_num(r.get("LIQUIDO")),
                    situacao=(r.get("REFERENCIA_NOME") or "").strip(), fonte=f.url, coletado_em=hoje))
        if len(publicados) == 1:  # nos outros meses, só os trechos que acharam alguém (e sempre os dois principais)
            termos = [t for t in fiorilli.TERMOS if t in achou or t in ("PREFEIT", "VEREAD")]
        mes -= 1
    if not publicados:
        raise SemConsulta(f"a folha está vazia em todos os meses consultados (até {mes + 1:02d}/{ano})")
    resumo = {"consulta": f.url, "meses_publicados": len(publicados),
              "ultimo_mes": "%d-%02d" % publicados[0], "cargos": "; ".join(sorted(cargos))}
    return out, resumo


# --- 2. SGP PSE (Câmara de Piraí) ---

class SessaoPse(Http):
    """O `comum.Http` (pausa e novas tentativas) com cookie e formulário; a página vem em ISO-8859-1."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 3, tempo: int = 60):
        super().__init__(pausa, tentativas, tempo)
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, str]:
        h = {"User-Agent": UA, "Accept": "text/html,*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form, encoding="latin-1").encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with self._op.open(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, _texto(r.read(), r.headers.get_content_charset())
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, _texto(e.read(), None)
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


def _texto(corpo: bytes, charset: str | None) -> str:
    try:
        return corpo.decode(charset or "utf-8")
    except (UnicodeDecodeError, LookupError):
        return corpo.decode("latin-1")


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def formulario_pse(pagina: str) -> dict:
    """Os campos da etapa 1 já preenchidos com o tipo "Agente Político" e todos os tipos de folha marcados."""
    vs = re.search(r'name="viewstate"[^>]*value="([^"]*)"', pagina)
    sel = re.search(r'<select name="tipo_beneficiario".*?</select>', pagina, re.S)
    agente = None
    for v, rotulo in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)<', sel.group(0) if sel else ""):
        if re.search(r"(?i)agente\s+pol", _limpo(rotulo)):
            agente = v
    if not vs or agente is None:
        raise SemConsulta("o Demonstrativo de Pagamentos não tem o tipo de beneficiário \"Agente Político\"")
    f = {"tipo_beneficiario": agente, "matricula_servidor": "", "nome_servidor": "", "acao_submit": "",
         "_flg_export": "html", "viewstate": vs.group(1), "proximo": "Próximo"}
    for i, cod in re.findall(r'name="inputTipoFolha\[(\d+)\]\[cod_tipo_folha\]"[^>]*value="([^"]*)"', pagina):
        f[f"inputTipoFolha[{i}][checked]"] = i
        f[f"inputTipoFolha[{i}][cod_tipo_folha]"] = cod
    return f


def tabela_pse(pagina: str) -> list[dict] | None:
    """As linhas da etapa 2 ({cabeçalho: valor}); None se a resposta não for a tabela (ex.: mês sem pagamento)."""
    t = re.search(r'<table id="inputPagamento".*?</table>', pagina, re.S)
    if not t:
        return None
    m = re.search(r"P\S+gina\s+\d+\s+de\s+(\d+)", pagina)
    if m and int(m.group(1)) > 1:
        raise ConnectionError(f"a lista tem {m.group(1)} páginas e o robô só lê a primeira")
    # a 1ª coluna (oculta, com os botões de escolha) vem como <th/>: vira "" e fica de fora
    cab = [_limpo(c) for c in re.findall(r"<th(?:\s[^>]*?)?(?:/>|>(.*?)</th>)", t.group(0), re.S)]
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", t.group(0), re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) == len(cab):
            out.append({c: _limpo(v) for c, v in zip(cab, tds) if c})
    return out


def _pega(r: dict, rx: str) -> str:
    for k, v in r.items():
        if re.search(rx, k, re.I):
            return v
    return ""


def _num(v) -> float | None:
    s = str(v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def coletar_pse(orgao: dict, meses: int, s: SessaoPse | None = None, hoje: date | None = None
                ) -> tuple[list[Linha], dict]:
    s = s or SessaoPse()
    hoje = hoje or date.today()
    u = urllib.parse.urlsplit(orgao["link"].strip())
    url = f"{u.scheme}://{u.netloc}{PSE_PESQUISA}"
    ano, mes = hoje.year, hoje.month
    out: list[Linha] = []
    publicados, cargos = [], set()
    for _ in range(meses + 4):  # o mês corrente e às vezes o anterior ainda não têm folha
        if len(publicados) >= meses:
            break
        st, p = s.pedir(url)
        if st >= 400 or 'name="viewstate"' not in p:
            raise ConnectionError(f"o Demonstrativo de Pagamentos não abriu ({st})")
        f = formulario_pse(p)
        f.update({"mes_pagamento": f"{mes:02d}", "ano_pagamento": str(ano)})
        st, p = s.pedir(url, f)
        if st >= 400:
            raise ConnectionError(f"a pesquisa de {mes:02d}/{ano} falhou ({st})")
        linhas = tabela_pse(p)
        if linhas is None and not re.search(r"(?i)nenhum pagamento encontrado", p):
            raise ConnectionError(f"resposta inesperada para {mes:02d}/{ano}")
        if linhas:
            publicados.append((ano, mes))
            for r in linhas:
                cargo = _pega(r, r"^cargo")
                m = mandato(cargo)
                if not m:
                    continue
                cargos.add(cargo)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="sgpcloud", mandato=m,
                    nome=_pega(r, r"^nome"), cargo=cargo, competencia=f"{ano}-{mes:02d}",
                    bruto=_num(_pega(r, r"bruto")), liquido=_num(_pega(r, r"l\S*quido")),
                    situacao=_pega(r, r"tipo da folha"), fonte=url, coletado_em=hoje.isoformat()))
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
    if not publicados:
        raise SemConsulta(f"nenhum pagamento de agente político nos meses consultados (até {mes:02d}/{ano})")
    resumo = {"consulta": url, "meses_publicados": len(publicados), "ultimo_mes": "%d-%02d" % publicados[0],
              "cargos": "; ".join(sorted(cargos))}
    return out, resumo


def coletar(orgao: dict, meses: int) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados, e o resumo para o estado."""
    if tipo_de_portal(orgao["link"]) == "pse":
        return coletar_pse(orgao, meses)
    return coletar_fiorilli(orgao, meses)
