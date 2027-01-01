import UIKit
import WebKit

/// O site inteiro dentro do aplicativo, com a barra de baixo. As páginas vêm de orcamento.com.br na hora: o que muda no site muda
/// aqui. São do aplicativo (../src/main.js) as boas-vindas, as escolhas, "Para você", a tela sem internet e as telas da cidade, do estado e de
/// Brasília; o resto é o site.
final class Tela: UIViewController, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, UITabBarDelegate {
    private enum Aba: Int, CaseIterable {
        case inicio, cidade, menu, avisos, enviar
        var nome: String { ["Início", "Cidade", "Menu", "Avisos", "Enviar"][rawValue] }
        var desenho: String { ["house", "building.2", "line.3.horizontal", "bell", "square.and.arrow.up"][rawValue] }
    }

    private static let espera: TimeInterval = 10
    private(set) var pagina: WKWebView!
    private let barra = UITabBar(), carregando = UIProgressView(progressViewStyle: .bar)
    private let ponte = Ponte(), planilhas = Planilhas()
    private var olhos: [NSKeyValueObservation] = []
    private var comBarra: NSLayoutConstraint!, semBarra: NSLayoutConstraint!
    /// Só existe enquanto a página do site pedida ainda não chegou.
    private var relogio: Timer?
    /// Sobe a cada pedido: a resposta de uma página que demora não desfaz um toque mais novo.
    private var vez = 0
    /// A página que não abriu, para o "Tentar de novo".
    private var falhou: String?
    /// O que o toque num aviso pediu, enquanto a primeira tela ainda não abriu.
    var rota: String?
    var pronta = false

