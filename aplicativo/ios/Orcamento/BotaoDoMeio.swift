import UIKit

/// O logo do aplicativo, num círculo branco: é o botão de "Conversar", que sobe do centro da barra de baixo. A barra do iPhone não tem um botão assim: este fica por cima do lugar do meio dela, que tem só o nome.
/// O leitor de tela encontra o lugar da barra, na ordem dos outros, e não este.
final class BotaoDoMeio: UIButton {
    /// Quanto o círculo passa do alto da barra.
    static let sobe: CGFloat = 26
    /// Do tamanho dos desenhos da barra.
    static let vazio = UIGraphicsImageRenderer(size: CGSize(width: 26, height: 24)).image { _ in }
    /// Com o telefone deitado, a barra é baixa e o nome fica ao lado do desenho: o círculo diminui e cabe no lugar dele.
    static let deitado: CGFloat = 0.55
    private let circulo = UIView()
    private static let papel = UIColor.white, tocado = UIColor(red: 0xEF / 255, green: 0xEC / 255, blue: 0xE4 / 255, alpha: 1)
    /// O mesmo desenho de ../src/desenhos.js (MARCA): as colunas, o losango e o círculo da bandeira, num quadro de 132 por 132.
    static let logo = UIGraphicsImageRenderer(size: CGSize(width: 40, height: 40)).image { c in
        func cor(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat) { UIColor(red: r / 255, green: g / 255, blue: b / 255, alpha: 1).setFill() }
        c.cgContext.scaleBy(x: 40 / 132, y: 40 / 132)
        c.cgContext.translateBy(x: 6, y: 23)   // 6, e não 4: as colunas ficam no meio do círculo
        cor(0x00, 0x9C, 0x3B)
        let altos: [CGFloat] = [5.16, 30.96, 29.24, 24.08, 17.2, 11.18, 5.16, 0]
        for (i, y) in altos.enumerated() { UIBezierPath(roundedRect: CGRect(x: CGFloat(i) * 16, y: y, width: 12, height: 86 - y), cornerRadius: 2.5).fill() }
        cor(0xFF, 0xDF, 0x00)
        let losango = UIBezierPath()
        losango.move(to: CGPoint(x: 10, y: 43))
        for p in [CGPoint(x: 62, y: 9), CGPoint(x: 114, y: 43), CGPoint(x: 62, y: 77)] { losango.addLine(to: p) }
        losango.fill()
        cor(0x00, 0x27, 0x76)
        UIBezierPath(ovalIn: CGRect(x: 42, y: 23, width: 40, height: 40)).fill()
    }

    init() {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        isAccessibilityElement = false
        let marca = UIImageView(image: Self.logo)
        circulo.backgroundColor = Self.papel
        circulo.layer.cornerRadius = 29
        circulo.layer.shadowColor = UIColor.black.cgColor
        circulo.layer.shadowOpacity = 0.2
        circulo.layer.shadowRadius = 5
        circulo.layer.shadowOffset = CGSize(width: 0, height: 1)
        circulo.layer.shadowPath = UIBezierPath(ovalIn: CGRect(x: 0, y: 0, width: 58, height: 58)).cgPath
        circulo.isUserInteractionEnabled = false
        circulo.addSubview(marca)
        addSubview(circulo)
        for v in [circulo, marca] { v.translatesAutoresizingMaskIntoConstraints = false }
        NSLayoutConstraint.activate([
            circulo.topAnchor.constraint(equalTo: topAnchor), circulo.centerXAnchor.constraint(equalTo: centerXAnchor), circulo.widthAnchor.constraint(equalToConstant: 58), circulo.heightAnchor.constraint(equalToConstant: 58),
            marca.centerXAnchor.constraint(equalTo: circulo.centerXAnchor), marca.centerYAnchor.constraint(equalTo: circulo.centerYAnchor),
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

    override var isHighlighted: Bool { didSet { circulo.backgroundColor = isHighlighted ? Self.tocado : Self.papel } }
}
