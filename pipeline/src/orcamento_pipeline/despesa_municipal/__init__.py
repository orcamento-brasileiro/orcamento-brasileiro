"""Despesa das prefeituras lida no portal de transparência de cada uma: a quem pagou e com que dinheiro.

Para onde nenhum tribunal de contas tem robô (ver docs/levantamento-fonte-recurso-portais.md). A prefeitura marca a
fonte do recurso em cada empenho, e é por ela que se vê o dinheiro de emenda parlamentar depois que ele cai na conta
da prefeitura (a emenda Pix e o fundo a fundo, em que o painel do TCU perde o rastro).

Como na folha municipal, um robô por empresa de portal (robos/<empresa>.py), e o mapa de qual cidade usa qual
sistema é o mesmo: pipeline/referencia/folha-municipal/orgaos.csv.

    uv run despesa-municipal coletar nucleogov --uf GO --ano 2025 --limite 10
    uv run despesa-municipal resumo nucleogov

Protótipo (16/12/2026): grava só na pasta local data/despesa-municipal/ (fora do git e do bucket). A carga em massa
e a publicação esperam a ordem do dono. Credor pessoa física nunca sai com nome nem CPF.
"""
