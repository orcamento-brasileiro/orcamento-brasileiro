import UIKit

/// O círculo de "Conversar", que sobe do centro da barra de baixo. A barra do iPhone não tem um botão assim: este fica por cima do lugar do meio dela, que tem só o nome.
/// O leitor de tela encontra o lugar da barra, na ordem dos outros, e não este.
final class BotaoDoMeio: UIButton {
    /// Quanto o círculo passa do alto da barra.
    static let sobe: CGFloat = 26
    /// Do tamanho dos desenhos da barra.
    static let vazio = UIGraphicsImageRenderer(size: CGSize(width: 26, height: 24)).image { _ in }
    private let circulo = UIView()
    private static let tinta = UIColor(red: 0x1E / 255, green: 0x1D / 255, blue: 0x1A / 255, alpha: 1)

    init() {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        isAccessibilityElement = false
        let balao = UIImageView(image: UIImage(systemName: "ellipsis.bubble", withConfiguration: UIImage.SymbolConfiguration(pointSize: 23, weight: .semibold)))
        balao.tintColor = .white
        circulo.backgroundColor = Self.tinta
        circulo.layer.cornerRadius = 29
        circulo.layer.borderWidth = 3
        circulo.layer.borderColor = UIColor.white.cgColor
        circulo.isUserInteractionEnabled = false
        circulo.addSubview(balao)
        addSubview(circulo)
        for v in [circulo, balao] { v.translatesAutoresizingMaskIntoConstraints = false }
        NSLayoutConstraint.activate([
            circulo.topAnchor.constraint(equalTo: topAnchor), circulo.centerXAnchor.constraint(equalTo: centerXAnchor), circulo.widthAnchor.constraint(equalToConstant: 58), circulo.heightAnchor.constraint(equalToConstant: 58),
            balao.centerXAnchor.constraint(equalTo: circulo.centerXAnchor), balao.centerYAnchor.constraint(equalTo: circulo.centerYAnchor),
        ])
    }
    /// O nome de um lugar da barra, onde o iPhone o escreveu.
    static func nome(_ texto: String, em v: UIView) -> UILabel? {
        if let l = v as? UILabel, l.text == texto, !l.isHidden, l.bounds.width > 0 { return l }
        for s in v.subviews { if let l = nome(texto, em: s) { return l } }
        return nil
    }
    required init?(coder: NSCoder) { nil }

    override var isHighlighted: Bool { didSet { circulo.backgroundColor = isHighlighted ? UIColor(red: 0x45 / 255, green: 0x42 / 255, blue: 0x3C / 255, alpha: 1) : Self.tinta } }
}
