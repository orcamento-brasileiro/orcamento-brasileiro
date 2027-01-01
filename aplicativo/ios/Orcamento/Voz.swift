import AVFoundation
import Speech

/// Escuta o que a pessoa fala e passa para texto, no próprio iPhone: o som não é gravado nem sai do telefone. Desligado junto com o ajudante (../src/ligado.js).
/// Só existe na montagem que tem no Info.plist as duas frases do pedido (microfone e fala): sem elas o iPhone fecharia o aplicativo, e com elas a loja mostra o pedido.
@MainActor
final class Voz: NSObject {
    /// O texto até agora, e se acabou.
    var ouviu: ((String, Bool) -> Void)?
    private let motor = AVAudioEngine()
    private let reconhece = SFSpeechRecognizer(locale: Locale(identifier: "pt-BR"))
    private var pedido: SFSpeechAudioBufferRecognitionRequest?
    private var tarefa: SFSpeechRecognitionTask?
    private var silencio: Timer?
    private var texto = ""
    private var vez = 0
    private(set) var ouvindo = false

    /// Este iPhone passa a fala para texto sem mandar o som para fora?
    var tem: Bool {
        ["NSMicrophoneUsageDescription", "NSSpeechRecognitionUsageDescription"].allSatisfy { Bundle.main.object(forInfoDictionaryKey: $0) != nil } && reconhece?.supportsOnDeviceRecognition == true
    }
    var permitida: Bool { SFSpeechRecognizer.authorizationStatus() == .authorized && AVAudioSession.sharedInstance().recordPermission == .granted }

    func pedir() async -> Bool {
        guard tem else { return false }
        guard await Voz.fala() else { return false }
        return await Voz.microfone()
    }
    private nonisolated static func fala() async -> Bool { await withCheckedContinuation { c in SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0 == .authorized) } } }
    private nonisolated static func microfone() async -> Bool { await withCheckedContinuation { c in AVAudioSession.sharedInstance().requestRecordPermission { c.resume(returning: $0) } } }

    /// `sozinha`: para quando a pessoa fica um tempo sem falar. Com o dedo no botão, só quando ela solta.
    func comecar(sozinha: Bool, palavras: [String] = []) -> Bool {
        cancelar()
        guard tem, permitida, let reconhece, reconhece.isAvailable else { return false }
        let som = AVAudioSession.sharedInstance(), p = SFSpeechAudioBufferRecognitionRequest()
        p.requiresOnDeviceRecognition = true
        p.shouldReportPartialResults = true
        p.contextualStrings = palavras
        do {
            try som.setCategory(.record, mode: .measurement, options: .duckOthers)
            try som.setActive(true, options: .notifyOthersOnDeactivation)
            let entrada = motor.inputNode, formato = entrada.outputFormat(forBus: 0)
            guard formato.sampleRate > 0, formato.channelCount > 0 else { return false }
            Voz.ligar(entrada, formato, p)
            motor.prepare()
            try motor.start()
        } catch {
            desligar()
            return false
        }
        texto = ""
        pedido = p
        ouvindo = true
        vez += 1
        let minha = vez
        if sozinha { esperar(6) }
        tarefa = reconhece.recognitionTask(with: p) { [weak self] r, erro in
            let dito = r?.bestTranscription.formattedString, fim = r?.isFinal ?? false
            Task { @MainActor in
                guard let self, self.vez == minha else { return }
                if let dito, !dito.isEmpty, dito != self.texto {
                    self.texto = dito
                    self.ouviu?(dito, false)
                    if sozinha, self.ouvindo { self.esperar(1.5) }
                }
                if fim || erro != nil { self.acabar() }
            }
        }
        return true
    }

    /// O som chega em outra linha de execução: por isso fica fora da principal.
    private nonisolated static func ligar(_ entrada: AVAudioInputNode, _ formato: AVAudioFormat, _ p: SFSpeechAudioBufferRecognitionRequest) {
        entrada.installTap(onBus: 0, bufferSize: 1024, format: formato) { b, _ in p.append(b) }
    }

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
        motor.inputNode.removeTap(onBus: 0)
        pedido?.endAudio()
        pedido = nil
        if ouvindo { try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation) }
        ouvindo = false
    }
}