    override func viewDidLoad() {
        super.viewDidLoad()
        let papel = UIColor.white, verde = UIColor(red: 0x0E / 255, green: 0x6B / 255, blue: 0x3B / 255, alpha: 1)
        view.backgroundColor = papel

        let ajustes = WKWebViewConfiguration()
        ajustes.applicationNameForUserAgent = "OrcamentoApp/" + (Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0")   // o site sabe que está no aplicativo
        ajustes.allowsInlineMediaPlayback = true
        ajustes.setURLSchemeHandler(Arquivos(), forURLScheme: Site.esquema)
        ajustes.userContentController.addScriptMessageHandler(ponte, contentWorld: .page, name: "avisos")
        ajustes.userContentController.add(planilhas, name: "planilhas")
        ajustes.userContentController.addUserScript(Planilhas.script)
        ajustes.userContentController.add(self, name: "telas")
        ajustes.userContentController.addUserScript(Tela.script)
        ponte.tela = self
        planilhas.tela = self

        pagina = WKWebView(frame: .zero, configuration: ajustes)
        pagina.navigationDelegate = self
        pagina.uiDelegate = self
        pagina.allowsBackForwardNavigationGestures = true   // arrastar da beirada volta, como no Safari
        pagina.isOpaque = false
        pagina.backgroundColor = papel
        #if DEBUG
        if #available(iOS 16.4, *) { pagina.isInspectable = true }
        #endif

        barra.items = Aba.allCases.map { UITabBarItem(title: $0.nome, image: UIImage(systemName: $0.desenho), tag: $0.rawValue) }
        barra.delegate = self
        barra.tintColor = verde
        carregando.progressTintColor = verde
        carregando.trackTintColor = .clear
        carregando.isHidden = true

        for v in [pagina!, barra, carregando] {
            v.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(v)
        }
        comBarra = pagina.bottomAnchor.constraint(equalTo: barra.topAnchor)
        semBarra = pagina.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor)
        let seguro = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            pagina.topAnchor.constraint(equalTo: seguro.topAnchor), pagina.leadingAnchor.constraint(equalTo: seguro.leadingAnchor), pagina.trailingAnchor.constraint(equalTo: seguro.trailingAnchor), comBarra,
            barra.leadingAnchor.constraint(equalTo: view.leadingAnchor), barra.trailingAnchor.constraint(equalTo: view.trailingAnchor), barra.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            carregando.topAnchor.constraint(equalTo: seguro.topAnchor), carregando.leadingAnchor.constraint(equalTo: view.leadingAnchor), carregando.trailingAnchor.constraint(equalTo: view.trailingAnchor),
        ])
        olhos = [
            pagina.observe(\.url) { [weak self] v, _ in self?.mudou(v.url?.absoluteString ?? "") },   // também a troca de tela dentro da mesma página (#)
            pagina.observe(\.estimatedProgress) { [weak self] v, _ in self?.carregando.setProgress(max(0.15, Float(v.estimatedProgress)), animated: true) },
        ]
        mostrarBarra(false)
        abrir("\(Site.esquema)://app/")
    }

    // MARK: Abrir

    func abrir(_ endereco: String) {
        guard let url = URL(string: endereco) else { return }
        vez += 1
        let vinha = url.scheme == Site.esquema && desistir()
        // Das telas do aplicativo para outra delas, só muda o que vem depois do #. Vale a página que está na tela: pagina.url já é a que vem.
        if url.scheme == Site.esquema, pagina.backForwardList.currentItem?.url.scheme == Site.esquema, let tela = url.fragment {
            pagina.evaluateJavaScript("if (location.hash !== '#\(tela)') location.hash = '#\(tela)'; else if (\(vinha)) \(Tela.deNovo)")
            return
        }
        pagina.load(URLRequest(url: url))
    }

    /// A pessoa foi para uma tela do aplicativo: a página do site que ainda vinha, e o relógio dela, não podem tomar o lugar dessa tela.
    private func desistir() -> Bool {
        guard relogio != nil else { return false }
        pagina.stopLoading()
        chegou()
        carregando.isHidden = true
        return true
    }

    /// Parar a página que vinha para também os números que a tela estava baixando: ela é desenhada de novo (src/main.js), já sem o pedido parado.
    private static let deNovo = "setTimeout(() => dispatchEvent(new Event('tentar')), 50)"
    /// Uma ligação da própria tela, ou voltar, troca só o que vem depois do #, e o WebKit não conta isso enquanto outra página está vindo.
    private static let script = WKUserScript(source: "if (location.protocol === '\(Site.esquema):') addEventListener('hashchange', () => webkit.messageHandlers.telas.postMessage(''))", injectionTime: .atDocumentStart, forMainFrameOnly: true)

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.frameInfo.securityOrigin.protocol == Site.esquema, desistir() else { return }
        // Para quem voltou, a lista do iPhone ficou uma tela atrasada, e o próximo "voltar" não faria nada.
        let aqui = m.frameInfo.request.url, lista = pagina.backForwardList
        if let antes = lista.backItem, antes.url == aqui, lista.currentItem?.url != aqui { pagina.go(to: antes) }
        pagina.evaluateJavaScript(Tela.deNovo)
    }

    /// Sai das telas do aplicativo para o site: a página que o aviso pediu, a que não abriu, a da cidade ou o início.
    func abrirSite(deNovo: Bool) {
        let url = rota.map(Site.doAviso) ?? (deNovo ? falhou : nil) ?? Site.cidade ?? Site.inicio
        rota = nil
        abrir(url)
    }

    func tocouNoAviso(_ nova: String) {
        guard ["#/chegou", "#/prefeitura"].contains(nova) else { return }
        rota = nova
        if pronta { abrirSite(deNovo: false) }
    }

    func compartilhar(_ coisas: [Any]) {
        let janela = UIActivityViewController(activityItems: coisas, applicationActivities: nil)
        janela.popoverPresentationController?.sourceView = barra
        present(janela, animated: true)
    }

    // MARK: A barra

    private func mostrarBarra(_ sim: Bool) {
        barra.isHidden = !sim
        comBarra.isActive = false
        semBarra.isActive = !sim
        comBarra.isActive = sim
    }

    private func mudou(_ url: String) {
        func limpa(_ s: String) -> String { s.replacingOccurrences(of: "/?([?#].*)?$", with: "", options: .regularExpression) }
        let doSite = !url.hasPrefix(Site.esquema)
        // Na primeira vez, as perguntas vêm uma depois da outra, sem a barra. Antes de a primeira tela se decidir, também não.
        mostrarBarra(doSite || (url.contains("#/") && !url.hasSuffix("?comeco")))
        // O estado não tem um botão embaixo: a pessoa entra nele por "Para você".
        let aba: Aba? = Site.eTela(url, "inicio") || url.hasPrefix(Site.local("estado/")) || (doSite && limpa(url) == limpa(Site.inicio)) ? .inicio
            : Site.eDaCidade(url) || (doSite && Site.cidade.map(limpa) == limpa(url)) ? .cidade
            : url.hasPrefix(Site.local("avisos")) ? .avisos : nil
        barra.selectedItem = aba.map { barra.items![$0.rawValue] }
    }

    func tabBar(_ b: UITabBar, didSelect item: UITabBarItem) {
        let url = pagina.url, aba = Aba(rawValue: item.tag)!
        // Menu e Enviar não são lugares: a marca volta para onde a pessoa está. Nos outros, ela muda com o endereço.
        if aba == .menu || aba == .enviar { mudou(url?.absoluteString ?? "") }
        switch aba {
        case .inicio: abrir(Site.local("inicio"))
        case .cidade: abrir(Site.local(Site.cidade == nil ? "cidade" : "dinheiro"))
        case .avisos: abrir(Site.local(Site.cidade == nil ? "cidade" : "avisos"))
        case .menu:   // o ☰ do próprio site: um item novo lá aparece aqui sozinho
            vez += 1
            pagina.evaluateJavaScript("(()=>{const m=document.querySelector('details.menu');if(m)m.open=!m.open;return !!m})()") { [weak self, vez] tem, _ in
                if tem as? Bool != true, vez == self?.vez { self?.abrir(Site.inicio + "#menu") }
            }
        case .enviar:
            if Site.eDoSite(url) { return compartilhar([pagina.title ?? "", url!]) }
            // Numa tela do aplicativo, vai o endereço da mesma coisa no site (src/telas.js).
            pagina.evaluateJavaScript("document.documentElement.dataset.site || ''") { [weak self] endereco, _ in
                guard let self else { return }
                if let e = endereco as? String, let u = URL(string: e), Site.eDoSite(u) { self.compartilhar([self.pagina.title ?? "", u]) } else { self.compartilhar([URL(string: Site.inicio)!]) }
            }
        }
    }

    // MARK: As páginas

    func webView(_ v: WKWebView, decidePolicyFor a: WKNavigationAction) async -> WKNavigationActionPolicy {
        guard a.targetFrame?.isMainFrame != false, let url = a.request.url else { return .allow }
        if url.scheme == Site.esquema { return .allow }
        if Site.eDoSite(url) {
            guard let alvo = a.targetFrame else { v.load(a.request); return .cancel }   // target=_blank
            // Um # da página que está na tela não baixa nada: não há o que esperar.
            func semParte(_ u: URL?) -> Substring? { u?.absoluteString.prefix { $0 != "#" } }
            if url.fragment != nil, a.navigationType != .reload, semParte(url) == semParte(alvo.request.url) {
                chegou()
                carregando.isHidden = true
                return .allow
            }
            esperar(url.absoluteString)
            return .allow
        }
        if ["http", "https", "mailto", "tel", "whatsapp"].contains(url.scheme ?? "") { await UIApplication.shared.open(url) }   // de fora: no navegador
        return .cancel
    }

    func webView(_ v: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = a.request.url, !url.absoluteString.isEmpty { Site.eDoSite(url) ? abrir(url.absoluteString) : UIApplication.shared.open(url) }
        return nil
    }

    /// O toque aparece na hora na tela. Com a rede travada não vem nem erro: depois de um tempo, vale como página que não abriu.
    private func esperar(_ url: String) {
        carregando.setProgress(0.15, animated: false)
        carregando.isHidden = false
        relogio?.invalidate()
        relogio = Timer.scheduledTimer(withTimeInterval: Tela.espera, repeats: false) { [weak self] _ in
            self?.pagina.stopLoading()
            self?.naoAbriu(url)
        }
    }

    private func chegou() {
        relogio?.invalidate()
        relogio = nil
    }

    private func naoAbriu(_ url: String) {
        chegou()
        falhou = url
        carregando.isHidden = true
        abrir(Site.local("sem-rede"))
    }

    func webView(_ v: WKWebView, didCommit n: WKNavigation!) { chegou() }

    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        carregando.isHidden = true
        pronta = true
        if v.url?.absoluteString == Site.inicio + "#menu" { v.evaluateJavaScript("{const m=document.querySelector('details.menu');if(m)m.open=true;history.replaceState(null,'','/')}") }
    }

    func webView(_ v: WKWebView, didFail n: WKNavigation!, withError erro: Error) { carregando.isHidden = true }

    func webView(_ v: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError erro: Error) {
        let e = erro as NSError
        if e.code == NSURLErrorCancelled || e.domain == "WebKitErrorDomain" { return }   // a pessoa já foi para outra
        naoAbriu((e.userInfo[NSURLErrorFailingURLStringErrorKey] as? String) ?? Site.inicio)
    }

    /// O iPhone às vezes fecha a página de um aplicativo parado para liberar memória, e ela voltaria em branco.
    func webViewWebContentProcessDidTerminate(_ v: WKWebView) { v.reload() }
}
