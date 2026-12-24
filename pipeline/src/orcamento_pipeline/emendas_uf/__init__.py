"""Os leitores das emendas estaduais que não cabem em emendas_estaduais.py: um arquivo por estado.

Cada módulo tem:
    META  = {"nome", "fonte", "url", "pago", "pix"}   # como em emendas_estaduais.ESTADOS
    NOTA  = "o que vale dizer do estado" ou None       # como em emendas_estaduais.NOTAS
    APELIDOS = {chave_nome(autor): nome de urna no TSE} # só os que a regra de nomes não liga sozinha, conferidos à mão
    def ler(forcar: bool, ibge_de) -> list[Linha]
"""

UFS = ("AM", "AP", "BA", "CE", "GO", "MT", "PB", "PI", "PR", "RN", "RO", "RR", "RS", "TO")
