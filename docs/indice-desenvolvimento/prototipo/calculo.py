"""Protótipo do índice: vida longa, segurança, saúde, educação, renda e moradia e infraestrutura, com suavização, metas
fixas e faixa de incerteza.

    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/dados.py     # antes, uma vez
    pipeline/.venv/bin/python docs/indice-desenvolvimento/prototipo/calculo.py

Para cada cidade e cada janela de três anos (2015–2017 até 2022–2024), pela residência:
- esperança de vida ao nascer: tábua de vida abreviada (18 faixas, a última aberta em 80 anos ou mais);
- mortalidade prematura por doenças crônicas (30 a 69 anos), padronizada pela estrutura de idade do Brasil
  no Censo 2022, por 100 mil, com os óbitos de causa mal definida redistribuídos na proporção das conhecidas;
- homicídios e mortes no trânsito, por 100 mil (segurança), com as mortes de intenção indeterminada repartidas
  entre homicídio, trânsito, suicídio e acidentes (redistribuir_indeterminadas());
- suicídios, por 100 mil (sexta nota da saúde; X60–X84 e Y87.0, como registrados, sem a correção de sub-registro,
  como os homicídios);
- saúde, educação, renda e trabalho e moradia e infraestrutura: ver dimensoes.py (dados de fonte_saude.py,
  fonte_educacao.py, fonte_cadunico.py, fonte_rais.py, fonte_vacinas.py e fonte_infraestrutura.py).

Suavização (bayesiano empírico de Marshall, 1991): cada taxa (por faixa de idade, para a tábua) é puxada para a
taxa da região geográfica imediata, tanto mais quanto menor a população exposta. Óbitos sem idade são
redistribuídos na proporção dos com idade da mesma cidade, ano e grupo.

Notas de 0 a 1 entre piso e meta fixos (PISO_META e dimensoes.PISO_META), dimensão = média simples das notas,
índice do protótipo = média geométrica das dimensões que a cidade tem (piso 0,01). Faixa de incerteza: SORTEIOS sorteios das taxas na
distribuição a posteriori da suavização (Gama), refazendo a tábua de vida e o índice a cada vez; publica-se o
intervalo de 90%.

Sub-registro de óbitos (ver calibrar() e cobertura.py): cada região imediata é corrigida pela sua cobertura
relativa ao estado, estimada com os Censos 2010 e 2022, e cada estado pela esperança de vida do IBGE. Nas
cidades com registro ruim ou com mortes trocadas entre vizinhas (registro_ruim()), a esperança de vida e as
doenças crônicas vêm da região imediata, com o motivo na coluna "aviso".

Saídas em saida/: resultado.csv (a última janela, com faixas), serie.csv (todas as janelas, sem faixas) e
indicadores_serie.csv (todos os indicadores de todas as janelas, na unidade do piso e da meta).
"""
import csv
import json
from collections import defaultdict
import os
from pathlib import Path

import numpy as np

import dimensoes as dim

AQUI = Path(__file__).parent
SAIDA = AQUI / "saida"
RAIZ = Path(__file__).resolve().parents[3]   # a raiz do repositório
# O cache dos dados brutos; numa worktree, que não tem o data/raw, aponte ORCAMENTO_DADOS para o do checkout principal.
RAIZ_DADOS = Path(os.environ.get("ORCAMENTO_DADOS") or RAIZ / "data" / "raw")
PROJECAO = RAIZ_DADOS / "ibge" / "projecao-2024" / "projecoes_2024_tab4_indicadores.xlsx"  # ftp.ibge.gov.br/Projecao_da_Populacao/Projecao_da_Populacao_2024/
ANOS = list(range(2015, 2025))
GRUPOS = ["todos", "dcnt", "homicidio", "transito", "maldefinida", "fora", "suicidio", "indeterminada",
          "acidente"]
K = 18
LARG = np.array([1, 4] + [5] * 15 + [0.0])         # largura das faixas; a última é aberta
DCNT = slice(7, 15)                                # faixas 30–34 a 65–69
SORTEIOS = 300
CALIBRAR = True   # ajusta o nível de cada estado à esperança de vida do IBGE (ver calibrar())
REGISTRO_RUIM = {            # cidade com registro ruim: vida longa vem da região imediata (ver registro_ruim())
    "cobertura_regiao": 0.80,    # cobertura estimada da região abaixo disto
    "mortalidade_relativa": 0.80,  # mortalidade padronizada abaixo disto da do estado, mesmo no limite de 95%...
    "cobertura_regiao_mortalidade": 0.90,  # ...e a região com cobertura estimada abaixo disto
    # mortes trocadas entre vizinhas (ver registro_ruim()), mortalidade padronizada contra a da região imediata:
    "troca_fora": 0.50,          # cidade sem hospital: parte das mortes dos moradores que ocorre em outra cidade...
    "troca_baixa": 0.90,         # ...e mortalidade abaixo disto da da região, mesmo no limite superior de 95%
    "troca_recebe": 0.25,        # cidade-polo: parte das mortes nos hospitais dela que é de moradores de fora...
    "troca_alta": 1.20,          # ...e mortalidade acima disto da da região, mesmo no limite inferior de 95%...
    "troca_hospital": 100,       # ...com pelo menos tantas mortes em hospital na janela
}
INDETERMINADAS = True  # reparte as mortes de intenção indeterminada (Y10–Y34) entre as violentas (ver redistribuir_indeterminadas())
COBERTURA = True  # dentro do estado, corrige cada região pela cobertura do registro estimada com os Censos (cobertura.py)
PISO_META = {   # valor que dá nota 0 -> valor que dá nota 1, pela regra de calibra.py: o pior e o melhor que 1%
                # das cidades ou 1% dos brasileiros vivem em 2015–2024, ou a meta que a lei fixa para cada cidade
    "e0": (70.0, 80.0),                  # anos
    "dcnt": (480.0, 240.0),              # por 100 mil, de 30 a 69 anos, padronizada
    "homicidio": (86.0, 4.7),            # por 100 mil
    "transito": (47.0, 7.1),             # por 100 mil
    "suicidio": (25.0, 2.6),             # por 100 mil
}
rng = np.random.default_rng(2026)


