"""A carga trimestral das emendas dos deputados estaduais: guardar os originais e conferir antes de ir ao site.

    uv run emendas-estaduais --resumo data/emendas-estaduais/leitura.json   # lê os 27 portais
    uv run emendas-estaduais-carga empacotar                                # no servidor de casa, depois da leitura
    uv run emendas-estaduais-carga conferir <pasta da coleta> <saída .md>   # no GitHub, antes do pull request

A leitura roda no servidor de casa, porque alguns portais só respondem do Brasil
(.github/scripts/fora-do-github/emendas-estaduais-trimestral.sh). O GitHub confere e abre o pull request
(emendas-estaduais.yml).

`empacotar` junta em data/emendas-estaduais/coleta/:
- carga.json              o que foi lido, o que falhou e o que a limpeza de CPF mudou;
- emendas-estaduais.json  o resultado (a cópia de referência que a leitura gravou);
- originais/<UF>.zip      os arquivos do portal de cada estado lido, como vieram, mas sem CPF;
- linhas/<UF>.json        o detalhe de cada emenda do estado, para o mapa (emendas_mapa_estadual.py).

O CPF sai antes de qualquer envio, porque o release e o bucket são públicos: nos arquivos de texto, o número vira [CPF];
numa planilha ou num PDF, que não dá para limpar sem refazer, o arquivo inteiro fica de fora, com aviso. Também saem os
números da conta bancária de quem recebeu, que o Acre, Minas, Rondônia, Roraima e Sergipe publicam, e os e-mails e
telefones de contato que aparecem no meio dos textos.

`conferir` aplica na cópia de referência só os estados que passaram: o que falhou na leitura, ou cujos números caíram
demais em relação ao que está no site, fica como estava. O pull request diz quais e por quê.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

from . import cidades as c
from . import emendas_estaduais as ee
from .cpf import cpf_valido

DADOS = c.RAIZ / "data" / "emendas-estaduais"
LEITURA = DADOS / "leitura.json"
COLETA = DADOS / "coleta"
VALIDADE = dt.timedelta(days=5)

# ---------------------------------------------------------------- CPF nos originais

# 11 dígitos seguidos, 9 e 2 com traço, ou em grupos de três com o mesmo separador. "123456789.01" e "123.456.789,01"
# são dinheiro e ficam de fora.
_FORMA = r"(?<!\d)(?<!\d[.,])(?:\d{11}|\d{9}-\d{2}|\d{3}(?P<sep>[.,\s])\d{3}(?P=sep)\d{3}[-./\s]{0,3}\d{2})(?!\d)"
_CPF = re.compile(r"(?i)(?P<antes>\bcpf\b\W{0,6}(?:n[\s.:ºo°]{0,4})?)?(?P<numero>" + _FORMA + ")")
# Códigos de 11 dígitos que passam na conta do CPF por acaso (1 em cada 100): o número da emenda no RJ (unidade, ano e
# ordem) e o da proposta no Fundo Nacional de Saúde, no texto das emendas de RO.
CODIGOS = {"RJ": re.compile(r"(?<!\d)\d{2}20[23]\d{6}(?!\d)"), "RO": re.compile(r"(?i)proposta\s*(?:n[\s.:ºo°]{0,4})?\d{11}(?!\d)")}
CAMPOS_DE_CODIGO = {("PA", "numero")}     # o número do convênio ou do contrato
# Estes estados publicam a conta bancária de quem recebeu. A conta daqui não usa esses números, e não há por que copiá-los.
COLUNAS_VAZIAS = {"AC": ("Banco", "Agência", "Conta Corrente"), "MG": ("agencia", "agencia_dv", "conta", "conta_dv"), "RO": ("Domicilio_bancario",)}
CAMPOS_VAZIOS = {"SE": {"dados_bancarios"}}      # o mesmo, nos arquivos JSON
COLUNAS_DA_PLANILHA = {"RR": ("AGÊNCIA", "CONTA CORRENTE")}      # o mesmo, na planilha .xlsx
_CONTA = re.compile(r"(?i)((?:conta\s+corrente|ag[êe]ncia)[\s:nº°.]{0,8})\d[\d.]*(?:-[\dx])?")
_CONTATO = re.compile(r"(?P<email>(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+)|\(\d{2}\)\s?9?\d{4}[-\s]?\d{4}(?!\d)")


def sem_cpf(t: str, uf: str) -> tuple[str, int]:
    """O texto com [CPF] no lugar de cada CPF, e quantos eram. O resto fica igual, até a pontuação em volta."""
    codigos = [m.span() for m in CODIGOS[uf].finditer(t)] if uf in CODIGOS else []
    quantos = 0

    def troca(m: re.Match) -> str:
        nonlocal quantos
        ini, fim = m.span("numero")
        digitos = re.sub(r"\D", "", m.group("numero"))
        if not (m.group("antes") or cpf_valido(digitos)) or any(a <= ini and fim <= b for a, b in codigos):
            return m.group(0)
        quantos += 1
        return (m.group("antes") or "") + "[CPF]"
    return _CPF.sub(troca, t), quantos


def sem_contato(t: str) -> str:
    """O texto com [e-mail] e [telefone] no lugar dos contatos."""
    return _CONTATO.sub(lambda m: "[e-mail]" if m.group("email") else "[telefone]", t)


def _json_sem_contato(x):
    if isinstance(x, dict):
        return {k: _json_sem_contato(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_json_sem_contato(v) for v in x]
    return sem_contato(x) if isinstance(x, str) else x


def _json_sem_cpf(x, uf: str, campo: str = "") -> tuple[object, int]:
    if isinstance(x, dict):
        pares = {k: _json_sem_cpf(v, uf, k) for k, v in x.items()}
        return {k: v for k, (v, _) in pares.items()}, sum(n for _, n in pares.values())
    if isinstance(x, list):
        itens = [_json_sem_cpf(v, uf, campo) for v in x]
        return [v for v, _ in itens], sum(n for _, n in itens)
    if isinstance(x, (bool, float)) or x is None or (uf, campo) in CAMPOS_DE_CODIGO:
        return x, 0
    t, n = sem_cpf(str(x), uf)
    return (t, n) if n else (x, 0)


def _texto_de_dentro(b: bytes) -> str:
    """O texto de uma planilha .xlsx ou de um PDF, só para procurar CPF."""
    if b[:4] == b"%PDF":
        import pypdfium2
        return "\n".join(p.get_textpage().get_text_range() for p in pypdfium2.PdfDocument(b))
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return "\n".join(re.sub(r"<[^>]+>", "|", z.read(n).decode("utf-8", "replace")) for n in z.namelist() if n.endswith(".xml"))


def esvaziar(t: str, colunas: tuple[str, ...]) -> str:
    """O CSV com estas colunas vazias. Para com erro se uma delas mudou de nome."""
    primeira = t.split("\n", 1)[0]
    sep, fim = ";" if primeira.count(";") > primeira.count(",") else ",", "\r\n" if primeira.endswith("\r") else "\n"
    linhas = list(csv.reader(io.StringIO(t, newline=""), delimiter=sep))
    cabecalho = [n.strip("\ufeff ") for n in linhas[0]]
    onde = [cabecalho.index(col) for col in colunas]
    for ln in linhas[1:]:
        for i in onde:
            if i < len(ln):
                ln[i] = ""
    saida = io.StringIO(newline="")
    csv.writer(saida, delimiter=sep, lineterminator=fim).writerows(linhas)
    return saida.getvalue()


_CELULA = re.compile(r'<c r="([A-Z]+)(\d+)"([^>/]*)>(.*?)</c>', re.S)
_TEXTO = re.compile(r"<si>(.*?)</si>|<si\s*/>", re.S)


def planilha_sem_conta(b: bytes, colunas: tuple[str, ...]) -> bytes:
    """A planilha .xlsx com estas colunas vazias, em todas as abas, e sem o número da conta no meio dos textos.

    A célula costuma guardar só a posição do texto numa lista à parte (sharedStrings.xml): o número tem de sair dos dois
    lugares. O resto do arquivo fica como veio. Para com erro se uma das colunas mudou de nome."""
    lista = "xl/sharedStrings.xml"
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        partes = [(i, z.read(i)) for i in z.infolist()]

    def texto(xml: str) -> str:
        return html.unescape("".join(re.findall(r"<t(?:\s[^>]*)?>([^<]*)</t>", xml)))

    textos = [texto(m.group(1) or "") for i, p in partes if i.filename == lista for m in _TEXTO.finditer(p.decode("utf-8"))]
    apagar, achadas = set(), set()

    def na_lista(m: re.Match) -> int | None:
        """A posição do texto da célula na lista, se é lá que ele está."""
        v = re.search(r"<v>(\d+)</v>", m.group(4)) if 't="s"' in m.group(3) else None
        return int(v.group(1)) if v else None

    def aba(xml: str) -> str:
        cabecalho = {}      # a coluna e a linha do título
        for m in _CELULA.finditer(xml):
            n = na_lista(m)
            if (nome := (texto(m.group(4)) if n is None else textos[n]).strip()) in colunas:
                cabecalho[m.group(1)] = int(m.group(2))
                achadas.add(nome)

        def esvazia(m: re.Match) -> str:
            if int(m.group(2)) <= cabecalho.get(m.group(1), 10**9):
                return m.group(0)
            if (n := na_lista(m)) is not None:
                apagar.add(n)
            return f'<c r="{m.group(1)}{m.group(2)}"{re.sub(r" t=.[a-zA-Z]+.", "", m.group(3))}/>'
        return _CONTA.sub(r"\1[conta]", _CELULA.sub(esvazia, xml) if cabecalho else xml)

    novas = {i.filename: aba(p.decode("utf-8")).encode() for i, p in partes if re.fullmatch(r"xl/worksheets/[^/]+\.xml", i.filename)}
    if faltam := set(colunas) - achadas:
        raise ValueError(f"a planilha não tem mais a coluna {', '.join(sorted(faltam))}")
    ordem = iter(range(len(textos)))
    for i, p in partes:
        if i.filename == lista:
            novas[lista] = _TEXTO.sub(lambda m: "<si><t></t></si>" if (n := next(ordem)) in apagar and re.search(r"\d", textos[n])
                                      else _CONTA.sub(r"\1[conta]", m.group(0)), p.decode("utf-8")).encode()
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for i, p in partes:
            z.writestr(zipfile.ZipInfo(i.filename, i.date_time), novas.get(i.filename, p), zipfile.ZIP_DEFLATED, 9)
    return saida.getvalue()


def sem_campos(x, campos: set[str]):
    """O JSON com estes campos vazios, em qualquer nível."""
    if isinstance(x, dict):
        return {k: "" if k in campos else sem_campos(v, campos) for k, v in x.items()}
    return [sem_campos(v, campos) for v in x] if isinstance(x, list) else x


def limpar(b: bytes, uf: str) -> tuple[bytes | None, int]:
    """(o arquivo limpo, quantos CPFs havia). None: tem CPF e não dá para limpar. Sem nada a tirar, os bytes são os mesmos."""
    if b[:4] == b"%PDF" or b[:2] == b"PK":
        if uf in COLUNAS_DA_PLANILHA and b[:2] == b"PK":
            b = planilha_sem_conta(b, COLUNAS_DA_PLANILHA[uf])
        n = sem_cpf(_texto_de_dentro(b), uf)[1]
        return (None, n) if n else (b, 0)
    try:
        t, cod = b.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        t, cod = b.decode("latin-1"), "latin-1"
    if uf in COLUNAS_VAZIAS:
        t = esvaziar(t, COLUNAS_VAZIAS[uf])
        b = t.encode(cod)
    try:
        doc = json.loads(t)
    except ValueError:
        if (sem := sem_contato(t)) != t:
            t = sem
            b = t.encode(cod)
        limpo, n = sem_cpf(t, uf)
    else:
        if (sem := _json_sem_contato(sem_campos(doc, CAMPOS_VAZIOS.get(uf, set())))) != doc:
            doc = sem
            b = json.dumps(doc, ensure_ascii=False).encode(cod, "replace")
        limpo, n = _json_sem_cpf(doc, uf)
        limpo = json.dumps(limpo, ensure_ascii=False)
    return (limpo.encode(cod, "replace"), n) if n else (b, 0)


# ---------------------------------------------------------------- no servidor de casa

def empacotar_uf(uf: str, destino: Path) -> dict:
    """Um zip com os originais do estado. O mesmo conteúdo dá sempre o mesmo zip (sem a data de cada arquivo)."""
    pasta = ee.PASTA / uf
    info = {"arquivos": 0, "cpf": 0, "fora": []}
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arq in sorted(pasta.rglob("*")):
            if not arq.is_file() or arq.name.startswith(("_", ".")):      # páginas temporárias de uma consulta
                continue
            nome = arq.relative_to(pasta).as_posix()
            try:
                limpo, n = limpar(arq.read_bytes(), uf)
            except Exception as e:      # sem a limpeza, o arquivo não sai daqui; os outros seguem
                print(f"{uf}/{nome}: a limpeza falhou ({type(e).__name__}); fica de fora", flush=True)
                limpo, n = None, 0
            info["cpf"] += n
            if limpo is None:
                info["fora"].append(nome)
                continue
            z.writestr(zipfile.ZipInfo(nome), limpo, zipfile.ZIP_DEFLATED, 9)
            info["arquivos"] += 1
    if not info["arquivos"]:
        destino.unlink()
    return info


def empacotar() -> None:
    leitura = json.loads(LEITURA.read_text(encoding="utf-8"))
    shutil.rmtree(COLETA, ignore_errors=True)
    COLETA.mkdir(parents=True)
    originais = {uf: empacotar_uf(uf, COLETA / "originais" / f"{uf}.zip") for uf in leitura["lidos"]}
    leitura["falhou"] = {uf: sem_cpf(erro, uf)[0] for uf, erro in leitura["falhou"].items()}
    shutil.copyfile(ee.REFERENCIA, COLETA / "emendas-estaduais.json")
    (COLETA / "linhas").mkdir()
    for uf in leitura["lidos"]:
        shutil.copyfile(ee.LINHAS / f"{uf}.json", COLETA / "linhas" / f"{uf}.json")
    (COLETA / "carga.json").write_text(json.dumps({**leitura, "originais": originais}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for uf, i in originais.items():
        if i["cpf"] or i["fora"]:
            print(f"{uf}: {i['cpf']} CPF tirados" + (f"; ficaram de fora: {', '.join(i['fora'])}" if i["fora"] else ""), flush=True)
    total = sum(a.stat().st_size for a in (COLETA / "originais").glob("*.zip"))
    print(f"{len(leitura['lidos'])} estados lidos, {len(leitura['falhou'])} com falha; originais: {total / 1e6:.0f} MB em {COLETA.relative_to(c.RAIZ)}")


# ---------------------------------------------------------------- no GitHub

def so_cidades(doc: dict) -> int:
    """Os códigos de 2 dígitos são o DF inteiro e o que SC dá ao estado."""
    return sum(1 for k in doc["mun"] if len(k) == 7)


def cidades_do_ano(doc: dict, uf: str, ano: str) -> int:
    return sum(1 for k, anos in doc["mun"].items() if len(k) == 7 and ano in anos and ee.uf_do_mun(k) == uf)  # 7 dígitos: sem o código do estado


def milhoes(v: float | None) -> str:
    return "—" if v is None else f"{v / 1e6:.1f}".replace(".", ",")


def motivo_para_segurar(uf: str, velho: dict, novo: dict) -> str | None:
    """None: entram os números novos. Senão, por que fica o que está no site.

    Um ano que já estava fechado na carga anterior quase não muda: cair mais de 10%, ou o indicado subir mais de 50%, pede
    alguém olhando. O ano que estava aberto cresce à vontade, mas não cai pela metade."""
    if uf not in novo["estados"]:
        return "a leitura não trouxe o estado"
    aberto_desde = int(velho["gerado"][:4])
    for ano, a in velho["uf"].get(uf, {}).items():
        b = novo["uf"][uf].get(ano)
        if b is None:
            return f"{ano} sumiu"
        queda = 0.5 if int(ano) >= aberto_desde else 0.1
        for campo, nome in (("i", "indicado"), ("p", "pago")):
            if a[campo] and (b[campo] or 0) < a[campo] * (1 - queda):
                return f"o {nome} de {ano} caiu de R$ {milhoes(a[campo])} mi para R$ {milhoes(b[campo])} mi"
        if int(ano) < aberto_desde and a["i"] and b["i"] > a["i"] * 1.5:
            return f"o indicado de {ano}, ano já fechado, subiu de R$ {milhoes(a['i'])} mi para R$ {milhoes(b['i'])} mi"
        ca, cb = cidades_do_ano(velho, uf, ano), cidades_do_ano(novo, uf, ano)
        if cb < ca * (1 - queda):
            return f"as cidades de {ano} caíram de {ca} para {cb}"
    return None


def so_estados(doc: dict, ufs: set[str]) -> dict:
    dep = {e["chave"]: e["uf"] for e in ee.eleitos()}
    return {**doc, "estados": {u: e for u, e in doc["estados"].items() if u in ufs}, "uf": {u: a for u, a in doc["uf"].items() if u in ufs},
            "mun": {k: a for k, a in doc["mun"].items() if ee.uf_do_mun(k) in ufs},
            "deputados": {k: a for k, a in doc["deputados"].items() if dep.get(k) in ufs}}


def conferir_cpf(coleta: Path, doc: dict) -> None:
    """Para tudo se sobrou algum CPF no que vai ficar público. Só a contagem: o registro do GitHub também é público."""
    n = 0
    for arq in sorted((coleta / "originais").glob("*.zip")):
        with zipfile.ZipFile(arq) as z:
            n += sum(limpar(z.read(nome), arq.stem)[1] for nome in z.namelist())
    textos: list[str] = []

    def juntar_textos(x) -> None:
        for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            juntar_textos(v)
        if isinstance(x, str) and not x.startswith("tse-"):      # a chave do TSE não é CPF, e tem 11 dígitos
            textos.append(x)
    juntar_textos(doc)
    for arq in sorted((coleta / "linhas").glob("*.json")):      # só os textos: o número da emenda do RJ parece um CPF
        juntar_textos([l[-2:] for l in json.loads(arq.read_text(encoding="utf-8"))["linhas"]])
    n += sum(sem_cpf(t, "")[1] for t in textos)
    if n:
        raise SystemExit(f"parei: {n} CPF na coleta. Nada foi publicado.")


def mudancas(velho: dict, novo: dict, ufs: set[str]) -> list[str]:
    linhas = []
    for uf in sorted(ufs):
        for ano, b in novo["uf"].get(uf, {}).items():
            a = velho["uf"].get(uf, {}).get(ano)
            if a and all(round((a[k] or 0) / 1e5) == round((b[k] or 0) / 1e5) for k in ("i", "p")):
                continue
            de = lambda k: f"{milhoes(a[k])} → {milhoes(b[k])}" if a else f"novo: {milhoes(b[k])}"  # noqa: E731
            ca, cb = cidades_do_ano(velho, uf, ano), cidades_do_ano(novo, uf, ano)
            linhas.append(f"| {uf} | {ano} | {de('i')} | {de('p')} | {ca} → {cb} |")
    return linhas


def relatorio(carga: dict, velho: dict, novo: dict, aceitos: set[str], segurados: dict[str, str]) -> list[str]:
    fim = dt.datetime.fromisoformat(carga["fim"])
    ano = fim.year
    saida = [f"Leitura do servidor de casa em {fim:%d/%m/%Y}: {len(carga['lidos'])} estados lidos, {len(carga['falhou'])} com falha.", "",
             f"- Cidades com emendas: {so_cidades(velho)} → {so_cidades(novo)}.",
             f"- Deputados ligados às páginas deles: {len(velho['deputados'])} → {len(novo['deputados'])}."]
    if carga["falhou"]:
        saida += ["", "**Falharam na leitura** (ficam com os números anteriores):", ""] + [f"- {u}: `{e}`" for u, e in sorted(carga["falhou"].items())]
    if segurados:
        saida += ["", "**Lidos, mas segurados** (ficam com os números anteriores até alguém olhar):", ""] + [f"- {u}: {m}." for u, m in sorted(segurados.items())]
    linhas = mudancas(velho, novo, aceitos)
    if linhas:
        saida += ["", "O que mudou, em R$ milhões:", "", "| UF | ano | indicado | pago | cidades |", "| --- | --- | ---: | ---: | ---: |", *linhas]
    parados = {u: max(e["anos"]) for u, e in novo["estados"].items() if e["anos"] and max(e["anos"]) < ano}
    if parados:
        saida += ["", f"Ainda sem {ano}: " + ", ".join(f"{u} (até {a})" for u, a in sorted(parados.items())) + ". "
                  "Na BA e em SP, o endereço do ano novo entra à mão (`PDFS` em `emendas_uf/ba.py` e `PAINEIS_SP`)."]
    notas = {u: e["nota"] for u, e in novo["estados"].items() if u in aceitos and re.search(r"20\d\d", e.get("nota") or "")}
    if notas:
        saida += ["", "<details><summary>Notas do site que citam um ano: conferir se ainda valem</summary>", ""] + [f"- **{u}**: {n}" for u, n in sorted(notas.items())] + ["", "</details>"]
    limpos = {u: i for u, i in carga.get("originais", {}).items() if i["cpf"]}
    if limpos:
        saida += ["", "CPF tirados dos originais antes do envio: " + ", ".join(f"{u} ({i['cpf']})" for u, i in sorted(limpos.items())) + "."]
    if fora := [f"{u}/{f}" for u, i in sorted(carga.get("originais", {}).items()) for f in i["fora"]]:
        saida += ["", "Originais que ficaram fora do bucket, por terem CPF num formato que não dá para limpar ou porque a limpeza falhou: " + ", ".join(f"`{f}`" for f in fora) + "."]
    return saida


def conferir(coleta: Path, saida: Path, agora: dt.datetime | None = None) -> None:
    carga = json.loads((coleta / "carga.json").read_text(encoding="utf-8"))
    lido = json.loads((coleta / "emendas-estaduais.json").read_text(encoding="utf-8"))
    velho = json.loads(ee.REFERENCIA.read_text(encoding="utf-8"))
    fim = dt.datetime.fromisoformat(carga["fim"])
    if (agora or dt.datetime.now()) - fim > VALIDADE:
        raise SystemExit(f"a leitura é de {fim:%d/%m/%Y}: o servidor de casa não rodou desta vez")
    if velho["gerado"] > lido["gerado"]:
        raise SystemExit(f"a cópia de referência ({velho['gerado']}) é mais nova que a leitura ({lido['gerado']}): rode a leitura de novo")
    conferir_cpf(coleta, lido)
    lidos = set(carga["lidos"])
    # Um estado que ainda não está na cópia de referência entra sem comparação.
    segurados = {uf: m for uf in lidos if uf in velho["estados"] and (m := motivo_para_segurar(uf, velho, lido))}
    aceitos = lidos - set(segurados)
    novo = ee.juntar(so_estados(lido, aceitos), velho, aceitos)
    ee._gravar(novo, ee.REFERENCIA)
    # O detalhe dos estados aceitos, para o mapa. O dos outros vem do mapa que está no ar.
    shutil.rmtree(ee.LINHAS, ignore_errors=True)
    ee.LINHAS.mkdir(parents=True)
    for uf in sorted(aceitos):
        shutil.copyfile(coleta / "linhas" / f"{uf}.json", ee.LINHAS / f"{uf}.json")
    texto = "\n".join(relatorio(carga, velho, novo, aceitos, segurados)) + "\n"
    saida.write_text(texto, encoding="utf-8")
    print(texto)


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-estaduais-carga", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="o_que", required=True)
    s.add_parser("empacotar", help="junta o resultado e os originais sem CPF em data/emendas-estaduais/coleta/")
    f = s.add_parser("conferir", help="aplica na cópia de referência os estados que passaram")
    f.add_argument("coleta", type=Path)
    f.add_argument("saida", type=Path)
    args = p.parse_args()
    if args.o_que == "empacotar":
        if not LEITURA.exists():
            sys.exit(f"falta {LEITURA.relative_to(c.RAIZ)}: rode antes `emendas-estaduais --resumo {LEITURA.relative_to(c.RAIZ)}`")
        empacotar()
    else:
        conferir(args.coleta, args.saida)


if __name__ == "__main__":
    main()
