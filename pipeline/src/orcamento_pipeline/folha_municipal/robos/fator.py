"""Robô da Fator Sistemas (transparencia.fatorsistemas.com.br): prefeituras e Câmaras da Bahia.

Como a página faz, sem captcha nem login:
1. Cada órgão tem um código (`pm_abare`, `cm_barra`, `cmandorinha`...). Ele vem do link do PNTP
   (`.../dados/folhapag.php?id=pm_abare`, `.../?id=pm_canapolis`, `.../despesa.php?id=...`) ou, quando o link é o site
   próprio da prefeitura ou da Câmara, de um link para o portal da Fator dentro dessa página.
2. `dados/folhapag.php?id=<código>` é a tela da folha: traz o nome do órgão (campo `nm_entidade`, usado para conferir
   que o código é do órgão certo) e a lista de regimes ("6 - Agente Político", "1 - Efetivo"...).
3. `dados/carregaFolha.php?id=<código>&mes=<1-12>&ano=<AAAA>&regime=<código ou -1>&nm_servidor=` devolve a tabela
   do mês inteira, de uma vez (sem paginação): nome, "Cargo / Função", regime, provento (bruto) e líquido.

Para pedir pouco ao portal: acha o último mês publicado perguntando só pelo regime de agente político; lê esse mês
inteiro (regime -1) uma vez para ver em que regimes estão os eleitos; e nos outros meses pede só esses regimes.
"""

from __future__ import annotations

import html
import re
from datetime import date

from ..comum import Http, Linha, SemConsulta, mandato, sem_acento, ver_colunas

BASE = "https://transparencia.fatorsistemas.com.br/dados"
TELA = BASE + "/folhapag.php?id={id}"
FOLHA = BASE + "/carregaFolha.php?id={id}&mes={mes}&ano={ano}&regime={regime}&nm_servidor="
EMPRESAS = ("fator",)   # valores da coluna `empresa` do orgaos.csv que este robô atende

# Códigos que não seguem o padrão do link do site (achados à mão em 04/12/2026 e conferidos pelo nome do órgão).
CODIGOS_CONHECIDOS = {
    ("2911600", "camara"): "cm_govmangabeira",       # Governador Mangabeira: o site aponta para o Fator RH
    ("2933059", "prefeitura"): "pm_varzea_da_roca",  # Várzea da Roça: idem
    # Pedro Alexandre: o portal da Câmara embute este código, e o nome no portal não tem a cidade ("CÂMARA MUNICIPAL
    # DE VEREADORES"); conferido em 07/12/2026.
    ("2924207", "camara"): "cm_pedroalexandre",
}

_ID = re.compile(r"fatorsistemas\.com\.br[^\"'\s<>]*?[?&](?:amp;|#038;)?id=([A-Za-z0-9_\-]+)", re.I)
_FATORRH = re.compile(r"fatorsistemas\.com\.br[^\"'\s<>]*?[?&](pm|cm)=(?:pm|cm)?([a-z0-9_]+)", re.I)
_REGIME_POLITICO = re.compile(r"agente\s*pol|pol[ií]tic|eletiv|mandato|subs[ií]dio", re.I)
_LIGACAO = {"DA", "DE", "DO", "DAS", "DOS", "E"}
_ERRO_BUSCA = re.compile(r"Retorno da Busca deu", re.I)
_ESPERA = re.compile(r"temporizado_tempo", re.I)
MESES_PROCURA = 14   # até quantos meses para trás procurar o último mês publicado
MESES_REGIME = 4     # até quantos meses (a partir do último) ler inteiros para achar o regime dos eleitos


