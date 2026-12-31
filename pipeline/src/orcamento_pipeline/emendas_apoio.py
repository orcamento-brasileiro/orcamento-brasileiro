"""Quem apoiou cada emenda de comissão, por cidade e por político (a página da cidade e a do político).

    uv run emendas-apoio                 # baixa a lista de apoiadores da CGU (~4 MB) e monta o arquivo do site
    uv run emendas-apoio --montar        # remonta a partir do que já foi baixado
    uv run emendas-apoio --sem-baixar    # só copia pipeline/referencia/emendas-apoio.json para o site

A emenda de comissão não tem um dono: quem decide é a comissão da Câmara ou do Senado. Desde 2022, em parte, e desde 2024,
quase sempre, o governo publica quem apoiou (pediu) cada uma: a lista "Apoiamento emendas parlamentares" do Portal da
Transparência, um CSV por ano, com uma linha por apoiador e empenho. A de bancada não tem nome: a CGU escreve "Não se aplica".

Os pagamentos vêm do mesmo arquivo do resto do site (EmendasParlamentares_PorFavorecido.csv, baixado por emendas.py), e a
lista é ligada a eles pelo número da emenda (12 dígitos) mais o CNPJ de quem recebeu: a mesma emenda atende muitas cidades.

Regras da conta:
- Cada empenho entra uma vez só, mesmo com vários apoiadores: a lista repete o valor inteiro em cada linha.
- O apoio retirado ("Data Retirada do Apoio") não conta, nem a comissão que aparece como apoiadora de si mesma.
- Com vários apoiadores, ninguém ganha o valor inteiro nem uma parte: o governo não diz quanto cada um pediu.
- A lista traz o total pago de cada empenho, sem o ano. O ano sai dos pagamentos: quando todos os empenhos daquele CNPJ têm
  os mesmos apoiadores, ou quando tudo foi pago num ano só. Fora disso, não dá para separar (`junto` na cidade, `fora` no político).
- Até 2024, o Portal mostra parte do dinheiro (a saúde, sobretudo) como paga ao Banco do Brasil, que é só o banco pagador.
  O destino sai da própria lista: o que ela diz que foi pago e não aparece no nome de quem recebeu passou pelo banco. No resto
  do site esses anos ainda têm uma parte estimada (comissao_destino.py), e por isso a parte da cidade começa em 2025.

- O lugar é o de quem recebeu. A empresa que vende máquinas para outras cidades recebe na sede dela: esses itens saem marcados
  (EMPRESA na cidade, DE_EMPRESA no político), para ninguém ler que a obra ou a compra foi para lá.

Nenhum CPF entra: de quem recebeu, só sai o nome de entidade sem fins lucrativos e de órgão público.

Saída: site/public/data/indicadores/emendas-apoio.json, com cópia em pipeline/referencia/emendas-apoio.json:
    {"carga", "pagoAte", "nomes": [...], "comissoes": [...], "acoes": [...],
     "cobertura": {ano: [pago em emendas de comissão, com o nome de quem apoiou]},
     "cidades": {ibge: {ano: {"t": total, "b": [valor, emendas] | ausente,
                              "i": [[emenda, comissão, ação, valor, [nomes], entidade, marcas], ...]}}},
     "politicos": {nome: {ano: {"so": [[lugar, uf, ibge, ação, valor], ...], "junto": [[..., [outros nomes]], ...], "fora": n}}}}
Marcas do item da cidade: 1 = paga em mais de um ano (seguida do ano e do valor), 2 = apoios que não dá para separar por ano.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import shutil
import urllib.request
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field

from . import cidades as c
from . import emendas as e
from .cpf import conferir_json, nome_sem_cpf
from .explorador_emendas import COLETIVOS, ZIP, nome_autor, nome_da_cidade
from .explorador_emendas import grupo as grupo_do_explorador
from .fichas_emendas import slug
from .fns import BANCO_DO_BRASIL
from .nomes_ibge import nomes_ibge
from .politicos import nome_proprio
from .rfb import casador

URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/emendas-parlamentares-apoiamento/{ano}_ApoiamentoEmendasParlamentares.zip"
PASTA = c.RAIZ / "data" / "raw" / "cgu" / "apoiamento"
SAIDA = c.RAIZ / "site" / "public" / "data" / "indicadores" / "emendas-apoio.json"
REFERENCIA = c.RAIZ / "pipeline" / "referencia" / "emendas-apoio.json"
FONTE = "Controladoria-Geral da União, Portal da Transparência: apoiamento de emendas parlamentares e pagamentos por favorecido"
PRIMEIRA_LISTA = 2022        # antes disso, a lista é das emendas do relator
PRIMEIRO_ANO_CIDADE = 2025   # antes, uma parte do destino da saúde é estimada (ver acima)
PRIMEIRO_ANO_POLITICO = 2023   # a legislatura atual, como em politicos.py
ULTIMO_ANO_BANCO = 2024      # de 2025 em diante, o Portal já mostra o fundo que recebeu
FOLGA = 1.0                  # reais: arredondamento entre os dois arquivos

# As comissões que faltam na lista do explorador.
COMISSOES = COLETIVOS | {
    "COM. DE COMUNICACAO": "Comissão de Comunicação", "COM. ASSUNTOS ECONOMICOS": "Comissão de Assuntos Econômicos",
    "COM. INTEG NAC DES REGIONAL E DA AMAZONIA - CINDRA": "Comissão de Integração Nacional, Desenvolvimento Regional e da Amazônia",
    "COM. DE DIREITOS HUMANOS, MINORIAS E IGUALDADE": "Comissão de Direitos Humanos, Minorias e Igualdade Racial",
    "COM. DIREITOS HUMANOS E LEGIS PARTI": "Comissão de Direitos Humanos e Legislação Participativa",
    "COM. DES ECONOMICO, IND. E COMERCIO": "Comissão de Desenvolvimento Econômico, Indústria e Comércio",
    "COM. MISTA DE COMB. A VIOLENCIA CONTRA A MULHER": "Comissão Mista de Combate à Violência contra a Mulher",
    "COM. CONST. JUSTICA E DE CIDADANIA": "Comissão de Constituição, Justiça e Cidadania", "COM. DE SEGURANCA PUBLICA": "Comissão de Segurança Pública",
    "COM. DEFESA DOS DIREITOS DA PESSOA IDOSA": "Comissão de Defesa dos Direitos da Pessoa Idosa", "COM. SENADO DO FUTURO": "Comissão Senado do Futuro",
    "COM. FISC FINANCEIRA E CONTROLE": "Comissão de Fiscalização Financeira e Controle",
    "COM. REL EXTERIORES E DEF. NACIONAL": "Comissão de Relações Exteriores e Defesa Nacional",
    "COM. DEFESA DIREITOS DAS PESSOAS COM DEFICIENCIA": "Comissão de Defesa dos Direitos das Pessoas com Deficiência",
    "COM. DEFESA DOS DIREITOS DAS PESSOAS COM DEFICIENC": "Comissão de Defesa dos Direitos das Pessoas com Deficiência",
    "COM. MEIO AMBIENTE": "Comissão de Meio Ambiente", "COM. MEIO AMB DESENV SUSTENTAVEL": "Comissão de Meio Ambiente e Desenvolvimento Sustentável",
    "COM. VIACAO E TRANSPORTES": "Comissão de Viação e Transportes", "COM. MINAS E ENERGIA": "Comissão de Minas e Energia",
    "COM. TRABALHO, ADM. E SERV.PUBLICO": "Comissão de Trabalho, Administração e Serviço Público",
    "COM. SEGURIDADE SOCIAL E FAMILIA": "Comissão de Seguridade Social e Família", "COM. LEGISLACAO PARTICIPATIVA": "Comissão de Legislação Participativa",
    "COM. CIENCIA, TECNOLOGIA, INOVACAO": "Comissão de Ciência, Tecnologia e Inovação", "COM. DEFESA DO CONSUMIDOR": "Comissão de Defesa do Consumidor",
    "COM. DE COMUNICACAO E DIREITO DIGITAL": "Comissão de Comunicação e Direito Digital", "COM. DE DEFESA DA DEMOCRACIA": "Comissão de Defesa da Democracia",
    "COM. FINANCAS E TRIBUTACAO": "Comissão de Finanças e Tributação",
    # Até 2022, por extenso e com a sigla no fim, às vezes cortada.
    "COMISSAO DE DESENVOLVIMENTO URBANO - CDU": "Comissão de Desenvolvimento Urbano", "COMISSAO DE EDUCACAO - CE": "Comissão de Educação",
    "COMISSAO DE EDUCACAO, CULTURA E ESPORTE - CE": "Comissão de Educação, Cultura e Esporte", "COMISSAO DE TURISMO - CTUR": "Comissão de Turismo",
    "COMISSAO DE DESENVOLVIMENTO REGIONAL E TURISMO - C": "Comissão de Desenvolvimento Regional e Turismo", "COMISSAO DO ESPORTE - CESPO": "Comissão do Esporte",
    "COMISSAO DE CULTURA - CCULT": "Comissão de Cultura", "COMISSAO DE ASSUNTOS SOCIAIS - CAS": "Comissão de Assuntos Sociais",
    "COMISSAO DE AGRICULTURA E REFORMA AGRARIA - CRA": "Comissão de Agricultura e Reforma Agrária", "COMISSAO DE MEIO AMBIENTE": "Comissão de Meio Ambiente",
    "COMISSAO DE VIACAO E TRANSPORTES - CVT": "Comissão de Viação e Transportes", "COMISSAO DE SERVICOS DE INFRA-ESTRUTURA - CI": "Comissão de Serviços de Infraestrutura",
}
# Os órgãos que recebem com mais frequência, como se escreve (a CGU publica sem acento).
ORGAOS = {
    "CAIXA ECONOMICA FEDERAL": "Caixa Econômica Federal", "SERVICO FEDERAL DE PROCESSAMENTO DE DADOS (SERPRO)": "Serpro",
    "EMPRESA BRASILEIRA DE CORREIOS E TELEGRAFOS": "Correios", "COMPANHIA DE DESENVOLVIMENTO E ACAO REGIONAL-CAR": "CAR, empresa do governo da Bahia",
    "EMPRESA DE ASSISTENCIA TECNICA E EXTENSAO RURAL DO ESTADO DE MINAS GERAIS - EMATER-MG": "Emater de Minas Gerais",
    "INST INTERAMERICANO DE COOPERACAO PARA A AGRICULTURA": "Instituto Interamericano de Cooperação para a Agricultura",
}

# Como a lista escreve alguns apoiadores → o nome na página do político. A CGU perde letras com acento ("C?LIA") e às vezes usa o nome civil;
# sem isto, a mesma pessoa contaria duas vezes. Conferidos um a um em 31/12/2026, pelo estado de quem recebeu.
APELIDOS = {
    "ALBERTO MOUR?O": "Alberto Mourão", "C?LIA XAKRIAB?": "Célia Xakriabá", "CAPIT?O ALBERTO NETO": "Capitão Alberto Neto", "CAPIT?O SAMUEL": "Capitão Samuel",
    "CLARISSA T?RCIO": "Clarissa Tércio", "D?LIO PINHEIRO": "Délio Pinheiro", "DUARTE GON?ALVES JR": "Duarte Gonçalves Jr", "H?LIO LEITE": "Hélio Leite",
    "HENRIQUE J?NIOR": "Henrique Júnior", "L?ZARO BOTELHO": "Lázaro Botelho", "LEBR?O": "Lebrão", "TAL?RIA PETRONE": "Talíria Petrone",
    "WASHINGTON QUAQU?": "Washington Quaquá",
    "AIRES DO ESPÍRITO SANTO RIBEIRO NETO": "Ribeiro Neto", "DEP. JOSIVALDO JP": "Josivaldo JP", "DR. ALLAN GARCÊS": "Allan Garcês",
    "DR. FLAVIO CAMPOS FERREIRA": "Dr Flávio", "EUDOCIA MARIA HOLANDA DE ARAÚJO CALDAS": "Dra. Eudócia", "FAUSTO SANTOS JR.": "Fausto Jr.",
    "INÁCIO FRANCISCO DE ASSIS NUNES ARRUDA": "Inácio Arruda", "ISMAEL ALEXANDRINO": "Dr. Ismael Alexandrino", "JORGE SILVA DE ARAÚJO": "Jorge Araújo",
    "JOSE RENAN VASCONCELOS CALHEIROS FILHO": "Renan Filho", "JOSÉ RENAN VASCONCELOS CALHEIROS FILHO": "Renan Filho", "LEO GADELHA": "Leonardo Gadelha",
    "MARGARETH GETTERT BUSETTI": "Margareth Buzetti", "NITINHO VITALE": "Nitinho", "PEDRO PINHEIRO CHAVES": "Pedro Chaves",
    "PEDRO PINHEIRO CHAVES SENADOR": "Pedro Chaves", "REINHOLD STEPHANES JÚNIOR": "Reinhold Stephanes", "RENZO DO AMARAL BRAZ": "Renzo Braz",
    "ROBERTA LEONTINA XISTO ACIOLY": "Roberta Acioly", "SERGIO BERGONSI TURRA": "Sérgio Turra", "VALDIR TRINDADE DOS SANTOS": "Valdir Trindade",
    "WEVERTON ROCHA MARQUES": "Weverton", "ZENAIDE MAIA CALADO PEREIRA DOS SANTOS": "Zenaide Maia",
}

# O que a ação do orçamento paga, em palavras comuns, pelo código (o nome oficial está no fim de cada linha, quando não é óbvio).
ACOES = {
    "2E90": "Dia a dia de hospitais e ambulatórios",         # incremento ao custeio da assistência hospitalar e ambulatorial
    "2E89": "Dia a dia dos postos de saúde",                 # incremento ao custeio da atenção primária
    "8535": "Obras e equipamentos de hospitais e clínicas",  # estruturação da atenção especializada
    "8581": "Obras e equipamentos de postos de saúde",       # estruturação da atenção primária
    "20RX": "Hospitais das universidades federais", "20YP": "Saúde indígena", "21BF": "Pesquisa em saúde", "20YD": "Formação de profissionais de saúde",
    "00SX": "Projetos de desenvolvimento local",             # desenvolvimento sustentável local integrado
    "00T1": "Abertura e melhoria de ruas",                   # implantação e qualificação viária
    "00SY": "Melhoria de áreas da cidade",                   # reabilitação, acessibilidade e modernização em áreas urbanas
    "00TO": "Rede de esgoto", "15XT": "Abastecimento de água", "21CC": "Coleta e destino do lixo", "00TI": "Moradia popular",
    "00T5": "Obras contra enchente e erosão", "1211": "Obras nas cidades do Calha Norte",
    "10V0": "Obras de turismo", "20Y3": "Eventos e divulgação do turismo", "21FN": "Projetos de turismo",
    "20ZV": "Apoio à agropecuária", "20Y6": "Pesquisa agropecuária", "211A": "Assentamentos da reforma agrária",
    "00SL": "Quadras, campos e praças de esporte", "20JP": "Projetos e eventos de esporte",
    "219G": "Assistência social", "219E": "Assistência social", "21G3": "Pessoas em situação de rua e catadores",
    "20ZF": "Projetos e eventos de cultura", "00VF": "Espaços de cultura", "211F": "Espaços de cultura", "14U2": "Espaços de cultura",
    "20RP": "Obras e equipamentos de escolas", "0509": "Apoio às escolas", "15R4": "Institutos federais", "15R3": "Universidades federais",
    "20GK": "Universidades federais", "00LV": "Bolsas de pesquisa",
    "21BM": "Segurança pública", "15F9": "Polícia Federal", "2726": "Combate ao tráfico", "1N47": "Navios da Marinha", "14T5": "Vigilância das fronteiras",
    "3138": "Aviação do Exército", "21GF": "Participação das mulheres na política", "2F07": "Prevenção da violência contra a mulher",
    "21GJ": "Combate à violência contra a mulher", "00SN": "Casas da Mulher Brasileira", "21GG": "Direitos das mulheres", "21AR": "Direitos humanos",
    "20I7": "Política de justiça", "20V8": "Inclusão digital", "210D": "Apoio a pequenas empresas", "210C": "Apoio a pequenas empresas",
    "20UC": "Projetos de transportes", "7N22": "Obra na rodovia BR-235", "7XG6": "Obra na rodovia BR-267", "2000": "Funcionamento de órgão público",
}
# Sem o código da ação (o pagamento não está na lista, ou a CGU não informou), vale a área do orçamento.
AREAS = {"Encargos especiais": "Outras despesas", "Múltiplo": "Várias áreas", "Desporto e lazer": "Esporte e lazer", "Urbanismo": "Ruas, praças e obras",
         "Organização agrária": "Reforma agrária", "Comércio e serviços": "Comércio, serviços e turismo", "Gestão ambiental": "Meio ambiente"}
SEM_ACAO = "Área não informada"
EMPRESA = "*"                                              # no lugar do nome da entidade, no item da cidade
DE_EMPRESA = " (pago a uma empresa com sede lá)"           # depois do uso, na linha do político


@dataclass
class Repasse:
    """O que uma emenda pagou a um CNPJ: os apoios (grupo de nomes, ação) → pago, e o pago por ano."""
    apoios: dict[tuple[tuple[str, ...], str], float] = field(default_factory=lambda: defaultdict(float))
    anos: dict[int, float] = field(default_factory=lambda: defaultdict(float))
    pago: float = 0.0        # a soma da lista
    incerto: bool = False    # passou pelo Banco do Brasil em mais de um ano


@dataclass(frozen=True)
class Parte:
    """Uma parte do que foi pago num ano, com quem apoiou. `nomes` vazio: o governo não publicou."""
    nomes: tuple[str, ...]
    acao: str
    valor: float
    junto: bool = False      # reúne apoios que não dá para separar


# ---------------------------------------------------------------- ler

def baixar(ate: int) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    for ano in range(PRIMEIRA_LISTA, ate + 1):
        req = urllib.request.Request(URL.format(ano=ano), headers={"User-Agent": c.USER_AGENT})
        with urllib.request.urlopen(req, timeout=120, context=c.CONTEXTO_TLS) as r:
            (PASTA / f"{ano}.zip").write_bytes(r.read())


def linhas_da_lista():
    """As linhas de todos os anos e a data mais nova dos arquivos (AAAA-MM-DD)."""
    linhas, carga = [], ""
    for arq in sorted(PASTA.glob("20*.zip")):
        if int(arq.stem) < PRIMEIRA_LISTA:
            continue
        with zipfile.ZipFile(arq) as z:
            for info in z.infolist():
                carga = max(carga, "{:04}-{:02}-{:02}".format(*info.date_time[:3]))
                with z.open(info) as f:
                    linhas += csv.DictReader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")
    if not linhas:
        raise SystemExit(f"falta a lista de apoiadores em {PASTA}")
    return linhas, carga


def e_pessoa(nome: str) -> bool:
    """A Comissão de Saúde aparece como apoiadora de alguns empenhos dela mesma: não é o nome de ninguém."""
    return bool(nome) and not nome.upper().startswith(("COM. ", "COMISS", "BANCADA", "RELATOR", "SEM INFORMA"))


def nome_da_pessoa(nome: str) -> str:
    return APELIDOS.get(nome.upper()) or nome_proprio(nome, pessoa=True)


def numero_emenda(s: str) -> str | None:
    """O número de 12 dígitos; "Sem informação" juntaria emendas que não têm nada a ver uma com a outra."""
    s = (s or "").strip()
    return s if len(s) == 12 and s.isdigit() else None


def empenhos(linhas) -> dict[tuple[str, str], Repasse]:
    """(emenda, CNPJ) → os apoios pagos. Um empenho conta uma vez; sem apoio válido, fica com o grupo vazio."""
    por_empenho: dict[str, dict] = {}
    for r in linhas:
        emenda = numero_emenda(r["Código da Emenda"])
        if r["Tipo de Emenda"].strip() != "RP8" or not emenda:
            continue
        x = por_empenho.setdefault(r["Empenho"], {"chave": (emenda, r["Código favorecido"].strip()), "acao": r["Código Ação"].strip(),
                                                  "pago": 0.0, "nomes": set()})
        x["pago"] = max(x["pago"], e.numero(r["Valor Pago"]))
        nome = " ".join(r["Apoiador"].split())
        if not r["Data Retirada do Apoio"].strip() and e_pessoa(nome):
            x["nomes"].add(nome_da_pessoa(nome))
    repasses: dict[tuple[str, str], Repasse] = defaultdict(Repasse)
    for x in por_empenho.values():
        if x["pago"] > 0:
            rep = repasses[x["chave"]]
            rep.apoios[(tuple(sorted(x["nomes"], key=slug)), x["acao"])] += x["pago"]
            rep.pago += x["pago"]
    return dict(repasses)


# ---------------------------------------------------------------- o ano

def por_o_ano(repasses: dict[tuple[str, str], Repasse], pagos: dict[tuple[str, str], dict[int, float]]) -> None:
    """Põe em cada repasse o pago por ano: o que está no nome de quem recebeu e, no que falta, o que passou pelo banco."""
    banco = {emenda: {a: v for a, v in anos.items() if v > FOLGA and a <= ULTIMO_ANO_BANCO} for (emenda, cnpj), anos in pagos.items() if cnpj == BANCO_DO_BRASIL}
    for (emenda, cnpj), rep in repasses.items():
        for ano, v in pagos.get((emenda, cnpj), {}).items():
            rep.anos[ano] += v
        falta = rep.pago - sum(rep.anos.values())
        if cnpj != BANCO_DO_BRASIL and falta > FOLGA and banco.get(emenda):
            if len(banco[emenda]) == 1:
                [ano] = banco[emenda]
                rep.anos[ano] += falta
            else:
                rep.incerto = True


def partes_do_ano(rep: Repasse, ano: int) -> list[Parte]:
    """O pago no ano, separado por quem apoiou."""
    v = rep.anos.get(ano, 0.0)
    if v <= 0:
        return []
    anos = [a for a, x in rep.anos.items() if x > 0]
    total = sum(rep.anos.values())
    grupos = {nomes for nomes, _ in rep.apoios}
    sobra = total - rep.pago          # pago sem empenho na lista: sem nome
    if len(anos) == 1 and not rep.incerto and abs(sobra) <= FOLGA:
        return [Parte(n, a, x) for (n, a), x in rep.apoios.items()]
    if len(anos) == 1 and not rep.incerto and sobra > FOLGA:
        return [Parte(n, a, x) for (n, a), x in rep.apoios.items()] + [Parte((), "", sobra)]
    acao = max(rep.apoios.items(), key=lambda x: x[1])[0][1]
    if len(grupos) == 1 and sobra <= FOLGA:
        return [Parte(next(iter(grupos)), acao, v)]
    # Vários grupos e vários anos: os nomes são estes, mas a lista não diz de quem é a parte paga neste ano.
    todos = tuple(sorted({n for g in grupos for n in g}, key=slug))
    return [Parte(todos, acao, v, junto=True)]


# ---------------------------------------------------------------- montar

def ler_pagamentos():
    """Do arquivo dos pagamentos: os de comissão por (emenda, CNPJ) e ano, quem recebeu, e a bancada por cidade."""
    ibge_de, oficiais = casador(), nomes_ibge()
    pagos: dict[tuple[str, str], dict[int, float]] = defaultdict(lambda: defaultdict(float))
    quem: dict[tuple[str, str], dict] = {}
    bancada: dict[tuple[str, int], list] = defaultdict(lambda: [0.0, set()])
    sem_numero = defaultdict(float)
    ultimo = ""
    with zipfile.ZipFile(ZIP) as z:
        area = {r["Código da Emenda"]: r["Nome Função"] for r in e.linhas(z, "EmendasParlamentares.csv")}
        for i, r in enumerate(e.linhas(z, "EmendasParlamentares_PorFavorecido.csv")):
            am, tipo = r["Ano/Mês"].strip(), r["Tipo de Emenda"]
            if not am[:4].isdigit() or not ("Comiss" in tipo or "Bancada" in tipo):
                continue
            ano, v = int(am[:4]), e.numero(r["Valor Recebido"])
            ultimo = max(ultimo, am)
            if ano < PRIMEIRO_ANO_POLITICO - 1:
                continue
            uf, mun = r["UF Favorecido"].strip(), r["Município Favorecido"].strip()
            ibge = (ibge_de(mun, uf) or "") if mun and uf else ""
            daqui = e.grupo(r["Natureza Jurídica"]) != 3      # como o total da cidade (emendas.py)
            if "Bancada" in tipo:
                if ibge and daqui and ano >= PRIMEIRO_ANO_CIDADE:
                    b = bancada[(ibge, ano)]
                    b[0] += v
                    b[1].add(r["Código da Emenda"])
                continue
            emenda = numero_emenda(r["Código da Emenda"])
            # Sem o número da emenda, cada linha é um repasse à parte, sem nome.
            chave = (emenda, r["Código do Favorecido"].strip()) if emenda else (f"s/n {i}", "")
            if not emenda:
                sem_numero[ano] += v
            pagos[chave][ano] += v
            pf = r["Tipo Favorecido"].strip().lower().startswith("pessoa f")
            quem.setdefault(chave, {
                "nome": "" if pf else nome_sem_cpf(" ".join(r["Favorecido"].split())), "pf": pf, "uf": uf, "ibge": ibge,
                "municipio": nome_da_cidade(ibge, mun, oficiais), "daqui": daqui, "grupo": grupo_do_explorador(r["Natureza Jurídica"]),
                "comissao": COMISSOES.get(" ".join(r["Nome do Autor da Emenda"].split()).upper()) or nome_autor(r["Nome do Autor da Emenda"]),
                "area": area.get(r["Código da Emenda"], "") or ""})
    return pagos, quem, bancada, f"{ultimo[:4]}-{ultimo[4:6]}", dict(sem_numero)


class Indice:
    """Uma lista de textos sem repetir: os arquivos guardam a posição."""
    def __init__(self):
        self.itens: list[str] = []
        self._pos: dict[str, int] = {}

    def __call__(self, s: str) -> int:
        if s not in self._pos:
            self._pos[s] = len(self.itens)
            self.itens.append(s)
        return self._pos[s]


def nome_acao(codigo: str, area: str) -> str:
    return ACOES.get(codigo) or AREAS.get(area, area) or SEM_ACAO


def favorecidos_da_lista(linhas) -> dict[tuple[str, str], dict]:
    """Quem recebeu, pela lista: vale para o que o Portal mostra como pago ao Banco do Brasil (até 2024)."""
    ibge_de, oficiais = casador(), nomes_ibge()
    quem = {}
    for r in linhas:
        emenda = numero_emenda(r["Código da Emenda"])
        chave = (emenda, r["Código favorecido"].strip())
        if not emenda or chave in quem or not r["Tipo Favorecido"].strip().lower().startswith("pessoa jur"):
            continue
        uf, mun, nome = r["UF Favorecido"].strip(), r["Município Favorecido"].strip(), " ".join(r["Favorecido"].split())
        ibge = (ibge_de(mun, uf) or "") if mun and uf else ""
        s = slug(nome)
        estadual = "estad" in s or s.startswith("fundo-de-saude-do-") or uf == "DF" and "fundo" in s
        quem[chave] = {"nome": nome_sem_cpf(nome), "pf": False, "uf": uf, "ibge": ibge, "municipio": nome_da_cidade(ibge, mun, oficiais),
                       "daqui": not estadual, "grupo": "Governo estadual" if estadual else "Prefeitura", "comissao": "", "area": ""}
    return quem


def lugar(q: dict) -> tuple[str, str, str]:
    """[nome, uf, código] do lugar na página do político: a cidade de quem recebeu, o governo do estado ou o órgão federal."""
    if q["grupo"] == "Governo estadual":
        return "", q["uf"], str(e.UF_SIGLA.get(q["uf"], ""))
    if not q["daqui"] and q["grupo"] not in ("Prefeitura", "Entidade sem fins lucrativos", "Empresa"):
        return ORGAOS.get(q["nome"].upper()) or nome_proprio(q["nome"]) if q["nome"] else "Sem lugar informado", "", ""
    return (q["municipio"], q["uf"], q["ibge"]) if q["municipio"] and q["uf"] else ("Sem lugar informado", "", "")


def montar(linhas, carga: str, pagos, quem, bancada, pago_ate: str) -> dict:
    repasses = empenhos(linhas)
    por_o_ano(repasses, pagos)
    nomes, comissoes, acoes = Indice(), Indice(), Indice()
    da_lista = favorecidos_da_lista(linhas)
    faltam = {a for rep in repasses.values() for _, a in rep.apoios} - ACOES.keys() - {"-1", ""}
    if faltam:
        print(f"::warning::ações sem nome simples em emendas_apoio.ACOES (vale a área): {', '.join(sorted(faltam))}")

    # Os nomes, em ordem: o arquivo não muda de uma carga para a outra sem motivo.
    for n in sorted({n for rep in repasses.values() for g, _ in rep.apoios for n in g}, key=slug):
        nomes(n)
    idx = lambda g: sorted(nomes(n) for n in g)
    if quebrados := [n for n in nomes.itens if "?" in n]:
        print(f"::warning::nomes com letra perdida, a pôr em emendas_apoio.APELIDOS: {', '.join(quebrados)}")

    # ---- as cidades: tudo que o arquivo dos pagamentos mostra, com nome ou sem
    cidades: dict[str, dict[int, dict]] = defaultdict(dict)
    for (ibge, ano), (v, codigos) in bancada.items():
        cidades[ibge].setdefault(ano, {"t": 0.0, "i": []})["b"] = [round(v), len(codigos)]
    cobertura: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for chave, anos in pagos.items():
        q, rep = quem[chave], repasses.get(chave)
        for ano, v in anos.items():
            cobertura[ano][0] += v
            if ano < PRIMEIRO_ANO_CIDADE or not q["daqui"] or not q["ibge"] or abs(v) < 0.005:
                continue
            x = cidades[q["ibge"]].setdefault(ano, {"t": 0.0, "i": []})
            x["t"] += v
            partes = partes_do_ano(rep, ano) if rep else []
            entidade = "" if q["pf"] else {"Entidade sem fins lucrativos": q["nome"], "Empresa": EMPRESA}.get(q["grupo"], "")
            outros = sorted((a, round(w)) for a, w in anos.items() if a != ano and w > FOLGA)
            for p in partes or [Parte((), "", v)]:
                marca = [2] if p.junto else [1, *outros[-1]] if outros and p.nomes else []
                x["i"].append([chave[0], comissoes(q["comissao"]), acoes(nome_acao(p.acao, q["area"])), p.valor, idx(p.nomes), entidade, marca])
    for anos in cidades.values():
        for x in anos.values():
            x["i"] = juntar_itens(x["i"])
            x["t"] = round(x["t"])

    # ---- a cobertura, pelo ano do pagamento: quanto tem o nome de alguém
    for rep in repasses.values():
        for ano in rep.anos:
            cobertura[ano][1] += sum(p.valor for p in partes_do_ano(rep, ano) if p.nomes)

    # ---- os políticos: a partir da lista (até 2024, o destino é o dela)
    politicos: dict[int, dict[int, dict]] = defaultdict(dict)
    for chave, rep in repasses.items():
        q = quem.get(chave) or da_lista.get(chave)
        if not q or q["pf"]:
            continue
        onde, empresa = lugar(q), DE_EMPRESA if q["grupo"] == "Empresa" and q["ibge"] else ""
        anos = [a for a, v in rep.anos.items() if v > FOLGA and a >= PRIMEIRO_ANO_POLITICO]
        for ano in anos:
            for p in partes_do_ano(rep, ano):
                ids = idx(p.nomes)
                for n in ids:
                    x = politicos[n].setdefault(ano, {"so": defaultdict(float), "junto": defaultdict(float), "fora": 0})
                    acao = acoes(nome_acao(p.acao, q["area"]) + empresa)
                    if p.junto:
                        x["fora"] += 1
                    elif len(ids) == 1:
                        x["so"][(*onde, acao)] += p.valor
                    else:
                        x["junto"][(*onde, acao, tuple(i for i in ids if i != n))] += p.valor
    ordem = lambda d: [[*k[:4], round(v), *map(list, k[4:])] for k, v in sorted(d.items(), key=lambda x: (-round(x[1]), x[0][:3])) if v > 0]
    return {
        "fonte": FONTE, "carga": carga, "pagoAte": pago_ate,
        "nomes": nomes.itens, "comissoes": comissoes.itens, "acoes": acoes.itens,
        "cobertura": {str(a): [round(t), round(min(n, t))] for a, (t, n) in sorted(cobertura.items()) if a >= PRIMEIRO_ANO_POLITICO},
        "cidades": {k: {str(a): x for a, x in sorted(v.items())} for k, v in sorted(cidades.items())},
        "politicos": {str(n): {str(a): {"so": ordem(x["so"]), "junto": ordem(x["junto"])} | ({"fora": x["fora"]} if x["fora"] else {})
                               for a, x in sorted(v.items())} for n, v in sorted(politicos.items())},
    }


def juntar_itens(itens: list[list]) -> list[list]:
    """Soma o que é igual para quem lê (mesma emenda, ação, apoiadores e entidade), do maior para o menor; sem nome, por comissão e área."""
    soma: dict[tuple, float] = defaultdict(float)
    for emenda, comissao, acao, v, ids, entidade, marca in itens:
        soma[(emenda if ids else "", comissao, acao, tuple(ids), entidade if ids else "", tuple(marca))] += v
    return [[k[0], k[1], k[2], round(v), list(k[3]), k[4], list(k[5])] for k, v in sorted(soma.items(), key=lambda x: (-round(x[1]), x[0])) if round(v)]


def copiar() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REFERENCIA, SAIDA)


def main() -> None:
    p = argparse.ArgumentParser(prog="emendas-apoio", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--montar", action="store_true", help="remonta com os arquivos já baixados")
    p.add_argument("--sem-baixar", action="store_true", help="só copia a referência para o site")
    args = p.parse_args()
    if args.sem_baixar:
        copiar()
        print(f"copiado {REFERENCIA.relative_to(c.RAIZ)}")
        return
    if not ZIP.exists():
        raise SystemExit(f"falta {ZIP.relative_to(c.RAIZ)}: rode antes `uv run emendas`")
    pagos, quem, bancada, pago_ate, sem_numero = ler_pagamentos()
    if not args.montar:
        baixar(int(pago_ate[:4]))
    linhas, carga = linhas_da_lista()
    doc = montar(linhas, carga, pagos, quem, bancada, pago_ate)
    conferir_json(doc, REFERENCIA.name)
    REFERENCIA.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    copiar()
    print(f"saída: {REFERENCIA.relative_to(c.RAIZ)} ({REFERENCIA.stat().st_size / 1e6:.1f} MB), lista de {carga}, pagamentos até {pago_ate}")
    print(f"{len(doc['nomes'])} apoiadores, {len(doc['cidades'])} cidades, {len(doc['politicos'])} políticos")
    for a, (t, n) in doc["cobertura"].items():
        print(f"  {a}: R$ {t / 1e6:,.0f} mi em emendas de comissão, {100 * n / t:.1f}% com nome (sem número da emenda: R$ {sem_numero.get(int(a), 0) / 1e6:.0f} mi)")


if __name__ == "__main__":
    main()
