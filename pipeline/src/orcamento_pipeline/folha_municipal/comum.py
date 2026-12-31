"""Partes comuns: pastas, quem é eleito pelo nome do cargo, HTTP com calma e os arquivos de saída."""

from __future__ import annotations

import csv
import json
import os
import re
import time
import unicodedata
import ssl
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from ..cidades import RAIZ

# Cada robô grava os seus arquivos (estado/<robô>.csv e politicos/<robô>.csv): várias sessões podem fazer robôs ao
# mesmo tempo sem mexer nos arquivos umas das outras. `pendentes` e `publicar` juntam tudo.
PASTA_REF = RAIZ / "pipeline" / "referencia" / "folha-municipal"   # pequeno, vai para o git
# Grande, vai para o bucket público. FOLHA_MUNICIPAL_DADOS aponta outra pasta (as sessões de cada robô gravam
# todas na mesma, cada uma no seu arquivo).
PASTA_DADOS = Path(os.environ.get("FOLHA_MUNICIPAL_DADOS") or RAIZ / "data" / "folha-municipal")
ORGAOS = PASTA_REF / "orgaos.csv"
PASTA_ESTADO = PASTA_REF / "estado"
PENDENTES = PASTA_REF / "pendentes.csv"
ESPELHO = PASTA_REF / "espelho.json"
PASTA_POLITICOS = PASTA_DADOS / "politicos"
POLITICOS = PASTA_DADOS / "politicos.csv"   # a junção de todos os robôs, montada pelo publicar
ESTADO_JUNTO = PASTA_DADOS / "estado.csv"   # idem
MUNICIPIOS = PASTA_REF / "municipios-ibge.json"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

class SemConsulta(Exception):
    """O portal existe, mas não tem a remuneração por mês com cargo e valor (vira 'sem-consulta' no estado)."""


# O texto de um erro vai para arquivos públicos (estado/, pendentes.csv, o bucket) e pode trazer a senha de um serviço
# que o robô usa: o Playwright, por exemplo, escreve a URL inteira da conexão, com usuário e senha.
OCULTO = "[oculto]"
_USUARIO_NA_URL = re.compile(r"(?<=://)[^\s/@\"']+@")
_USUARIO_SEM_ESQUEMA = re.compile(r"(?<![\w/.:-])[^\s/@:\"']+:[^\s/@\"']+@(?=[\w.-]+:\d)")
_CHAVE_NA_URL = re.compile(r"([?&](?:api_?key|access_?token|token|secret|password|senha)=)[^&\s\"']+", re.I)
_VARIAVEL_SECRETA = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|SENHA|WSS|PROXY$")
COLUNAS_DE_ERRO = ("erro", "detalhe", "motivo", "evidencia")


def sem_credencial(texto: str) -> str:
    """O texto sem usuário e senha de URL, sem chave em parâmetro e sem o valor das variáveis secretas do ambiente."""
    if not texto:
        return texto
    for nome, valor in os.environ.items():
        if len(valor) >= 8 and _VARIAVEL_SECRETA.search(nome.upper()):
            texto = texto.replace(valor, OCULTO)
    texto = _USUARIO_NA_URL.sub(f"{OCULTO}@", texto)
    texto = _USUARIO_SEM_ESQUEMA.sub(f"{OCULTO}@", texto)
    return _CHAVE_NA_URL.sub(rf"\1{OCULTO}", texto)


def texto_do_erro(e: BaseException, limite: int | None = 300, tipo: bool = True) -> str:
    """O erro como vai para os arquivos. Esconde antes de cortar: uma URL cortada no meio da senha não tem mais o @
    que a denuncia."""
    return sem_credencial(f"{type(e).__name__}: {e}" if tipo else str(e))[:limite]


def _erros_sem_credencial(linha: dict) -> dict:
    """A última barreira, na gravação: vale também para o texto que não passou por texto_do_erro."""
    return linha | {c: sem_credencial(linha[c]) for c in COLUNAS_DE_ERRO if isinstance(linha.get(c), str)}