class Fator:
    def __init__(self, http: Http | None = None):
        self.http = http or Http()

    def pagina(self, url: str) -> str:
        st, corpo = self.http.chamar(url, cabecalhos={"Accept": "text/html,*/*"})
        if st == 403:
            raise ConnectionError(f"Fator: 403 (recusou o acesso) em {url}")
        if st >= 400:
            raise ConnectionError(f"Fator: {st} em {url}")
        texto = corpo.decode("utf-8", "replace")
        if texto.count("�") > 20:   # página em latin-1
            texto = corpo.decode("latin-1")
        if _ESPERA.search(texto) and "nm_entidade" not in texto:
            # Página de espera ("Tempo restante: 30 segundos", recarrega sozinha), que a Fator manda a quem pediu
            # demais (07/12/2026): não é código inexistente nem mês vazio. O órgão fica com erro, para tentar depois.
            raise ConnectionError(f"Fator: página de espera (pedidos demais) em {url}")
        return texto

    def tela(self, codigo: str) -> tuple[str, dict[str, str]] | None:
        """(nome do órgão, {rótulo do regime: código}) ou None se o código não existir."""
        h = self.pagina(TELA.format(id=codigo))
        m = re.search(r'name="nm_entidade"[^>]*value="([^"]*)"', h)
        if not m:
            return None
        regimes = {}
        sel = re.search(r'<select name="regime".*?</select>', h, re.S)
        for cod, rot in re.findall(r"<option[^>]*value=['\"]?(-?\d+)['\"]?[^>]*>([^<]*)", sel.group(0) if sel else ""):
            if cod != "-1":
                regimes[_rotulo(rot)] = cod
        return html.unescape(m.group(1)).strip(), regimes

    def folha(self, codigo: str, ano: int, mes: int, regime: str = "-1") -> list[dict]:
        h = self.pagina(FOLHA.format(id=codigo, mes=mes, ano=ano, regime=regime))
        if _ERRO_BUSCA.search(h):
            # Em 07/12/2026 toda busca voltava a tabela vazia com o alerta "o Retorno da Busca deu : Access violation":
            # é erro do servidor, não mês sem folha (senão o órgão viraria "sem folha publicada").
            raise ConnectionError(f"Fator: o portal respondeu erro interno na busca da folha ({codigo}, {mes}/{ano})")
        return ler_tabela(h)


def _rotulo(r: str) -> str:
    """'6 - 6 - Agente Político' -> 'AGENTE POLITICO' (a tabela mostra só 'Agente Político')."""
    r = re.sub(r"^\s*(\d+\s*-\s*)+", "", html.unescape(r))
    return re.sub(r"\s+", " ", sem_acento(r)).strip()


