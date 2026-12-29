"""Offline shot dictionary. All labels describe illustrative models, never observations."""

import re
from functools import lru_cache

from cosmos_importar import normal

# ID, public title, English title, alternative triggers. A topic is not a file.
GRUPOS = {
    "astronomia": [
        (
            "transit",
            "Trânsito de exoplaneta",
            "Exoplanet transit",
            "transito planetario|curva de luz de transito|planetary transit",
        ),
        (
            "binary",
            "Órbita binária excêntrica",
            "Eccentric binary orbit",
            "binaria excentrica|sistema binario excentrico",
        ),
        (
            "pulsar",
            "Farol de um pulsar",
            "Pulsar beams",
            "pulsar de neutrons|feixes do pulsar|pulsar|pulsares|pulsars",
        ),
        (
            "ring",
            "Anel de Einstein",
            "Einstein ring",
            "arcos gravitacionais|lente gravitacional|gravitational lensing",
        ),
        (
            "micro",
            "Microlente gravitacional",
            "Gravitational microlensing",
            "microlente|microlensing|microlentes gravitacionais",
        ),
        (
            "waves",
            "Ondas gravitacionais",
            "Gravitational waves",
            "onda gravitacional|gravitational wave",
        ),
        ("total", "Eclipse solar total", "Total solar eclipse", "totalidade do eclipse solar"),
        ("annular", "Eclipse solar anular", "Annular solar eclipse", "eclipse anular|annular eclipse"),
        (
            "rv",
            "Velocidade radial estelar",
            "Stellar radial velocity",
            "efeito doppler estelar|stellar doppler shift",
        ),
        (
            "redshift",
            "Desvio cosmológico para o vermelho",
            "Cosmological redshift",
            "redshift cosmologico|desvio para o vermelho|redshift",
        ),
    ],
    "atomos e ondas": [
        ("s1", "Orbital 1s do hidrogênio", "Hydrogen 1s orbital", "orbital 1s|1s orbital"),
        ("s2", "Orbital 2s do hidrogênio", "Hydrogen 2s orbital", "orbital 2s|2s orbital"),
        (
            "pz",
            "Orbital 2pz do hidrogênio",
            "Hydrogen 2pz orbital",
            "orbital 2p|orbital 2pz|2p orbital|2pz orbital",
        ),
        ("xy", "Orbital 3dxy do hidrogênio", "Hydrogen 3dxy orbital", "orbital 3dxy|3dxy orbital"),
        ("dz", "Orbital 3dz2 do hidrogênio", "Hydrogen 3dz2 orbital", "orbital 3dz2|3dz2 orbital"),
        (
            "box",
            "Partícula na caixa em superposição",
            "Particle in a box",
            "poco infinito|particula na caixa|caixa quantica|infinite well",
        ),
        (
            "gauss",
            "Dispersão do pacote de onda",
            "Wave packet spreading",
            "pacote gaussiano|pacote de ondas|free wave packet",
        ),
        (
            "osc",
            "Oscilador harmônico quântico",
            "Quantum harmonic oscillator",
            "estado coerente do oscilador",
        ),
        (
            "barrier",
            "Tunelamento quântico",
            "Quantum tunneling",
            "efeito tunel|quantum tunnelling|barreira de potencial",
        ),
        (
            "beat",
            "Batimentos quânticos na caixa",
            "Quantum beats in a box",
            "batimento quantico|batimentos quanticos",
        ),
    ],
    "optica e spin": [
        (
            "slit",
            "Difração por fenda simples",
            "Single slit diffraction",
            "fenda unica|fenda simples|single slit",
        ),
        (
            "double",
            "Interferência de dupla fenda",
            "Double slit interference",
            "dupla fenda|fenda dupla|duas fendas|double slit",
        ),
        ("grating", "Rede de difração", "Diffraction grating", "grade de difracao"),
        (
            "which",
            "Dupla fenda com marcação de caminho",
            "Which path detection",
            "dupla fenda sem interferencia|detector de caminho|which path",
        ),
        ("rabi", "Oscilações de Rabi", "Rabi oscillations", "oscilacao de rabi|rabi oscillation"),
        (
            "phase",
            "Precessão na esfera de Bloch",
            "Bloch sphere precession",
            "esfera de bloch|bloch sphere|fase do qubit",
        ),
        (
            "dephase",
            "Descoerência de um qubit",
            "Qubit dephasing",
            "decoerencia|descoerencia|dephasing|decoherence",
        ),
        ("spin", "Experimento de Stern Gerlach", "Stern Gerlach experiment", "stern gerlach"),
        ("polar", "Lei de Malus", "Malus law", "polarizadores cruzados|crossed polarizers|malus s law"),
        (
            "bell",
            "Correlações de Bell",
            "Bell correlations",
            "par de bell|bell pair|estado de bell|bell state",
        ),
    ],
}
ITENS = {row[0]: (group, *row[1:]) for group, items in GRUPOS.items() for row in items}
PREFIXO = "crossing-lab-v1-"