# A situação de cada órgão:
#   sem-fonte        o PNTP não tem link de remuneração
#   fonte-conhecida  tem link, mas ainda não há robô para a empresa (ou não rodou)
#   sem-consulta     o robô não achou a consulta de remuneração no portal
#   sem-eleitos      achou a folha, mas nenhum cargo de prefeito, vice ou vereador
#   erro             o portal falhou na coleta
#   coletado         há eleitos com valor
CAMPOS_ESTADO = ["uf", "municipio", "orgao", "ibge", "empresa", "situacao", "consulta", "ultimo_mes",
                 "meses_publicados", "linhas", "cargos", "erro", "atualizado_em", "link"]


def estado_do_robo(robo: str) -> Path:
    return PASTA_ESTADO / f"{robo}.csv"


# Cada tentativa de coleta, uma linha por órgão, sem nunca sobrescrever (o estado guarda só a última): é a evidência
# do índice de transparência verificada (docs/indice-transparencia-verificada.md). Fica na pasta de dados, fora do git.
CAMPOS_TENTATIVA = ["momento", "duracao_s", "robo", "versao", "uf", "municipio", "orgao", "ibge", "empresa", "link",
                    "situacao", "bloqueio", "consulta", "meses_pedidos", "ultimo_mes", "meses_com_valor",
                    "primeiro_mes_dados", "ultimo_mes_dados", "linhas", "com_bruto", "com_liquido", "cargos", "erro",
                    "colunas", "evidencia"]


def tentativas_do_robo(robo: str) -> Path:
    return PASTA_DADOS / "tentativas" / f"{robo}.csv"   # PASTA_DADOS lida na hora (os testes trocam a pasta)


