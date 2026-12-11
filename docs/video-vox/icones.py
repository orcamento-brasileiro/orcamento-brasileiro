"""Desenhos (SVG 200×200) de cada área do gasto, para o vídeo Vox da cidade.

O <g data-vive="..."> mexe um pouco enquanto o desenho está na tela (vive() na cena):
pulsa, anda, bandeira, arvore, balanca (o padrão gira de leve). Os de 12, 10, 09, 26 e 15 e o aluno vêm
do vídeo de São Paulo; os outros foram desenhados para as áreas que aparecem nas outras cidades.
"""

ICONES = {
    "12": """<line x1="20" y1="172" x2="180" y2="172" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<g data-vive="bandeira" style="transform-box:fill-box;transform-origin:0% 100%"><line x1="100" y1="44" x2="100" y2="12" stroke="#161b24" stroke-width="5"/><polygon points="100,12 132,20 100,28" fill="#0e6b3b" stroke="#161b24" stroke-width="4" stroke-linejoin="round"/></g>
<rect x="38" y="82" width="124" height="90" fill="#f2c14e" stroke="#161b24" stroke-width="6"/><polygon points="26,88 100,42 174,88" fill="#c0392b" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<rect x="86" y="124" width="28" height="48" fill="#161b24"/><rect x="50" y="100" width="26" height="22" fill="#9cc6e4" stroke="#161b24" stroke-width="5"/><rect x="124" y="100" width="26" height="22" fill="#9cc6e4" stroke="#161b24" stroke-width="5"/>
<circle cx="100" cy="72" r="9" fill="#f6f2e8" stroke="#161b24" stroke-width="4"/>""",
    "10": """<line x1="20" y1="172" x2="180" y2="172" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="40" y="70" width="120" height="102" fill="#fff" stroke="#161b24" stroke-width="6"/><rect x="40" y="70" width="120" height="16" fill="#9cc6e4" stroke="#161b24" stroke-width="5"/>
<rect x="54" y="100" width="20" height="20" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/><rect x="126" y="100" width="20" height="20" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/><rect x="54" y="134" width="20" height="20" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/><rect x="126" y="134" width="20" height="20" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/>
<rect x="84" y="128" width="32" height="44" fill="#161b24"/>
<g data-vive="pulsa" style="transform-box:fill-box;transform-origin:50% 50%"><circle cx="100" cy="42" r="30" fill="#fff" stroke="#161b24" stroke-width="6"/><rect x="92" y="24" width="16" height="36" fill="#d62828"/><rect x="82" y="34" width="36" height="16" fill="#d62828"/></g>""",
    "09": """<line x1="20" y1="176" x2="180" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<g data-vive="balanca" style="transform-box:fill-box;transform-origin:50% 100%">
<line x1="86" y1="140" x2="80" y2="176" stroke="#161b24" stroke-width="10" stroke-linecap="round"/><line x1="106" y1="140" x2="112" y2="176" stroke="#161b24" stroke-width="10" stroke-linecap="round"/>
<path d="M70 88 Q96 74 122 88 L126 146 L66 146 Z" fill="#5b7bb8" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<circle cx="96" cy="56" r="22" fill="#e8b48c" stroke="#161b24" stroke-width="6"/><path d="M74 54 Q78 30 96 32 Q116 30 118 54 Q108 42 96 44 Q84 42 74 54Z" fill="#e9e6df" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/>
<path d="M140 78 Q140 64 152 64 Q162 64 162 76" fill="none" stroke="#8a5a2b" stroke-width="8" stroke-linecap="round"/><line x1="140" y1="78" x2="140" y2="176" stroke="#8a5a2b" stroke-width="8" stroke-linecap="round"/>
<line x1="120" y1="98" x2="140" y2="112" stroke="#161b24" stroke-width="9" stroke-linecap="round"/></g>""",
    "26": """<line x1="12" y1="178" x2="188" y2="178" stroke="#161b24" stroke-width="6" stroke-linecap="round" stroke-dasharray="18 12"/>
<g data-vive="anda"><rect x="44" y="30" width="112" height="132" rx="16" fill="#f5d142" stroke="#161b24" stroke-width="6"/>
<rect x="60" y="40" width="80" height="16" rx="3" fill="#161b24"/><text x="100" y="53" font-size="13" font-weight="900" fill="#f5d142" text-anchor="middle" font-family="Helvetica, Arial">CENTRO</text>
<rect x="56" y="64" width="88" height="54" rx="6" fill="#9cc6e4" stroke="#161b24" stroke-width="5"/>
<circle cx="66" cy="138" r="9" fill="#fff" stroke="#161b24" stroke-width="4"/><circle cx="134" cy="138" r="9" fill="#fff" stroke="#161b24" stroke-width="4"/><rect x="86" y="132" width="28" height="10" rx="3" fill="#161b24"/>
<rect x="54" y="160" width="20" height="16" rx="3" fill="#161b24"/><rect x="126" y="160" width="20" height="16" rx="3" fill="#161b24"/></g>""",
    "15": """<line x1="16" y1="172" x2="184" y2="172" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<line x1="40" y1="172" x2="40" y2="62" stroke="#161b24" stroke-width="6"/><path d="M40 62 Q40 50 54 50" fill="none" stroke="#161b24" stroke-width="6"/><rect x="48" y="50" width="20" height="14" rx="4" fill="#f5d142" stroke="#161b24" stroke-width="4"/>
<rect x="106" y="120" width="14" height="52" fill="#8a5a2b" stroke="#161b24" stroke-width="5"/>
<g data-vive="arvore" style="transform-box:fill-box;transform-origin:50% 100%"><circle cx="113" cy="82" r="38" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="90" cy="100" r="22" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="138" cy="100" r="22" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="113" cy="100" r="26" fill="#2f8f4e"/></g>
<rect x="132" y="146" width="48" height="8" rx="2" fill="#c0392b" stroke="#161b24" stroke-width="4"/><line x1="138" y1="154" x2="138" y2="172" stroke="#161b24" stroke-width="5"/><line x1="174" y1="154" x2="174" y2="172" stroke="#161b24" stroke-width="5"/>""",
    "aluno": """<line x1="20" y1="180" x2="180" y2="180" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<g data-vive="anda">
<rect x="112" y="84" width="40" height="54" rx="10" fill="#c0392b" stroke="#161b24" stroke-width="6"/><rect x="120" y="108" width="24" height="16" rx="4" fill="#e0553f" stroke="#161b24" stroke-width="4"/>
<line x1="88" y1="146" x2="84" y2="180" stroke="#161b24" stroke-width="10" stroke-linecap="round"/><line x1="108" y1="146" x2="112" y2="180" stroke="#161b24" stroke-width="10" stroke-linecap="round"/>
<rect x="74" y="128" width="48" height="24" rx="5" fill="#3f6fb5" stroke="#161b24" stroke-width="6"/>
<path d="M72 92 Q98 80 124 92 L124 134 L72 134 Z" fill="#fff" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<line x1="120" y1="94" x2="116" y2="128" stroke="#161b24" stroke-width="6"/>
<circle cx="98" cy="58" r="24" fill="#c98a5e" stroke="#161b24" stroke-width="6"/><path d="M74 56 Q76 30 98 32 Q122 30 122 56 Q112 44 98 46 Q84 44 74 56Z" fill="#2b2118" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/>
<circle cx="90" cy="60" r="3" fill="#161b24"/><circle cx="106" cy="60" r="3" fill="#161b24"/><path d="M90 70 Q98 76 106 70" fill="none" stroke="#161b24" stroke-width="3.5" stroke-linecap="round"/>
<g transform="rotate(-12 64 118)"><rect x="46" y="102" width="34" height="40" rx="3" fill="#f5d142" stroke="#161b24" stroke-width="5"/><line x1="63" y1="104" x2="63" y2="140" stroke="#161b24" stroke-width="3"/></g>
<line x1="76" y1="98" x2="66" y2="118" stroke="#161b24" stroke-width="8" stroke-linecap="round"/></g>""",
    # administração: prancheta com papéis e carimbo
    "04": """<line x1="20" y1="176" x2="180" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="52" y="34" width="96" height="136" rx="8" fill="#c98d5a" stroke="#161b24" stroke-width="6"/><rect x="64" y="50" width="72" height="108" fill="#fff" stroke="#161b24" stroke-width="5"/>
<rect x="80" y="26" width="40" height="18" rx="4" fill="#9aa3ad" stroke="#161b24" stroke-width="5"/>
<line x1="74" y1="70" x2="126" y2="70" stroke="#161b24" stroke-width="5"/><line x1="74" y1="86" x2="126" y2="86" stroke="#161b24" stroke-width="5"/><line x1="74" y1="102" x2="112" y2="102" stroke="#161b24" stroke-width="5"/>
<g data-vive="pulsa" style="transform-box:fill-box;transform-origin:50% 50%"><circle cx="136" cy="136" r="24" fill="#f6f2e8" stroke="#8e5aa8" stroke-width="6"/><path d="M124 136 L133 145 L150 126" fill="none" stroke="#8e5aa8" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></g>""",
    # assistência social: duas pessoas e um coração
    "08": """<line x1="20" y1="176" x2="180" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<path d="M36 176 L40 120 Q62 104 84 120 L88 176 Z" fill="#3f6fb5" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/><circle cx="62" cy="92" r="20" fill="#c98a5e" stroke="#161b24" stroke-width="6"/>
<path d="M112 176 L116 128 Q138 112 160 128 L164 176 Z" fill="#e58a3a" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/><circle cx="138" cy="102" r="18" fill="#e8b48c" stroke="#161b24" stroke-width="6"/>
<line x1="84" y1="134" x2="116" y2="140" stroke="#161b24" stroke-width="9" stroke-linecap="round"/>
<g data-vive="pulsa" style="transform-box:fill-box;transform-origin:50% 50%"><path d="M100 64 C86 50 70 60 80 74 L100 92 L120 74 C130 60 114 50 100 64 Z" fill="#d62828" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/></g>""",
    # dívida e repasses: nota de dinheiro saindo com seta
    "28": """<line x1="20" y1="176" x2="180" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="40" y="108" width="120" height="62" rx="6" fill="#7fb894" stroke="#161b24" stroke-width="6"/><circle cx="100" cy="139" r="16" fill="#f6f2e8" stroke="#161b24" stroke-width="5"/><text x="100" y="146" font-size="20" font-weight="900" fill="#161b24" text-anchor="middle" font-family="Helvetica, Arial">$</text>
<g data-vive="anda"><path d="M58 84 L142 84" stroke="#c8331f" stroke-width="12" stroke-linecap="round"/><path d="M126 62 L150 84 L126 106" fill="none" stroke="#c8331f" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/></g>
<rect x="40" y="30" width="50" height="34" rx="4" fill="#f6f2e8" stroke="#161b24" stroke-width="5"/><line x1="50" y1="42" x2="80" y2="42" stroke="#161b24" stroke-width="4"/><line x1="50" y1="52" x2="72" y2="52" stroke="#161b24" stroke-width="4"/>""",
    # moradia: duas casas
    "16": """<line x1="16" y1="174" x2="184" y2="174" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="30" y="104" width="70" height="70" fill="#f2c14e" stroke="#161b24" stroke-width="6"/><polygon points="22,108 65,68 108,108" fill="#c0392b" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/><rect x="56" y="136" width="20" height="38" fill="#161b24"/>
<g data-vive="balanca" style="transform-box:fill-box;transform-origin:50% 100%"><rect x="108" y="88" width="64" height="86" fill="#f6f2e8" stroke="#161b24" stroke-width="6"/><polygon points="100,92 140,54 180,92" fill="#e58a3a" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<rect x="120" y="104" width="16" height="16" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/><rect x="146" y="104" width="16" height="16" fill="#9cc6e4" stroke="#161b24" stroke-width="4"/><rect x="132" y="138" width="18" height="36" fill="#161b24"/></g>""",
    # segurança: escudo com estrela
    "06": """<g data-vive="pulsa" style="transform-box:fill-box;transform-origin:50% 50%"><path d="M100 22 L164 46 Q164 132 100 178 Q36 132 36 46 Z" fill="#2f4a63" stroke="#161b24" stroke-width="7" stroke-linejoin="round"/>
<path d="M100 40 L148 58 Q148 124 100 158 Q52 124 52 58 Z" fill="#3f6fb5" stroke="#f6f2e8" stroke-width="4" stroke-linejoin="round"/>
<polygon points="100,66 110,92 138,92 116,108 124,134 100,118 76,134 84,108 62,92 90,92" fill="#f5d142" stroke="#161b24" stroke-width="4" stroke-linejoin="round"/></g>""",
    # água e esgoto: torneira com gota
    "17": """<line x1="20" y1="178" x2="180" y2="178" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="24" y="52" width="80" height="28" rx="6" fill="#9aa3ad" stroke="#161b24" stroke-width="6"/><path d="M104 56 L132 56 Q150 56 150 74 L150 92 L126 92 L126 80 L104 80 Z" fill="#9aa3ad" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<rect x="56" y="32" width="18" height="20" fill="#c8331f" stroke="#161b24" stroke-width="5"/><rect x="42" y="24" width="46" height="12" rx="4" fill="#c8331f" stroke="#161b24" stroke-width="5"/>
<g data-vive="anda"><path d="M138 108 Q138 108 152 130 Q160 146 138 150 Q116 146 124 130 Z" fill="#4fa0d8" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/></g>
<path d="M112 178 Q112 160 138 160 Q164 160 164 178" fill="#4fa0d8" stroke="#161b24" stroke-width="5"/>""",
    # Câmara de vereadores: prédio com cúpula
    "01": """<line x1="16" y1="176" x2="184" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="30" y="160" width="140" height="16" fill="#e9e6df" stroke="#161b24" stroke-width="5"/>
<rect x="44" y="92" width="112" height="68" fill="#f6f2e8" stroke="#161b24" stroke-width="6"/>
<line x1="64" y1="100" x2="64" y2="156" stroke="#161b24" stroke-width="7"/><line x1="88" y1="100" x2="88" y2="156" stroke="#161b24" stroke-width="7"/><line x1="112" y1="100" x2="112" y2="156" stroke="#161b24" stroke-width="7"/><line x1="136" y1="100" x2="136" y2="156" stroke="#161b24" stroke-width="7"/>
<rect x="36" y="80" width="128" height="14" fill="#e9e6df" stroke="#161b24" stroke-width="5"/><path d="M64 80 Q64 40 100 40 Q136 40 136 80 Z" fill="#6b4f2a" stroke="#161b24" stroke-width="6"/>
<g data-vive="bandeira" style="transform-box:fill-box;transform-origin:0% 100%"><line x1="100" y1="40" x2="100" y2="12" stroke="#161b24" stroke-width="5"/><polygon points="100,12 128,19 100,26" fill="#0e6b3b" stroke="#161b24" stroke-width="4" stroke-linejoin="round"/></g>""",
    # meio ambiente: árvore com folhas
    "18": """<line x1="16" y1="174" x2="184" y2="174" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<rect x="92" y="118" width="16" height="56" fill="#8a5a2b" stroke="#161b24" stroke-width="5"/>
<g data-vive="arvore" style="transform-box:fill-box;transform-origin:50% 100%"><circle cx="100" cy="80" r="44" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="72" cy="104" r="24" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="128" cy="104" r="24" fill="#2f8f4e" stroke="#161b24" stroke-width="6"/><circle cx="100" cy="100" r="30" fill="#2f8f4e"/>
<path d="M82 66 Q100 52 118 66" fill="none" stroke="#7fd39a" stroke-width="6" stroke-linecap="round"/></g>""",
    # esporte: bola
    "27": """<line x1="20" y1="178" x2="180" y2="178" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<g data-vive="anda"><circle cx="100" cy="102" r="62" fill="#fff" stroke="#161b24" stroke-width="7"/>
<polygon points="100,78 122,94 114,120 86,120 78,94" fill="#161b24"/><path d="M100 78 L100 42 M122 94 L156 82 M114 120 L134 150 M86 120 L66 150 M78 94 L44 82" stroke="#161b24" stroke-width="5"/></g>""",
    # cultura: máscaras de teatro
    "13": """<g data-vive="balanca" style="transform-box:fill-box;transform-origin:50% 50%"><path d="M36 44 Q76 30 112 44 Q116 104 74 126 Q32 104 36 44 Z" fill="#f5d142" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<circle cx="58" cy="70" r="7" fill="#161b24"/><circle cx="90" cy="70" r="7" fill="#161b24"/><path d="M56 94 Q74 110 92 94" fill="none" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<path d="M90 84 Q128 70 164 84 Q168 144 126 166 Q84 144 90 84 Z" fill="#b7a22e" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<circle cx="112" cy="110" r="7" fill="#161b24"/><circle cx="144" cy="110" r="7" fill="#161b24"/><path d="M110 146 Q128 130 146 146" fill="none" stroke="#161b24" stroke-width="6" stroke-linecap="round"/></g>""",
    # agricultura: broto na terra
    "20": """<path d="M20 160 Q100 140 180 160 L180 180 L20 180 Z" fill="#8a5a2b" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<g data-vive="arvore" style="transform-box:fill-box;transform-origin:50% 100%"><path d="M100 152 L100 84" stroke="#2f8f4e" stroke-width="9" stroke-linecap="round"/>
<path d="M100 110 Q60 110 52 70 Q92 70 100 110 Z" fill="#2f8f4e" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/><path d="M100 96 Q140 96 150 52 Q108 54 100 96 Z" fill="#7fb894" stroke="#161b24" stroke-width="5" stroke-linejoin="round"/></g>""",
    # qualquer outra área: pasta com papéis
    "outra": """<line x1="20" y1="176" x2="180" y2="176" stroke="#161b24" stroke-width="6" stroke-linecap="round"/>
<path d="M30 66 L82 66 L94 54 L170 54 L170 166 L30 166 Z" fill="#e0b400" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>
<g data-vive="anda"><rect x="54" y="34" width="70" height="84" fill="#fff" stroke="#161b24" stroke-width="5"/><line x1="66" y1="54" x2="112" y2="54" stroke="#161b24" stroke-width="4"/><line x1="66" y1="68" x2="112" y2="68" stroke="#161b24" stroke-width="4"/><line x1="66" y1="82" x2="100" y2="82" stroke="#161b24" stroke-width="4"/></g>
<path d="M30 88 L170 88 L170 166 L30 166 Z" fill="#f5d142" stroke="#161b24" stroke-width="6" stroke-linejoin="round"/>""",
}
