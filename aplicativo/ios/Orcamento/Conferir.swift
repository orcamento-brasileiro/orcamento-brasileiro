import BackgroundTasks
import UserNotifications

/// Baixa o arquivo da cidade escolhida e avisa se chegou algo novo. É o próprio aparelho que confere: o site não sabe quem usa o aplicativo nem
/// que cidade cada um escolheu.
///
/// O iPhone decide quando deixa conferir com o aplicativo fechado: para quem abre pouco, pode demorar dias. Por isso ele confere também ao ser
/// aberto, se já passou um dia.
enum Conferir {
    static let guardado = UserDefaults(suiteName: "avisos")!
    private static let tarefa = "br.com.orcamentobrasileiro.app.conferir"
    private static let dia: TimeInterval = 24 * 3600
    private static let maiorArquivo = 1_000_000

    static var ligado: Bool { guardado.bool(forKey: "emendas") || guardado.bool(forKey: "contas") }

    /// Tem de ser chamado antes de o aplicativo terminar de abrir.
    static func registrar() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: tarefa, using: .main) { t in
            marcar()
            let trabalho = Task {
                await conferir()
                t.setTaskCompleted(success: !Task.isCancelled)
            }
            t.expirationHandler = { trabalho.cancel() }
        }
    }

    /// Pede ao iPhone a próxima conferida, um dia depois da última.
    static func marcar() {
        BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: tarefa)
        guard ligado else { return }
        let pedido = BGAppRefreshTaskRequest(identifier: tarefa)
        pedido.earliestBeginDate = max(Date(), ultima.addingTimeInterval(dia))
        try? BGTaskScheduler.shared.submit(pedido)
    }

    static func seFazUmDia() async {
        if ligado, Date().timeIntervalSince(ultima) >= dia { await conferir() }
    }

    private static var ultima: Date { guardado.object(forKey: "conferiu") as? Date ?? .distantPast }

    static func conferir() async {
        guard ligado, let ibge = guardado.string(forKey: "ibge"), let base = guardado.string(forKey: "base") else { return }
        let hoje = ISO8601DateFormatter.string(from: Date(), timeZone: .current, formatOptions: .withFullDate)
        guard let url = URL(string: "\(base)/\(ibge).json?d=\(hoje)"),
              let (dados, resposta) = try? await URLSession.shared.data(for: URLRequest(url: url, timeoutInterval: 20)),
              (resposta as? HTTPURLResponse)?.statusCode == 200, dados.count <= maiorArquivo else { return }
        guardado.set(Date(), forKey: "conferiu")
        guard let doc = try? JSONSerialization.jsonObject(with: dados) as? Novidade.Doc, doc["ibge"] as? String == ibge,
              guardado.string(forKey: "ibge") == ibge, let resumo = try? Novidade.resumo(doc),
              let paraGuardar = try? JSONSerialization.data(withJSONObject: resumo) else { return }   // arquivo estragado: fica para amanhã
        guard let visto = guardado.data(forKey: "visto").flatMap({ try? JSONSerialization.jsonObject(with: $0) as? Novidade.Doc }), visto["ibge"] as? String == ibge else {
            guardado.set(paraGuardar, forKey: "visto")   // a primeira vez só marca o ponto de partida
            return
        }
        // No máximo um aviso por semana. O que chegar nesse meio-tempo entra na conta do próximo.
        if let avisou = guardado.object(forKey: "avisou") as? Date, (0..<7 * dia).contains(Date().timeIntervalSince(avisou)) { return }
        guard let n = try? Novidade.comparar(visto, doc, emendas: guardado.bool(forKey: "emendas"), contas: guardado.bool(forKey: "contas")), await mostrar(n) else { return }
        guardado.set(paraGuardar, forKey: "visto")
        guardado.set(Date(), forKey: "avisou")
    }

    #if DEBUG
    /// Só na versão de teste: esquece o último mês já visto e confere na hora, para o aviso dele aparecer com os dados de verdade.
    static func testarAviso() async {
        guard let dados = guardado.data(forKey: "visto"), var visto = try? JSONSerialization.jsonObject(with: dados) as? Novidade.Doc,
              var meses = visto["meses"] as? Novidade.Doc, let ultimo = meses.keys.max() else { return }
        meses[ultimo] = nil
        visto["meses"] = meses
        guardado.set(try? JSONSerialization.data(withJSONObject: visto), forKey: "visto")
        guardado.removeObject(forKey: "avisou")
        await conferir()
    }
    #endif

    static func deixa() async -> Bool {
        let s = await UNUserNotificationCenter.current().notificationSettings().authorizationStatus
        return s == .authorized || s == .provisional
    }

    /// Mostra o aviso; devolve false quando o aparelho não deixa.
    private static func mostrar(_ n: Novidade) async -> Bool {
        guard await deixa() else { return false }
        let c = UNMutableNotificationContent()
        c.title = n.titulo
        c.body = n.texto
        c.sound = .default
        c.userInfo = ["rota": n.rota]
        return (try? await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "novidade", content: c, trigger: nil))) != nil
    }
}
