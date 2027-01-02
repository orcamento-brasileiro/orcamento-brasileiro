import CoreLocation
import UIKit
import UserNotifications
import WebKit

/// O que as telas do aplicativo (../src/avisos.js) pedem ao iPhone: permissão, avisos, a cidade escolhida, abrir o site, mandar uma imagem ou uma foto, o bairro e o ponto do mapa. O site não tem acesso:
/// só responde a quem veio de dentro do aplicativo.
final class Ponte: NSObject, WKScriptMessageHandlerWithReply {
    weak var tela: Tela?
    private let lugar = Lugar()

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
        case "mandar":   // a imagem do quadro (ou a foto do problema, que pode não haver) e o texto, na janela de mandar do iPhone
            if corpo["foto"] as? Bool == true, (corpo["imagem"] as? String ?? "").isEmpty {
                tela?.compartilhar([corpo["texto"] as? String ?? ""])
                return ([String: Any](), nil)
            }
            guard let texto = corpo["imagem"] as? String, let dados = Data(base64Encoded: texto), let imagem = UIImage(data: dados) else { return (nil, "não deu para fazer a imagem") }
            tela?.compartilhar([imagem, corpo["texto"] as? String ?? ""])
            return ([String: Any](), nil)
        case "barra":   // nas perguntas, as ações delas ficam no lugar da barra de baixo
            tela?.semBarraNasTelas(corpo["sim"] as? Bool == false)
            return ([String: Any](), nil)
        case "leitor":   // com o VoiceOver ou o Controle Assistivo, as perguntas não passam sozinhas
            return (["ligado": UIAccessibility.isVoiceOverRunning || UIAccessibility.isSwitchControlRunning], nil)
        case "ajudante":   // o botão "Conversar", no centro da barra, e o que este iPhone sabe fazer (desligado: ../src/ligado.js)
            tela?.comAjudante()
            return (["voz": tela?.voz.tem ?? false, "modelo": Modelo.estado], nil)
        case "ouvir":
            return (["o": await tela?.ouvir(ditando: corpo["ditando"] as? Bool ?? false) ?? "sem"], nil)
        case "parar":
            tela?.voz.parar()
            return ([String: Any](), nil)
        case "dizer":   // a resposta em voz alta; quando acaba, a tela recebe "falou"
            tela?.dizer(corpo["texto"] as? String ?? "")
            return ([String: Any](), nil)
        case "calarFala":
            tela?.fala.calar()
            return ([String: Any](), nil)
        case "calar":
            tela?.calar()
            return ([String: Any](), nil)
        case "modelo":
            let campos = (corpo["campos"] as? [[Any]] ?? []).compactMap { c in (c.first as? String).flatMap { n in (c.last as? [String]).map { (nome: n, opcoes: $0) } } }
            do { return (try await Modelo.responder(instrucoes: corpo["instrucoes"] as? String ?? "", pedido: corpo["texto"] as? String ?? "", campos: campos), nil) } catch { return (["erro": "\(error)"], nil) }
        #if DEBUG
        case "gravar":   // só na cópia de teste: o resultado de uma medida, para buscar pelo cabo
            let pasta = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            try? (corpo["texto"] as? String ?? "").write(to: pasta.appendingPathComponent("medida.json"), atomically: true, encoding: .utf8)
            return ([String: Any](), nil)
        #endif
        case "onde":
            return (await lugar.achar(), nil)
        case "posicao":
            if corpo["soSeDeixou"] as? Bool == true, !Lugar.deixou { return (["semPermissao": true], nil) }   // ao abrir o mapa, sem perguntar nada
            return (await lugar.achar(ponto: true), nil)
        default:
            return (nil, "não existe")
        }
    }
}

/// Descobre o bairro de onde a pessoa está, uma vez, quando ela toca em "Usar onde estou". Quem troca a posição pelo nome do bairro é o próprio iPhone, e a tela
/// recebe só os nomes. Em "Apontar um problema", a tela recebe o ponto, para abrir o mapa ali, e não o manda a ninguém.
@MainActor
final class Lugar: NSObject, CLLocationManagerDelegate {
    private var gerente: CLLocationManager?
    private var espera: CheckedContinuation<[String: Any], Never>?
    private var relogio: Task<Void, Never>?
    private var soPonto = false

    nonisolated override init() { super.init() }

    static var deixou: Bool { [.authorizedWhenInUse, .authorizedAlways].contains(CLLocationManager().authorizationStatus) }

    func achar(ponto: Bool = false) async -> [String: Any] {
        responder([:])   // um segundo toque desiste do primeiro
        soPonto = ponto
        let g = CLLocationManager()
        g.desiredAccuracy = ponto ? kCLLocationAccuracyNearestTenMeters : kCLLocationAccuracyHundredMeters
        gerente = g
        return await withCheckedContinuation { c in
            espera = c
            g.delegate = self   // a resposta sobre a permissão vem logo em seguida, mesmo se ela já foi dada
        }
    }

    private func responder(_ r: [String: Any]) {
        relogio?.cancel()
        relogio = nil
        gerente?.delegate = nil
        gerente = nil
        espera?.resume(returning: r)
        espera = nil
    }

    nonisolated func locationManagerDidChangeAuthorization(_ g: CLLocationManager) {
        let estado = g.authorizationStatus
        Task { @MainActor in
            switch estado {
            case .notDetermined: gerente?.requestWhenInUseAuthorization()
            case .authorizedWhenInUse, .authorizedAlways:
                guard relogio == nil else { return }   // o iPhone pode avisar duas vezes que a pessoa deixou
                gerente?.requestLocation()
                relogio = Task { try? await Task.sleep(nanoseconds: 12_000_000_000); if !Task.isCancelled { responder([:]) } }
            default: responder(["negado": true])
            }
        }
    }

    nonisolated func locationManager(_ g: CLLocationManager, didUpdateLocations l: [CLLocation]) {
        guard let aqui = l.last else { return }
        let quem = ObjectIdentifier(g), perto = aqui.horizontalAccuracy >= 0 && aqui.horizontalAccuracy <= 1_000   // com a posição aproximada, dá para dizer a cidade, não o bairro
        Task { @MainActor in
            guard espera != nil else { return }
            if soPonto { return responder(["lng": aqui.coordinate.longitude, "lat": aqui.coordinate.latitude, "erro": aqui.horizontalAccuracy < 0 ? 1_000 : aqui.horizontalAccuracy]) }
            let p = try? await CLGeocoder().reverseGeocodeLocation(aqui, preferredLocale: Locale(identifier: "pt_BR")).first
            guard gerente.map(ObjectIdentifier.init) == quem else { return }   // a pessoa já tocou de novo: quem responde é o pedido novo
            responder(["bairro": perto ? p?.subLocality : nil, "cep": perto ? p?.postalCode : nil, "cidade": p?.locality ?? p?.subAdministrativeArea, "estado": p?.administrativeArea].compactMapValues { $0 })
        }
    }

    nonisolated func locationManager(_ g: CLLocationManager, didFailWithError erro: Error) {
        Task { @MainActor in responder([:]) }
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
