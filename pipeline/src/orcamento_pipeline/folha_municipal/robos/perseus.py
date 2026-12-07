"""Robô da Perseus Data (perseusdata2.com): Câmaras e uma prefeitura do Amazonas.

Cada órgão tem um site WordPress em `perseusdata2.com/<órgão>/`. A página de servidores não tem consulta: é uma
estante de arquivos do Google Drive mostrada pelo plugin "Use-your-Drive" (pastas ano → mês → PDFs). O plugin lista
as pastas pelo `admin-ajax.php` do próprio site, sem captcha nem login, com os mesmos dados que a página usa:
- a página traz `UseyourDrive_vars` (endereço do ajax e o `refresh_nonce`) e, no módulo, `data-token`,
  `data-account-id` e `data-path`;
- `POST admin-ajax.php` com `action=useyourdrive-get-filelist`, a pasta (`lastFolder`) e o caminho (`folderPath`,
  devolvido pela listagem da pasta de cima) devolve o HTML da pasta: subpastas e arquivos (id e nome);
- `GET admin-ajax.php?action=useyourdrive-download&id=...` baixa o arquivo.

Os PDFs são relatórios do programa de folha de cada órgão (Betha, Fiorilli, Infortread), um por mês. O robô acha o
arquivo do mês (o "Folha Vereadores" quando há; senão a folha geral, sem os de efetivos, comissionados, saúde, 13º,
férias e resumos) e lê os eleitos com um leitor por modelo de relatório:
- Betha "Extrato Mensal da Folha": um bloco por pessoa, "Cargo:" na linha de baixo, "Total Proventos" e "Total Líquido";
- Betha "Resumo da Folha por Funcionário": "Cargo: X" em cima e uma linha por pessoa com sete valores em R$;
- Infortread "Folha Sintética": linha com matrícula, nome, cargo e oito valores;
- Fiorilli "Relação dos Funcionarios": linha com nome, cargo, proventos, descontos e líquido (o nome às vezes
  continua na linha de baixo);
- Fiorilli "Folha de Pagamento" (analítica): um bloco por pessoa, com "Proventos Descontos Líquido" no fim.
Outro modelo vai para o leitor genérico do robô do Interlegis.

Alguns PDFs trazem CPF, PIS, data de admissão e empréstimos consignados de cada pessoa. Nada disso é guardado: datas,
CPF e PIS são apagados de cada linha logo depois de tirar o texto do PDF, e só ficam nome, cargo, bruto e líquido.
"""

from __future__ import annotations

import html
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

from ..comum import UA, Http, Linha, SemConsulta, mandato, sem_acento
from . import interlegis

EMPRESAS = ("outra:perseusdata2.com",)
PROFUNDIDADE = 4               # níveis de pasta abaixo da raiz do módulo
TAMANHO_MAXIMO = 40_000_000

_MESES = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "OUT": 10,
          "NOV": 11, "DEZ": 12}
_MES_NOME = re.compile(r"(?<![A-Z])(JAN(?:EIRO)?|FEV(?:EREIRO)?|MAR(?:CO)?|ABR(?:IL)?|MAI(?:O)?|JUN(?:HO)?|"
                       r"JUL(?:HO)?|AGO(?:STO)?|SET(?:EMBRO)?|OUT(?:UBRO)?|NOV(?:EMBRO)?|DEZ(?:EMBRO)?)(?![A-Z])")
_MES_NUMERO = re.compile(r"^\s*(?:PASTA\s*)?(\d{1,2})(?!\d)")
_ANO = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
# Pastas e arquivos que não são a folha mensal dos eleitos.
_PULAR_PASTA = re.compile(r"(?<![\d])13(?!\d)|ADIANTAMENTO|DECIMO|FERIAS|RELACAO|CONCURSO|CARGOS|DIARIA|ESTAGI|"
                          r"PENSION|COMISSION|COMISIONAD|EFETIV|SAUDE|DECLARA|CONTRATO|RESCIS")
_PULAR_ARQUIVO = re.compile(_PULAR_PASTA.pattern + r"|RESUMO|RECIBO|TABELA|SERVIDOR|ESTAVEL|INATIV|APOSENT|"
                            r"CONSIGNA|PROVISAO|ENCARGO|GUIA|GPS|SEFIP|RAIS")
