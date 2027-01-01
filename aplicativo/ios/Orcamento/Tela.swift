import UIKit
import WebKit

/// O site inteiro dentro do aplicativo, com a barra de baixo. As páginas vêm de orcamento.com.br na hora: o que muda no site muda
/// aqui. São do aplicativo (../src/main.js) as boas-vindas, as escolhas, o Início, a tela sem internet e as telas da cidade, do estado e de
/// Brasília; o resto é o site.
final class Tela: UIViewController, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, UITabBarDelegate {
    private enum Aba: Int, CaseIterable {
        case inicio, mapa, participar, enviar
        var nome: String { ["Início", "Mapa", "Participar", "Enviar"][rawValue] }
        var desenho: String { ["house", "map", "megaphone", "square.and.arrow.up"][rawValue] }
    }

    private static let espera: TimeInterval = 10
    private(set) var pagina: WKWebView!
    private let barra = UITabBar(), carregando = UIProgressView(progressViewStyle: .bar)
    /// Enviar só aparece numa página do site: as telas do aplicativo têm o botão delas, no alto.
    private let botoes = Aba.allCases.map { UITabBarItem(title: $0.nome, image: UIImage(systemName: $0.desenho), tag: $0.rawValue) }
    private var marcada = Aba.inicio
    private let ponte = Ponte(), planilhas = Planilhas()
    private var olhos: [NSKeyValueObservation] = []
    private var comBarra: NSLayoutConstraint!, semBarra: NSLayoutConstraint!
    /// Só existe enquanto a página do site pedida ainda não chegou.
    private var relogio: Timer?
    /// A página que não abriu, para o "Tentar de novo".
    private var falhou: String?
    /// O que o toque num aviso pediu, enquanto a primeira tela ainda não abriu.
    var rota: String?
    var pronta = false
    /// A tela do aplicativo que está aberta é a das perguntas, que tem as ações dela no lugar da barra.
    private var lendo = false
    /// O botão de perguntar, ao lado da barra: tocar abre a conversa, segurar escuta. Só existe quando a tela pede (../src/ajudante.js, desligado em ligado.js).
    private lazy var botaoDePerguntar = criarBotao()
    private var barraInteira: NSLayoutConstraint!
    private var comBotao = false
    let voz = Voz()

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
        // No iOS 26, a barra do teclado flutua por cima da página sem entrar na conta do espaço livre: a folha com campo deixa lugar para ela (src/estilo.css).
        if #available(iOS 26, *) { ajustes.userContentController.addUserScript(WKUserScript(source: "document.documentElement.classList.add('barra-solta')", injectionTime: .atDocumentStart, forMainFrameOnly: true)) }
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

