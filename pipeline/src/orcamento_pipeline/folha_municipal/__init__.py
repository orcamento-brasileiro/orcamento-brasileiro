"""Quanto ganham prefeitos, vices e vereadores, lido no portal de transparência de cada prefeitura e Câmara.

Os Tribunais de Contas recebem a folha de todos os municípios, mas poucos a publicam (docs/levantamento-mandatos-locais.md).
Por isso vamos aos portais. Cada empresa de portal (Betha, Fiorilli, Núcleo Gov...) é igual em todas as cidades que a
contratam, então há um robô por empresa, não por cidade (pasta robos/, um arquivo por empresa; o guia para fazer
um robô novo está em docs/folha-municipal.md).

    uv run folha-municipal mapa [--visitar]             # PNTP → qual empresa faz o portal de cada órgão
    uv run folha-municipal coletar --robo betha --uf AC [--meses 12] [--municipio "Rio Branco"]
    uv run folha-municipal estado                       # quantos órgãos em cada situação
    uv run folha-municipal pendentes                    # os que faltam e por quê
    uv run folha-municipal marcas                       # a marca de cada órgão sem folha (fora do ar, não achamos...)
    uv run folha-municipal notas --politicos <csv>      # notas por componente de cada órgão com folha
    uv run folha-municipal revisitar-fora-do-ar         # abre de novo os sites que não responderam
    uv run folha-municipal quadro --robo betha          # servidores por vínculo, soma da folha (só contagens)
    uv run folha-municipal publicar                     # junta tudo e envia ao bucket público

O mapa vem do Programa Nacional de Transparência Pública (PNTP/Atricon): para cada prefeitura e Câmara, o avaliador
guarda o link que abriu no critério 6.2, "Divulga a remuneração nominal de cada servidor/autoridade/Membro?".

Dados pessoais: só ficam os eleitos (prefeito, vice e vereadores), com nome, cargo e valores, que são públicos
(Lei 12.527/2011, art. 8º; STF, ARE 652.777). Nos robôs da coleta, os outros servidores são lidos só na busca por
cargo e não são gravados. O `quadro` (quadro.py) lê a folha inteira de um mês: grava as contagens no git e a folha
com nome, cargo e valores de todos os servidores em data/folha-municipal/servidores-mensal, fora do git, que pode ir ao
bucket público (decisão de 20/12/2026). O CPF não é pedido nem guardado.

Saídas (cada robô só grava os seus arquivos, para várias pessoas ou sessões fazerem robôs ao mesmo tempo):
- pipeline/referencia/folha-municipal/orgaos.csv: um órgão por linha, com a empresa e o link.
- pipeline/referencia/folha-municipal/estado/<robô>.csv: a situação de cada órgão que o robô tentou.
- pipeline/referencia/folha-municipal/pendentes.csv: os órgãos sem dado, o motivo e se pedem foco no fim.
- pipeline/referencia/folha-municipal/marcas.csv: a marca de cada órgão sem folha e a barreira de cada portal.
- pipeline/referencia/folha-municipal/quadro/<robô>.csv: por órgão, servidores em cada vínculo, soma da folha,
  quantos ganham mais que o prefeito, admissões por mês e servidores por área (só números).
- pipeline/referencia/folha-municipal/notas.csv: disponibilidade, atualidade, formato e completude por órgão;
  formatos.csv diz o formato e as colunas de cada robô.
- data/folha-municipal/tentativas/<robô>.csv: cada tentativa de coleta, só acrescentada (fora do git).
- data/folha-municipal/politicos/<robô>.csv: um eleito por mês (fora do git; vai ao bucket pelo `publicar`).
- pipeline/referencia/folha-municipal/espelho.json: o endereço da última versão publicada no bucket.
"""
