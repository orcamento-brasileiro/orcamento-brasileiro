import Foundation

/// Os endereços: o site, a página da cidade escolhida e as telas do próprio aplicativo (as mesmas do Android, feitas em ../src).
enum Site {
    static let origem = Bundle.main.object(forInfoDictionaryKey: "Site") as? String ?? "https://orcamentobrasileiro.com.br"
    static let inicio = origem + "/"
    static let esquema = "orcamento"
    private static let telas = esquema + "://app/#/"

    static func local(_ tela: String) -> String { telas + tela }

    /// Uma tela do aplicativo, com ou sem o "?comeco" da primeira vez.
    static func eTela(_ url: String, _ tela: String) -> Bool { url == local(tela) || url.hasPrefix(local(tela) + "?") }

    static func eDoSite(_ u: URL?) -> Bool {
        guard let u, let esquema = u.scheme, let host = u.host else { return false }
        let de = "\(esquema)://\(host)" + (u.port.map { ":\($0)" } ?? "")
        return de == origem || de == "https://www.orcamentobrasileiro.com.br"
    }

    /// A página da cidade escolhida, ou nil.
    static var cidade: String? { Conferir.guardado.string(forKey: "caminho").map { origem + $0 + "/" } }

    /// Para onde vai o toque num aviso: a parte da página da cidade de que ele fala.
    static func doAviso(_ rota: String) -> String { cidade.map { $0 + (rota == "#/prefeitura" ? "" : "#emendas") } ?? inicio }
}