def registrar_tentativa(robo: str, tentativa: dict) -> None:
    """Acrescenta uma linha ao tentativas/<robô>.csv (com o cabeçalho, se o arquivo é novo)."""
    import fcntl

    arq = tentativas_do_robo(robo)
    arq.parent.mkdir(parents=True, exist_ok=True)
    with arq.open("a+", newline="", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        antigas = None
        if f.readline().strip() != ",".join(CAMPOS_TENTATIVA):
            f.seek(0)
            antigas = list(csv.DictReader(f))
        if antigas is not None:   # arquivo de uma versão com outras colunas (ou novo): reescreve com o cabeçalho de hoje
            f.seek(0)
            f.truncate()
        w = csv.DictWriter(f, fieldnames=CAMPOS_TENTATIVA, extrasaction="ignore")
        if antigas is not None:
            w.writeheader()
            w.writerows(map(_erros_sem_credencial, antigas))
        w.writerow(_erros_sem_credencial(tentativa))


# A barreira que o portal põe antes da folha vira uma marca do índice, mesmo quando o robô passa por ela
# (docs/indice-transparencia-verificada.md). Duas formas de o robô dizer:
#   BARREIRA no módulo, para a barreira que está sempre lá: "captcha", ou por órgão {"camara": "cpf"};
#   anotar_barreira("captcha") na hora em que passa, para a que só aparece em alguns portais ou em algumas vezes.
BARREIRAS = ["cpf", "login", "captcha", "anti-robo", "token"]   # na ordem em que aparecem na marca
_vistas = threading.local()


def anotar_barreira(tipo: str) -> None:
    """O robô passou por uma barreira nesta coleta (vale para o órgão que a thread está coletando)."""
    if tipo not in BARREIRAS:
        raise ValueError(f"barreira desconhecida: {tipo}")
    if not hasattr(_vistas, "tipos"):
        _vistas.tipos = set()
    _vistas.tipos.add(tipo)


def limpar_barreiras() -> None:
    _vistas.tipos = set()


def barreiras_vistas() -> set[str]:
    return set(getattr(_vistas, "tipos", set()))


def barreira_declarada(modulo, orgao: dict) -> set[str]:
    """A barreira fixa que o robô declara em BARREIRA (texto ou {órgão: texto}; vários tipos separados por '; ')."""
    b = getattr(modulo, "BARREIRA", "") or ""
    if isinstance(b, dict):
        b = b.get(orgao.get("orgao", ""), "")
    return {x.strip() for x in b.split(";") if x.strip()}


def juntar_barreiras(*grupos) -> str:
    tipos = set().union(*grupos)
    return "; ".join([t for t in BARREIRAS if t in tipos] + sorted(tipos - set(BARREIRAS)))


# Colunas que o portal mostra junto com a folha (componente "completude" do índice). Basta saber se a coluna existe:
# nenhum valor é guardado. O nome da coluna (ou a chave do registro da API) é comparado sem acento e sem espaço.
COLUNAS = {
    "lotacao": re.compile(r"LOTAC|SECRETARIA|ORGANOGRAMA|SETOR|DEPARTAMENTO|CENTRODECUSTO|CENTROCUSTO|LOCALDETRAB"
                          r"|LOCALTRAB|UNIDADE(?!GESTORA)|ORGAOLOTA"),
    "vinculo": re.compile(r"VINCUL|REGIME|NATUREZA|TIPOCONTRAT|FORMADEADMI|FORMAADMI|TIPOSERVIDOR"),
    "verbas_separadas": re.compile(r"TIPOFOLHA|TIPODAFOLHA|TIPOCALCULO|TIPODECALCULO|NOMEFOLHA|REFERENCIANOME"
                                   r"|^FOLHA$|^TIPO$"),
}


def anotar_colunas(**itens: bool) -> None:
    """O robô viu (True) ou não viu (False) uma informação nesta coleta: lotacao, vinculo, verbas_separadas."""
    vistas = _vistas.__dict__.setdefault("colunas", {})
    for item, tem in itens.items():
        if item not in COLUNAS:
            raise ValueError(f"coluna desconhecida: {item}")
        vistas[item] = vistas.get(item, False) or bool(tem)


def ver_colunas(campos, completo: bool = False) -> None:
    """Anota as colunas a partir do cabeçalho da tabela (lista de nomes) ou de um registro da API (dict).

    No dict, a chave só conta se tiver texto (um campo sempre vazio não mostra nada; um número puro costuma ser
    código). completo=True quando `campos` é tudo o que o portal mostra: aí a coluna que falta vira "não"."""
    if isinstance(campos, dict):
        nomes = [k for k, v in campos.items() if isinstance(v, str) and re.search(r"[A-Za-zÀ-ÿ]", v)]
    else:
        nomes = [str(c) for c in campos]
    nomes = [re.sub(r"[^A-Z0-9]", "", sem_acento(n)) for n in nomes]
    achou = {item: any(rx.search(n) for n in nomes) for item, rx in COLUNAS.items()}
    anotar_colunas(**{i: t for i, t in achou.items() if t or completo})


def limpar_colunas() -> None:
    _vistas.colunas = {}


def colunas_vistas() -> str:
    """"lotacao=sim; vinculo=nao" (só os itens que o robô anotou)."""
    vistas = getattr(_vistas, "colunas", {})
    return "; ".join(f"{i}={'sim' if vistas[i] else 'nao'}" for i in COLUNAS if i in vistas)


# Evidência de cada tentativa (decisão de 20/12/2026, docs/indice-transparencia-verificada.md):
# - falha ou barreira: a página que o link do órgão mostra na hora, em evidencias/<AAAA-MM-DD>/<robô>/, por 90 dias.
#   A pasta é privada: o `publicar` não a envia.
# - coleta que deu certo: só o hash das linhas coletadas (a folha já é publicada; guardar a página repetiria nomes).
DIAS_EVIDENCIA = 90


def pasta_evidencias() -> Path:
    return PASTA_DADOS / "evidencias"


def guardar_evidencia(robo: str, orgao: dict, dia: str) -> str:
    """Abre o link do órgão uma vez e guarda a página. Devolve "sha256:<hash> <caminho>" ou "sem resposta: <erro>"."""
    import hashlib

    if os.environ.get("FOLHA_MUNICIPAL_SEM_EVIDENCIA") or not str(orgao.get("link", "")).startswith("http"):
        return ""
    try:
        status, corpo = Http(pausa=0, tentativas=1, tempo=20).chamar(orgao["link"], cabecalhos={"Accept": "*/*"})
    except Exception as e:  # noqa: BLE001  (o portal fora do ar também é evidência)
        return f"sem resposta: {texto_do_erro(e, 186)}"
    nome = re.sub(r"[^\w-]", "_", f"{orgao.get('ibge') or orgao.get('municipio')}-{orgao.get('orgao')}")
    arq = pasta_evidencias() / dia / robo / f"{nome}.html"
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(corpo)
    return f"sha256:{hashlib.sha256(corpo).hexdigest()} http {status} {arq.relative_to(PASTA_DADOS)}"


def hash_das_linhas(linhas: list) -> str:
    import hashlib

    texto = "\n".join(sorted(f"{x.nome}|{x.cargo}|{x.competencia}|{x.bruto}|{x.liquido}" for x in linhas))
    return f"linhas:sha256:{hashlib.sha256(texto.encode()).hexdigest()}"


def limpar_evidencias(hoje=None) -> int:
    """Apaga as pastas de evidência com mais de 90 dias (o prazo decidido). Devolve quantas apagou."""
    import shutil
    from datetime import date as _date, timedelta

    limite = ((hoje or _date.today()) - timedelta(days=DIAS_EVIDENCIA)).isoformat()
    apagadas = 0
    for d in sorted(pasta_evidencias().glob("????-??-??")):
        if d.is_dir() and d.name < limite:
            shutil.rmtree(d)
            apagadas += 1
    return apagadas


def resumo_das_linhas(linhas: list) -> dict:
    """O que a tentativa trouxe, calculado das linhas (e não do resumo de cada robô, que não é comparável)."""
    com_valor = sorted({x.competencia for x in linhas if x.bruto or x.liquido})
    return {"meses_com_valor": len(com_valor),
            "primeiro_mes_dados": com_valor[0] if com_valor else "",
            "ultimo_mes_dados": com_valor[-1] if com_valor else "",
            "com_bruto": sum(1 for x in linhas if x.bruto),
            "com_liquido": sum(1 for x in linhas if x.liquido)}


def versao_do_codigo() -> str:
    """O commit do código que fez a coleta ('' fora de um checkout git)."""
    import subprocess

    try:
        r = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                           timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def politicos_do_robo(robo: str) -> Path:
    return PASTA_POLITICOS / f"{robo}.csv"


@contextmanager
def trava_gravacao(pasta: Path, nome: str):
    """Uma única execução pode atualizar os CSVs da mesma coleta por vez."""
    import fcntl

    pasta.mkdir(parents=True, exist_ok=True)
    with (pasta / nome).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise RuntimeError("já existe uma coleta atualizando os mesmos arquivos") from e
        yield


def ler_estado(pasta: Path | None = None, orgaos: Path | None = None) -> list[dict]:
    """O estado de todos os robôs juntos, uma linha por órgão.

    Quando um órgão muda de robô, a linha antiga fica no estado do robô anterior (ex.: a Câmara de Arcos, "sem-consulta"
    no interlegis e "coletado" no cidade360). Vale a linha cuja empresa é a do órgão hoje no orgaos.csv; empatando,
    a coletada e depois a mais recente."""
    atual = {}
    arq_orgaos = orgaos or ORGAOS
    if arq_orgaos.exists():
        atual = {chave_orgao(o["uf"], o["municipio"], o["orgao"]): o["empresa"] for o in ler_csv(arq_orgaos)}
    melhor: dict[tuple[str, str, str], dict] = {}
    for f in sorted((pasta or PASTA_ESTADO).glob("*.csv")):
        for r in ler_csv(f):
            k = chave_orgao(r["uf"], r["municipio"], r["orgao"])
            peso = (r.get("empresa") == atual.get(k), r.get("situacao") == "coletado", r.get("atualizado_em") or "")
            if k not in melhor or peso > melhor[k][0]:
                melhor[k] = (peso, r)
    return [r for _, r in melhor.values()]


def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()


# O cargo começa pelo nome do mandato: "PREFEITO", "PREFEITO MUNICIPAL", "PREFEITO - 140", "VICE - PREFEITO",
# "VEREADOR", "VEREADORA PRESIDENTE", "PRESIDENTE DA CAMARA". Não entram "SECRETARIO DO PREFEITO",
# "CHEFE DE GABINETE DO PREFEITO" nem "ASSESSOR DE VEREADOR", em que o mandato vem depois de outra palavra.
_VICE = re.compile(r"^\s*VICE[\s\-_.]*PREFEIT[OA]\b")
_PREFEITO = re.compile(r"^\s*PREFEIT[OA]\b")
_VEREADOR = re.compile(r"^\s*(VEREADOR(A|ES|AS)?|EDIL)\b|^\s*PRESIDENTE\s+(DA\s+)?CAMARA\b|^\s*PRESIDENTE\s+VEREADORA?\b"
                       r"|^\s*AGENTE\s+POLITICO\b.*VEREAD|^\s*AGENTES?\s+POLITICOS?\s+(DO\s+)?LEGIS")
# Prefixo de grupo antes do mandato: "CC-PREFEITO" (Itu), "Subsidio/Vereadores" (Guarapuava, cadastro da IPM).
_PREFIXO = re.compile(r"^\s*(?:CC|SUBSIDIOS?)\s*[-/]\s*(?=[A-Z])")
# Muitos sistemas de folha põem o código do cargo antes do nome: "1 - PREFEITO MUNICIPAL", "27-11-PREFEITO(A)",
# "4800 - PREFEITO", "2-1246 - VICE-PREFEITO", "71  PREFEITO". Só números e traços saem; "4-CC 02 - SUB-PREFEITO" fica.
_CODIGO = re.compile(r"^\s*\d[\d./]*(?:\s*[-\u2013]\s*\d[\d./]*)*\s*[-\u2013]?\s*(?=[A-Z])")


def mandato(cargo: str) -> str | None:
    c = _PREFIXO.sub("", _CODIGO.sub("", sem_acento(cargo), count=1), count=1)
    if _VICE.search(c):
        return "vice-prefeito"
    if _PREFEITO.search(c):
        return "prefeito"
    if _VEREADOR.search(c):
        return "vereador"
    return None


# Palavras para a busca de cargos no portal (a busca é por trecho do nome).
BUSCA_CARGOS = ["PREFEIT", "VEREAD", "EDIL", "PRESIDENTE", "POLITIC"]


# --- eleitos de 2024 pelo TSE, para as folhas que mostram o nome e não mostram o cargo ---

TSE_2024 = RAIZ / "data" / "raw" / "tse" / "consulta_cand_2024.zip"   # num worktree: ligação para o do checkout
_ELEITOS: dict[str, dict[str, list[tuple[str, str]]]] = {}


def so_letras(s: str) -> str:
    """O nome para comparar: sem acento, só letras, maiúsculo ("Sônia de Brito" = "SONIA DE BRITO")."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", sem_acento(s or ""))).strip()


def eleitos_2024(uf: str, municipio: str, arquivo: Path | None = None) -> list[tuple[str, str]]:
    """[(cargo, nome)] dos eleitos de 2024 no município: PREFEITO, VICE-PREFEITO e VEREADOR, com o nome completo.

    Do arquivo do TSE só se leem o município, o cargo, o nome e o resultado: o CPF e os outros dados pessoais da
    tabela nunca são lidos. Eleição suplementar e suplente que assumiu ficam de fora. Sem o arquivo, lista vazia."""
    arquivo = arquivo or TSE_2024
    chave = f"{arquivo}|{uf}"
    if chave not in _ELEITOS:
        por_muni: dict[str, list[tuple[str, str]]] = {}
        if arquivo.exists():
            import io
            import zipfile
            with zipfile.ZipFile(arquivo) as z, z.open(f"consulta_cand_2024_{uf.upper()}.csv") as bruto:
                leitor = csv.reader(io.TextIOWrapper(bruto, encoding="latin-1"), delimiter=";")
                cab = next(leitor)
                i = {c: cab.index(c) for c in ("NM_UE", "DS_CARGO", "NM_CANDIDATO", "DS_SIT_TOT_TURNO")}
                for r in leitor:
                    if r[i["DS_SIT_TOT_TURNO"]].startswith("ELEITO"):
                        par = (r[i["DS_CARGO"]], r[i["NM_CANDIDATO"]].strip())
                        lista = por_muni.setdefault(so_letras(r[i["NM_UE"]]), [])
                        if par not in lista:
                            lista.append(par)
        _ELEITOS[chave] = por_muni
    return list(_ELEITOS[chave].get(so_letras(municipio), []))


class Http:
    """GET/POST com pausa entre chamadas e novas tentativas em erro de rede ou 5xx."""

    def __init__(self, pausa: float = 0.4, tentativas: int = 3, tempo: int = 60):
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo
        self._ultima = 0.0

    def chamar(self, url: str, corpo=None, cabecalhos: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "application/json"} | (cabecalhos or {})
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo).encode()
            h["Content-Type"] = "application/json"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if "CERTIFICATE_VERIFY_FAILED" in str(e) or "Hostname mismatch" in str(e):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h),
                                                    timeout=self.tempo,
                                                    context=ssl._create_unverified_context()) as r:
                            return r.status, r.read()
                    except Exception as e2:  # noqa: BLE001
                        e = e2
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")


@dataclass
class Linha:
    """Um eleito num mês."""

    ibge: int | None
    uf: str
    municipio: str
    orgao: str          # prefeitura | camara
    empresa: str
    mandato: str        # prefeito | vice-prefeito | vereador
    nome: str
    cargo: str          # como está no portal
    competencia: str    # AAAA-MM
    bruto: float | None
    liquido: float | None
    situacao: str
    fonte: str          # link da consulta
    coletado_em: str


CAMPOS = [f.name for f in fields(Linha)]


def ler_csv(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    with caminho.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def gravar_csv(caminho: Path, linhas: list[dict], campos: list[str]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(map(_erros_sem_credencial, linhas) if set(COLUNAS_DE_ERRO) & set(campos) else linhas)
    tmp.replace(caminho)


def chave_orgao(uf: str, municipio: str, orgao: str) -> tuple[str, str, str]:
    return (uf, municipio, orgao)


def juntar_politicos(robo: str, novas: list[Linha], refeitos: set[tuple[str, str, str]],
                     manter_antes_de: str | None = None) -> int:
    """Troca no politicos/<robô>.csv as linhas dos órgãos coletados agora e mantém as dos outros.

    Com `manter_antes_de` ("AAAA-MM", o 1º mês da janela consultada), um órgão refeito guarda os meses mais antigos
    que a janela e que a coleta nova não trouxe: é a coleta mensal, que pede só os últimos meses e não pode apagar o
    histórico. Sem ele (o padrão), o órgão refeito fica só com o que veio agora."""
    arq = politicos_do_robo(robo)
    meses_novos: dict[tuple[str, str, str], set[str]] = {}
    for n in novas:
        meses_novos.setdefault(chave_orgao(n.uf, n.municipio, n.orgao), set()).add(n.competencia)

    def fica(r: dict) -> bool:
        k = chave_orgao(r["uf"], r["municipio"], r["orgao"])
        if k not in refeitos:
            return True
        return bool(manter_antes_de) and r["competencia"] < manter_antes_de \
            and r["competencia"] not in meses_novos.get(k, set())

    velhas = [r for r in ler_csv(arq) if fica(r)]
    linhas = velhas + [asdict(n) for n in novas]
    linhas.sort(key=lambda r: (r["uf"], r["municipio"], r["orgao"], r["mandato"], r["nome"], r["competencia"]))
    gravar_csv(arq, linhas, CAMPOS)
    return len(linhas)