def carregar():
    mun = list(csv.DictReader((SAIDA / "municipios.csv").open()))
    pop_ids = {l["ibge"] for l in csv.DictReader((SAIDA / "populacao_idade.csv").open())}
    mun = [m for m in mun if m["ibge"] in pop_ids]
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    n, a = len(mun), len(ANOS)
    pop = np.zeros((n, a, K))
    for l in csv.DictReader((SAIDA / "populacao_idade.csv").open()):
        pop[idx[l["ibge"]], int(l["ano"]) - ANOS[0], int(l["faixa"])] = float(l["pessoas"])
    ob = np.zeros((len(GRUPOS), n, a, K))
    ign = np.zeros((len(GRUPOS), n, a))
    for l in csv.DictReader((SAIDA / "obitos.csv").open()):
        i = idx.get(l["ibge"])
        if i is None:
            continue
        if not ANOS[0] <= int(l["ano"]) <= ANOS[-1]:
            continue
        g, t, f = GRUPOS.index(l["grupo"]), int(l["ano"]) - ANOS[0], int(l["faixa"])
        if f < 0:
            ign[g, i, t] += int(l["obitos"])
        else:
            ob[g, i, t, f] += int(l["obitos"])
    # idade ignorada: na proporção das idades conhecidas da mesma cidade, ano e grupo (ou do Brasil, se não houver)
    tot = ob.sum(axis=3, keepdims=True)
    brasil = ob.sum(axis=(1, 2), keepdims=True)
    brasil = brasil / np.maximum(brasil.sum(axis=3, keepdims=True), 1)
    prop = np.where(tot > 0, ob / np.maximum(tot, 1), np.broadcast_to(brasil, ob.shape))
    ob += prop * ign[..., None]
    regs = sorted({m["imediata"] for m in mun})
    reg = np.array([regs.index(m["imediata"]) for m in mun])
    return mun, pop, ob, reg


def carregar_hospital(mun: list[dict]) -> np.ndarray:
    """Óbitos em hospital pela cidade onde ocorreram, por ano (n, anos, 2: todos, de moradores de outras cidades)."""
    idx = {m["ibge"]: i for i, m in enumerate(mun)}
    h = np.zeros((len(mun), len(ANOS), 2))
    for l in csv.DictReader((SAIDA / "obitos_hospital.csv").open()):
        i = idx.get(l["ibge"])
        if i is not None and ANOS[0] <= int(l["ano"]) <= ANOS[-1]:
            h[i, int(l["ano"]) - ANOS[0]] = int(l["obitos_hospital"]), int(l["de_outras_cidades"])
    return h


