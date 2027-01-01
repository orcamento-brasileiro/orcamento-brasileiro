import XCTest

/// Usa o aplicativo como uma pessoa usaria, num simulador, com o site que está no ar. Cada tela fica guardada em imagem no resultado do teste.
final class TestesDeTela: XCTestCase {
    private let app = XCUIApplication()
    private var pagina: XCUIElement { app.webViews.firstMatch }

    override func setUp() { continueAfterFailure = false }

    private func foto(_ nome: String) {
        sleep(1)   // o texto já existe antes de a tela terminar de se desenhar
        let f = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        f.name = nome
        f.lifetime = .keepAlways
        add(f)
    }

    /// Este texto em qualquer parte da página: "Uberlândia" também acha "Sua cidade Uberlândia".
    private func com(_ texto: String) -> XCUIElement {
        pagina.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", texto)).firstMatch
    }

    @discardableResult
    private func ver(_ texto: String, espera: TimeInterval = 20, linha: UInt = #line) -> XCUIElement {
        let e = com(texto)
        XCTAssertTrue(e.waitForExistence(timeout: espera), "não apareceu: \(texto)", line: linha)
        return e
    }

    /// Espera uma página do site. O aplicativo desiste dela em 10 segundos (Tela.espera), e a máquina do GitHub às vezes leva mais que isso na
    /// primeira: toca em "Tentar de novo", como uma pessoa faria. São três toques no máximo; o site que não abre nunca continua sendo uma falha.
    private func verDoSite(_ texto: String, linha: UInt = #line) {
        let e = com(texto), deNovo = pagina.buttons["Tentar de novo"]
        for vez in 1...3 {
            if e.waitForExistence(timeout: 15) { return }
            guard deNovo.exists else { continue }
            foto("sem-rede-\(vez)")
            deNovo.tap()
        }
        XCTAssertTrue(e.waitForExistence(timeout: 15), "a página do site não abriu, nem tentando de novo: não apareceu \(texto)", line: linha)
    }

    /// Sai das boas-vindas. No primeiro uso do simulador, a página demora a ficar pronta e um toque pode se perder: toca de novo até a tela mudar.
    private func comecar() {
        let cidade = pagina.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'Qual é a sua cidade'")).firstMatch
        for _ in 1...5 where !cidade.exists {
            if pagina.buttons["Começar"].exists { pagina.buttons["Começar"].tap() }
            _ = cidade.waitForExistence(timeout: 12)
        }
        XCTAssertTrue(cidade.exists, "o botão Começar não abriu a escolha da cidade")
    }

    private func aba(_ nome: String) { app.tabBars.buttons[nome].tap() }

    func testPrimeiraVezEAviso() {
        app.launch()
        ver("Dinheiro público é de todos.", espera: 60)
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "a barra não aparece nas boas-vindas")
        foto("01-boas-vindas")
        comecar()

        let campo = pagina.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {%d, %d}", XCUIElement.ElementType.searchField.rawValue, XCUIElement.ElementType.textField.rawValue)).firstMatch
        campo.tap()
        campo.typeText("Uberlândia")
        let cidade = pagina.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Uberlândia'")).firstMatch
        XCTAssertTrue(cidade.waitForExistence(timeout: 20), "Uberlândia não apareceu na busca")
        foto("02-cidade")
        cidade.tap()

        ver("Quer receber avisos de Uberlândia?")
        foto("03-avisos")
        pagina.buttons["Ligar os avisos"].tap()
        let aparelho = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let permissao = aparelho.alerts.firstMatch
        XCTAssertTrue(permissao.waitForExistence(timeout: 15), "o iPhone não perguntou se pode avisar")
        foto("04-permissao")
        permissao.buttons.element(boundBy: 1).tap()   // Não Permitir | Permitir
        ver("Uberlândia")
        XCTAssertTrue(app.tabBars.firstMatch.waitForExistence(timeout: 5))
        foto("05-inicio")

        // Um assunto abre a folha com os três lugares, e fechar volta ao Início.
        pagina.links["Saúde"].tap()
        let fechar = pagina.buttons["Fechar"]
        XCTAssertTrue(fechar.waitForExistence(timeout: 20), "a folha do assunto não abriu")
        ver("Minas Gerais")
        foto("05-saude")
        fechar.tap()
        ver("Escolha um assunto")

        // O aviso, com os dados de verdade: a versão de teste esquece o último mês visto, e ele volta como novidade.
        sleep(8)   // a primeira conferida, que só marca o ponto de partida
        app.terminate()
        app.launchArguments = ["-testar-aviso"]
        app.launch()
        let aviso = aparelho.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'Uberlândia' AND label CONTAINS 'emenda'")).firstMatch
        // Na máquina do GitHub, o aviso já levou 48 segundos para descer.
        XCTAssertTrue(aviso.waitForExistence(timeout: 150), "o aviso não apareceu")
        foto("06-aviso")
        aviso.tap()
        // As emendas da cidade, dentro do aplicativo. Sem os números dela no servidor, a tela diz que não deu para abrir "os números de Uberlândia".
        wait(for: [expectation(for: NSPredicate(format: "isSelected == true"), evaluatedWith: app.tabBars.buttons["Cidade"])], timeout: 30)
        ver("Uberlândia")
        sleep(2)
        foto("07-toque-no-aviso")
    }

    func testSite() {
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 30) {
            comecar()
            ver("Começar pelo Brasil inteiro").tap()
        }
        ver("Escolha um assunto")
        foto("10-inicio-brasil")

        // O governo federal abre dentro do aplicativo. Sem os números no servidor, a tela diz que não deu para abrir.
        pagina.links.matching(NSPredicate(format: "label BEGINSWITH 'Brasil'")).firstMatch.tap()
        sleep(4)
        foto("11-governo-federal")
        aba("Início")
        ver("Escolha um assunto")

        aba("Menu")
        ver("Mapa do dinheiro")
        foto("12-menu")
        pagina.links.matching(NSPredicate(format: "label CONTAINS 'Mais no site'")).firstMatch.tap()   // a página inicial do site com o ☰ dela aberto
        verDoSite("O governo federal")
        foto("12b-menu-do-site")

        aba("Enviar")
        let janela = app.otherElements["ActivityListView"]
        XCTAssertTrue(janela.waitForExistence(timeout: 15), "a janela de enviar não abriu")
        foto("13-enviar")
        app.swipeDown(velocity: .fast)
        if janela.exists { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08)).tap() }

        aba("Início")
        ver("Escolha um assunto")
        foto("14-de-volta")

        XCUIDevice.shared.orientation = .landscapeLeft
        sleep(2)
        foto("15-deitado")
        XCUIDevice.shared.orientation = .portrait
    }
}
