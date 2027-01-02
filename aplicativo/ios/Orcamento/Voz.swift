import AVFoundation
import Speech

/// Escuta o que a pessoa fala e passa para texto, no próprio iPhone: o som não é gravado nem sai do telefone. Desligado junto com o ajudante (../src/ligado.js).
/// Só existe na montagem que tem no Info.plist as duas frases do pedido (microfone e fala): sem elas o iPhone fecharia o aplicativo, e com elas a loja mostra o pedido.
@MainActor
final class Voz: NSObject {
    /// O texto até agora, e se acabou.
    var ouviu: ((String, Bool) -> Void)?
    /// A força do som, de 0 a 1, umas dez vezes por segundo.
    var nivel: ((Double) -> Void)?
    /// Quanto silêncio, em segundos, quer dizer que a pessoa terminou.
    var pausa: TimeInterval = 1.5
    private let motor = AVAudioEngine()
    private let reconhece = SFSpeechRecognizer(locale: Locale(identifier: "pt-BR"))
    private var pedido: SFSpeechAudioBufferRecognitionRequest?
    private var tarefa: SFSpeechRecognitionTask?
    private var silencio: Timer?
    private var texto = ""
    private var antes = ""
    private var vez = 0
    private(set) var ouvindo = false

    /// Este iPhone passa a fala para texto sem mandar o som para fora?
    var tem: Bool {
        #if DEBUG
        if Voz.deTeste != nil { return true }
        #endif
        return ["NSMicrophoneUsageDescription", "NSSpeechRecognitionUsageDescription"].allSatisfy { Bundle.main.object(forInfoDictionaryKey: $0) != nil } && reconhece?.supportsOnDeviceRecognition == true
    }
    var permitida: Bool {
        #if DEBUG
        if Voz.deTeste != nil { return true }
        #endif
        return SFSpeechRecognizer.authorizationStatus() == .authorized && AVAudioSession.sharedInstance().recordPermission == .granted
    }

    #if DEBUG
    /// O iPhone simulado não sabe ouvir: com "-voz-de-teste", a frase que vem depois chega como se alguém a falasse. Vazia, ninguém falou.
    private static let deTeste: [String]? = { let a = ProcessInfo.processInfo.arguments; return a.firstIndex(of: "-voz-de-teste").map { i in i + 1 < a.count ? a[i + 1].split(separator: " ").map(String.init) : [] } }()
    private var jaFingiu = false
    private func fingir(_ frase: [String]) -> Bool {
        let palavras = jaFingiu && pausa < 2 ? [] : frase   // na conversa por voz, a frase vem uma vez só: senão ela se perguntaria sem parar
        jaFingiu = true
        vez += 1
        ouvindo = true
        texto = ""
        let minha = vez
        Task {
            try? await Task.sleep(nanoseconds: 2_500_000_000)
            for p in palavras where vez == minha && ouvindo {
                texto += (texto.isEmpty ? "" : " ") + p
                ouviu?(texto, false)
                for n in [0.4, 0.9, 0.6] { nivel?(n); try? await Task.sleep(nanoseconds: 250_000_000) }
            }
            if vez == minha, ouvindo { try? await Task.sleep(nanoseconds: 1_500_000_000) }
            if vez == minha, ouvindo { parar() }
        }
        return true
    }
    #endif

