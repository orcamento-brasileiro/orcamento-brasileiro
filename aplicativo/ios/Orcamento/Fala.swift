import AVFoundation

/// Lê a resposta em voz alta, com a voz do próprio iPhone: o texto não sai do telefone. Desligado junto com o ajudante (../src/ligado.js).
@MainActor
final class Fala: NSObject, AVSpeechSynthesizerDelegate {
    /// Leu até o fim. Quem manda calar não recebe este recado.
    var acabou: (() -> Void)?
    private(set) var dizendo = false
    private let leitor = AVSpeechSynthesizer()
    private var daVez: AVSpeechUtterance?

    override init() {
        super.init()
        leitor.delegate = self
    }

    /// A melhor voz em português do Brasil que a pessoa tem. As melhores ("Aprimorada" e "Premium") se baixam nos ajustes do iPhone; sem nenhuma, a de sempre.
    static func melhor(_ vozes: [AVSpeechSynthesisVoice] = AVSpeechSynthesisVoice.speechVoices()) -> AVSpeechSynthesisVoice? {
        let boa = vozes.filter { $0.language == "pt-BR" }.max { $0.quality.rawValue < $1.quality.rawValue }
        return boa.flatMap { $0.quality == .default ? nil : $0 } ?? AVSpeechSynthesisVoice(language: "pt-BR")
    }

    func dizer(_ texto: String) {
        calar()
        guard !texto.isEmpty else { acabou?(); return }
        let som = AVAudioSession.sharedInstance()
        try? som.setCategory(.playback, mode: .spokenAudio, options: .duckOthers)
        try? som.setActive(true)
        let u = AVSpeechUtterance(string: texto)
        u.voice = Fala.melhor()
        daVez = u
        dizendo = true
        leitor.speak(u)
    }

    func calar() {
        guard dizendo else { return }
        daVez = nil
        leitor.stopSpeaking(at: .immediate)
        soltar()
    }

    private func soltar() {
        dizendo = false
        let som = AVAudioSession.sharedInstance()
        try? som.setActive(false, options: .notifyOthersOnDeactivation)
        try? som.setCategory(.soloAmbient)
    }

    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        let qual = ObjectIdentifier(u)
        Task { @MainActor in
            guard let daVez, ObjectIdentifier(daVez) == qual else { return }
            self.daVez = nil
            soltar()
            acabou?()
        }
    }
}
