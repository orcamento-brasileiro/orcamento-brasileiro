"""Os dados do aplicativo de celular (aplicativo/): um arquivo pequeno por cidade.

    uv run aplicativo                                  # a partir dos Parquet do explorador em data/publico
    uv run aplicativo --pagamentos URL --textos URL    # ou de outro lugar, como o bucket
    uv run aplicativo --cidade 3170206                 # só uma cidade, para conferir

Grava data/publico/aplicativo/v1/<código IBGE>.json; toda semana, o workflow emendas-explorador.yml refaz e manda para
explorador/aplicativo/v1/ no bucket. O celular baixa
só o arquivo da cidade escolhida, uns 5 KB, e compara com o que já tinha visto para saber se chegou dinheiro novo.

Cada arquivo tem os últimos meses com pagamento de emenda, as maiores linhas de cada mês e, das contas da prefeitura, quanto vai
para cada área de cada R$ 100. O texto do pedido entra como está na fonte; `para` é a versão curta, em palavras comuns, e só existe
quando o pedido diz um uso só. Se a mesma entidade tem vários pedidos na mesma emenda, não dá para saber qual deles o pagamento
cobriu, e o aplicativo diz isso. Quem recebeu e não tem CNPJ é pessoa física: entra na soma do mês, sem nome.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import unicodedata
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import duckdb

from . import cidades as c
from .emendas_mapa import SEM_NUMERO
from .explorador_emendas import NAO_LIBERADO
from .fichas_emendas import slug

REFERENCIA = c.RAIZ / "pipeline" / "referencia"
PUBLICO = c.RAIZ / "data" / "publico"
SAIDA = PUBLICO / "aplicativo" / "v1"
SITE = "https://orcamento.com.br"
MESES = 6       # quantos meses com pagamento a tela mostra
LINHAS = 10     # as maiores de cada mês; o resto vira "e mais N"
BRASILIA = "5300108"

DE_UF = {"AC": "do Acre", "AL": "de Alagoas", "AM": "do Amazonas", "AP": "do Amapá", "BA": "da Bahia", "CE": "do Ceará", "DF": "do Distrito Federal",
         "ES": "do Espírito Santo", "GO": "de Goiás", "MA": "do Maranhão", "MG": "de Minas Gerais", "MS": "de Mato Grosso do Sul",
         "MT": "de Mato Grosso", "PA": "do Pará", "PB": "da Paraíba", "PE": "de Pernambuco", "PI": "do Piauí", "PR": "do Paraná",
         "RJ": "do Rio de Janeiro", "RN": "do Rio Grande do Norte", "RO": "de Rondônia", "RR": "de Roraima", "RS": "do Rio Grande do Sul",
         "SC": "de Santa Catarina", "SE": "de Sergipe", "SP": "de São Paulo", "TO": "do Tocantins"}

# Os nomes das áreas do gasto, em palavras do dia a dia (os mesmos de site/src/lib/ficha-html.ts), com uma explicação quando ajuda.
AREAS = {"01": ("Câmara de Vereadores", ""), "02": ("Dívidas na Justiça", ""), "03": ("Procuradoria", ""), "04": ("Administração", "o funcionamento da prefeitura"),
         "06": ("Segurança", ""), "08": ("Assistência social", ""), "09": ("Aposentadorias", "dos servidores da prefeitura"), "10": ("Saúde", "postos, urgência e hospitais"),
         "11": ("Trabalho", ""), "12": ("Educação", "creches e escolas"), "13": ("Cultura", ""), "14": ("Direitos da cidadania", ""), "15": ("Ruas, praças e obras", ""),
         "16": ("Habitação", ""), "17": ("Água e esgoto", "saneamento da cidade"), "18": ("Meio ambiente", ""), "19": ("Ciência e tecnologia", ""),
         "20": ("Agricultura", ""), "22": ("Indústria", ""), "23": ("Comércio e serviços", ""), "24": ("Comunicação", ""), "25": ("Energia e iluminação", ""),
         "26": ("Transporte", ""), "27": ("Esporte e lazer", ""), "28": ("Dívida e repasses", "")}

# Os pedidos padronizados da saúde e da assistência social, que são a maioria, em palavras comuns.
PADROES = [
    (r"PISO DA ATEN[CÇ][AÃ]O PRIM[AÁ]RIA", "Postos de saúde"),
    (r"M[EÉ]DIA E ALTA COMPLEXIDADE", "Consultas com especialista, exames e hospitais"),
    (r"EQUIPAMENTO.*SA[UÚ]DE BUCAL", "Equipamentos de saúde bucal"),
    (r"EQUIPAMENTO.*UNIDADE B[AÁ]SICA DE SA[UÚ]DE", "Equipamentos para postos de saúde"),
    (r"EQUIPAMENTO.*ATEN[CÇ][AÃ]O ESPECIALIZADA", "Equipamentos para hospitais e clínicas"),
    (r"^AQUISI[CÇ][AÃ]O DE UNIDADE M[OÓ]VEL DE SA[UÚ]DE", "Veículo para a saúde"),
    (r"^AQUISI[CÇ][AÃ]O DE UNIDADE ODONTOL[OÓ]GICA M[OÓ]VEL", "Consultório móvel de dentista"),
    (r"FUNDO NACIONAL DE ASSIST[EÊ]NCIA SOCIAL.*AQUISI[CÇ][AÃ]O DE EQUIPAMENTOS", "Equipamentos e veículos para a assistência social"),
    (r"FUNDO NACIONAL DE ASSIST[EÊ]NCIA SOCIAL", "Serviços de assistência social"),
]
SEM_TEXTO = re.compile(r"^(SEM INFORMA[CÇ][AÃ]O|CONV[EÊ]NIO AGUARDANDO DETALHAMENTO.*|)\.?$")
VARIOS = re.compile(r"MAIS DE UM EXECUTOR E OBJETO")
# A fonte escreve muitos nomes sem acento. Só entram palavras que não têm outra leitura sem ele.
ACENTOS = {slug(p): p for p in """açúcar agrícola água área áreas asfáltica asfáltico básica básicas básico câmara ceará ciência ciências científica científico clínica
    clínicas comunitária comunitário crédito criança crianças diagnóstico elétrica elétrico filantrópica ginásio hídrica hídricos hidráulica
    hidráulico história histórico laboratório laboratórios máquinas média médica médico médicos memória metálica móveis município municípios música
    núcleo oncológico paróquia polícia política políticas praça pública público públicas públicos região rodoviária saúde serviço
    serviços solidária técnica técnico tecnológica tecnológico trânsito turística turístico união universitária universitário urgência veículo
    veículos viária""".split()}
# "construcao" → "construção", "solucoes" → "soluções", "assistencia" → "assistência"
FINAIS = [(re.compile(r"(?i)cao$"), "ção"), (re.compile(r"(?i)coes$"), "ções"), (re.compile(r"(?i)(?<=...)encia$"), "ência"), (re.compile(r"(?i)(?<=..)ancia$"), "ância")]
MINUSCULAS = {"a", "as", "o", "os", "e", "de", "da", "das", "do", "dos", "em", "na", "no", "nas", "nos", "para", "com", "por"}


CPF = re.compile(r"(?<!\d)\d{3}[. ]?\d{3}[. ]?\d{3}[-. /]?\d{2}(?!\d)")


def e_cpf(s: str) -> bool:
    """Os dois últimos dígitos conferem. Separa o CPF dos códigos de 11 dígitos, como o do CRAS."""
    n = [int(x) for x in re.sub(r"\D", "", s)]
    return len(n) == 11 and len(set(n)) > 1 and all(sum(a * b for a, b in zip(n[:k], range(k + 1, 1, -1))) * 10 % 11 % 10 == n[k] for k in (9, 10))


def sem_cpf(s: str) -> str:
    """O nome de empresa do microempreendedor antigo termina com o CPF da pessoa ("FULANO DE TAL 12345678909")."""
    return re.sub(r"\s{2,}", " ", CPF.sub(lambda m: "" if e_cpf(m[0]) else m[0], s)).strip(" -")


def acentos(s: str) -> str:
    """Põe o acento que falta nas palavras de ACENTOS e nos finais de FINAIS, com a mesma caixa de letra."""
    def uma(m: re.Match) -> str:
        p = ACENTOS.get(m[0].lower()) or next((r.sub(f, m[0].lower()) for r, f in FINAIS if r.search(m[0])), None)
        return m[0] if not p else p.upper() if m[0].isupper() else p[:1].upper() + p[1:] if m[0][0].isupper() else p
    return re.sub(r"[A-Za-z]+(?![A-Za-zÀ-ÿ])(?<![À-ÿ])", uma, s)


def sem_acento(s: str) -> str:
    return "".join(unicodedata.normalize("NFD", x)[0] for x in s)


def com_a_cidade(s: str, cidade: str, uf: str) -> str:
    """O nome da cidade com acento onde ele falta. Escrito em minúsculas ou só maiúsculas, vale apenas onde é mesmo a cidade: antes de "/MG"
    ou depois de "município de"."""
    s = unicodedata.normalize("NFC", s)
    plano, alvo = sem_acento(s), sem_acento(cidade)
    partes, fim = [], 0
    for m in re.finditer(rf"(?i)\b{re.escape(alvo)}\b", plano):
        if m[0] == alvo or re.match(rf"\s*[/-]\s*{uf}\b", plano[m.end():]) or re.search(r"(?i)\b(cidade|municipio|municipal|prefeitura) de $", plano[: m.start()]):
            partes += [s[fim: m.start()], cidade]
            fim = m.end()
    return "".join(partes) + s[fim:]


def nome_proprio(s: str) -> str:
    """"FUNDACAO DE APOIO UNIVERSITARIO" → "Fundação de Apoio Universitário". O número que a Receita põe antes do nome do MEI sai."""
    s = sem_cpf(re.sub(r"^[\d.\-/ ]+(?=\D)", "", s.strip()))
    if s.isupper():
        s = " ".join(p if i and p in MINUSCULAS else p[:1].upper() + p[1:] for i, p in enumerate(s.lower().split()))
    return acentos(s)


def frase(s: str) -> str:
    """O pedido em letra normal: a fonte escreve quase tudo em maiúsculas."""
    s = sem_cpf(re.sub(r"\s+", " ", s)).strip(" .")
    return acentos(s[:1].upper() + s[1:].lower() if s.isupper() else s[:1].upper() + s[1:])


def finalidade(objetos: list[str]) -> tuple[str, str]:
    """(versão curta, texto do pedido) quando há um uso só; ("", "varios") quando há mais de um; ("", "") sem informação."""
    unicos = {re.sub(r"\s+", " ", o).strip(" .").upper(): o for o in objetos if not SEM_TEXTO.match(re.sub(r"\s+", " ", o).strip().upper())}
    if not unicos:
        return "", ""
    if len(unicos) > 1 or VARIOS.search(next(iter(unicos))):
        return "", "varios"
    chave, original = next(iter(unicos.items()))
    curta = next((p for r, p in PADROES if re.search(r, chave)), "") or frase(original)
    return curta, frase(original)


def de_cada_cem(valores: list[float]) -> list[int]:
    """Reparte 100 sem que o arredondamento faça a soma passar ou faltar."""
    total = sum(valores)
    if total <= 0:
        return [0 for _ in valores]
    exatos = [v / total * 100 for v in valores]
    partes = [int(x) for x in exatos]
    for i in sorted(range(len(exatos)), key=lambda i: partes[i] - exatos[i])[: 100 - sum(partes)]:
        partes[i] += 1
    return partes


def prefeitura(ficha: dict, ano: int) -> dict | None:
    """Quanto vai para cada área, de cada R$ 100, e o gasto por mês para cada morador."""
    gastos = sorted(((v[0], cod) for cod, v in (ficha.get("f") or {}).items() if v[0] > 0), reverse=True)
    if not gastos or not ficha.get("pop"):
        return None
    maiores, outras = gastos[:6], gastos[6:]
    valores = [v for v, _ in maiores] + ([sum(v for v, _ in outras)] if outras else [])
    partes = de_cada_cem(valores)
    linhas = [[*AREAS.get(cod, (cod, "")), n] for (_, cod), n in zip(maiores, partes)]
    if len(outras) == 1:
        linhas.append([*AREAS.get(outras[0][1], (outras[0][1], "")), partes[-1]])
    elif outras:
        nomes = [AREAS.get(cod, (cod,))[0] for _, cod in outras[:2]]
        nomes = [n if n.startswith("Câmara") else n[:1].lower() + n[1:] for n in nomes]
        linhas.append([f"Outras {len(outras)} áreas", f"como {nomes[0]} e {nomes[1]}", partes[-1]])
    return {"ano": ano, "porMes": round(ficha["total"][0] / ficha["pop"] / 12), "areas": linhas}


def ler(url: str):
    pedido = urllib.request.Request(url, headers={"User-Agent": "orcamento-pipeline"})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        return json.load(r)


def autores() -> tuple[dict[str, dict], str]:
    """Nome com acento, cargo de hoje e foto de cada autor, pelo nome sem acento."""
    resumo = json.loads((REFERENCIA / "emendas-mapa-resumo.json").read_text(encoding="utf-8"))
    base, local = resumo["base"], PUBLICO / "emendas-mapa" / resumo["versao"] / "autores.json"
    # Na carga semanal, a pasta do mapa acabou de ser feita aqui e pode não estar no bucket ainda.
    lista = json.loads(local.read_text(encoding="utf-8")) if local.exists() else ler(f"{base}/autores.json")
    fotos = {slug(a): d.get("foto") for a, d in lista.items()}
    saida = {}
    for p in json.loads((REFERENCIA / "politicos.json").read_text(encoding="utf-8"))["politicos"]:
        # Todos os nomes que a CGU usa para a pessoa: a cidade recebe a emenda com um deles.
        chaves = {slug(n) for n in [p.get("autor"), *p.get("nomes", [])] if n}
        if p.get("atual") is False:
            chaves -= saida.keys()
        if not chaves:
            continue
        cargo = p.get("cargo") or ""
        if p.get("atual") is False:
            cargo = f"Foi {cargo[:1].lower()}{cargo[1:]}" if cargo else ""
        partido = p.get("partido") or ""
        partido = "" if re.match(r"(?i)s/ ?partido", partido) else partido
        lugar = DE_UF.get(p.get("uf") or "", "")
        for chave in chaves:
            saida[chave] = {"nome": p["nome"], "cargo": f"{cargo}, {partido} {lugar}".strip() if partido else f"{cargo} {lugar}".strip()}
    for chave, foto in fotos.items():
        if foto:
            saida.setdefault(chave, {})["foto"] = f"{base}/{foto.replace('fotos/', 'mini/')}"
    return saida, base


def gerar(pagamentos: str, textos: str, ano_contas: int, so: str | None = None) -> int:
    con = duckdb.connect()
    if "://" in pagamentos + textos:
        con.execute("INSTALL httpfs; LOAD httpfs")
    filtro = f"AND ibge = '{so}'" if so and re.fullmatch(r"\d{7}", so) else ""
    con.execute(f"CREATE TABLE p AS SELECT * FROM read_parquet('{pagamentos}') WHERE regexp_matches(ibge, '^\\d{{7}}$') {filtro}")
    ultimo, = con.execute("SELECT max(ano * 100 + mes) FROM p").fetchone()
    ano = ultimo // 100
    desde = (ano - 1) * 100 + ultimo % 100
    con.execute(f"CREATE TABLE r AS SELECT * FROM p WHERE ano * 100 + mes > {desde}")
    # O plano de emenda Pix que o governo não liberou não é o destino do dinheiro que chegou (explorador_emendas.situacao_do_plano).
    # Pagamento sem o número da emenda não ganha objeto: seria o de qualquer convênio sem número de quem tem o mesmo nome.
    con.execute(f"""CREATE TABLE t AS SELECT emenda, codigo, beneficiario, objeto FROM read_parquet('{textos}')
                    WHERE emenda IN (SELECT emenda FROM r) AND emenda <> '{SEM_NUMERO}' AND situacao <> '{NAO_LIBERADO}'""")

    pedidos: dict[tuple[str, str], list[str]] = defaultdict(list)
    for emenda, codigo, nome, objeto in con.execute("SELECT DISTINCT emenda, codigo, beneficiario, objeto FROM t ORDER BY ALL").fetchall():
        for chave in {codigo, slug(nome or "")} - {"", None, "sem-nome"}:
            pedidos[(emenda, chave)].append(objeto or "")
    quem_mandou, _ = autores()

    totais = dict(con.execute(f"SELECT ibge, CAST(round(sum(valor)) AS BIGINT) FROM p WHERE ano = {ano} GROUP BY ibge").fetchall())
    meses: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for ibge, mes, emenda, autor, tipo, favorecido, codigo, grupo, area, valor, n in con.execute("""
        SELECT ibge, ano * 100 + mes, emenda, min(autor), min(tipo), min(favorecido), codigo, min(grupo),
               min(area), sum(valor) AS v, count(*) FROM r GROUP BY ibge, ano * 100 + mes, emenda, codigo ORDER BY v DESC, emenda, codigo""").fetchall():
        meses[ibge][mes].append((emenda, autor, tipo, favorecido, codigo, grupo, area, valor, n))

    cidades = [(nome, uf, BRASILIA if ibge == 53 else str(ibge), str(ibge), caminho) for nome, uf, caminho, _, ibge in ler(f"{SITE}/cidades/lista.json")]
    cidades = [x for x in cidades if not so or x[2] == so]
    with ThreadPoolExecutor(8) as ex:
        ufs = sorted({uf.lower() for _, uf, *_ in cidades})
        contas = dict(zip(ufs, ex.map(lambda uf: ler(f"{SITE}/dados/fichas/{ano_contas}/{uf}.json"), ufs)))

    if not so and SAIDA.exists():
        shutil.rmtree(SAIDA)
    SAIDA.mkdir(parents=True, exist_ok=True)
    for nome, uf, ibge, ente, caminho in cidades:
        lista, cidade = [], re.sub(r" \(Distrito Federal\)$", "", nome)
        for mes in sorted(meses.get(ibge, {}), reverse=True)[:MESES]:
            linhas = meses[ibge][mes]
            visiveis, resto_v, resto_n = [], 0.0, 0
            for emenda, autor, tipo, favorecido, codigo, grupo, area, valor, n in linhas:
                if len(visiveis) == LINHAS or valor <= 0 or not re.fullmatch(r"\d{14}", codigo or ""):
                    resto_v, resto_n = resto_v + valor, resto_n + n
                    continue
                curta, pedido = finalidade(pedidos.get((emenda, codigo)) or pedidos.get((emenda, slug(favorecido))) or [])
                curta, pedido = com_a_cidade(curta, cidade, uf), com_a_cidade(pedido, cidade, uf)
                a = quem_mandou.get(slug(autor), {})
                linha = {"e": emenda, "autor": a.get("nome", autor), "cargo": a.get("cargo"), "foto": a.get("foto"), "tipo": tipo, "v": round(valor), "n": n,
                         "grupo": grupo, "quem": com_a_cidade(nome_proprio(favorecido), cidade, uf), "area": None if area in ("Encargos especiais", "Múltiplo", "") else area,
                         "para": curta, "pedido": pedido}
                visiveis.append({k: v for k, v in linha.items() if v not in (None, "")})
            lista.append({"mes": f"{mes // 100}-{mes % 100:02d}", "v": round(sum(x[7] for x in linhas)), "n": sum(x[8] for x in linhas), "linhas": visiveis,
                          **({"resto": {"v": round(resto_v), "n": resto_n}} if resto_n else {})})
        ficha = contas[uf.lower()]["entes"].get(ente) or contas[uf.lower()]["entes"].get(ibge)
        doc = {"ibge": ibge, "nome": cidade, "uf": uf, "caminho": caminho, "ano": ano, "totalAno": totais.get(ibge, 0),
               "meses": lista, "prefeitura": prefeitura(ficha, ano_contas) if ficha and uf != "DF" else None}
        texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        achados = [m[0] for m in CPF.finditer(re.sub(r'"(e|foto|v)":("[^"]*"|\d+)', "", texto)) if e_cpf(m[0])]
        if achados:
            raise SystemExit(f"aplicativo: {ibge}.json tem {len(achados)} número(s) que são CPF; nada disso pode ir para o bucket")
        (SAIDA / f"{ibge}.json").write_text(texto, encoding="utf-8")
    return len(cidades)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--pagamentos", default=str(PUBLICO / "emendas-pagamentos.parquet"))
    p.add_argument("--textos", default=str(PUBLICO / "emendas-textos.parquet"))
    p.add_argument("--ano-contas", type=int, default=2025, help="o ano das contas das prefeituras que o site mostra")
    p.add_argument("--cidade", help="código IBGE de uma cidade só")
    a = p.parse_args()
    n = gerar(a.pagamentos, a.textos, a.ano_contas, a.cidade)
    if not a.cidade and n < 5_500:
        raise SystemExit(f"aplicativo: só {n} cidades; são 5.570. Nada disso deve ir para o bucket")
    tamanho = sum(f.stat().st_size for f in SAIDA.glob("*.json"))
    print(f"aplicativo: {n} cidades em {SAIDA.relative_to(c.RAIZ)}, {tamanho / 1e6:.1f} MB ao todo")


if __name__ == "__main__":
    main()
