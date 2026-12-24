// Os testes de Novidade.swift, os mesmos do Android (NovidadeTest.java). Rodam no computador, sem simulador: npm run teste-iphone
import Foundation

typealias Doc = [String: Any]
var erros = 0, feitos = 0
func igual(_ a: String?, _ b: String?, linha: Int = #line) {
    feitos += 1
    let a = a?.replacingOccurrences(of: "\u{00a0}", with: " ")
    if a != b { erros += 1; print("linha \(linha): veio \(a ?? "nada"), esperado \(b ?? "nada")") }
}
func l(_ e: String, _ v: Int, _ para: String) -> Doc { ["e": e, "quem": "Fundo", "v": v, "n": 1, "para": para] }
func mes(_ m: String, _ v: Int, _ n: Int, _ linhas: Doc...) -> Doc { ["mes": m, "v": v, "n": n, "linhas": linhas] }
func doc(_ contas: Int, _ meses: Doc..., ano: Int = 2026) -> Doc {
    ["ibge": "3170206", "nome": "Uberlândia", "ano": ano, "meses": meses, "prefeitura": ["ano": contas, "areas": [["Saúde", "postos", 30] as [Any]]] as Doc]
}
/// Tudo passa por texto, como no aparelho.
func texto(_ d: Doc) throws -> Doc { try JSONSerialization.jsonObject(with: JSONSerialization.data(withJSONObject: d)) as! Doc }
func comparar(_ antes: Doc, _ agora: Doc, contas: Bool = true) throws -> Novidade? {
    try Novidade.comparar(texto(Novidade.resumo(texto(antes))), texto(agora), emendas: true, contas: contas)
}

// Mês novo vira aviso, com destaque
var n = try comparar(doc(2025, mes("2026-11", 500_000, 1)), doc(2025, mes("2026-12", 2_163_084, 8, l("1", 995_000, ""), l("2", 275_780, "Equipamentos de saúde bucal")), mes("2026-11", 500_000, 1)))
igual(n?.titulo, "Chegaram R$ 2,2 milhões em Uberlândia")
igual(n?.texto, "São 8 pagamentos de emendas em dezembro. Um deles, de R$ 276 mil, é para equipamentos de saúde bucal.")
igual(n?.rota, "#/chegou")
// Nada novo, correção para menos e centavos não avisam
igual(try comparar(doc(2025, mes("2026-12", 2_163_084, 8)), doc(2025, mes("2026-12", 2_163_084, 8)))?.titulo, nil)
igual(try comparar(doc(2025, mes("2026-12", 900_000, 3)), doc(2025, mes("2026-12", 800_000, 3)))?.titulo, nil)
igual(try comparar(doc(2025, mes("2026-12", 900_000, 3)), doc(2025, mes("2026-12", 900_400, 3)))?.titulo, nil)
// Só conta a diferença do mês
n = try comparar(doc(2025, mes("2026-12", 900_000, 3, l("1", 900_000, "Postos de saúde"))), doc(2025, mes("2026-12", 950_000, 4, l("1", 900_000, "Postos de saúde"), l("2", 50_000, "Reforma da praça"))))
igual(n?.titulo, "Chegaram R$ 50 mil em Uberlândia")
igual(n?.texto, "É um pagamento de emenda em dezembro, para reforma da praça.")
// Mês antigo que volta para a lista não é novidade
igual(try comparar(doc(2025, mes("2026-12", 900_000, 3), mes("2026-10", 5_000, 1)), doc(2025, mes("2026-12", 900_000, 3), mes("2026-10", 5_000, 1), mes("2026-02", 700_000, 2)))?.titulo, nil)
// A virada do ano diz o ano
igual(try comparar(doc(2025, mes("2026-12", 900_000, 3)), doc(2025, mes("2027-01", 10_000, 2), mes("2026-12", 900_000, 3), ano: 2027))?.texto, "São 2 pagamentos de emendas em janeiro.")
igual(Novidade.nomeMes("2026-12", 2027), "dezembro de 2026")
// Contas novas avisam só quando não há dinheiro novo
let antes = doc(2025, mes("2026-12", 900_000, 3))
n = try comparar(antes, doc(2026, mes("2026-12", 900_000, 3)))
igual(n?.titulo, "Saíram as contas de 2026 de Uberlândia")
igual(n?.texto, "De cada R$ 100 que a prefeitura gastou, R$ 30 foram para saúde.")
igual(n?.rota, "#/prefeitura")
igual(try comparar(antes, doc(2026, mes("2026-12", 900_000, 3)), contas: false)?.titulo, nil)
igual(try comparar(antes, doc(2026, mes("2026-12", 990_000, 4)))?.rota, "#/chegou")
// Cidade sem contas nem emendas
var vazia = doc(2025)
vazia["prefeitura"] = NSNull()
igual(try comparar(vazia, vazia)?.titulo, nil)
igual(try comparar(vazia, doc(2025, mes("2026-12", 7_000, 1)))?.titulo, "Chegaram R$ 7 mil em Uberlândia")
// Valores curtos iguais aos da tela
for (v, t) in [(1_000_000, "R$ 1 milhão"), (1_949_999, "R$ 1,9 milhão"), (999_600, "R$ 1 milhão"), (120_400_000, "R$ 120 milhões"), (2_500_000_000, "R$ 2,5 bilhões"), (534, "R$ 534")] { igual(Novidade.curto(v), t) }

print("\(feitos - erros) de \(feitos) certos")
exit(erros == 0 ? 0 : 1)