_ELEITOS_NO_NOME = re.compile(r"VEREAD|AGENTES?\s*POLITIC|PREFEIT|SUBSIDIO")


# --- 1. O Drive pelo site -----------------------------------------------------------------------------------------

@dataclass
class Entrada:
    id: str
    nome: str          # com a extensão, quando é arquivo
    pasta: bool


@dataclass
class Arquivo:
    id: str
    nome: str
    caminho: tuple[str, ...]   # nomes das pastas, da raiz até a do arquivo
    ano: int
    mes: int
    modulo: dict


class Portal(Http):
    """O `comum.Http` com POST de formulário (o admin-ajax do WordPress não lê JSON)."""

    def __init__(self, pausa: float = 1.0, tentativas: int = 3, tempo: int = 90):
        super().__init__(pausa, tentativas, tempo)

    def pedir(self, url: str, form: dict | None = None) -> tuple[int, bytes]:
        h = {"User-Agent": UA, "Accept": "*/*"}
        dados = None
        if form is not None:
            dados = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        erro = None
        for i in range(self.tentativas):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=h), timeout=self.tempo) as r:
                    return r.status, self._ler(r)
            except urllib.error.HTTPError as e:
                if e.code < 500 or i == self.tentativas - 1:
                    return e.code, e.read()
                erro = e
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                erro = e
            time.sleep(2 * (i + 1))
        raise ConnectionError(f"{url}: {erro}")

    def _ler(self, r) -> bytes:
        """O corpo em pedaços, com prazo total: o servidor às vezes segura a resposta mandando pouco a pouco, e o
        tempo-limite do socket (por leitura) nunca estoura."""
        fim = time.monotonic() + 3 * self.tempo
        partes, tamanho = [], 0
        while True:
            if time.monotonic() > fim:
                raise TimeoutError(f"resposta demorou mais de {3 * self.tempo} s")
            p = r.read(65536)
            if not p:
                return b"".join(partes)
            partes.append(p)
            tamanho += len(p)
            if tamanho > TAMANHO_MAXIMO:
                return b"".join(partes)

    def pagina(self, url: str) -> str:
        st, corpo = self.pedir(url)
        if st != 200:
            raise ConnectionError(f"{url}: {st}")
        return corpo.decode("utf-8", "replace")

    def listar(self, modulo: dict, pasta: str, caminho: str) -> tuple[str, list[Entrada]]:
        """(caminho desta pasta, entradas) — o caminho vai no pedido de cada subpasta."""
        st, corpo = self.pedir(modulo["ajax"], {
            "listtoken": modulo["token"], "account_id": modulo["conta"], "lastFolder": pasta,
            "folderPath": caminho, "sort": "name:asc", "action": "useyourdrive-get-filelist",
            "_ajax_nonce": modulo["nonce"], "query": ""})
        if st != 200:
            raise ConnectionError(f"lista do Drive ({pasta or 'raiz'}): {st} {corpo[:120]!r}")
        try:
            d = json.loads(corpo)
        except ValueError as e:
            raise ConnectionError(f"lista do Drive ({pasta or 'raiz'}) não é JSON: {corpo[:120]!r}") from e
        return d.get("folderPath") or caminho, entradas(d.get("html") or "")

    def baixar(self, modulo: dict, arquivo_id: str) -> bytes:
        q = urllib.parse.urlencode({"action": "useyourdrive-download", "dl": "1", "id": arquivo_id,
                                    "account_id": modulo["conta"], "listtoken": modulo["token"]})
        st, corpo = self.pedir(modulo["ajax"] + "?" + q)
        if st != 200:
            raise ConnectionError(f"download {arquivo_id}: {st}")
        if len(corpo) > TAMANHO_MAXIMO:
            raise ConnectionError(f"download {arquivo_id}: arquivo grande demais")
        return corpo


def modulos(pagina: str) -> list[dict]:
    """Os módulos de lista de arquivos do Use-your-Drive na página, com o que a lista pede."""
    m = re.search(r"UseyourDrive_vars\s*=\s*(\{.*?\});", pagina, re.S)
    if not m:
        return []
    try:
        v = json.loads(m.group(1))
    except ValueError:
        return []
    out = []
    for attrs in re.findall(r"<div id='UseyourDrive-[^']*' class='wpcp-module[^']*'([^>]*)>", pagina):
        a = dict(re.findall(r"data-([\w-]+)='([^']*)'", attrs))
        if a.get("token") and a.get("account-id") and a.get("list", "files") == "files":
            out.append({"ajax": v.get("ajax_url"), "nonce": v.get("refresh_nonce"), "token": a["token"],
                        "conta": a["account-id"], "raiz": a.get("id", ""), "caminho": a.get("path", "")})
    return [x for x in out if x["ajax"] and x["nonce"]]