    func pedir() async -> Bool {
        guard tem else { return false }
        guard await Voz.fala() else { return false }
        return await Voz.microfone()
    }
    private nonisolated static func fala() async -> Bool { await withCheckedContinuation { c in SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0 == .authorized) } } }
    private nonisolated static func microfone() async -> Bool { await withCheckedContinuation { c in AVAudioSession.sharedInstance().requestRecordPermission { c.resume(returning: $0) } } }

    /// Para sozinha quando a pessoa fica um tempo sem falar.
    func comecar() -> Bool {
        cancelar()
        #if DEBUG
        if let frase = Voz.deTeste { return fingir(frase) }
        #endif
        guard tem, permitida, let reconhece, reconhece.isAvailable else { return false }
        let som = AVAudioSession.sharedInstance(), p = SFSpeechAudioBufferRecognitionRequest()
        p.requiresOnDeviceRecognition = true
        p.shouldReportPartialResults = true
        do {
            try som.setCategory(.record, mode: .measurement, options: .duckOthers)
            try som.setActive(true, options: .notifyOthersOnDeactivation)
            let entrada = motor.inputNode, formato = entrada.outputFormat(forBus: 0)
            guard formato.sampleRate > 0, formato.channelCount > 0 else { return false }
            pedido = p
            Voz.ligar(entrada, formato, p) { [weak self] n in Task { @MainActor in if let self, self.ouvindo { self.nivel?(n) } } }
            motor.prepare()
            try motor.start()
        } catch {
            desligar()
            return false
        }
        texto = ""
        antes = ""
        ouvindo = true
        vez += 1
        let minha = vez
        esperar(6)
        tarefa = reconhece.recognitionTask(with: p) { [weak self] r, erro in
            let dito = r?.bestTranscription.formattedString, fim = r?.isFinal ?? false
            Task { @MainActor in
                guard let self, self.vez == minha else { return }
                if let dito, !dito.isEmpty, self.antes + dito != self.texto {
                    if Voz.recomecou(de: String(self.texto.dropFirst(self.antes.count)), para: dito) { self.antes = self.texto + " " }
                    self.texto = self.antes + dito
                    self.ouviu?(self.texto, false)
                    if self.ouvindo { self.esperar(self.pausa) }
                }
                if fim || erro != nil { self.acabar() }
            }
        }
        return true
    }

    /// O som chega em outra linha de execução: por isso fica fora da principal.
    private nonisolated static func ligar(_ entrada: AVAudioInputNode, _ formato: AVAudioFormat, _ p: SFSpeechAudioBufferRecognitionRequest, _ nivel: @escaping @Sendable (Double) -> Void) {
        entrada.installTap(onBus: 0, bufferSize: 4096, format: formato) { b, _ in
            p.append(b)
            guard let som = b.floatChannelData?[0], b.frameLength > 0 else { return }
            var soma: Float = 0
            for i in 0..<Int(b.frameLength) { soma += som[i] * som[i] }
            nivel(min(1, max(0, (10 * log10(Double(soma) / Double(b.frameLength) + 1e-9) + 55) / 35)))   // de -55 dB, o silêncio, a -20
        }
    }

    /// Depois de uma pausa, o iPhone às vezes recomeça o texto do zero, sem o que já tinha ouvido. Uma correção nunca encurta tanto.
    static func recomecou(de velho: String, para novo: String) -> Bool { velho.count >= 8 && novo.count * 2 < velho.count }

    private func esperar(_ segundos: TimeInterval) {
        silencio?.invalidate()
        silencio = Timer.scheduledTimer(withTimeInterval: segundos, repeats: false) { [weak self] _ in Task { @MainActor in self?.parar() } }
    }

    /// A pessoa terminou: as últimas palavras ainda podem chegar.
    func parar() {
        guard ouvindo else { return }
        desligar()
        let minha = vez
        Task { try? await Task.sleep(nanoseconds: 1_200_000_000); if self.vez == minha { self.acabar() } }
    }

    private func acabar() {
        desligar()
        vez += 1
        tarefa?.cancel()
        tarefa = nil
        ouviu?(texto, true)
    }

    func cancelar() {
        guard ouvindo || tarefa != nil else { return }
        desligar()
        vez += 1
        tarefa?.cancel()
        tarefa = nil
    }

    private func desligar() {
        silencio?.invalidate()
        if motor.isRunning { motor.stop() }
        if pedido != nil { motor.inputNode.removeTap(onBus: 0) }
        pedido?.endAudio()
        pedido = nil
        if ouvindo {
            let som = AVAudioSession.sharedInstance()
            try? som.setActive(false, options: .notifyOthersOnDeactivation)
            try? som.setCategory(.soloAmbient)   // a de gravar calaria o "Ouvir" da resposta
        }
        ouvindo = false
    }
}
