"""Choose source-locked CPU animation for stills. No writes to the media catalog."""

import re
from math import isfinite

# Order is significant. A suggestion is not a guarantee that the image passes preflight.
DISCOS = (
    "mercurio venus terra lua marte jupiter saturno urano netuno plutao io europa tita encelado exoplaneta"
)
FROTAS = (
    "nave satelite iss webb juno voyager galileo cassini parker hubble telescopio new_horizons osiris sonda"
)
TEMAS = {
    "rotacao": DISCOS,
    "correntes": "terra venus tita exoplaneta marte agua vulcao",
    "horizonte": "terra iss agua",
    "aneis": "saturno",
    "vortice": "jupiter urano netuno saturno venus",
    "aurora": "aurora terra jupiter",
    "plasma": "sol estrela",
    "espiral": "galaxia andromeda via_lactea",
    "nebulosa": "nebulosa via_lactea universo galaxia",
    "choque": "supernova colisao atomica",
    "acrecao": "buraco_negro",
    "lente": "materia_escura gravidade tunel tempo buraco_negro galaxia universo",
    "mares": "asteroide gravidade colisao buraco_negro",
    "orbita": "asteroide sistema " + DISCOS,
    "cauda": "cometa",
    "meteoros": "meteoro terra lua",
    "poeira": "marte lua curiosity perseverance asteroide",
    "lava": "vulcao io",
    "cinzas": "vulcao",
    "exaustao": "foguete nave",
    "reflexo": FROTAS + " foguete",
    "cintilacao": "estrela via_lactea nebulosa universo galaxia andromeda materia_escura",
    "ondas": "agua terra",
    "campo": "magnetismo emaranhado acelerador molecula fraca",
    "fluxo": "voo_luz luz multiverso",
}
ORIGINAIS = ("observacional", "filmagem")
RESTRITO = r"\b(foto real|imagem real|registro real|filmagem real|video real|filmagem de arquivo|documental|documentario|sem efeitos|sem animacao|documentary|real footage|actual photograph|no effects)\b"


def opcoes(tema):
    return [nome for nome, grupo in TEMAS.items() if tema in grupo.split()]


def intencao(texto, tema, modo):
    """Choose requested motion before the generic subject heuristic."""
    if modo not in ("obrigatorio", "automatico"):
        return modo
    for nome, padrao in (
        ("rotacao", r"\b(rotacao|gira|girando|rotate|rotating|rotation|spinning)\b"),
        ("lente", r"lente gravitacional|gravitational lens"),
        ("mares", r"forcas? de mare|tidal|espaguetifica"),
        ("choque", r"onda de choque|shock ?wave"),
        ("vortice", r"turbulencia|tempestade|vortice|storm|vortex"),
        ("correntes", r"nuvens|clouds|turbulencia|tempestade|storm"),
        ("aurora", r"aurora"),
        ("aneis", r"aneis|rings"),
        ("plasma", r"plasma|granulacao|proeminencia"),
        ("meteoros", r"chuva de meteoros|meteor shower"),
    ):
        if nome in opcoes(tema) and re.search(padrao, texto):
            return nome
    return modo


def politica(texto, estilo, modo, efeito, intensidade):
    if not isfinite(intensidade) or not 0.1 <= intensidade <= 2:
        raise ValueError("COSMOS_INTENSIDADE: use de 0,1 a 2.")
    if modo not in ("automatico", "obrigatorio", "desligado") or efeito not in (
        "",
        "auto",
        "original",
        "imersao",
        *TEMAS,
    ):
        raise ValueError("COSMOS_EFEITO: consulte efeitos em catalogo_cosmos.")
    pedido = efeito if efeito in TEMAS or efeito == "imersao" else ""
    if estilo in ORIGINAIS or re.search(RESTRITO, texto) or modo == "desligado" or efeito == "original":
        if pedido or modo == "obrigatorio" and (efeito == "original" or estilo != "filmagem"):
            raise ValueError("COSMOS_ORIGINAL: animação incompatível com a preservação solicitada.")
        return "original"
    if pedido and pedido != "imersao" and estilo == "simulacao":
        raise ValueError(
            "COSMOS_EFEITO: use acervo ou uma imagem fornecida para dirigir efeitos sobre fotos."
        )
    return pedido or modo