def entradas(trecho: str) -> list[Entrada]:
    """Subpastas e arquivos do HTML de uma listagem (sem a pasta de cima, marcada 'pf')."""
    out = []
    blocos = re.split(r"(?=<div class='entry[ '])", trecho)
    for b in blocos:
        m = re.match(r"<div class='entry([^']*)' data-id='([^']*)' data-name='([^']*)'", b)
        if not m or "pf" in m.group(1).split():
            continue
        classes, eid, nome = m.group(1).split(), m.group(2), html.unescape(m.group(3))
        if "folder" in classes:
            out.append(Entrada(eid, nome.strip(), True))
        elif "file" in classes:
            com_ext = re.search(r"data-name='(" + re.escape(m.group(3)) + r"\.\w{2,5})'", b)
            out.append(Entrada(eid, html.unescape(com_ext.group(1)) if com_ext else nome, False))
    return out


# --- 2. Achar a folha de cada mês ---------------------------------------------------------------------------------

def _mes_no_nome(s: str) -> int | None:
    m = _MES_NOME.search(sem_acento(s))
    return _MESES[m.group(1)[:3]] if m else None


def datar(nome: str, caminho: tuple[str, ...]) -> tuple[int, int] | None:
    """(ano, mês) de um arquivo pelo nome e pelas pastas: o mês por extenso no nome do arquivo ou na pasta mais
    próxima; senão o número no começo do nome da pasta ("01", "8. Agosto", "PASTA 01"). O número do começo do nome
    do arquivo não vale ("01.FOPAG ... REF. MARÇO" é a ordem do arquivo na pasta)."""
    ano = None
    for s in (nome, *reversed(caminho)):
        a = _ANO.search(s)
        if a:
            ano = int(a.group(1))
            break
    mes = _mes_no_nome(nome)
    if mes is None:
        for s in reversed(caminho):
            mes = _mes_no_nome(s)
            if mes is None and not _ANO.fullmatch(s.strip()):
                n = _MES_NUMERO.match(sem_acento(s))
                if n and 1 <= int(n.group(1)) <= 12:
                    mes = int(n.group(1))
            if mes is not None:
                break
    return (ano, mes) if ano and mes else None


def explorar(p: Portal, modulo: dict, ano_minimo: int) -> list[Arquivo]:
    """Os arquivos de folha de `ano_minimo` para cá, andando pelas pastas (as de anos velhos e as que não são da
    folha mensal ficam de fora)."""
    out: list[Arquivo] = []
    fila = [(modulo["raiz"], modulo["caminho"], ())]
    while fila:
        pasta, caminho, nomes = fila.pop(0)
        caminho, itens = p.listar(modulo, pasta, caminho)
        for e in itens:
            s = sem_acento(e.nome)
            if e.pasta:
                a = _ANO.search(s)
                if len(nomes) >= PROFUNDIDADE or _PULAR_PASTA.search(re.sub(r"(?<!\d)20\d\d(?!\d)", "", s)):
                    continue
                if a and int(a.group(1)) < ano_minimo:
                    continue
                fila.append((e.id, caminho, nomes + (e.nome,)))
                continue
            if not re.search(r"\.(pdf|xlsx|csv)$", e.nome, re.I) or _PULAR_ARQUIVO.search(s):
                continue
            quando = datar(e.nome, nomes)
            if quando and quando[0] >= ano_minimo:
                out.append(Arquivo(e.id, e.nome, nomes, quando[0], quando[1], modulo))
    return out


def escolher(arquivos: list[Arquivo]) -> dict[tuple[int, int], list[Arquivo]]:
    """{(ano, mês): arquivos a ler}: os que dizem ser dos vereadores/prefeito, se houver; senão todos do mês."""
    por_mes: dict[tuple[int, int], list[Arquivo]] = {}
    for a in arquivos:
        por_mes.setdefault((a.ano, a.mes), []).append(a)
    for k, lista in por_mes.items():
        eleitos = [a for a in lista if _ELEITOS_NO_NOME.search(sem_acento(a.nome))]
        por_mes[k] = sorted(eleitos or lista, key=lambda a: a.nome)
    return por_mes