# Starting points. Certain sequences need local maps or archival footage.
SEQUENCIAS = [
    [
        "Sistema Solar",
        "Mercúrio girando | Vênus em rotação | Terra em rotação | Marte em rotação | Júpiter em rotação | Anéis de Saturno | Urano em rotação | Netuno em rotação",
    ],
    [
        "Atmosferas",
        "Voo entre nuvens de Vênus | Entrando na atmosfera de Júpiter | Voo entre nuvens de Saturno",
    ],
    ["Viagem orbital", "Satélite 3D sobre a Terra | Terra vista da ISS | Lua em rotação"],
    ["Exploração", "Foguete decolando | Estação espacial internacional | Astronauta no espaço"],
    ["Observatórios", "Telescópio Hubble | James Webb | Galáxia de Andrômeda"],
    ["Evolução estelar", "Nebulosa | Superfície do Sol | Explosão de supernova | Farol de um pulsar"],
    ["Objetos compactos", "Órbita binária excêntrica | Ondas gravitacionais | Buraco negro"],
    [
        "Como detectar exoplanetas",
        "Trânsito de exoplaneta | Velocidade radial estelar | Microlente gravitacional",
    ],
    ["Luz e distância", "Galáxia de Andrômeda | Desvio cosmológico para o vermelho | Anel de Einstein"],
    ["Eclipses", "Sol em rotação | Eclipse solar anular | Eclipse solar total"],
    ["Mundos gelados", "Europa de Júpiter | Encélado | Titã | Plutão"],
    ["Pequenos corpos", "Asteroide | Cometa | Chuva de meteoros"],
    ["História da luz", "Difração por fenda simples | Interferência de dupla fenda | Rede de difração"],
    ["Informação de caminho", "Interferência de dupla fenda | Dupla fenda com marcação de caminho"],
    ["Medições e pares", "Experimento de Stern Gerlach | Lei de Malus | Correlações de Bell"],
    [
        "Controle de qubits",
        "Oscilações de Rabi | Precessão na esfera de Bloch | Descoerência de um qubit",
    ],
    [
        "Probabilidade no hidrogênio",
        "Orbital 1s do hidrogênio | Orbital 2s do hidrogênio | Orbital 2pz do hidrogênio",
    ],
    [
        "Simetria dos orbitais",
        "Orbital 2pz do hidrogênio | Orbital 3dxy do hidrogênio | Orbital 3dz2 do hidrogênio",
    ],
    [
        "Confinamento e energia",
        "Partícula na caixa em superposição | Batimentos quânticos na caixa | Oscilador harmônico quântico",
    ],
    ["Dispersão e barreiras", "Dispersão do pacote de onda | Tunelamento quântico"],
    ["Partículas", "Colisão de partículas no acelerador | Eletromagnetismo | Força fraca"],
    ["Matéria", "Orbital 1s do hidrogênio | Molécula de água | Tunelamento quântico"],
    ["Gravitação", "Gravidade | Matéria escura | Anel de Einstein"],
    [
        "Viagem hipotética",
        "Vista da cabine da nave em órbita da Terra | Travessia do buraco de minhoca | Proxima Cen b",
    ],
]


def sequencias(inicio, limite):
    return {
        "tipo": "roteiros",
        "encontrados": len(SEQUENCIAS),
        "inicio": inicio,
        "proximo": inicio + limite if inicio + limite < len(SEQUENCIAS) else None,
        "aviso": "Valide cada sugestão no acervo local. Confira fontes, modelos didáticos, hipóteses e tempo de cada plano.",
        "itens": [
            {"titulo": title, "roteiro": text, "segundos_por_cena": 3, "estilo": "automatico"}
            for title, text in SEQUENCIAS[inicio : inicio + limite]
        ],
    }


@lru_cache(maxsize=1)
def _indice():
    return {
        k: {normal(a) for a in [pt, en, *aliases.split("|")]}
        for k, (_, pt, en, aliases) in ITENS.items()
    }


def reconhecer(texto):
    frase = " " + normal(texto) + " "
    acertos = [(k, a) for k, aliases in _indice().items() for a in aliases if f" {a} " in frase]
    # The which-path experiment explicitly includes two slits.
    chaves = {k for k, a in acertos if not any(f" {a} " in f" {b} " and a != b for _, b in acertos)}
    if "which" in chaves:
        chaves.discard("double")
    if len(chaves) > 1:
        raise ValueError("COSMOS_LAB: separe os fenômenos com | para dirigir cada experiência.")
    return next(iter(chaves), None)


