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

    /// Espera aparecer este texto em qualquer parte da página: "Uberlândia" também acha "Sua cidade Uberlândia".
    @discardableResult
    private func ver(_ texto: String, espera: TimeInterval = 20, linha: UInt = #line) -> XCUIElement {
        let e = pagina.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", texto)).firstMatch
        XCTAssertTrue(e.waitForExistence(timeout: espera), "não apareceu: \(texto)", line: linha)
        return e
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
        foto("05-para-voce")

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
        ver("Governo federal")
        foto("10-para-voce-brasil")

        ver("Página inicial do site").tap()
        ver("O governo federal", espera: 30)
        foto("11-site")
        aba("Menu")
        ver("Governo federal")
        foto("12-menu")
        aba("Menu")

        aba("Enviar")
        let janela = app.otherElements["ActivityListView"]
        XCTAssertTrue(janela.waitForExistence(timeout: 15), "a janela de enviar não abriu")
        foto("13-enviar")
        app.swipeDown(velocity: .fast)
        if janela.exists { app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08)).tap() }

        aba("Início")
        ver("Governo federal")
        foto("14-de-volta")

        XCUIDevice.shared.orientation = .landscapeLeft
        sleep(2)
        foto("15-deitado")
        XCUIDevice.shared.orientation = .portrait
    }
}
