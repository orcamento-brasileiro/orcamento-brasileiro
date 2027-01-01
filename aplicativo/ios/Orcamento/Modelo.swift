import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

/// O modelo de linguagem que já vem no iPhone (Apple Intelligence, do iPhone 15 Pro em diante, com o iOS 26): funciona sem internet, e a pergunta não sai do telefone. Aqui só se passa o
/// pedido; o que pedir, e a conferência de cada número da resposta, estão em ../src/modelo.js. Nos outros iPhones ele não existe, e o ajudante usa o modelo pequeno que vem no aplicativo.
enum Modelo {
    /// "sim", ou por que não: "aparelho", "desligado" (nos Ajustes do iPhone), "baixando" ou "versao" (do iOS).
    static var estado: String {
        #if canImport(FoundationModels)
        if #available(iOS 26, *) {
            switch SystemLanguageModel.default.availability {
            case .available: return SystemLanguageModel.default.supportsLocale(Locale(identifier: "pt_BR")) ? "sim" : "aparelho"
            case .unavailable(.appleIntelligenceNotEnabled): return "desligado"
            case .unavailable(.modelNotReady): return "baixando"
            default: return "aparelho"
            }
        }
        #endif
        return "versao"
    }

    /// Com `campos`, o modelo só pode responder com uma das opções de cada um; sem eles, escreve um texto.
    static func responder(instrucoes: String, pedido: String, campos: [(nome: String, opcoes: [String])]) async throws -> [String: String] {
        #if canImport(FoundationModels)
        if #available(iOS 26, *) {
            let conversa = LanguageModelSession(instructions: instrucoes), ajustes = GenerationOptions(sampling: .greedy, maximumResponseTokens: 300)
            if campos.isEmpty { return ["texto": try await conversa.respond(to: pedido, options: ajustes).content] }
            let raiz = DynamicGenerationSchema(name: "Resposta", properties: campos.map { .init(name: $0.nome, schema: DynamicGenerationSchema(name: $0.nome, anyOf: $0.opcoes)) })
            let r = try await conversa.respond(to: pedido, schema: GenerationSchema(root: raiz, dependencies: []), options: ajustes).content
            return try Dictionary(uniqueKeysWithValues: campos.map { ($0.nome, try r.value(String.self, forProperty: $0.nome)) })
        }
        #endif
        throw CocoaError(.featureUnsupported)
    }
}