def circulo(cinza):
    """Conservative full limb detector. Never assume a terrain crop is a globe."""
    import cv2 as cv
    import numpy as np

    h, w = cinza.shape
    m = min(h, w)
    if m < 48:
        return None
    for level in (22, 9, 45):
        mask = (cinza > level).astype("uint8")
        mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        for contour in sorted(
            cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0],
            key=cv.contourArea,
            reverse=True,
        )[:3]:
            (x, y), r = cv.minEnclosingCircle(contour)
            if not 0.115 * m < r < 0.5 * m or min(x, y, w - x, h - y) < r * 0.98:
                continue
            if cv.contourArea(contour) < 0.84 * np.pi * r * r:
                continue
            yy, xx = np.ogrid[:h, :w]
            rr = (xx - x) ** 2 + (yy - y) ** 2
            annulus = cinza[(rr > 1.06 * r * r) & (rr < 1.6 * r * r)]
            if annulus.size and np.quantile(annulus, 0.8) < 22:
                return [round(float(a), 6) for a in (x / w, y / h, r / m)]
    return None


def inspecionar(path, tema, titulo, pedido, centro=None, livre=False):
    import cv2 as cv
    import numpy as np
    from cosmos_orbita import ler_foto

    if pedido == "original":
        return None
    explicito = pedido in TEMAS
    candidatos = [pedido] if explicito else opcoes(tema)
    if not candidatos or (explicito and not livre and pedido not in opcoes(tema)):
        return None
    titulo = titulo.lower()
    if re.search(
        r"\b(portrait|group photo|briefing|crew members|ceremony|crew portrait|press conference|technicians|parade|astronauts?|interview|engineers|team members|map of|diagram|infographic|chart|sample[s]?|internal magnetic field|tracing the arms|installation|install|assembly|clean room|testing|press event|preparations|press site|prepares|parachute test|artist comparison|comparison of|payload bay)\b",
        titulo,
    ):
        return None
    imagem = ler_foto(path, 384)
    lum = cv.cvtColor(imagem, cv.COLOR_RGB2GRAY)
    h, w = lum.shape
    if min(h, w) < 24 or lum.std() < 2:
        return None
    r, g, b = cv.split(imagem.astype("f"))
    disco = (
        circulo(lum)
        if set(candidatos) & {"rotacao", "orbita", "correntes", "vortice", "plasma", "mares"}
        else None
    )
    energia = cv.GaussianBlur(lum.astype("f"), (0, 0), max(1, min(w, h) * 0.065))
    yy, xx = np.unravel_index(energia.argmax(), energia.shape)
    pico = [float(xx / w), float(yy / h)]
    centro = centro or [0.5, 0.5]
    for nome in candidatos:
        if nome in ("vortice", "correntes") and re.search(
            "surface|superficie|magellan|radar|terrain|crater|topograph|tessera|mons|perspective view|3-d perspective|ring of saturn|saturn a ring",
            titulo,
        ):
            continue
        if (
            tema == "venus"
            and nome in ("vortice", "correntes")
            and not livre
            and not re.search("cloud|atmospher|nuvem|nuvens", titulo)
        ):
            continue
        if nome == "mares" and ("bellecia" in titulo or "laboratory" in titulo):
            continue
        if nome == "rotacao" and "ring" in titulo and tema == "saturno":
            continue
        if not explicito:
            if nome == "aneis" and not re.search(r"\brings?\b|aneis", titulo):
                continue
            if nome == "vortice" and tema == "saturno" and "ring" in titulo:
                continue
            if nome == "horizonte" and not re.search(
                "horizon|limb|daybreak|airglow|sunset|orbital sunrise|twilight|atmosphere|night lights|city lights",
                titulo,
            ):
                continue
            if (
                nome == "mares"
                and tema == "asteroide"
                and (
                    not disco
                    and (lum < 32).mean() < 0.46
                    or re.search(
                        "surface|close up|texture|region|mountain|spacecraft|orbiting|view of earth", titulo
                    )
                )
            ):
                continue
            if nome == "orbita" and tema == "asteroide" and not disco:
                continue
            if nome == "cauda" and re.search("terrain|surface|approach|landscape", titulo):
                continue
            if nome in ("lava", "cinzas") and not re.search(
                "lava|eruption|erupting|plume|caldera|ash cloud|erupts|active volcano|sulfur|hot spot", titulo
            ):
                continue
            if nome == "lava" and not re.search("lava|hot spot|glow|incandescent|magma", titulo):
                continue
            if (
                nome == "correntes"
                and not disco
                and tema != "exoplaneta"
                and not re.search("storm|cloud|hurricane|cyclone|typhoon|nuvens|atmospher|wind", titulo)
            ):
                continue
            if nome == "rotacao" and tema in ("jupiter", "urano", "netuno", "saturno"):
                continue
            if (
                nome in ("meteoros", "aurora", "ondas")
                and tema != "meteoro"
                and tema != "aurora"
                and tema != "agua"
            ):
                continue
            if (
                nome in ("orbita", "poeira")
                and tema in DISCOS.split()
                and not (nome == "poeira" and tema in ("marte", "lua") and not disco)
            ):
                continue
            if (
                nome == "poeira"
                and not livre
                and (
                    not re.search(
                        "surface|rover|crater|regolith|terrain|landing|dune|ground|horizon|pouso|dust|soil|tracks|rock|sand",
                        titulo,
                    )
                    or re.search(
                        "spacecraft|from orbit|overhead|orbital|hirise|reconnaissance|apollo 8|aboard|module|laboratory|factory|fit check",
                        titulo,
                    )
                )
            ):
                continue
            if nome == "exaustao" and (
                not (
                    livre
                    or re.search("launch|liftoff|lift.off|ignition|decolagem|ascent|engine test", titulo)
                )
                or re.search("prior to|pad|before|prelaunch|pre-launch|rollout|rehearsal|streak", titulo)
            ):
                continue
            if nome == "plasma" and tema == "estrela" and not disco:
                continue
            if nome == "espiral" and (
                tema == "via_lactea" or re.search("deep field|cluster|field of", titulo.lower())
            ):
                continue
        if nome == "rotacao" and not disco:
            continue
        if (
            nome == "aurora"
            and np.mean(
                ((g > r * 1.15) & (g > b * 1.02) & (g > 45)) | ((b > g * 1.15) & (r > g * 1.15) & (b > 60))
            )
            < 0.006
        ):
            continue
        if nome in ("lava", "exaustao"):
            quente = (r > 135) & (r > g * 1.15) & (r > b * 1.6)
            if nome == "exaustao":
                quente &= (g > 86) & (r > 188)
                if not explicito and not ((r > 243) & (g > 211) & (b > 145)).any():
                    continue
            if quente.mean() < 0.001:
                continue
            calor = cv.GaussianBlur(quente.astype("f"), (0, 0), max(1, min(h, w) * 0.026))
            cy, cx = np.unravel_index(calor.argmax(), calor.shape)
            centro = [float(cx / w), float(cy / h)]
        if (
            nome == "cintilacao"
            and np.count_nonzero(
                (lum == cv.dilate(lum, np.ones((5, 5), np.uint8)))
                & (lum > 85)
                & (lum.astype("f") - cv.blur(lum, (7, 7)) > 22)
            )
            < 4
        ):
            continue
        if nome in ("espiral", "plasma") and min(*pico, 1 - pico[0], 1 - pico[1]) > 0.14:
            centro = pico
        if nome in ("choque", "lente", "acrecao", "cinzas"):
            centro = [0.5, 0.5]
        if disco and nome in ("rotacao", "vortice", "correntes", "orbita", "plasma", "mares"):
            centro = disco[:2]
        return dict(efeito=nome, centro=[round(float(a), 6) for a in centro], disco=disco, versao=1)
    return None


