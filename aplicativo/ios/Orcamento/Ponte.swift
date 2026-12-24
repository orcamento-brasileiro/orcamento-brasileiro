import UserNotifications
import WebKit

/// O que as telas do aplicativo (../src/avisos.js) pedem ao iPhone: permissão, avisos, a cidade escolhida e abrir o site. O site não tem acesso:
/// só responde a quem veio de dentro do aplicativo.
final class Ponte: NSObject, WKScriptMessageHandlerWithReply {
    weak var tela: Tela?

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) async -> (Any?, String?) {
        guard m.frameInfo.isMainFrame, m.frameInfo.securityOrigin.protocol == Site.esquema, let corpo = m.body as? [String: Any], let pedido = corpo["pedido"] as? String else { return (nil, "não pode") }
        let g = Conferir.guardado
        switch pedido {
        case "pedir":
            let sim = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
            return (["permitido": sim ?? false], nil)
        case "estado":
            return (["ligado": Conferir.ligado ? await Conferir.deixa() : false], nil)
        case "configurar":
            guard let ibge = corpo["ibge"] as? String, ibge.range(of: "^[0-9]{7}$", options: .regularExpression) != nil else { return (nil, "cidade inválida") }
            if ibge != g.string(forKey: "ibge") { g.removeObject(forKey: "avisou"); g.removeObject(forKey: "conferiu") }   // cidade nova: a semana recomeça
            g.set(ibge, forKey: "ibge")
            g.set(corpo["base"] as? String ?? "", forKey: "base")
            g.set(corpo["emendas"] as? Bool ?? false, forKey: "emendas")
            g.set(corpo["contas"] as? Bool ?? false, forKey: "contas")
            Conferir.marcar()
            Task { await Conferir.seFazUmDia() }
            return ([String: Any](), nil)
        case "cidade":
            guard let caminho = corpo["caminho"] as? String, caminho.range(of: "^/cidades/[a-z]{2}/[a-z0-9-]+$", options: .regularExpression) != nil else { return (nil, "cidade inválida") }
            g.set(caminho, forKey: "caminho")
            return ([String: Any](), nil)
        case "aberto":
            tela?.pronta = true
            return (["aviso": tela?.rota != nil], nil)
        case "site":
            tela?.abrirSite(deNovo: corpo["deNovo"] as? Bool ?? false)
            return ([String: Any](), nil)
        default:
            return (nil, "não existe")
        }
    }
}

/// Entrega as telas do aplicativo, que vêm dentro dele (a pasta dist), para funcionarem sem internet.
final class Arquivos: NSObject, WKURLSchemeHandler {
    private static let tipos = ["html": "text/html", "js": "text/javascript", "css": "text/css", "woff2": "font/woff2", "svg": "image/svg+xml", "json": "application/json"]

    func webView(_ v: WKWebView, start t: WKURLSchemeTask) {
        guard let url = t.request.url, let pasta = Bundle.main.resourceURL?.appendingPathComponent("dist").standardizedFileURL else { return }
        let arquivo = pasta.appendingPathComponent(url.path.count > 1 ? url.path : "index.html").standardizedFileURL
        guard arquivo.path.hasPrefix(pasta.path + "/"), let dados = try? Data(contentsOf: arquivo) else { return t.didFailWithError(URLError(.fileDoesNotExist)) }
        let cabecalhos = ["Content-Type": Arquivos.tipos[arquivo.pathExtension] ?? "application/octet-stream", "Content-Length": String(dados.count), "Cache-Control": "no-cache"]
        t.didReceive(HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: cabecalhos)!)
        t.didReceive(dados)
        t.didFinish()
    }

    func webView(_ v: WKWebView, stop t: WKURLSchemeTask) {}
}