def posterior(d: np.ndarray, p: np.ndarray, reg: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Bayesiano empírico local (Marshall, 1991), coluna a coluna. d e p: (n,) ou (n, k).

    Em cada região, a média m e a variância real s² das taxas (descontado o ruído de Poisson) dão uma priori
    Gama(m²/s², m/s²); com d óbitos em p pessoas-ano, a posteriori é Gama(a, b) com a = m²/s² + d e b = m/s² + p.
    A taxa suavizada é a/b, igual à fórmula de Marshall, m + c (d/p − m) com c = s² / (s² + m/p). Sem variância
    real (s² = 0), a taxa fica na média da região."""
    d2, p2 = np.atleast_2d(d.T).T.astype(float), np.atleast_2d(p.T).T.astype(float)
    nr = reg.max() + 1
    a, b = np.zeros_like(d2), np.zeros_like(d2)
    cnt = np.bincount(reg, minlength=nr)
    for j in range(d2.shape[1]):
        dj, pj = d2[:, j], p2[:, j]
        sd, sp = np.bincount(reg, dj, nr), np.bincount(reg, pj, nr)
        m = np.divide(sd, sp, out=np.zeros(nr), where=sp > 0)
        r = np.divide(dj, pj, out=m[reg].copy(), where=pj > 0)
        pbar = np.divide(sp, cnt, out=np.ones(nr), where=cnt > 0)
        s2 = np.bincount(reg, pj * (r - m[reg]) ** 2, nr) / np.maximum(sp, 1e-9) - m / pbar
        s2 = np.maximum(s2, 1e-9 * m + 1e-300)
        a[:, j] = (m ** 2 / s2)[reg] + dj
        b[:, j] = (m / s2)[reg] + pj
    if d.ndim == 1:
        return a[:, 0], b[:, 0]
    return a, b


def suavizar(d: np.ndarray, p: np.ndarray, reg: np.ndarray) -> np.ndarray:
    """A taxa suavizada (média da posteriori)."""
    a, b = posterior(d, p, reg)
    return np.divide(a, b, out=np.zeros_like(a), where=b > 0)


def esperanca_vida(m: np.ndarray) -> np.ndarray:
    """Tábua abreviada a partir das taxas por faixa m (n, 18). a0 de Coale-Demeny; a(1-4) = 1,5; demais n/2."""
    n = LARG
    a = np.tile(n / 2, (m.shape[0], 1))
    a[:, 0] = np.where(m[:, 0] < 0.107, 0.07 + 1.7 * m[:, 0], 0.35)
    a[:, 1] = 1.5
    q = n * m / (1 + (n - a) * m)
    q[:, -1] = 1.0
    q = np.clip(q, 0, 1)
    l = np.ones_like(m)
    for k in range(1, K):
        l[:, k] = l[:, k - 1] * (1 - q[:, k - 1])
    d = l * q
    L = n * (l - d) + a * d
    L[:, -1] = np.divide(l[:, -1], m[:, -1], out=np.full(m.shape[0], 5.0) * l[:, -1], where=m[:, -1] > 0)
    return L.sum(axis=1)


def nota(x: np.ndarray, chave: str) -> np.ndarray:
    piso, meta = PISO_META[chave]
    return np.clip((x - piso) / (meta - piso), 0, 1)


def media_geometrica(dims: list[np.ndarray]) -> np.ndarray:
    """Média geométrica das dimensões que a cidade tem (piso 0,01 em cada uma)."""
    d = np.stack(dims)
    return np.exp(dim.nanmedia(np.log(np.maximum(d, 0.01)), axis=0))


def de_taxas(t: dict[str, np.ndarray], padrao: np.ndarray, ruim: np.ndarray | None = None,
             reg: np.ndarray | None = None, educacao: np.ndarray | None = None,
             renda: np.ndarray | None = None, vacinas: np.ndarray | None = None,
             infraestrutura: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Indicadores, notas e índice a partir das taxas: m (n, 18), md (n, 8, de 30 a 69 anos), hom e tra (n,) e,
    se houver, as da saúde: mi (óbitos infantis por nascido), pn (pré-natal inadequado), ad (mães de 10 a 19
    anos), ic (internações sensíveis à atenção primária, por internação). Nas cidades marcadas em ruim, m, md e mi
    vêm da região (m_reg, md_reg e mi_reg, uma linha por região). educacao: a nota da dimensão (n,), pronta.
    vacinas: a cobertura média da janela, em % (n,), quinto indicador da saúde onde houver. infraestrutura: a nota
    da dimensão moradia e infraestrutura (n,), pronta."""
    m, md, mi = t["m"], t["md"], t.get("mi")
    if ruim is not None and ruim.any():
        m, md = m.copy(), md.copy()
        m[ruim] = t["m_reg"][reg[ruim]]
        md[ruim] = t["md_reg"][reg[ruim]]
        if mi is not None:
            mi = mi.copy()
            mi[ruim] = t["mi_reg"][reg[ruim]]
    e0 = esperanca_vida(m)
    dcnt = (md * padrao).sum(axis=1) * 1e5
    hom, tra = t["hom"] * 1e5, t["tra"] * 1e5
    vida = (nota(e0, "e0") + nota(dcnt, "dcnt")) / 2
    seg = (nota(hom, "homicidio") + nota(tra, "transito")) / 2
    r = {"e0": e0, "dcnt": dcnt, "homicidio": hom, "transito": tra, "vida_longa": vida, "seguranca": seg}
    dims = [vida, seg]
    if mi is not None:
        r["mort_infantil"] = mi * 1000
        r["prenatal_inadequado"], r["maes_ate_19"], r["icsap"] = t["pn"], t["ad"], t["ic"]
        notas = [dim.nota(r["mort_infantil"], "mort_infantil"), dim.nota(t["pn"], "prenatal_inadequado"),
                 dim.nota(t["ad"], "maes_ate_19"), dim.nota(t["ic"], "icsap")]
        if vacinas is not None:
            r["vacinas"] = vacinas
            notas.append(dim.nota(vacinas, "vacinas"))
        if "sui" in t:
            r["suicidio"] = t["sui"] * 1e5
            notas.append(nota(r["suicidio"], "suicidio"))
        r["saude"] = dim.media_disponivel(notas)
        dims.append(r["saude"])
    if educacao is not None:
        r["educacao"] = educacao
        dims.append(educacao)
    if renda is not None:
        r["renda"] = renda
        dims.append(renda)
    if infraestrutura is not None:
        r["infraestrutura"] = infraestrutura
        dims.append(infraestrutura)
    r["indice"] = media_geometrica(dims)
    return r


def indicadores(ob: np.ndarray, p: np.ndarray, reg: np.ndarray, padrao: np.ndarray, ruim: np.ndarray | None = None,
                ajuste_regiao: np.ndarray | None = None, saude: dict[str, np.ndarray] | None = None,
                educacao: np.ndarray | None = None, renda: np.ndarray | None = None,
                vacinas: np.ndarray | None = None, infraestrutura: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """ob: (grupos, n, 18) óbitos da janela; p: (n, 18) pessoas-ano. Taxas suavizadas, índice e as posterioris.
    As taxas da região são a soma das cidades (sem suavizar; posteriori Gama(óbitos, pessoas-ano)), com os óbitos
    multiplicados por ajuste_regiao (por região)."""
    post = {"m": posterior(ob[0], p, reg),
            "md": posterior(ob[1][:, DCNT], p[:, DCNT], reg),
            "hom": posterior(ob[2].sum(axis=1), p.sum(axis=1), reg),
            "tra": posterior(ob[3].sum(axis=1), p.sum(axis=1), reg),
            "sui": posterior(ob[GRUPOS.index("suicidio")].sum(axis=1), p.sum(axis=1), reg)}
    nr = reg.max() + 1
    aj = ajuste_regiao if ajuste_regiao is not None else np.ones(nr)
    soma = lambda x: np.stack([np.bincount(reg, x[:, k], nr) for k in range(x.shape[1])], axis=1)
    post["m_reg"] = (soma(ob[0]) * aj[:, None], soma(p))
    post["md_reg"] = (soma(ob[1][:, DCNT]) * aj[:, None], soma(p[:, DCNT]))
    if saude is not None:
        nasc = saude["nascidos"]
        post["mi"] = posterior(ob[0][:, 0], nasc, reg)
        post["mi_reg"] = (np.bincount(reg, ob[0][:, 0], nr) * aj, np.bincount(reg, nasc, nr))
        post["pn"] = posterior(nasc - saude["consultas_7"], nasc, reg)
        post["ad"] = posterior(saude["maes_ate_19"], nasc, reg)
        post["ic"] = posterior(saude["icsap"], saude["internacoes"], reg)
    r = de_taxas({k: np.divide(a, b, out=np.zeros_like(a), where=b > 0) for k, (a, b) in post.items()}, padrao, ruim,
                 reg, educacao, renda, vacinas, infraestrutura)
    r["_post"] = post
    return r


def redistribuir_mal_definidas(o: np.ndarray) -> np.ndarray:
    """Fator, por cidade e faixa, que leva os óbitos por doenças crônicas a incluir sua parte dos óbitos de causa
    mal definida (R00–R99), na proporção das causas conhecidas: todos / (todos − mal definidos)."""
    conhecidos = o[0] - o[4]
    return np.divide(o[0], conhecidos, out=np.ones_like(o[0]), where=conhecidos > 0)


def redistribuir_indeterminadas(o: np.ndarray, uf: np.ndarray) -> np.ndarray:
    """Morte violenta de intenção indeterminada (Y10–Y34) é agressão, suicídio ou acidente que o atestado não
    separou; em São Paulo é quase metade das mortes violentas (a capital teve 2.337 em 2023, contra 282 homicídios
    e 222 suicídios). Como no GBD, cada uma é repartida entre homicídio, trânsito, suicídio e outros acidentes na
    proporção que eles têm no estado, na mesma faixa de idade (a proporção da cidade seria instável nas pequenas).
    o: (grupos, n, 18) óbitos da janela; uf: (n,) inteiro."""
    o = o.copy()
    alvos = [GRUPOS.index(g) for g in ("homicidio", "transito", "suicidio", "acidente")]
    ind = o[GRUPOS.index("indeterminada")]
    conhecidas = np.stack([o[k] for k in alvos])                       # (4, n, 18)
    por_uf = np.stack([np.stack([np.bincount(uf, c[:, f], uf.max() + 1) for f in range(K)], axis=1)
                       for c in conhecidas])                           # (4, ufs, 18)
    brasil = conhecidas.sum(axis=1, keepdims=True)                     # (4, 1, 18)
    tot = por_uf.sum(axis=0, keepdims=True)
    prop = np.where(tot > 0, por_uf / np.maximum(tot, 1e-12), brasil / np.maximum(brasil.sum(axis=0, keepdims=True), 1e-12))
    for j, k in enumerate(alvos):
        o[k] = o[k] + ind * prop[j][uf]
    return o


def smr(d: np.ndarray, p: np.ndarray, taxa_de: np.ndarray, o: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mortalidade padronizada pela idade (óbitos observados / esperados pelas taxas do grupo de cada cidade:
    estado ou região), com os limites inferior e superior de 95% (aproximação de Byar)."""
    esperado = np.zeros(len(d))
    for g in np.unique(taxa_de):
        s = taxa_de == g
        taxa = o[s].sum(axis=0) / np.maximum(p[s].sum(axis=0), 1e-9)
        esperado[s] = (p[s] * taxa).sum(axis=1)
    r = np.divide(d, esperado, out=np.ones(len(d)), where=esperado > 0)
    dd = np.maximum(d, 1)
    inf = np.divide(d * (1 - 1 / (9 * dd) - 1.96 / (3 * np.sqrt(dd))) ** 3, esperado,
                    out=np.zeros(len(d)), where=esperado > 0)
    sup = np.divide((d + 1) * (1 - 1 / (9 * (d + 1)) + 1.96 / (3 * np.sqrt(d + 1))) ** 3, esperado,
                    out=np.full(len(d), np.inf), where=esperado > 0)
    return r, inf, sup


def registro_ruim(o: np.ndarray, p: np.ndarray, mun: list[dict], cob_regiao: np.ndarray,
                  reg: np.ndarray | None = None, hosp: np.ndarray | None = None) -> tuple[np.ndarray, list[str]]:
    """Marca as cidades cujo registro de óbitos não sustenta uma esperança de vida própria, com o motivo.
    o: óbitos registrados da janela (sem correção); cob_regiao: cobertura estimada da região de cada cidade;
    reg: região imediata de cada cidade; hosp: óbitos em hospital na cidade, na janela (n, 2: todos, de moradores
    de outras cidades).
    Duas regras de registro que falta:
    - a região imediata tem cobertura estimada abaixo de REGISTRO_RUIM["cobertura_regiao"] (cobertura.py);
    - a mortalidade padronizada pela idade (pelas taxas do estado) fica abaixo de
      REGISTRO_RUIM["mortalidade_relativa"] da do estado mesmo no limite superior de 95% (aproximação de Byar),
      ou seja, baixa demais para ser acaso, numa região com cobertura estimada abaixo de
      REGISTRO_RUIM["cobertura_regiao_mortalidade"]. Sem essa condição, a regra marcava cidades ricas onde se
      morre menos de verdade (Santana de Parnaíba, Balneário Camboriú).
    A % de causas mal definidas não entra: com ela, o óbito está registrado e só a causa falta (em Nova Iguaçu,
    15%), o que não mexe na esperança de vida; para as doenças crônicas, esses óbitos são redistribuídos
    (ver redistribuir_mal_definidas()).
    E uma de mortes trocadas entre vizinhas, quando há reg e hosp. A declaração de óbito leva o endereço que a
    família ou o hospital informam, e parte dos moradores de cidades sem hospital é anotada como moradora da
    cidade do hospital (endereço de parente para ser atendido lá, ou o endereço do próprio hospital). Na região
    de São Paulo, Jandira (62% das mortes fora, só 8 mortes em hospital na cidade em três anos) saía com 5 anos
    a mais de esperança de vida que Barueri, cujos hospitais recebem um terço das mortes de outras cidades e cuja
    mortalidade ficava 33% acima da da região. Marca, contra a mortalidade da região imediata:
    - a cidade-polo: hospitais com pelo menos troca_hospital mortes na janela, troca_recebe delas de moradores de
      outras cidades, e mortalidade acima de troca_alta da da região mesmo no limite inferior de 95%;
    - a cidade sem hospital: troca_fora das mortes dos moradores em outra cidade e mortalidade abaixo de
      troca_baixa da da região mesmo no limite superior de 95%.
    Uma cidade-polo com mortalidade alta de verdade também cai aqui; a região é o melhor que se pode dizer dela
    enquanto o endereço das mortes não for confiável."""
    lim = REGISTRO_RUIM
    d = o[0].sum(axis=1)
    uf = np.array([m["uf"] for m in mun])
    smr_uf, _, sup = smr(d, p, uf, o[0])
    if reg is not None and hosp is not None:
        smr_rg, inf_rg, sup_rg = smr(d, p, reg, o[0])
        fora = np.divide(o[GRUPOS.index("fora")].sum(axis=1), d, out=np.zeros(len(d)), where=d > 0)
        recebe = np.divide(hosp[:, 1], hosp[:, 0], out=np.zeros(len(d)), where=hosp[:, 0] > 0)
    ruim = np.zeros(len(d), dtype=bool)
    motivos = []
    for i in range(len(d)):
        m = []
        if np.isfinite(cob_regiao[i]) and cob_regiao[i] < lim["cobertura_regiao"]:
            m.append(f"cobertura estimada da região {100 * cob_regiao[i]:.0f}%")
        if sup[i] < lim["mortalidade_relativa"] and np.isfinite(cob_regiao[i]) \
                and cob_regiao[i] < lim["cobertura_regiao_mortalidade"]:
            m.append(f"mortalidade {100 * (1 - smr_uf[i]):.0f}% abaixo da do estado, pela idade")
        if reg is not None and hosp is not None:
            if hosp[i, 0] >= lim["troca_hospital"] and recebe[i] >= lim["troca_recebe"] \
                    and inf_rg[i] >= lim["troca_alta"]:
                m.append(f"mortalidade {100 * (smr_rg[i] - 1):.0f}% acima da da região, pela idade, e "
                         f"{100 * recebe[i]:.0f}% das mortes nos hospitais daqui são de moradores de outras cidades")
            if fora[i] >= lim["troca_fora"] and sup_rg[i] < lim["troca_baixa"]:
                m.append(f"{100 * fora[i]:.0f}% dos moradores morrem em outra cidade e a mortalidade fica "
                         f"{100 * (1 - smr_rg[i]):.0f}% abaixo da da região, pela idade")
        ruim[i] = bool(m)
        motivos.append("; ".join(m))
    return ruim, motivos


def oficial_uf() -> dict[tuple[str, int], float]:
    """(código do estado, ano) -> esperança de vida ao nascer das Projeções da População do IBGE, revisão de 2024
    (tabela 4, indicadores implícitos, e0_T), que já usa o Censo 2022 e mostra a queda da covid em 2020 e 2021. A
    revisão de 2018 (SIDRA 7362), usada até a validação, não tinha a covid e errava os estados em até 5 anos."""
    import openpyxl
    wb = openpyxl.load_workbook(PROJECAO, read_only=True, data_only=True)
    linhas = list(wb.worksheets[0].iter_rows(values_only=True))
    cab = next(l for l in linhas if l and "e0_T" in l)
    ia, ic, ie = cab.index("ANO"), cab.index("CÓD."), cab.index("e0_T")
    return {(str(l[ic]), int(l[ia])): float(l[ie]) for l in linhas[linhas.index(cab) + 1:]
            if l and l[ia] and l[ie] is not None and len(str(l[ic])) == 2}


def calibrar(ob: np.ndarray, pop: np.ndarray, mun: list[dict], fim: int, oficial: dict,
             relativo: np.ndarray | None = None) -> np.ndarray:
    """Sub-registro de óbitos: o SIM não capta todas as mortes, sobretudo no Norte e no Nordeste, e a esperança
    de vida calculada direto dele fica alta demais lá. Aqui o total de óbitos de cada estado é multiplicado por um
    fator único, achado por bisseção, que faz a esperança de vida do estado (somando as cidades) igualar a média
    da projeção do IBGE nos três anos da janela. Corrige o nível entre estados; o sub-registro maior nas cidades
    pequenas e pobres de dentro de cada estado continua lá, a menos que venha o fator relativo de cada cidade
    (cobertura.py), aplicado antes. Os dois fatores valem para todos os óbitos e para os de doenças crônicas;
    homicídios e trânsito ficam como registrados (morte violenta passa pelo IML e falta menos no registro)."""
    o, p = janela(pop, ob, fim)
    o = o.copy()
    if relativo is not None:
        o[0] *= relativo[:, None]
        o[1] *= relativo[:, None]
    uf = np.array([m["ibge"][:2] for m in mun])
    fator = np.ones(len(mun))
    for cod in np.unique(uf):
        sel = uf == cod
        alvo = np.mean([oficial[(cod, a)] for a in range(fim - 2, fim + 1)])
        m = o[0][sel].sum(axis=0) / p[sel].sum(axis=0)
        lo, hi = 0.5, 2.0
        for _ in range(50):
            k = (lo + hi) / 2
            if esperanca_vida((m * k)[None])[0] > alvo:
                lo = k
            else:
                hi = k
        fator[sel] = k
    o[0] *= fator[:, None]
    o[1] *= fator[:, None]
    return o, fator


def posicao(x: np.ndarray) -> np.ndarray:
    """1 = maior valor."""
    ordem = np.argsort(-x, kind="stable")
    pos = np.empty(len(x), dtype=int)
    pos[ordem] = np.arange(1, len(x) + 1)
    return pos


def janela(pop, ob, fim: int):
    t = fim - ANOS[0]
    return ob[:, :, t - 2:t + 1].sum(axis=2), pop[:, t - 2:t + 1].sum(axis=1)


def main(destino: Path | None = None) -> None:
    """destino: pasta das saídas (saida/ se não vier; sensibilidade.py usa outra)."""
    destino = destino or SAIDA
    mun, pop, ob, reg = carregar()
    hosp = carregar_hospital(mun)
    n = len(mun)
    b22 = pop[:, 2022 - ANOS[0], DCNT].sum(axis=0)
    padrao = b22 / b22.sum()
    serie = {}
    oficial = oficial_uf()
    relativo = None
    nr = reg.max() + 1
    ajuste_regiao = np.ones(nr)
    cob_regiao = np.full(n, np.nan)
    if COBERTURA:
        import cobertura
        cm, cn, cd = cobertura.carregar()
        cuf, creg = cobertura.por_area(cm, cn, cd, "uf"), cobertura.por_area(cm, cn, cd, "imediata")
        fr = cobertura.fator_relativo(cm, cuf, creg)
        cheio = cobertura.fator_relativo(cm, cuf, creg, referencia=0)
        relativo = np.array([fr.get(m_["ibge"], 1.0) for m_ in mun])
        ajuste_regiao[reg] = np.array([cheio.get(m_["ibge"], 1.0) for m_ in mun]) / relativo
        cob_regiao = np.array([creg[m_["imediata"]]["cobertura"] if cobertura.confiavel(creg.get(m_["imediata"]))
                               else np.nan for m_ in mun])
    marcas = {}
    ufs = sorted({m_["uf"] for m_ in mun})
    uf_int = np.array([ufs.index(m_["uf"]) for m_ in mun])
    saude_anos, educ_anos, renda_anos = dim.carregar_saude(mun), dim.carregar_educacao(mun), dim.carregar_renda(mun)
    vac_anos = dim.carregar_vacinas(mun)
    creche_mat = dim.carregar_creche(mun)
    infra_anos = dim.carregar_infraestrutura(mun)
    grupo_arranjo, nome_arranjo = dim.arranjos(mun)
    educ_janela, renda_janela, infra_janela = {}, {}, {}
    fatores = {}
    for fim in range(ANOS[0] + 2, ANOS[-1] + 1):
        o, p = janela(pop, ob, fim)
        t = fim - ANOS[0]
        marcas[fim] = registro_ruim(o, p, mun, cob_regiao, reg, hosp[:, t - 2:t + 1].sum(axis=1))
        redist = redistribuir_mal_definidas(o)
        if CALIBRAR:
            o, fatores[fim] = calibrar(ob, pop, mun, fim, oficial, relativo)
        o = o.copy()
        o[1] *= redist
        if INDETERMINADAS:
            o = redistribuir_indeterminadas(o, uf_int)
        educ_janela[fim] = dim.educacao_janela(educ_anos, fim)
        if creche_mat is not None:
            educ_janela[fim]["creche"] = dim.creche_janela(creche_mat, pop, fim)
        renda_dim, renda_janela[fim] = dim.renda_dimensao(renda_anos, pop, fim, grupo_arranjo)
        infra_dim = None
        if infra_anos is not None:
            infra_dim, infra_janela[fim] = dim.infraestrutura_dimensao(infra_anos, fim)
        serie[fim] = indicadores(o, p, reg, padrao, marcas[fim][0], ajuste_regiao, dim.saude_janela(saude_anos, fim),
                                 dim.educacao_dimensao(educ_janela[fim])[0], renda_dim,
                                 None if vac_anos is None else dim.vacinas_janela(vac_anos, fim), infra_dim)
        e0_br = esperanca_vida((o[0].sum(axis=0) / p.sum(axis=0))[None])[0]
        print(f"{fim - 2}–{fim}: esperança de vida do Brasil pelos dados brutos = {e0_br:.1f}; "
              f"mediana das cidades = {np.median(serie[fim]['e0']):.1f}", flush=True)
    fim = ANOS[-1]
    o, p = janela(pop, ob, fim)
    base = serie[fim]
    if CALIBRAR:
        uf_fator = {m_["uf"]: fatores[fim][i] for i, m_ in enumerate(mun)}
        print("fator de correção dos óbitos, 2022–2024:", ", ".join(f"{u} {k:.2f}" for u, k in sorted(uf_fator.items(), key=lambda x: -x[1])))
    sims = defaultdict(list)
    for s in range(SORTEIOS):
        sorteio = {k: rng.gamma(np.maximum(a_, 1e-300), 1 / np.maximum(b_, 1e-300)) for k, (a_, b_) in base["_post"].items()}
        r = de_taxas(sorteio, padrao, marcas[fim][0], reg, base["educacao"], base["renda"], base.get("vacinas"),
                     base.get("infraestrutura"))
        sims["indice"].append(r["indice"])
        sims["e0"].append(r["e0"])
        sims["pos"].append(posicao(r["indice"]))
    faixa = {k: np.percentile(np.array(v), [5, 95], axis=0) for k, v in sims.items()}
    pos = posicao(base["indice"])
    hab = p.sum(axis=1) / 3
    def r_(x, casas):
        return "" if x is None or not np.isfinite(x) else round(float(x), casas)

    ej, rj = educ_janela[fim], renda_janela[fim]
    ij = infra_janela.get(fim, {})
    def pct(k, i):
        return r_(100 * ij[k][i], 1) if k in ij else ""
    with (destino / "resultado.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "nome", "uf", "habitantes", "vida_longa_da", "aviso",
                    "e0", "e0_min", "e0_max", "dcnt_100mil", "homicidio_100mil", "transito_100mil",
                    "mort_infantil_mil", "prenatal_inadequado_pct", "maes_ate_19_pct", "icsap_pct", "vacinas_pct",
                    "suicidio_100mil", "nota_saeb_ai", "nota_saeb_af", "distorcao_fun", "distorcao_med", "abandono_fun", "abandono_med",
                    "creche_pct", "superior_pct", "pobreza_pct", "emprego_formal_pct", "massa_salarial_hab", "arranjo",
                    "agua_pct", "esgoto_pct", "lixo_pct", "pavimento_pct", "calcada_pct", "bueiro_pct",
                    "iluminacao_pct", "arvore_pct", "banda_larga_pct", "sinal_4g_pct", "parto_longe_pct", "parede_pct", "aperto_pct", "trajeto_longo_pct",
                    "cultura_alcance",
                    "vida_longa", "seguranca", "saude", "educacao", "renda", "infraestrutura",
                    "indice", "indice_min", "indice_max",
                    "posicao", "posicao_melhor", "posicao_pior"])
        ruim, motivos = marcas[fim]
        for i, m_ in enumerate(mun):
            w.writerow([m_["ibge"], m_["nome"], m_["uf"], round(hab[i]), "região imediata" if ruim[i] else "cidade",
                        motivos[i], r_(base["e0"][i], 2), r_(faixa["e0"][0][i], 2), r_(faixa["e0"][1][i], 2),
                        r_(base["dcnt"][i], 1), r_(base["homicidio"][i], 1), r_(base["transito"][i], 1),
                        r_(base["mort_infantil"][i], 1), r_(100 * base["prenatal_inadequado"][i], 1),
                        r_(100 * base["maes_ate_19"][i], 1), r_(100 * base["icsap"][i], 1),
                        r_(base["vacinas"][i], 1) if "vacinas" in base else "",
                        r_(base["suicidio"][i], 1) if "suicidio" in base else "",
                        r_(ej["nota_ai"][i], 2), r_(ej["nota_af"][i], 2), r_(ej["tdi_fun"][i], 1),
                        r_(ej["tdi_med"][i], 1), r_(ej["aband_fun"][i], 1), r_(ej["aband_med"][i], 1),
                        r_(100 * ej["creche"][i], 1) if "creche" in ej else "",
                        r_(100 * ej["superior"][i], 1) if "superior" in ej else "", r_(100 * rj["pobreza"][i], 1), r_(100 * rj["emprego_formal"][i], 1),
                        r_(rj["massa_salarial"][i], 0), nome_arranjo[i],
                        *[pct(k, i) for k in ("agua", "esgoto", "lixo", "pavimento", "calcada", "bueiro",
                                              "iluminacao", "arvore", "banda_larga", "sinal_4g", "parto_longe", "parede",
                                              "aperto", "trajeto_longo")],
                        r_(ij["cultura"][i], 1) if "cultura" in ij else "",
                        r_(base["vida_longa"][i], 3), r_(base["seguranca"][i], 3), r_(base["saude"][i], 3),
                        r_(base["educacao"][i], 3), r_(base["renda"][i], 3),
                        r_(base["infraestrutura"][i], 3) if "infraestrutura" in base else "",
                        r_(base["indice"][i], 3),
                        r_(faixa["indice"][0][i], 3), r_(faixa["indice"][1][i], 3),
                        pos[i], int(faixa["pos"][0][i]), int(faixa["pos"][1][i])])
    # todos os indicadores de todas as janelas, na unidade do piso e da meta (para calibrar: ver calibra.py)
    chaves = list(PISO_META) + list(dim.PISO_META)
    with (destino / "indicadores_serie.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "janela", "habitantes", *chaves])
        for fim_, r in serie.items():
            fontes = {**{k: r[k] for k in chaves if k in r}, **educ_janela[fim_], **renda_janela[fim_],
                      **infra_janela.get(fim_, {})}
            hab_ = janela(pop, ob, fim_)[1].sum(axis=1) / 3
            for i, m_ in enumerate(mun):
                w.writerow([m_["ibge"], f"{fim_ - 2}-{fim_}", round(hab_[i]),
                            *[r_(fontes[k][i], 4) if k in fontes else "" for k in chaves]])
    with (destino / "serie.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ibge", "janela", "vida_longa_da", "e0", "dcnt_100mil", "homicidio_100mil", "transito_100mil",
                    "mort_infantil_mil", "vacinas_pct", "banda_larga_pct", "parto_longe_pct", "vida_longa",
                    "seguranca", "saude", "educacao", "renda", "infraestrutura", "indice"])
        for fim_, r in serie.items():
            for i, m_ in enumerate(mun):
                w.writerow([m_["ibge"], f"{fim_ - 2}-{fim_}", "regiao" if marcas[fim_][0][i] else "cidade",
                            r_(r["e0"][i], 2), r_(r["dcnt"][i], 1), r_(r["homicidio"][i], 1), r_(r["transito"][i], 1),
                            r_(r["mort_infantil"][i], 1), r_(r["vacinas"][i], 1) if "vacinas" in r else "",
                            r_(100 * infra_janela[fim_]["banda_larga"][i], 1) if fim_ in infra_janela else "",
                            r_(100 * infra_janela[fim_]["parto_longe"][i], 1) if fim_ in infra_janela else "",
                            r_(r["vida_longa"][i], 3), r_(r["seguranca"][i], 3),
                            r_(r["saude"][i], 3), r_(r["educacao"][i], 3), r_(r["renda"][i], 3),
                            r_(r["infraestrutura"][i], 3) if "infraestrutura" in r else "", r_(r["indice"][i], 3)])
    ruim = marcas[fim][0]
    print(f"registro ruim em 2022–2024: {ruim.sum()} cidades ({100 * ruim.mean():.0f}%), "
          f"{100 * (hab * ruim).sum() / hab.sum():.1f}% da população; por estado: "
          + ", ".join(f"{u} {v}" for u, v in sorted(((u, int(sum(ruim[i] for i, m_ in enumerate(mun) if m_["uf"] == u)))
                                                     for u in sorted({m_["uf"] for m_ in mun})), key=lambda x: -x[1]) if v))
    largura = faixa["pos"][1] - faixa["pos"][0]
    for lim, rot in ((5000, "até 5 mil"), (20000, "5 a 20 mil"), (100000, "20 a 100 mil"), (1e12, "mais de 100 mil")):
        sel = (hab < lim) & (hab >= {5000: 0, 20000: 5000, 100000: 20000, 1e12: 100000}[lim])
        print(f"largura mediana da faixa de posição, cidades de {rot}: {np.median(largura[sel]):.0f} posições "
              f"({sel.sum()} cidades)")


if __name__ == "__main__":
    main()