# --- 3. Ler o PDF -------------------------------------------------------------------------------------------------

_DATA = re.compile(r"\d{2}/\d{2}/\d{4}")
_DOCUMENTO = re.compile(r"[\d*X]{3}\.[\d*X]{3}\.[\d*X]{3}-[\d*X]{2}|\d{3}\.\d{5}\.\d{2}-\d|"
                        r"(?<![\d.,])\d[\d.\-]{8,}\d(?![\d,])")   # CPF, PIS e qualquer número longo
_VALOR = re.compile(r"(?<![\d.,])-?\d{1,3}(?:\.\d{3})*,\d{2}(?![\d,])")
# A Mesa da Câmara sem a palavra "vereador": "PRESIDENTE", "VICE-PRESIDENTE", "1º SECRETÁRIO", "2º TESOUREIRO".
# "SECRETARIO LEGISLATIVO" e "TESOUREIRO" sem número são servidores.
_MESA = re.compile(r"^\s*(\d\s*\W?\s*)?(VICE.?)?PRESIDENTE\s*$|^\s*\d\s*\W?\s*(SECRETARI[OA]|TESOUREIR[OA])\s*$")
_CATEGORIA = r"MENSALISTA|HORISTA|DIARISTA|SEMANALISTA|QUINZENALISTA"


def limpar(texto: str) -> list[str]:
    """As linhas do texto sem datas, CPF, PIS e números longos (feito antes de qualquer leitura)."""
    return [_DOCUMENTO.sub(" ", _DATA.sub(" ", l)) for l in texto.splitlines()]


def _texto_pdf(dados: bytes, apertado: bool = False) -> str:
    """O texto do PDF; `apertado` separa as linhas que ficam a menos de 3 pontos uma da outra (na Folha Sintética
    da Infortread a 2ª linha de um nome comprido é desenhada por cima da 1ª e as letras se misturam)."""
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join((p.extract_text(y_tolerance=1) if apertado else p.extract_text()) or "" for p in pdf.pages)


def _valores(s: str) -> list[float]:
    return [float(v.replace(".", "").replace(",", ".")) for v in _VALOR.findall(s)]


def _nome(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" -–:")
    return s if len(s.split()) >= 2 and not re.search(r"\d", s) else ""


@dataclass
class Achado:
    nome: str
    cargo: str
    bruto: float | None
    liquido: float | None
    mandato: str = ""


def competencia(linhas: list[str]) -> tuple[int, int] | None:
    """O mês de referência escrito no cabeçalho ("Mês/Ano: 08/2026", "Referencia : 10/2026", "Março/2026",
    "02/2026 à 02/2026"). As datas dd/mm/aaaa já foram apagadas."""
    for l in linhas[:12]:
        s = sem_acento(l)
        m = re.search(r"(?<![\d/])(0?[1-9]|1[0-2])/(20\d\d)(?!\d)", s)
        if m:
            return int(m.group(2)), int(m.group(1))
        m = re.search(r"(?<![A-Z])" + _MES_NOME.pattern + r"\s*/\s*(20\d\d)", s)
        if m:
            return int(m.group(2)), _MESES[m.group(1)[:3]]
    return None


def _betha_extrato(linhas: list[str]) -> list[Achado]:
    """Um bloco por pessoa: "71NOME ... Mensalista ...", "Cargo:VEREADOR (A) Estrutura ...", "Total Proventos:",
    "Total Líquido: R$"."""
    out, atual = [], None
    for l in linhas:
        s = sem_acento(l)
        m = re.match(r"^\s*\d+\s*([^\d]+?)(?:\s{2,}|\s+(?=%s))" % _CATEGORIA, s)
        if m and re.search(r"\b(%s)\b" % _CATEGORIA, s) and not s.startswith("CODIGO"):
            atual = Achado(_nome(_cortar(l, m.group(1))), "", None, None)
            out.append(atual)
            continue
        if atual is None:
            continue
        c = re.search(r"CARGO\s*:\s*(.*?)\s*(ESTRUTURA|$)", s)
        if c and not atual.cargo:
            atual.cargo = c.group(1).strip()
        p = re.search(r"TOTAL PROVENTOS\s*:\s*R?\$?\s*(" + _VALOR.pattern + ")", s)
        if p:
            atual.bruto = _valores(p.group(1))[0]
        q = re.search(r"TOTAL LIQUIDO\s*:\s*R?\$?\s*(" + _VALOR.pattern + ")", s)
        if q:
            atual.liquido = _valores(q.group(1))[0]
    return out


