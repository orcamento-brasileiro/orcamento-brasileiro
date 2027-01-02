import UIKit

/// Uma onda de voz, num círculo verde: é o botão de "Conversar", que sobe do centro da barra de baixo. A barra do iPhone não tem um botão assim: este fica por cima do lugar do meio dela, que tem só o nome.
/// O leitor de tela encontra o lugar da barra, na ordem dos outros, e não este.
final class BotaoDoMeio: UIButton {
    /// Quanto o círculo passa do alto da barra.
    static let sobe: CGFloat = 26
    /// Do tamanho dos desenhos da barra.
    static let vazio = UIGraphicsImageRenderer(size: CGSize(width: 26, height: 24)).image { _ in }
    /// Com o telefone deitado, a barra é baixa e o nome fica ao lado do desenho: o círculo diminui e cabe no lugar dele.
    static let deitado: CGFloat = 0.55
    private let circulo = UIView()
    private static let verde = UIColor(red: 0x0E / 255, green: 0x6B / 255, blue: 0x3B / 255, alpha: 1), tocado = UIColor(red: 0x0A / 255, green: 0x52 / 255, blue: 0x2A / 255, alpha: 1)
    /// O mesmo desenho de ../src/escuta.js (ONDA), num quadro de 24 por 24, com o traço mais grosso.
    static let onda = UIGraphicsImageRenderer(size: CGSize(width: 34, height: 34)).image { c in
        c.cgContext.scaleBy(x: 34 / 24, y: 34 / 24)
        UIColor.white.setStroke()
        let traco = UIBezierPath(), metades: [CGFloat] = [1.5, 4.5, 8, 4.5, 1.5]
        for (i, m) in metades.enumerated() {
            let x = 4 + CGFloat(i) * 4
            traco.move(to: CGPoint(x: x, y: 12 - m))
            traco.addLine(to: CGPoint(x: x, y: 12 + m))
        }
        traco.lineWidth = 2.3
        traco.lineCapStyle = .round
        traco.stroke()
    }

    init() {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        isAccessibilityElement = false
        let desenho = UIImageView(image: Self.onda)
        circulo.backgroundColor = Self.verde
        circulo.layer.cornerRadius = 29
        circulo.layer.shadowColor = UIColor.black.cgColor
        circulo.layer.shadowOpacity = 0.2
        circulo.layer.shadowRadius = 5
        circulo.layer.shadowOffset = CGSize(width: 0, height: 1)
        circulo.layer.shadowPath = UIBezierPath(ovalIn: CGRect(x: 0, y: 0, width: 58, height: 58)).cgPath
        circulo.isUserInteractionEnabled = false
        circulo.addSubview(desenho)
        addSubview(circulo)
        for v in [circulo, desenho] { v.translatesAutoresizingMaskIntoConstraints = false }
        NSLayoutConstraint.activate([
            circulo.topAnchor.constraint(equalTo: topAnchor), circulo.centerXAnchor.constraint(equalTo: centerXAnchor), circulo.widthAnchor.constraint(equalToConstant: 58), circulo.heightAnchor.constraint(equalToConstant: 58),
            desenho.centerXAnchor.constraint(equalTo: circulo.centerXAnchor), desenho.centerYAnchor.constraint(equalTo: circulo.centerYAnchor),
        ])
    }
    /// O nome de um lugar da barra, onde o iPhone o escreveu.
    static func nome(_ texto: String, em v: UIView) -> UILabel? {
        if let l = v as? UILabel, l.text == texto, !l.isHidden, l.bounds.width > 0 { return l }
        for s in v.subviews { if let l = nome(texto, em: s) { return l } }
        return nil
    }
    /// O centro do círculo, que fica no alto do botão.
    static let centro: CGFloat = 29
    func encolher(_ sim: Bool) { circulo.transform = sim ? CGAffineTransform(scaleX: Self.deitado, y: Self.deitado) : .identity }
    required init?(coder: NSCoder) { nil }

    override var isHighlighted: Bool { didSet { circulo.backgroundColor = isHighlighted ? Self.tocado : Self.verde } }
}