def _texto(cel: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", cel))).replace("\xa0", " ").strip()


def ler_tabela(h: str) -> list[dict]:
    """As linhas da tabela da folha, como {cabeçalho: texto}."""
    linhas, cab = [], None
    for tr in re.split(r"<tr\b[^>]*>", h)[1:]:
        cels = [_texto(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]", tr, re.S)]
        if not cels:
            continue
        if cab is None:
            if any(sem_acento(c).startswith("NOME") for c in cels):
                cab = [sem_acento(c) for c in cels]
            continue
        if len(cels) >= len(cab):
            linhas.append(dict(zip(cab, cels)))
    return linhas


def _col(linha: dict, *prefixos: str) -> str:
    for p in prefixos:
        for k, v in linha.items():
            if k.startswith(p):
                return v
    return ""


def _num(v: str) -> float | None:
    s = (v or "").replace("R$", "").strip()
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".") if "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def cargo_e_mandato(cargo_funcao: str, regime: str) -> tuple[str, str | None]:
    """'VEREADOR  /  VEREADOR' -> ('VEREADOR', 'vereador'). A função (depois da barra) só conta para agente político:
    o vice-prefeito que é também secretário aparece como 'SECRETARIO ... / VICE-PREFEITO'."""
    # A barra que separa cargo e função tem espaço dos dois lados; a de "LEI 663/2024" não.
    partes = [p.strip() for p in re.split(r"(?:^|\s)/(?=\s|$)", cargo_funcao) if p.strip()]
    unicas = list(dict.fromkeys(partes))
    cargo = " / ".join(unicas)
    m = mandato(unicas[0]) if unicas else None
    if not m and _REGIME_POLITICO.search(regime or ""):
        m = next((x for x in (mandato(p) for p in unicas[1:]) if x), None) or mandato(cargo)
    return cargo, m


def _antes(ano: int, mes: int, n: int = 1) -> tuple[int, int]:
    t = ano * 12 + (mes - 1) - n
    return t // 12, t % 12 + 1


def codigos_do_link(link: str) -> list[str]:
    return list(dict.fromkeys(_ID.findall(link or "")))


def codigos_da_pagina(h: str) -> list[str]:
    """Os códigos citados nos links para o portal da Fator, e os palpites a partir dos links do Fator RH."""
    cods = list(dict.fromkeys(_ID.findall(h)))
    for tipo, nome in _FATORRH.findall(h):
        cods += [f"{tipo.lower()}_{nome.lower()}", f"{tipo.lower()}{nome.lower()}"]
    return list(dict.fromkeys(cods))


def _e_camara(nome_orgao: str) -> bool:
    return bool(re.search(r"CAMARA|LEGISLATIV", sem_acento(nome_orgao)))


def confere(nome_orgao: str, orgao: dict) -> bool:
    """O nome mostrado pelo portal é do órgão do orgaos.csv (mesma cidade, Câmara × prefeitura)?"""
    def palavras(t: str) -> str:   # sem "da/de/do": o portal escreve "VARZEA DO ROÇA" para Várzea da Roça
        return " ".join(w for w in re.sub(r"[^A-Z ]", " ", sem_acento(t)).split() if w not in _LIGACAO)

    n = palavras(nome_orgao)
    if f" {palavras(orgao['municipio'])} " not in f" {n} ":
        return False
    camara = bool(re.search(r"CAMARA|LEGISLATIV", n))
    return camara == (orgao["orgao"] == "camara")


def achar_codigo(f: Fator, orgao: dict) -> tuple[str, str, dict[str, str]]:
    """(código, nome do órgão no portal, regimes)."""
    cands = codigos_do_link(orgao["link"])
    conhecido = CODIGOS_CONHECIDOS.get((str(orgao.get("ibge") or ""), orgao["orgao"]))
    if conhecido:
        cands.append(conhecido)
    if not cands:  # site próprio: procurar o link do portal da Fator na página
        link = orgao["link"] if re.match(r"https?://", orgao["link"]) else "https://" + orgao["link"]
        try:
            cands = codigos_da_pagina(f.pagina(link))
        except ConnectionError as e:
            raise SemConsulta(f"site próprio não abriu: {e}") from e
    # Prefere os códigos do tipo do órgão (pm_ para prefeitura, cm_ para Câmara).
    pref = "cm" if orgao["orgao"] == "camara" else "pm"
    cands.sort(key=lambda c: not c.lower().startswith(pref))
    vistos = []
    for c in cands[:6]:
        t = f.tela(c)
        if t is None:
            continue
        vistos.append(f"{c}={t[0]}")
        # O código conhecido vale mesmo sem a cidade no nome, desde que seja do tipo certo (Câmara × prefeitura).
        if confere(t[0], orgao) or (c == conhecido and _e_camara(t[0]) == (orgao["orgao"] == "camara")):
            return c, t[0], t[1]
    raise SemConsulta("nenhum código da Fator deste órgão" + (f" (vistos: {'; '.join(vistos)})" if vistos else
                                                             f" (candidatos: {', '.join(cands[:6]) or 'nenhum'})"))


def coletar(orgao: dict, meses: int, f: Fator | None = None, hoje: date | None = None) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    f = f or Fator()   # um cliente por órgão, com sua pausa
    hoje = hoje or date.today()
    codigo, _, regimes = achar_codigo(f, orgao)
    politico = next((c for r, c in regimes.items() if _REGIME_POLITICO.search(r)), None)
    # A Câmara só tem vereadores e a prefeitura só prefeito e vice. Há código de Câmara que devolve a folha da
    # prefeitura (Ponto Novo): assim ela não entra duas vezes.
    aceitos = {"vereador"} if orgao["orgao"] == "camara" else {"prefeito", "vice-prefeito"}

    # 1. O último mês publicado (primeiro pelo regime de agente político, que é leve; senão, a folha toda).
    ultimo, cache = None, {}
    for regime in ([politico] if politico else []) + ["-1"]:
        ano, mes = hoje.year, hoje.month
        for _ in range(MESES_PROCURA):
            linhas = f.folha(codigo, ano, mes, regime)
            if linhas:
                ultimo = (ano, mes)
                cache[(ano, mes, regime)] = linhas
                break
            ano, mes = _antes(ano, mes)
        if ultimo:
            break
    resumo = {"consulta": codigo, "meses_publicados": 0, "ultimo_mes": "", "cargos": ""}
    if not ultimo:
        raise SemConsulta(f"{codigo}: nenhuma folha publicada nos últimos {MESES_PROCURA} meses")
    resumo["ultimo_mes"] = f"{ultimo[0]}-{ultimo[1]:02d}"

    # 2. O último mês inteiro: em que regimes estão os eleitos. Se o último mês for uma folha parcial (ex.: só o
    #    adiantamento de dezembro, sem o prefeito), olha até 3 meses antes.
    todos = cache.get((*ultimo, "-1")) or f.folha(codigo, *ultimo, "-1")
    com_eleitos: set[str] = set()
    for i in range(MESES_REGIME):
        folha_i = todos if i == 0 else f.folha(codigo, *_antes(*ultimo, i), "-1")
        com_eleitos = {_rotulo(_col(r, "REGIME")) for r in folha_i
                       if cargo_e_mandato(_col(r, "CARGO"), _col(r, "REGIME"))[1] in aceitos}
        if com_eleitos:
            break
    pedir = sorted({regimes.get(r, "-1") for r in com_eleitos})
    if "-1" in pedir:   # um regime sem código na lista: pede a folha toda
        pedir = ["-1"]

    # 3. Os meses, do último para trás.
    hoje_iso = hoje.isoformat()
    fonte = TELA.format(id=codigo)
    out, publicados, cargos = [], 0, set()
    ano, mes = ultimo
    for i in range(meses):
        if i:
            ano, mes = _antes(ano, mes)
        if not pedir:
            break
        linhas = todos if i == 0 else [x for r in pedir for x in (cache.get((ano, mes, r)) or f.folha(codigo, ano, mes, r))]
        if i and not linhas and pedir != ["-1"]:
            # mês sem eleitos nos regimes de antes: confere se há folha nesse mês (conta como publicado)
            linhas = f.folha(codigo, ano, mes, "-1")
        publicados += bool(linhas)
        vistos: set[tuple[str, str]] = set()
        for r in linhas:
            ver_colunas(list(r), completo=True)   # as colunas da tabela
            regime = _col(r, "REGIME")
            cargo, m = cargo_e_mandato(_col(r, "CARGO"), regime)
            if m not in aceitos:
                continue
            cargos.add(cargo)
            nome = _col(r, "NOME")
            nota = [regime]
            if deslig := _col(r, "DT. DESLIG", "DESLIG"):
                nota.append(f"desligado em {deslig}")
            # A tabela junta as folhas do mês sem dizer qual é qual: em novembro e dezembro a segunda linha da mesma
            # pessoa costuma ser o 13º. Fica marcada para não ser somada ao subsídio sem querer.
            chave = (_col(r, "MATRICULA") or nome, cargo)
            if chave in vistos:
                nota.append("outra folha no mês (13º ou complementar)")
            vistos.add(chave)
            out.append(Linha(
                ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="fator", mandato=m,
                nome=nome, cargo=cargo, competencia=f"{ano}-{mes:02d}",
                bruto=_num(_col(r, "PROVENTO")), liquido=_num(_col(r, "LIQUIDO")),
                situacao="; ".join(nota), fonte=fonte, coletado_em=hoje_iso))
    if not pedir:
        publicados = 1
    resumo["meses_publicados"] = publicados
    resumo["cargos"] = "; ".join(sorted(cargos))
    return out, resumo