def _cortar(original: str, trecho_sem_acento: str) -> str:
    """O trecho do original (com acentos) que corresponde a um trecho de sem_acento(original)."""
    s, pos = "", []
    for k, ch in enumerate(original):
        t = sem_acento(ch)
        s += t
        pos += [k] * len(t)
    i = s.find(trecho_sem_acento)
    if i < 0 or not trecho_sem_acento:
        return trecho_sem_acento
    return original[pos[i]:pos[i + len(trecho_sem_acento) - 1] + 1]


def _betha_resumo(linhas: list[str]) -> list[Achado]:
    """"Cargo: PREFEITO" e, abaixo, "14371 - 0 NOME R$ a R$ b R$ proventos R$ d R$ e R$ f R$ líquido"."""
    out, cargo = [], ""
    for l in linhas:
        s = sem_acento(l)
        c = re.match(r"^\s*CARGO\s*:\s*(?:\d+\s*-\s*)?(.+?)\s*$", s)
        if c:
            cargo = _cortar(l, c.group(1))
            continue
        m = re.match(r"^\s*\d+\s*-\s*\d+\s+([^\d$]+?)\s+R\$", s)
        v = _valores(l)
        if m and len(v) >= 7:
            out.append(Achado(_nome(_cortar(l, m.group(1))), cargo, v[2], v[-1]))
    return out


def _cargo_na_linha(tokens: list[str]) -> int | None:
    """Onde começa o cargo de mandato numa linha "NOME DA PESSOA CARGO valores" (o nome tem ao menos 2 palavras)."""
    for i in range(2, len(tokens)):
        if not re.match(r"[^\W\d_]", tokens[i]):
            continue  # o cargo começa numa palavra, não no código ("0002 - VEREADOR")
        resto = " ".join(tokens[i:])
        if mandato(resto) or _MESA.search(sem_acento(resto)) or re.match(r"AGENTE\s+POLITIC", sem_acento(resto)):
            return i
    return None


def _so_nome(l: str) -> bool:
    """Linha que é só um pedaço de nome: até 4 palavras, só letras."""
    return bool(re.fullmatch(r"[^\W\d_][^\d,:/()]*", l.strip())) and len(l.split()) <= 4 \
        and not re.search(r"\b(TOTAL|PAGINA|CARGO|NOME|QUANTIDADE)\b", sem_acento(l))


def _linha_com_valores(linhas: list[str], minimo: int, depois: bool = False, antes: bool = False
                       ) -> list[tuple[str, str, list[float]]]:
    """(nome, cargo, valores) das linhas "matrícula NOME CARGO v1 v2 ...". O resto de um nome comprido pode estar
    na linha de baixo (`depois`, Fiorilli) ou, sobreposto, logo acima (`antes`, Infortread)."""
    out = []
    for i, l in enumerate(linhas):
        m = re.match(r"^\s*(?:\d+\s+)?(.+?)\s+((?:-?[\d.]+,\d{2}\s*){%d,})$" % minimo, l.strip())
        if not m:
            continue
        tokens = m.group(1).split()
        k = _cargo_na_linha(tokens)
        if k is None:
            continue
        nome = " ".join(tokens[:k])
        if depois and i + 1 < len(linhas) and _so_nome(linhas[i + 1]):
            nome += " " + linhas[i + 1].strip()
        if antes and i > 0 and _so_nome(linhas[i - 1]):
            nome += " " + linhas[i - 1].strip()
        out.append((_nome(nome), " ".join(tokens[k:]), _valores(m.group(2))))
    return out


def _infortread(linhas: list[str]) -> list[Achado]:
    """Rem. Básica, Outros Rend, Total Rend, Descontos, Previdência, I.R., Sal. Fam, Líquido."""
    return [Achado(n, c, v[2], v[-1]) for n, c, v in _linha_com_valores(linhas, 8, antes=True) if len(v) == 8]