def pesquisar(texto):
    s = normal(texto)
    q = set(s.split()) - {"de", "do", "da", "a", "o", "the", "of", "em", "um", "uma"}
    grupos = {
        "quantica": ("atomos e ondas", "optica e spin"),
        "quantico": ("atomos e ondas", "optica e spin"),
        "mecanica quantica": ("atomos e ondas", "optica e spin"),
        "quantum": ("atomos e ondas", "optica e spin"),
        "quantum mechanics": ("atomos e ondas", "optica e spin"),
        "espaco": ("astronomia",),
        "space": ("astronomia",),
        "astronomy": ("astronomia",),
    }
    if not s:
        return list(ITENS)
    if s in grupos:
        return [k for k, (g, *_) in ITENS.items() if g in grupos[s]]

    def score(k):
        termos = _indice()[k] | {ITENS[k][0], k}
        direto = max((len(a) for a in termos if f" {a} " in f" {s} "), default=0)
        return 1 + direto if direto else int(not s or (bool(q) and q <= set(" ".join(termos).split())))

    return sorted([k for k in ITENS if score(k)], key=score, reverse=True)


def listar(chaves, arquivos, inicio, limite):
    return {
        "total": len(ITENS),
        "encontrados": len(chaves),
        "inicio": inicio,
        "proximo": inicio + limite if inicio + limite < len(chaves) else None,
        "grupos": {g: len(l) for g, l in GRUPOS.items()},
        "uso": "Envie roteiro a produzir_cosmos para simular. Use estilo acervo para o clipe disponível. Sem escala física.",
        "itens": [
            {
                "id": k,
                "grupo": ITENS[k][0],
                "roteiro": ITENS[k][1],
                "english": ITENS[k][2],
                "sha": arquivos.get(PREFIXO + k),
            }
            for k in chaves[inicio : inicio + limite]
        ],
    }


def plano(texto, estilo, movimento, item=None):
    from cosmos_busca import nomes
    from cosmos_catalogo import caminho, ler, resumo
    from cosmos_movimento import RESTRITO

    s = normal(texto)
    if not item and re.search(r"\b(satelite 3d sobre a terra|3d satellite over earth)\b", s):
        rows = ler(
            "SELECT * FROM itens WHERE id=? AND classe='animacao' AND status='revisado'",
            ("crossing-orbit-v1-earth",),
        )
        if not rows or estilo == "simulacao":
            raise ValueError("COSMOS_LAB: tomada 3D indisponível. Consulte o acervo local.")
        item = rows[0]
    k = None if item else reconhecer(s)
    if not (item or k):
        return None
    if k == "ring" and re.search(r"\b(buraco negro|black hole|disco de acrecao)\b", s):
        # Preserve the previous dedicated black-hole effect.
        return None
    if k in ("total", "annular") and (estilo in ("observacional", "filmagem") or re.search(RESTRITO, s)):
        return None
    if k and (nomes(s) or re.search(r"\b(?:psr|kepler|toi|trappist|messier|ngc|m)\s*\d+", s)):
        raise ValueError(
            "COSMOS_LAB: a demonstração não identifica esse objeto. Forneça a mídia específica."
        )
    if estilo in ("observacional", "filmagem") or re.search(RESTRITO, normal(texto)):
        raise ValueError("COSMOS_LAB: uma demonstração não serve como registro observacional.")
    if movimento not in ("automatico", "obrigatorio", "original"):
        raise ValueError("COSMOS_LAB: efeitos de fotos e voos são incompatíveis com o laboratório.")
    if k and re.search(r"(fotorrealista|photorealistic|foto|fotografia|photograph|photoreal)", s):
        raise ValueError("COSMOS_LAB: este modelo é esquemático. Forneça uma imagem compatível.")
    if estilo == "acervo" and not item:
        itens = ler(
            "SELECT * FROM itens WHERE id=? AND classe='animacao' AND status='revisado'", (PREFIXO + k,)
        )
        if not itens:
            raise ValueError(
                "COSMOS_LAB: clipe ausente. Se desejar a versão procedural, solicite simulacao."
            )
        item = itens[0]
    aviso = "Modelo didático. Escalas, cores e tempos ilustrativos. Não é uma observação."
    if item:
        caminho(item)
        return {
            "tema": item["tema"],
            "motor": "animacao",
            "classe": "Animação de acervo",
            "mundo": "",
            "avisos": [aviso],
            "midia": resumo(item),
        }
    return {
        "tema": k,
        "motor": "laboratorio",
        "classe": "Modelo didático",
        "mundo": "",
        "avisos": [aviso],
        "grupo": ITENS[k][0],
    }