def escolher(itens, modo):
    from cosmos_catalogo import caminho

    if not itens or modo == "original":
        return next(iter(itens), None)
    if modo == "rotacao" or (itens[0]["tema"] == "venus" and modo == "obrigatorio"):
        itens = sorted(
            itens,
            key=lambda a: (
                not re.search(
                    r"blue marble|full disk|global view|hemispheric|full moon|whole planet",
                    a["titulo"].lower(),
                )
            ),
        )
    for item in itens[: 12 if modo != "automatico" else 4]:
        if item["classe"] == "filmagem":
            if modo not in TEMAS:
                return item
            continue
        if modo in TEMAS and modo not in opcoes(item["tema"]):
            continue
        if not opcoes(item["tema"]):
            continue
        anim = inspecionar(
            caminho(item), item["tema"], item["titulo"], modo, (item.get("_perfil") or {}).get("centro")
        )
        if anim:
            return dict(item, _movimento=anim)
    if modo != "automatico":
        raise ValueError(
            "COSMOS_MOVIMENTO: nenhuma fonte compatível entre as candidatas examinadas. Selecione outra imagem ou efeito."
        )
    return itens[0]


def configurar(p, modo, intensidade, fixa):
    if p["motor"] not in ("foto", "ambiente"):
        if modo in TEMAS:
            raise ValueError("COSMOS_EFEITO: este efeito requer uma imagem.")
        if fixa and (not p.get("mapas") or p["motor"] == "descida"):
            raise ValueError("COSMOS_CAMERA: este motor não oferece câmera fixa.")
        if p.get("mapas"):
            p.update(camera_fixa=fixa, intensidade=intensidade)
        return
    p["camera_fixa"] = fixa
    anim = p.get("movimento")
    if anim:
        anim["intensidade"] = intensidade
        if anim["efeito"] in ("exaustao", "lava", "rotacao"):
            # Keep the emitting region in frame even in portrait crops.
            cx, cy = anim["centro"]
            camera = p.setdefault("camera", dict(modo="foco", chaves=[[0.5, 0.5, 1.01], [0.5, 0.5, 1.06]]))
            a, b = camera["chaves"]
            dx, dy = (b[0] - a[0]) / 2, (b[1] - a[1]) / 2
            camera["chaves"] = [[cx - dx, cy - dy, a[2]], [cx + dx, cy + dy, b[2]]]
        p["classe"] = "Simulação sobre imagem"
        p["avisos"] = [a for a in p["avisos"] if not a.startswith(("Imagem fixa", "Ilustração fixa"))]
        p["avisos"].append("Movimento sintetizado, sem escala física. O crédito identifica a fonte original.")
        if anim["efeito"] == "rotacao":
            p["avisos"].append(
                "Arco parcial do hemisfério visível. Para giro completo use uma textura global."
            )
    else:
        if modo in TEMAS or modo == "obrigatorio":
            raise ValueError("COSMOS_MOVIMENTO: imagem incompatível com o efeito solicitado.")
        if modo == "automatico" and p["motor"] == "ambiente":
            return
        p["motor"] = "foto"
        p["avisos"] = [a for a in p["avisos"] if not a.startswith(("Imagem fixa", "Ilustração fixa"))]
        p["avisos"].append(
            "Imagem fixa sem movimento interno." if fixa else "Imagem fixa com movimento de câmera."
        )


def medir(p, w, h):
    """Measure the internal effect with a locked camera before queueing. No labels or cuts."""
    import cv2 as cv
    import numpy as np
    from cosmos_render import movimento

    k = min(1, 352 / max(w, h))
    fn = movimento(dict(p, camera_fixa=True), round(w * k), round(h * k), maximo=640)
    inicio = fn(0.0)
    delta = np.zeros(inicio.shape[:2], np.uint8)
    for t in (0.22, 0.49, 0.81):
        delta = np.maximum(delta, cv.absdiff(inicio, fn(t)).max(axis=2))
    area = float((delta > 3).mean())
    if area < 0.0006:
        raise ValueError(
            "COSMOS_MOVIMENTO: prévia sem movimento interno mensurável. Mude o efeito, o enquadramento ou a fonte."
        )
    p["movimento"]["previa"] = dict(camera_fixa=True, amostras=4, fracao_alterada=round(area, 5))
