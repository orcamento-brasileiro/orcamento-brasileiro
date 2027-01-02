import UIKit
import WebKit

/// O site inteiro dentro do aplicativo, com a barra de baixo. As páginas vêm de orcamento.com.br na hora: o que muda no site muda
/// aqui. São do aplicativo (../src/main.js) as boas-vindas, as escolhas, o Início, a tela sem internet e as telas da cidade, do estado e de
/// Brasília; o resto é o site.
final class Tela: UIViewController, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, UITabBarDelegate {
    private enum Aba: Int, CaseIterable {
        case inicio, mapa, conversar, ajustes, participar, enviar
        var nome: String { ["Início", "Mapa", "Conversar", "Ajustes", "Participar", "Enviar"][rawValue] }
        /// No lugar do desenho de Conversar, um vazio do mesmo tamanho: o círculo dele fica por cima da barra (BotaoDoMeio.swift), e o nome continua na linha dos outros.
        var desenho: UIImage? { self == .conversar ? BotaoDoMeio.vazio : UIImage(systemName: ["house", "map", "", "slider.horizontal.3", "megaphone", "square.and.arrow.up"][rawValue]) }
    }

    private static let espera: TimeInterval = 10
    private(set) var pagina: WKWebView!
    private let barra = UITabBar(), carregando = UIProgressView(progressViewStyle: .bar)
    private let botoes = Aba.allCases.map { UITabBarItem(title: $0.nome, image: $0.desenho, tag: $0.rawValue) }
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
    /// "Conversar", no centro da barra: um toque abre a tela que já ouve. Só existe quando a tela pede (../src/main.js, desligado em ligado.js); sem ele, a barra não tem nem os Ajustes.
    private let meio = BotaoDoMeio()
    private var comMeio = false
    private lazy var meioNoNome = meio.centerXAnchor.constraint(equalTo: barra.centerXAnchor)
    private lazy var meioNoAlto = meio.topAnchor.constraint(equalTo: barra.topAnchor, constant: -BotaoDoMeio.sobe)
    let voz = Voz()
    let fala = Fala()
    /// Cada pedido de ouvir: um novo, ou a pessoa desistir, cancela o que ainda esperava a permissão.
    private var pedidoDeOuvir = 0
    private var leu = false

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

        barra.items = itens(doSite: false)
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
        meio.isHidden = !(sim && comMeio)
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

    /// Enviar só aparece numa página do site: as telas do aplicativo têm o botão delas, no alto. Com Conversar no centro, ele toma o lugar dos Ajustes, e ficam dois de cada lado.
    private func itens(doSite: Bool) -> [UITabBarItem] {
        let quais: [Aba] = comMeio ? [.inicio, .mapa, .conversar, doSite ? .enviar : .ajustes, .participar] : [.inicio, .mapa, .participar] + (doSite ? [.enviar] : [])
        return quais.map { botoes[$0.rawValue] }
    }

    private func mudou(_ url: String) {
        if !Site.eTela(url, "ajudante") { calar() }   // quem saiu da conversa não está mais falando com ela
        func limpa(_ s: String) -> String { s.replacingOccurrences(of: "/?([?#].*)?$", with: "", options: .regularExpression) }
        let doSite = !url.hasPrefix(Site.esquema)
        // Na primeira vez, as perguntas vêm uma depois da outra, sem a barra. Antes de a primeira tela se decidir, também não.
        mostrarBarra(doSite || (url.contains("#/") && !url.hasSuffix("?comeco") && !lendo))
        switch Site.botao(url) {
        case "inicio": marcada = .inicio
        case "mapa": marcada = .mapa
        case "participar": marcada = .participar
        case "ajustes": marcada = comMeio ? .ajustes : .inicio
        default: if [Site.inicio, Site.cidade ?? Site.inicio].map(limpa).contains(limpa(url)) { marcada = .inicio }   // nas outras páginas do site, a marca fica em quem as abriu
        }
        let daqui = itens(doSite: doSite), marca = botoes[marcada.rawValue]
        if barra.items != daqui { barra.setItems(daqui, animated: false) }
        barra.selectedItem = daqui.contains(marca) ? marca : nil
    }

    // MARK: Conversar (desligado: ../src/ligado.js)