def _fiorilli_relacao(linhas: list[str]) -> list[Achado]:
    """Total Proventos, Total Descontos, Total Líquido."""
    return [Achado(n, c, v[0], v[-1]) for n, c, v in _linha_com_valores(linhas, 3, depois=True) if len(v) == 3]


def _fiorilli_nominal(linhas: list[str]) -> list[Achado]:
    """"Relação Nominal": nome, cargo, Total Bruto, Total do Mês, Líquido (sem matrícula)."""
    return [Achado(n, c, v[0], v[-1]) for n, c, v in _linha_com_valores(linhas, 3) if len(v) == 3]


def _fiorilli_analitica(linhas: list[str]) -> list[Achado]:
    """"50-2 NOME 0008 - VEREADOR" e, no fim do bloco, "Base FGTS ... Proventos Descontos Líquido" com os valores
    na linha de baixo."""
    out, atual = [], None
    for i, l in enumerate(linhas):
        s = sem_acento(l)
        m = re.match(r"^\s*\d+-\d+\s+(.+?)\s+(?:\d{1,2}\s+)?\d{3,5}\s*-\s*(.+?)\s*$", l)
        if m and not re.search(r"\d", m.group(1)):
            atual = Achado(_nome(m.group(1)), m.group(2).strip(), None, None)
            out.append(atual)
            continue
        if atual and re.search(r"PROVENTOS\s+DESCONTOS\s+LIQUIDO\s*$", s) and i + 1 < len(linhas):
            v = _valores(linhas[i + 1])
            if len(v) >= 3:
                atual.bruto, atual.liquido = v[-3], v[-1]
            atual = None
    return out


def ler_pdf(texto: str, orgao: str, eleitos_no_nome: bool) -> tuple[list[Achado], tuple[int, int] | None, str]:
    """(eleitos, mês do cabeçalho, vínculo) do texto de um PDF. O CPF nunca passa da primeira linha."""
    linhas = limpar(texto)
    topo = sem_acento(" ".join(linhas[:15]))
    if "EXTRATO MENSAL DA FOLHA" in topo:
        achados = _betha_extrato(linhas)
    elif "RESUMO DA FOLHA POR FUNCIONARIO" in topo:
        achados = _betha_resumo(linhas)
    elif "FOLHA SINTETICA" in topo:
        achados = _infortread(linhas)
    elif "RELACAO NOMINAL" in topo and "TOTAL BRUTO" in topo:
        achados = _fiorilli_nominal(linhas)
    elif "RELACAO DOS FUNCIONARIOS" in topo:
        achados = _fiorilli_relacao(linhas)
    elif any(re.search(r"PROVENTOS\s+DESCONTOS\s+LIQUIDO\s*$", sem_acento(l)) for l in linhas):
        achados = _fiorilli_analitica(linhas)
    else:
        achados = [Achado(a.nome, a.cargo, a.bruto, a.liquido) for a in interlegis.ler_texto("\n".join(linhas), orgao)]
    vinculo = ""
    for l in linhas[:15]:
        v = re.search(r"V[IÍií]nculo\s*:\s*(?:\d+\s*-\s*)?(.+?)\s*$", l, re.I)
        if v:
            vinculo = v.group(1)
            break
    politico = eleitos_no_nome or "AGENTE POLITIC" in topo
    out = []
    for a in achados:
        if not a.nome or (a.bruto is None and a.liquido is None):
            continue
        m = mandato(a.cargo)
        if not m and orgao == "camara" and politico and (_MESA.search(sem_acento(a.cargo))
                                                         or re.match(r"AGENTE\s+POLITIC", sem_acento(a.cargo))):
            m = "vereador"   # "PRESIDENTE", "2º SECRETÁRIO" na folha dos vereadores
        if m and not mandato(a.nome):
            out.append(Achado(a.nome, a.cargo or m.upper(), a.bruto, a.liquido, m))
    return out, competencia(linhas), vinculo


