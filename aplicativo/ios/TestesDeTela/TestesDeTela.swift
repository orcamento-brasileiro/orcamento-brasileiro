import CoreLocation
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
    /// No meio do botão, como um dedo: o círculo cobre o lugar dele na barra, e o tap() do teste procuraria um canto livre, que já é do Mapa.
    private func tocarEmConversar() { app.tabBars.buttons["Conversar"].coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }

    // Os testes rodam em ordem alfabética, e este precisa do aplicativo recém-instalado: os que escolhem cidade têm nome que vem depois.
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

        // As abas trocam o lugar, e os Ajustes abrem e voltam. Sem os números da cidade no servidor, as telas dizem que não deu para abrir.
        ver("Tudo sobre Uberlândia")
        pagina.links["Minas Gerais"].tap()
        ver("Tudo sobre o estado")
        foto("05-estado")
        pagina.links["Ajustes"].tap()
        ver("O que vem primeiro no Início")
        foto("05-ajustes")
        aba("Início")
        ver("Tudo sobre Uberlândia")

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
        // As emendas da cidade, dentro do aplicativo, e não o Início, que é o que tem os Ajustes. Sem os números dela no servidor, a tela diz que não deu para abrir "os números de Uberlândia".
        sleep(4)
        wait(for: [expectation(for: NSPredicate(format: "exists == false"), evaluatedWith: pagina.links["Ajustes"])], timeout: 30)
        ver("Uberlândia")
        foto("07-toque-no-aviso")
    }

    /// As perguntas de um assunto passam sozinhas, com o dedo ou pelo nome da próxima, no pé, sem a barra de baixo. Roda por último, pela ordem do nome: o primeiro uso precisa do aplicativo recém-instalado.
    /// O arrasto da beirada se confere à mão no simulador: o do XCTest o iPhone não reconhece como vindo da beirada.
    func testVaiDeLado() throws {
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 30) {
            comecar()
            ver("Começar pelo Brasil inteiro").tap()
        }
        // Quem tem uma cidade escolhida vê as abas; quem começou pelo Brasil já está nele.
        let brasil = pagina.links["Brasil"].firstMatch, assunto = pagina.links["Dívida"].firstMatch
        if brasil.waitForExistence(timeout: 5) { brasil.tap() }
        try XCTSkipUnless(assunto.waitForExistence(timeout: 20), "sem os números do governo federal no servidor, não há perguntas")
        ver("Tudo sobre o governo federal")
        assunto.tap()
        pagina.links.matching(NSPredicate(format: "label ENDSWITH '?' OR label CONTAINS '? '")).firstMatch.tap()

        let passos = pagina.images.matching(NSPredicate(format: "label BEGINSWITH 'Pergunta '")).firstMatch
        XCTAssertTrue(passos.waitForExistence(timeout: 15), "não abriu uma pergunta")
        func naPergunta(_ n: Int, espera: TimeInterval = 8, linha: UInt = #line) {
            wait(for: [expectation(for: NSPredicate(format: "label BEGINSWITH %@", "Pergunta \(n) de"), evaluatedWith: passos)], timeout: espera)
            XCTAssertTrue(passos.label.hasPrefix("Pergunta \(n) de"), "devia estar na pergunta \(n): \(passos.label)", line: linha)
        }
        func dedo(_ de: CGFloat, _ ate: CGFloat, y: CGFloat = 0.3) {
            let a = app.coordinate(withNormalizedOffset: CGVector(dx: de, dy: y)), b = app.coordinate(withNormalizedOffset: CGVector(dx: ate, dy: y))
            a.press(forDuration: 0.02, thenDragTo: b, withVelocity: .default, thenHoldForDuration: 0)
            sleep(1)
        }
        naPergunta(1)
        foto("20-pergunta-1")
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "nas perguntas, as ações delas ficam no lugar da barra")
        if pagina.buttons["Passar sozinha"].firstMatch.exists { pagina.buttons["Passar sozinha"].firstMatch.tap() }   // o aparelho lembra: um teste que parou no meio deixou parado
        naPergunta(2, espera: 40)   // ninguém tocou: o tempo de ler é de 25 segundos, no máximo
        pagina.buttons["Parar de passar sozinha"].firstMatch.tap()
        XCTAssertTrue(pagina.buttons["Passar sozinha"].firstMatch.waitForExistence(timeout: 5), "o botão de parar não parou")
        dedo(0.2, 0.9)
        naPergunta(1)
        dedo(0.85, 0.15)
        naPergunta(2)
        foto("21-pergunta-2")
        dedo(0.85, 0.15)
        naPergunta(3)
        dedo(0.2, 0.9)
        naPergunta(2)
        dedo(0.2, 0.9)
        naPergunta(1)
        pagina.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Próxima: '")).firstMatch.tap()
        naPergunta(2)
        pagina.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Anterior: '")).firstMatch.tap()
        naPergunta(1)
        sleep(1)
        pagina.buttons["Passar sozinha"].firstMatch.tap()
        // O último toque, no alto, volta ao assunto, com as perguntas dele.
        pagina.buttons["A dívida do governo federal"].firstMatch.tap()
        XCTAssertTrue(passos.waitForNonExistence(timeout: 8), "voltar, no alto, tem de sair das perguntas")
        XCTAssertTrue(app.tabBars.firstMatch.isHittable, "de volta à lista, a barra aparece de novo")
        foto("22-de-volta-ao-assunto")
    }

    /// O mapa do dinheiro: as abas levam o mapa de um lugar a outro, os dedos arrastam e aproximam, e a folha de baixo sobe com a lista.
    func testUsarOMapaDoDinheiro() throws {
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 30) {
            comecar()
            ver("Começar pelo Brasil inteiro").tap()
        }
        ver("Tudo sobre")
        foto("40-inicio")
        aba("Mapa")
        let procurar = pagina.buttons["Procurar um lugar"].firstMatch, lista = pagina.buttons["Abrir a lista"].firstMatch
        try XCTSkipUnless(procurar.waitForExistence(timeout: 20), "sem os números do mapa no servidor, não há mapa")
        XCTAssertTrue(app.tabBars.firstMatch.isHittable, "no mapa, a barra de baixo continua")
        foto("41-mapa")
        let meio = pagina.coordinate(withNormalizedOffset: CGVector(dx: 0.45, dy: 0.4))
        meio.tap()
        ver("de cada R$")
        foto("42-estado")
        meio.press(forDuration: 0.05, thenDragTo: pagina.coordinate(withNormalizedOffset: CGVector(dx: 0.6, dy: 0.3)))
        pagina.pinch(withScale: 3, velocity: 2)
        sleep(2)
        foto("43-aproximado")
        lista.tap()
        ver("As cidades d")   // "de", "do" ou "da"
        foto("44-lista")
        pagina.buttons["Fechar a lista"].firstMatch.tap()
        procurar.tap()
        app.typeText("Santos")
        pagina.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Santos'")).firstMatch.tap()
        ver("Santos")
        sleep(2)
        foto("45-santos")
    }

    /// Apontar um problema pelo mapa: o que viu, onde está (com a pergunta do iPhone), o endereço escrito com o teclado aberto, e o texto pronto.
    @available(iOS 16.4, *)   // dizer ao simulador onde ele está
    func testUsarOApontar() {
        XCUIDevice.shared.location = XCUILocation(location: CLLocation(latitude: -18.9177, longitude: -48.2620))   // uma rua de Uberlândia
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 20) {
            comecar()
            let busca = pagina.descendants(matching: .any).matching(NSPredicate(format: "elementType IN {%d, %d}", XCUIElement.ElementType.searchField.rawValue, XCUIElement.ElementType.textField.rawValue)).firstMatch
            busca.tap()
            busca.typeText("Uberlândia")
            pagina.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Uberlândia'")).firstMatch.tap()
            ver("Agora não").tap()
        }
        ver("Tudo sobre")
        aba("Participar")
        ver("Apontar um problema").tap()
        ver("O que você viu?")
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "a barra de baixo devia sumir")
        let onde = pagina.buttons["Usar onde estou"]
        XCTAssertTrue(onde.waitForExistence(timeout: 30), "o mapa das ruas não abriu")
        foto("30-o-que-viu")
        onde.tap()
        let deixar = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons.matching(NSPredicate(format: "label CONTAINS 'Durante' OR label CONTAINS 'While'")).firstMatch
        if deixar.waitForExistence(timeout: 6) { deixar.tap() }
        sleep(4)
        foto("31-onde-estou")
        ver("Rua e calçada").tap()
        ver("Buraco na rua").tap()
        ver("Perto de")
        sleep(2)
        foto("32-onde-e")
        pagina.buttons.matching(NSPredicate(format: "label CONTAINS 'Corrigir' OR label CONTAINS 'Perto de'")).firstMatch.tap()
        ver("Qual é o endereço?")
        let campo = pagina.textFields.firstMatch
        campo.tap()
        campo.typeText(", 210")
        foto("33-endereco-com-teclado")
        XCTAssertTrue((campo.value as? String ?? "").hasSuffix(", 210"), "o que se escreve entra no fim da rua")
        let segue = pagina.buttons["Continuar"]
        XCTAssertTrue(segue.isHittable, "o teclado cobriu o botão")
        segue.tap()
        ver("Tem uma foto?")
        foto("34-foto")
        pagina.buttons["Sem foto"].tap()
        ver("O seu texto está pronto")
        ver("O endereço é:")
        foto("35-texto")
        pagina.buttons["Copiar o texto"].tap()
        ver("Agora mande para a ouvidoria")
        foto("36-copiado")
    }

    /// "Conversar": um toque, sem segurar, abre a conversa já ouvindo; a resposta vem quando a pessoa se cala, é lida em voz alta, e o iPhone volta a ouvir. A conversa fica sempre na tela. Só na cópia que tem a conversa ligada (README.md, "O que está desligado").
    func testUsarOConversar() throws {
        app.launchArguments = ["-voz-de-teste", "Quanto vai para a saúde?"]
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 15) {
            comecar()
            ver("Começar pelo Brasil inteiro").tap()
        }
        ver("Tudo sobre")
        let conversar = app.tabBars.buttons["Conversar"]
        try XCTSkipUnless(conversar.waitForExistence(timeout: 5), "a conversa está desligada nesta cópia")
        XCTAssertEqual(app.tabBars.buttons.allElementsBoundByIndex.map(\.label), ["Início", "Mapa", "Conversar", "Ajustes", "Participar"])
        XCTAssertFalse(pagina.links["Ajustes"].exists, "os Ajustes desceram para a barra")
        sleep(3)
        foto("60-inicio")
        aba("Ajustes")
        ver("O que vem primeiro no Início")
        XCTAssertTrue(app.tabBars.buttons["Ajustes"].isSelected)
        foto("61-ajustes")
        aba("Mapa")
        sleep(3)
        foto("62-mapa")

        tocarEmConversar()
        ver("O que você quer saber?", espera: 5)
        ver("Pode falar", espera: 5)
        foto("63-abre-ouvindo")
        ver("Respondendo", espera: 60)   // ninguém tocou em mais nada
        XCTAssertFalse(app.tabBars.firstMatch.isHittable, "na conversa, a barra dá lugar ao campo")
        sleep(3)
        foto("65-resposta")
        pagina.buttons["Interromper e falar"].tap()
        ver("Pode falar", espera: 5)
        XCTAssertTrue(pagina.staticTexts["Quanto vai para a saúde?"].exists, "a conversa continua na tela")
        pagina.buttons["Encerrar a voz"].tap()
        pagina.buttons["Ditar a pergunta"].tap()
        XCTAssertTrue(pagina.textFields["A sua pergunta"].waitForExistence(timeout: 20), "o que foi ditado não voltou para o campo")
        XCTAssertEqual(pagina.textFields["A sua pergunta"].value as? String, "Quanto vai para a saúde?")
        foto("65-ditado")
        pagina.textFields["A sua pergunta"].tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5), "o teclado não abriu")
        foto("66-escrever")
        pagina.buttons["Fechar"].firstMatch.tap()
        XCTAssertTrue(app.tabBars.buttons["Mapa"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.tabBars.buttons["Mapa"].isSelected, "fechar volta para onde a pessoa estava")

        // Ninguém falou.
        app.terminate()
        app.launchArguments = ["-voz-de-teste"]
        app.launch()
        ver("Tudo sobre")
        tocarEmConversar()
        ver("Não ouvi nada.", espera: 15)
        foto("67-nao-ouvi")
        pagina.buttons["Falar"].tap()
        ver("Pode falar", espera: 5)
        pagina.buttons["Fechar"].firstMatch.tap()
        ver("Tudo sobre")

        // Numa página do site, Enviar toma o lugar dos Ajustes, e fechar volta para ela.
        aba("Ajustes")
        pagina.links.matching(NSPredicate(format: "label CONTAINS 'Mais no site'")).firstMatch.tap()
        verDoSite("O governo federal")
        XCTAssertEqual(app.tabBars.buttons.allElementsBoundByIndex.map(\.label), ["Início", "Mapa", "Conversar", "Enviar", "Participar"])
        foto("68-no-site")
        tocarEmConversar()
        ver("O que você quer saber?", espera: 10)
        pagina.buttons["Fechar"].firstMatch.tap()
        verDoSite("O governo federal")

        aba("Início")
        ver("Tudo sobre")
        XCUIDevice.shared.orientation = .landscapeLeft
        sleep(2)
        foto("69-deitado")
        tocarEmConversar()
        ver("O que você quer saber?", espera: 5)
        foto("70-deitado-ouvindo")
        XCUIDevice.shared.orientation = .portrait
    }

    func testSite() {
        app.launch()
        if pagina.buttons["Começar"].waitForExistence(timeout: 30) {
            comecar()
            ver("Começar pelo Brasil inteiro").tap()
        }
        ver("Tudo sobre")   // o governo federal ou, se o outro teste já escolheu uma, a cidade
        sleep(4)
        foto("10-inicio")
        XCTAssertFalse(app.tabBars.buttons["Enviar"].exists, "Enviar só aparece nas páginas do site")

        aba("Mapa")
        sleep(4)
        foto("11-mapa")
        aba("Participar")
        ver("Participar")
        foto("12-participar")
        aba("Início")
        ver("Tudo sobre")
        pagina.links["Ajustes"].tap()
        ver("Mais no site")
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
        ver("Tudo sobre")
        foto("14-de-volta")

        XCUIDevice.shared.orientation = .landscapeLeft
        sleep(2)
        foto("15-deitado")
        XCUIDevice.shared.orientation = .portrait
    }
}
