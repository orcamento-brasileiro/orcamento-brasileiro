import Foundation

/// Os endereços: o site, a página da cidade escolhida e as telas do próprio aplicativo (as mesmas do Android, feitas em ../src).
enum Site {
    static let origem = Bundle.main.object(forInfoDictionaryKey: "Site") as? String ?? "https://orcamento.com.br"
    static let inicio = origem + "/"
    static let esquema = "orcamento"
    private static let telas = esquema + "://app/#/"

    static func local(_ tela: String) -> String { telas + tela }

    /// Uma tela do aplicativo, com ou sem o "?comeco" da primeira vez, ou uma de dentro dela ("inicio/saude").
    static func eTela(_ url: String, _ tela: String) -> Bool { url == local(tela) || url.hasPrefix(local(tela) + "?") || url.hasPrefix(local(tela) + "/") }

    /// O botão de baixo de uma tela do aplicativo: "inicio", "cidade", "avisos" ou "menu"; nil se ela não é de nenhum.
    static func botao(_ url: String) -> String? {
        guard url.hasPrefix(telas), let nome = url.dropFirst(telas.count).split(whereSeparator: { "/?".contains($0) }).first else { return nil }
        switch nome {
        case "boas-vindas", "assuntos", "sem-rede": return nil
        case "inicio", "estado", "brasil": return "inicio"   // o estado e o governo federal não têm um botão: a pessoa entra neles pelo Início
        case "avisos": return "avisos"
        case "menu", "mapa", "de", "sugerir", "apontar", "perguntar": return "menu"   // "de": outra cidade, aberta pelo mapa ou pela busca
        default: return "cidade"
        }
    }

    /// Links antigos têm o endereço de antes, que leva à mesma página no de agora.
    private static let outros = ["https://www.orcamento.com.br", "https://orcamentobrasileiro.com.br", "https://www.orcamentobrasileiro.com.br"]

    static func eDoSite(_ u: URL?) -> Bool {
        guard let u, let esquema = u.scheme, let host = u.host else { return false }
        let de = "\(esquema)://\(host)" + (u.port.map { ":\($0)" } ?? "")
        return de == origem || outros.contains(de)
    }

    /// A página da cidade escolhida, ou nil.
    static var cidade: String? { Conferir.guardado.string(forKey: "caminho").map { origem + $0 + "/" } }

    /// Para onde vai o toque num aviso: a tela da cidade de que ele fala.
    static func doAviso(_ rota: String) -> String { cidade == nil ? inicio : local(rota == "#/prefeitura" ? "dinheiro" : "cap/emendas") }
}