def ler_arquivo(dados: bytes, nome: str, orgao: str) -> tuple[list[Achado], tuple[int, int] | None, str, str]:
    """(eleitos, mês do cabeçalho, vínculo, observação) de um arquivo baixado."""
    eleitos_no_nome = bool(_ELEITOS_NO_NOME.search(sem_acento(nome)))
    if dados[:4] == b"%PDF":
        texto = _texto_pdf(dados)
        if "FOLHA SINTETICA" in sem_acento(texto[:2000]):
            texto = _texto_pdf(dados, apertado=True)
        if len(texto.strip()) < 50:
            return [], None, "", "PDF só com imagem"
        if texto.count("(cid:") > 50:
            return [], None, "", "PDF com fonte sem mapa de letras (texto ilegível)"
        achados, comp, vinculo = ler_pdf(texto, orgao, eleitos_no_nome)
        return achados, comp, vinculo, ""
    if dados.lstrip()[:1] == b"<":
        return [], None, "", "página em vez de arquivo"
    tipo = "xlsx" if dados[:2] == b"PK" else "csv"
    out = []
    for a in interlegis.ler_tabela(interlegis.tabela(dados, tipo), orgao):
        m = a.mandato or mandato(a.cargo)
        if m:
            out.append(Achado(a.nome, a.cargo, a.bruto, a.liquido, m))
    return out, None, "", ""


# --- 4. Juntar tudo -----------------------------------------------------------------------------------------------

def _pagina(link: str) -> str:
    u = urllib.parse.urlsplit((link or "").strip())
    if "perseusdata2.com" not in u.netloc:
        raise SemConsulta(f"link fora da Perseus Data: {link}")
    return urllib.parse.urlunsplit((u.scheme or "https", u.netloc, u.path or "/", u.query, ""))


def coletar(orgao: dict, meses: int, p: Portal | None = None, hoje: date | None = None
            ) -> tuple[list[Linha], dict]:
    """Os eleitos do órgão nos últimos `meses` meses publicados. Devolve as linhas e um resumo para o estado."""
    p = p or Portal()
    hoje = hoje or date.today()
    url = _pagina(orgao["link"])
    mods = modulos(p.pagina(url))
    if not mods:
        raise SemConsulta("a página não tem a lista de arquivos do Drive (Use-your-Drive)")
    ano_minimo = hoje.year - (meses // 12 + 1)
    arquivos = [a for m in mods for a in explorar(p, m, ano_minimo)]
    por_mes = escolher(arquivos)
    if not por_mes:
        raise SemConsulta(f"nenhum arquivo de folha mensal nas pastas de {ano_minimo} para cá")

    out: list[Linha] = []
    publicados: list[tuple[int, int]] = []
    cargos: set[str] = set()
    vistos: set[tuple[str, str]] = set()
    obs: list[str] = []
    for (ano, mes) in sorted(por_mes, reverse=True):
        if len(publicados) >= meses:
            break
        if (ano, mes) > (hoje.year, hoje.month):
            continue
        lidos = 0
        for a in por_mes[(ano, mes)]:
            achados, comp, vinculo, nota = ler_arquivo(p.baixar(a.modulo, a.id), a.nome, orgao["orgao"])
            if nota:
                obs.append(f"{ano}-{mes:02d} {a.nome}: {nota}")
                continue
            lidos += 1
            if comp and comp != (ano, mes):
                obs.append(f"{a.nome} na pasta de {ano}-{mes:02d} diz {comp[0]}-{comp[1]:02d}")
            ca, cm = comp or (ano, mes)
            for x in achados:
                chave = (f"{ca}-{cm:02d}", sem_acento(x.nome))
                if chave in vistos:
                    continue
                vistos.add(chave)
                cargos.add(x.cargo)
                out.append(Linha(
                    ibge=int(orgao["ibge"]) if orgao.get("ibge") else None, uf=orgao["uf"],
                    municipio=orgao["municipio"], orgao=orgao["orgao"], empresa="perseus",
                    mandato=x.mandato, nome=x.nome, cargo=x.cargo,
                    competencia=f"{ca}-{cm:02d}", bruto=x.bruto, liquido=x.liquido, situacao=vinculo,
                    fonte=url, coletado_em=hoje.isoformat()))
        if lidos:
            publicados.append((ano, mes))
    meses_com_linha = sorted({x.competencia for x in out}, reverse=True)
    resumo = {"consulta": url, "meses_publicados": len(publicados),
              "ultimo_mes": meses_com_linha[0] if meses_com_linha else (
                  f"{publicados[0][0]}-{publicados[0][1]:02d}" if publicados else ""),
              "cargos": "; ".join(sorted(cargos)), "obs": "; ".join(obs)}
    return out, resumo