        barra.items = Array(botoes.dropLast())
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
        barraInteira = barra.trailingAnchor.constraint(equalTo: view.trailingAnchor)
        NSLayoutConstraint.activate([
            pagina.topAnchor.constraint(equalTo: seguro.topAnchor), pagina.leadingAnchor.constraint(equalTo: seguro.leadingAnchor), pagina.trailingAnchor.constraint(equalTo: seguro.trailingAnchor), comBarra,
            barra.leadingAnchor.constraint(equalTo: view.leadingAnchor), barraInteira, barra.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            carregando.topAnchor.constraint(equalTo: seguro.topAnchor), carregando.leadingAnchor.constraint(equalTo: view.leadingAnchor), carregando.trailingAnchor.constraint(equalTo: view.trailingAnchor),
        ])
        olhos = [
            pagina.observe(\.url) { [weak self] v, _ in self?.mudou(v.url?.absoluteString ?? "") },   // também a troca de tela dentro da mesma página (#)
            pagina.observe(\.estimatedProgress) { [weak self] v, _ in self?.carregando.setProgress(max(0.15, Float(v.estimatedProgress)), animated: true) },
        ]
        mostrarBarra(false)
        #if DEBUG
        let pedidos = ProcessInfo.processInfo.arguments   // "-medir ajuste,0,60": teste/ajudante/aparelho.js
        if let i = pedidos.firstIndex(of: "-medir"), i + 1 < pedidos.count { return abrir("\(Site.esquema)://app/?medir=\(pedidos[i + 1])") }
        #endif
        abrir("\(Site.esquema)://app/")
    }

    // MARK: Abrir

    func abrir(_ endereco: String) {
        guard let url = URL(string: endereco) else { return }
        let vinha = url.scheme == Site.esquema && desistir()
        // Das telas do aplicativo para outra delas, só muda o que vem depois do #. Vale a página que está na tela: pagina.url já é a que vem.
        if url.scheme == Site.esquema, pagina.backForwardList.currentItem?.url.scheme == Site.esquema, let tela = url.fragment {
            // No botão em que já se está, a tela volta ao começo (src/main.js).
            pagina.evaluateJavaScript("if (location.hash !== '#\(tela)') location.hash = '#\(tela)'; else { dispatchEvent(new Event('alto')); if (\(vinha)) \(Tela.deNovo) }")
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
        guard m.frameInfo.securityOrigin.protocol == Site.esquema else { return }
        // Nas perguntas que passam de lado, arrastar da beirada esquerda só volta de tela na primeira: nas outras, volta uma pergunta (src/telas.js). O da direita passa para a próxima,
        // em vez de ir para a tela de onde a pessoa voltou. Em qualquer outra tela, os dois são os do iPhone.
        let recado = m.body as? String ?? ""
        beirada(volta: recado != "beirada:passa", adiante: recado.isEmpty)
        guard recado.isEmpty, desistir() else { return }
        // Para quem voltou, a lista do iPhone ficou uma tela atrasada, e o próximo "voltar" não faria nada.
        let aqui = m.frameInfo.request.url, lista = pagina.backForwardList
        if let antes = lista.backItem, antes.url == aqui, lista.currentItem?.url != aqui { pagina.go(to: antes) }
        pagina.evaluateJavaScript(Tela.deNovo)
    }

    /// Liga ou desliga o dedo que vem de cada beirada. Trocar `allowsBackForwardNavigationGestures` não serve: depois de religado, o gesto não volta mais (iOS 26).
    private func beirada(volta: Bool, adiante: Bool) {
        for case let da as UIScreenEdgePanGestureRecognizer in pagina.gestureRecognizers ?? [] { da.isEnabled = da.edges == .right ? adiante : volta }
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
        if comBotao { botaoDePerguntar.isHidden = !sim }
        comBarra.isActive = false
        semBarra.isActive = !sim
        comBarra.isActive = sim
    }

    /// O recado da tela (../src/main.js) chega depois de o endereço mudar: a barra se acerta de novo com ele.
    func semBarraNasTelas(_ sim: Bool) {
        lendo = sim
        mudou(pagina.url?.absoluteString ?? "")
        view.layoutIfNeeded()   // a tela espera a altura nova para desenhar a pergunta
    }

    private func mudou(_ url: String) {
        func limpa(_ s: String) -> String { s.replacingOccurrences(of: "/?([?#].*)?$", with: "", options: .regularExpression) }
        let doSite = !url.hasPrefix(Site.esquema)
        // Na primeira vez, as perguntas vêm uma depois da outra, sem a barra. Antes de a primeira tela se decidir, também não.
        mostrarBarra(doSite || (url.contains("#/") && !url.hasSuffix("?comeco") && !lendo))
        switch Site.botao(url) {
        case "inicio": marcada = .inicio
        case "mapa": marcada = .mapa
        case "participar": marcada = .participar
        default: if [Site.inicio, Site.cidade ?? Site.inicio].map(limpa).contains(limpa(url)) { marcada = .inicio }   // nas outras páginas do site, a marca fica em quem as abriu
        }
        let itens = doSite ? botoes : Array(botoes.dropLast())
        if barra.items?.count != itens.count { barra.setItems(itens, animated: false) }
        barra.selectedItem = botoes[marcada.rawValue]
    }

    // MARK: Perguntar (desligado: ../src/ligado.js)

    func comAjudante() {
        guard !comBotao else { return }
        comBotao = true
        view.addSubview(botaoDePerguntar)
        barraInteira.isActive = false
        NSLayoutConstraint.activate([
            barra.trailingAnchor.constraint(equalTo: botaoDePerguntar.leadingAnchor, constant: -2),
            botaoDePerguntar.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -16),
            botaoDePerguntar.centerYAnchor.constraint(equalTo: barra.topAnchor, constant: 27),
            botaoDePerguntar.widthAnchor.constraint(equalToConstant: 56), botaoDePerguntar.heightAnchor.constraint(equalToConstant: 56),
        ])
        botaoDePerguntar.isHidden = barra.isHidden
        voz.ouviu = { [weak self] texto, fim in self?.contar(fim ? "fim" : "texto", texto) }
    }

    private func criarBotao() -> UIButton {
        let b = UIButton(type: .custom)
        b.translatesAutoresizingMaskIntoConstraints = false
        b.setImage(UIImage(systemName: "mic.fill", withConfiguration: UIImage.SymbolConfiguration(pointSize: 22, weight: .semibold)), for: .normal)
        b.tintColor = .white
        b.backgroundColor = UIColor(red: 0x1E / 255, green: 0x1D / 255, blue: 0x1A / 255, alpha: 1)
        b.layer.cornerRadius = 28
        b.accessibilityLabel = "Perguntar"
        b.accessibilityHint = "Abre a conversa. Na conversa, começa a escutar."
        b.addTarget(self, action: #selector(tocouEmPerguntar), for: .touchUpInside)
        let segurar = UILongPressGestureRecognizer(target: self, action: #selector(segurou))
        segurar.minimumPressDuration = 0.25
        segurar.allowableMovement = 200
        b.addGestureRecognizer(segurar)
        return b
    }

    private var naConversa: Bool { Site.eTela(pagina.url?.absoluteString ?? "", "ajudante") }

    /// Na conversa, o toque começa e termina de escutar; em outra tela, abre a conversa.
    @objc private func tocouEmPerguntar() {
        guard naConversa else { return abrir(Site.local("ajudante")) }
        if voz.ouvindo { return voz.parar() }
        Task { await ouvir(sozinha: true) }
    }

    @objc private func segurou(_ g: UILongPressGestureRecognizer) {
        switch g.state {
        case .began:
            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
            if !naConversa { abrir(Site.local("ajudante")) }
            Task { await ouvir(sozinha: false); if g.state != .began && g.state != .changed { voz.parar() } }   // soltou antes de começar
        case .ended: voz.parar()
        case .cancelled, .failed: voz.cancelar(); contar("fim", "")
        default: break
        }
    }

    /// Na primeira vez, o iPhone pergunta se pode: a janela dele tira o dedo do botão, e a pessoa segura de novo depois.
    @discardableResult
    func ouvir(sozinha: Bool) async -> Bool {
        guard voz.tem else { contar("sem", ""); return false }
        if !voz.permitida {
            let sim = await voz.pedir()
            contar(sim ? "pode" : "negado", "")
            return false
        }
        let foi = voz.comecar(sozinha: sozinha)
        contar(foi ? "ouvindo" : "sem", "")
        botaoDePerguntar.backgroundColor = foi ? UIColor(red: 0xB3 / 255, green: 0x26 / 255, blue: 0x1E / 255, alpha: 1) : botaoDePerguntar.backgroundColor
        return foi
    }

    /// O que a voz fez, para a conversa (../src/ouvir.js). Só para as telas do aplicativo: o site não fica sabendo.
    private func contar(_ o: String, _ texto: String) {
        if o == "fim" || o == "sem" { botaoDePerguntar.backgroundColor = UIColor(red: 0x1E / 255, green: 0x1D / 255, blue: 0x1A / 255, alpha: 1) }
        guard pagina.url?.scheme == Site.esquema, let d = try? JSONSerialization.data(withJSONObject: ["o": o, "texto": texto]), let j = String(data: d, encoding: .utf8) else { return }
        pagina.evaluateJavaScript("dispatchEvent(new CustomEvent('voz', { detail: \(j) }))")
    }

    func tabBar(_ b: UITabBar, didSelect item: UITabBarItem) {
        let url = pagina.url, aba = Aba(rawValue: item.tag)!
        // Enviar não é um lugar: a marca volta para onde a pessoa está. Nos outros, ela muda com o endereço.
        if aba == .enviar { mudou(url?.absoluteString ?? "") }
        switch aba {
        case .inicio: abrir(Site.local("inicio"))
        case .mapa: abrir(Site.local("mapa"))
        case .participar: abrir(Site.local("participar"))
        case .enviar: compartilhar([pagina.title ?? "", Site.eDoSite(url) ? url! : URL(string: Site.inicio)!])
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

    func webView(_ v: WKWebView, didCommit n: WKNavigation!) {
        chegou()
        beirada(volta: true, adiante: true)
    }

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
