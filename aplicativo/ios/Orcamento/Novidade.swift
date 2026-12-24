import Foundation

/// Compara o arquivo da cidade com o que já tinha sido visto e escreve o aviso. É a mesma regra do Android (Novidade.java), com os mesmos
/// testes (../Testes/main.swift, que rodam no computador): mudou lá, muda aqui.
struct Novidade {
    typealias Doc = [String: Any]

    /// Menos que isto é acerto de centavos, não dinheiro que chegou.
    static let minimo = 1000
    private static let nbsp = "\u{00a0}"
    private static let meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

    let titulo: String
    let texto: String
    /// A parte da página da cidade que o toque no aviso abre.
    let rota: String

    struct Estragado: Error {}
    private static func pegar<T>(_ d: Doc, _ k: String) throws -> T {
        guard let v = d[k] as? T else { throw Estragado() }
        return v
    }

    /// O que se guarda do arquivo para a próxima comparação: por mês, o valor, os pagamentos e as linhas; e o ano das contas.
    static func resumo(_ doc: Doc) throws -> Doc {
        var meses: Doc = [:]
        for m in try pegar(doc, "meses") as [Doc] {
            var linhas: Doc = [:]
            for l in try pegar(m, "linhas") as [Doc] { linhas[try chave(l)] = try pegar(l, "v") as Int }
            meses[try pegar(m, "mes")] = ["v": try pegar(m, "v") as Int, "n": try pegar(m, "n") as Int, "linhas": linhas] as Doc
        }
        let contas = try (doc["prefeitura"] as? Doc).map { try pegar($0, "ano") as Int } ?? 0
        return ["ibge": try pegar(doc, "ibge") as String, "meses": meses, "contas": contas]
    }

    /// O aviso a mostrar, ou nil quando não há nada novo.
    static func comparar(_ visto: Doc, _ doc: Doc, emendas: Bool, contas: Bool) throws -> Novidade? {
        if emendas, let n = try dinheiro(visto, doc) { return n }
        return contas ? try contasNovas(visto, doc) : nil
    }

    private static func dinheiro(_ visto: Doc, _ doc: Doc) throws -> Novidade? {
        let antes: Doc = try pegar(visto, "meses")
        let primeiro = antes.keys.min()   // o mês mais antigo já visto: o que vier de antes dele não é novidade
        var valor = 0, pagamentos = 0, quando: [String] = []
        var destaque: (v: Int, para: String)?
        for m in try pegar(doc, "meses") as [Doc] {
            let mes: String = try pegar(m, "mes")
            if let primeiro, mes < primeiro { continue }
            let a = antes[mes] as? Doc
            let mais = try pegar(m, "v") - (a?["v"] as? Int ?? 0)
            if mais <= 0 { continue }
            valor += mais
            pagamentos += max(0, try pegar(m, "n") - (a?["n"] as? Int ?? 0))
            quando.append(mes)
            let linhas = a?["linhas"] as? Doc ?? [:]
            for l in try pegar(m, "linhas") as [Doc] {
                let para = l["para"] as? String ?? "", v: Int = try pegar(l, "v")
                let nova = linhas[try chave(l)] == nil && (l["n"] as? Int ?? 1) == 1 && !para.isEmpty && para.count <= 60
                if nova, v > destaque?.v ?? Int.min { destaque = (v, para) }
            }
        }
        if valor < minimo { return nil }
        let em = quando.count == 1 ? " em " + nomeMes(quando[0], try pegar(doc, "ano")) : ""
        let texto: String
        if pagamentos == 1 {
            texto = "É um pagamento de emenda" + em + (destaque.map { ", para " + minuscula($0.para) } ?? "") + "."
        } else if pagamentos > 1 {
            texto = "São \(pagamentos) pagamentos de emendas" + em + "."
                + (destaque.map { " Um deles, de " + curto($0.v) + ", é para " + minuscula($0.para) + "." } ?? "")
        } else {
            texto = "É dinheiro de emendas" + em + "."
        }
        return Novidade(titulo: "Chegaram " + curto(valor) + " em " + (try pegar(doc, "nome")), texto: texto, rota: "#/chegou")
    }

    private static func contasNovas(_ visto: Doc, _ doc: Doc) throws -> Novidade? {
        guard let p = doc["prefeitura"] as? Doc else { return nil }
        let ano: Int = try pegar(p, "ano")
        if ano <= visto["contas"] as? Int ?? 0 { return nil }
        guard let maior = (try pegar(p, "areas") as [[Any]]).first, maior.count > 2, let area = maior[0] as? String, let reais = maior[2] as? Int else { throw Estragado() }
        return Novidade(
            titulo: "Saíram as contas de \(ano) de " + (try pegar(doc, "nome")),
            texto: "De cada R$\(nbsp)100 que a prefeitura gastou, R$\(nbsp)\(reais) foram para " + minuscula(area) + ".",
            rota: "#/prefeitura")
    }

    private static func chave(_ linha: Doc) throws -> String { (try pegar(linha, "e")) + "|" + (linha["quem"] as? String ?? "") }
    private static func minuscula(_ s: String) -> String { s.prefix(1).lowercased() + s.dropFirst() }

    static func nomeMes(_ m: String, _ ano: Int) -> String {
        guard let k = Int(m.suffix(2)), (1...12).contains(k) else { return m }
        return m.prefix(4) == String(ano) ? meses[k - 1] : meses[k - 1] + " de " + m.prefix(4)
    }

    /// "R$ 2,2 milhões", "R$ 276 mil": a mesma regra de curto() em src/texto.js.
    static func curto(_ v: Int) -> String {
        if v >= 999_950_000 { return "R$" + nbsp + casa(v, 1_000_000_000) + nbsp + (v < 1_950_000_000 ? "bilhão" : "bilhões") }
        if v >= 999_500 { return "R$" + nbsp + casa(v, 1_000_000) + nbsp + (v < 1_950_000 ? "milhão" : "milhões") }
        if v >= 1_000 { return "R$\(nbsp)\((v + 500) / 1000)\(nbsp)mil" }
        return "R$\(nbsp)\(v)"
    }

    private static func casa(_ v: Int, _ por: Int) -> String {
        if v >= 100 * por { return String((v + por / 2) / por) }
        let decimos = (v * 10 + por / 2) / por
        return decimos % 10 == 0 ? String(decimos / 10) : "\(decimos / 10),\(decimos % 10)"
    }
}