    func comAjudante() {
        guard !comMeio else { return }
        comMeio = true
        view.addSubview(meio)
        comBarra.constant = -BotaoDoMeio.sobe   // a página acaba acima do círculo: ele nunca cobre um botão dela
        NSLayoutConstraint.activate([
            meioNoNome, meioNoAlto,
            meio.widthAnchor.constraint(equalToConstant: 76), meio.bottomAnchor.constraint(equalTo: barra.bottomAnchor),
        ])
        meio.addTarget(self, action: #selector(conversar), for: .touchUpInside)
        botoes[Aba.conversar.rawValue].accessibilityHint = "Abre e começa a ouvir a sua pergunta"
        voz.ouviu = { [weak self] texto, fim in self?.contar(["o": fim ? "fim" : "texto", "texto": texto]) }
        fala.acabou = { [weak self] in self?.contar(["o": "falou"]) }
        voz.nivel = { [weak self] n in self?.contar(["o": "nivel", "nivel": n]) }
        let avisos = NotificationCenter.default
        avisos.addObserver(self, selector: #selector(acabouDeLer), name: UIAccessibility.announcementDidFinishNotification, object: nil)
        avisos.addObserver(self, selector: #selector(saiu), name: UIApplication.didEnterBackgroundNotification, object: nil)
        mudou(pagina.url?.absoluteString ?? "")
    }

    /// Os lugares da barra não têm todos a mesma largura: o círculo fica em cima do nome dele, e não do meio da tela.
    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        acertarMeio()
    }
    /// A barra só arruma os nomes dela depois do giro.
    override func viewWillTransition(to tamanho: CGSize, with giro: UIViewControllerTransitionCoordinator) {
        super.viewWillTransition(to: tamanho, with: giro)
        giro.animate(alongsideTransition: nil) { [weak self] _ in
            self?.acertarMeio()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self?.acertarMeio() }
        }
    }
    private func acertarMeio() {
        guard comMeio, let nome = BotaoDoMeio.nome(Aba.conversar.nome, em: barra) else { return }
        let onde = nome.convert(nome.bounds, to: barra), deitado = traitCollection.verticalSizeClass == .compact
        guard abs(onde.midX - barra.bounds.midX) < 40, barra.bounds.contains(CGPoint(x: onde.midX, y: onde.midY)) else { return }   // no meio do giro, os nomes ainda estão fora do lugar
        // Deitado, o nome fica ao lado do desenho, e o círculo, menor, no lugar do desenho: 16 é a metade do círculo, e 6, o espaço até o nome.
        let desvio = (deitado ? onde.minX - 22 : onde.midX) - barra.bounds.midX, alto = deitado ? onde.midY - BotaoDoMeio.centro : -BotaoDoMeio.sobe, pe = deitado ? 0 : -BotaoDoMeio.sobe
        meio.encolher(deitado)
        if abs(desvio - meioNoNome.constant) > 0.5 { meioNoNome.constant = desvio }
        if abs(alto - meioNoAlto.constant) > 0.5 { meioNoAlto.constant = alto }
        if comBarra.constant != pe { comBarra.constant = pe }
    }

    /// Um toque, de qualquer tela. Quem começa a ouvir é a própria conversa, quando já está aberta (../src/escuta.js).
    @objc private func conversar() {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        abrir(Site.local("ajudante/ouvir"))
    }

    /// "ouvindo"; "negado": a pessoa não deixou usar o microfone; "sem": este iPhone não passa a fala para texto; "parou": ela desistiu antes de começar.
    func ouvir(ditando: Bool) async -> String {
        pedidoDeOuvir += 1
        fala.calar()
        voz.pausa = ditando ? 4 : 1.5   // quem dita para um pouco para pensar
        UIApplication.shared.isIdleTimerDisabled = true   // numa conversa por voz ninguém toca na tela, e ela se apagaria no meio
        let este = pedidoDeOuvir
        guard voz.tem else { return "sem" }
        if !voz.permitida { guard await voz.pedir() else { return "negado" } }   // na primeira vez, o iPhone pergunta; com o sim, já começa
        await esperarOLeitor()
        guard este == pedidoDeOuvir else { return "parou" }
        if voz.comecar() { return "ouvindo" }
        try? await Task.sleep(nanoseconds: 400_000_000)   // a janela da permissão ainda estava saindo da frente
        guard este == pedidoDeOuvir else { return "parou" }
        return voz.comecar() ? "ouvindo" : "sem"
    }

    /// A pessoa desistiu: nada do que foi dito chega à tela.
    func calar() {
        pedidoDeOuvir += 1
        voz.cancelar()
        UIApplication.shared.isIdleTimerDisabled = false
    }

    func dizer(_ texto: String) {
        voz.cancelar()
        UIApplication.shared.isIdleTimerDisabled = true
        fala.dizer(texto)
    }

    /// Com o VoiceOver, a pergunta só começa depois que ele acaba de ler: senão, o telefone ouviria a voz dele.
    private func esperarOLeitor() async {
        guard UIAccessibility.isVoiceOverRunning else { return }
        try? await Task.sleep(nanoseconds: 1_500_000_000)
        leu = false
        UIAccessibility.post(notification: .announcement, argument: "Pode falar")
        for _ in 1...50 where !leu { try? await Task.sleep(nanoseconds: 100_000_000) }
    }
    @objc private func acabouDeLer() { leu = true }

    @objc private func saiu() {
        guard voz.ouvindo || fala.dizendo else { return }
        fala.calar()
        calar()
        contar(["o": "fim", "texto": ""])
    }

    /// O que a voz fez, para a tela (../src/ouvir.js). Só para as do aplicativo: o site não fica sabendo.
    private func contar(_ recado: [String: Any]) {
        guard pagina.url?.scheme == Site.esquema, let d = try? JSONSerialization.data(withJSONObject: recado), let j = String(data: d, encoding: .utf8) else { return }
        pagina.evaluateJavaScript("dispatchEvent(new CustomEvent('voz', { detail: \(j) }))")
    }

    func tabBar(_ b: UITabBar, didSelect item: UITabBarItem) {
        let url = pagina.url, aba = Aba(rawValue: item.tag)!
        // Enviar e Conversar não são um lugar: a marca volta para onde a pessoa está. Nos outros, ela muda com o endereço.
        if aba == .enviar || aba == .conversar { mudou(url?.absoluteString ?? "") }
        switch aba {
        case .inicio: abrir(Site.local("inicio"))
        case .mapa: abrir(Site.local("mapa"))
        case .conversar: conversar()
        case .ajustes: abrir(Site.local("ajustes"))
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
