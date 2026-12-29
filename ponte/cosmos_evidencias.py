"""Learn catalog context separately from the pixel-only prediction.

Use only original titles and descriptive terms. Do not pass a topic, path,
collection, identifier or approval decision to the text featurizer.
"""

from collections import Counter
import re
import unicodedata

import numpy as np
import cosmos_visual as vis


VOCABULARIO = {
    "acelerador": "accelerator|cyclotron|synchrotron|cern|hadron collider|lhc",
    "agua": "ocean current|ocean waves|seawater|ocean surface|ocean water|oceano|water cycle|hurricane",
    "andromeda": "andromeda|m31|m 31",
    "asteroide": "asteroid|asteroids|vesta|bennu|apophis|ryugu|ceres",
    "astronauta": "astronaut|astronauts|astronautas|spacewalk|spacewalks|extravehicular activity|eva|spacesuit|cosmonaut|crew members|crewmembers|moonwalk|moonwalking",
    "atomica": "nuclear explosion|atomic bomb|atomic test|mushroom cloud|nuclear test|explosao atomica",
    "aurora": "auroras|aurorae|auroral|northern lights|southern lights",
    "buraco_negro": "black hole|black holes|event horizon|accretion disk|disco de acrecao",
    "cassini": "cassini spacecraft|cassini orbiter|cassini huygens",
    "colisao": "collision|collisions|colliding|interacting galaxies|merging galaxies|galaxy merger|galaxy mergers|interacting pair|galaxies merging|merger of galaxies|colliding galaxies|dart|colisao de galaxias",
    "cometa": "comet|comets|halley|neowise|hale bopp|cometary",
    "curiosity": "curiosity rover|mars science laboratory|msl rover",
    "emaranhado": "entangled|entanglement|entrelacamento|bell test|bell state|epr",
    "encelado": "enceladus",
    "estrela": "star|stars|stellar|globular cluster|star cluster|open cluster|pulsar|binary star|newborn stars|cluster of stars|cluster of newborn stars|white dwarf|red giant|neutron star",
    "europa": "europan",
    "exoplaneta": "exoplanet|exoplanets|extrasolar|trappist|hot jupiter",
    "foguete": "rocket|rockets|booster|liftoff|lift off|sls|delta ii|atlas v|falcon 9|launch pad",
    "fraca": "weak force|weak interaction|beta decay|decay|w boson|z boson|electron capture|interacao fraca",
    "galaxia": "galaxy|galaxies|galactic|spiral galaxy|elliptical galaxy",
    "galileo": "galileo spacecraft|galileo probe",
    "gps": "global positioning|trilateration|navstar",
    "gravidade": "gravity|gravitational waves|gravitational wave|gravitational lens|gravitational lensing|space time|spacetime",
    "hubble": "hubble space telescope|hst|hubble servicing",
    "io": "jovian moon io",
    "iss": "international space station|space station|estacao espacial",
    "juno": "juno spacecraft|juno probe",
    "jupiter": "jovian|jupiter|great red spot|junocam",
    "lua": "moon|lunar|moonwalk|apollo",
    "luz": "speed of light|light cone|light clock|velocidade da luz",
    "magnetismo": "magnetic field|magnetosphere|magnetic fields|magnetic dipole|magnetism|electromagnetism|campo magnetico",
    "marte": "mars|martian|hirise|mars reconnaissance orbiter|mro",
    "materia_escura": "dark matter",
    "mercurio": "mercury|mercurian|messenger spacecraft",
    "meteoro": "meteor|meteor shower|meteors|perseids|perseid|geminids",
    "meteorito": "meteorite|meteorites",
    "microscopio": "microscope|microscopy|elektronenmikroskop",
    "molecula": "molecular|molecule|ball and stick|molecules",
    "multiverso": "multiverse|parallel universe|many worlds|multiple universes",
    "nave": "space shuttle|orbiter|atlantis|space capsule|endeavour|crew dragon|cargo dragon|dragon spacecraft|spacecraft|space ship|soyuz|starliner|command module|lunar module|space shuttle orbiter",
    "nebulosa": "nebula|nebulae|nebular|interstellar dust|gas and dust|star forming region",
    "netuno": "neptune|neptunian",
    "new_horizons": "new horizon",
    "olhar": "world map|map of the world|mapa mundi",
    "osiris": "osiris rex",
    "parker": "parker solar probe",
    "perseverance": "mars 2020|perseverance rover|ingenuity",
    "plutao": "pluto",
    "satelite": "satellite|satellites|communications satellite",
    "saturno": "saturn|saturnian",
    "sistema": "solar system|sistema solar",
    "sol": "sun|solar flare|solar activity|sunspot|solar eclipse|solar dynamics observatory|sdo|sunspots|solar corona",
    "sonda": "space probe|pioneer|dawn spacecraft|mariner|probe",
    "supernova": "supernovae|supernova remnant|snr",
    "telescopio": "telescope|observatory|chandra|spitzer|radio telescope|vlt",
    "tempo": "time dilation|time travel|twin paradox|viagem no tempo",
    "terra": "earth|earth surface|earth observations|landscape|earth observation",
    "tita": "titan",
    "tunel": "wormhole|einstein rosen|buraco de minhoca",
    "universo": "universe|big bang|cosmic web|cosmic microwave background|teia cosmica",
    "urano": "uranus|uranian",
    "venus": "venusian|magellan",
    "via_lactea": "milky way",
    "voyager": "voyager spacecraft|voyager probe",
    "vulcao": "volcano|volcanic|volcanoes|eruption|lava flow",
    "webb": "jwst|james webb|webb space telescope",
}


def words(t):
    normalized = unicodedata.normalize("NFKD", (t or "")[:2400].casefold()).encode("ascii", "ignore").decode()
    return re.findall("[a-z0-9]+", normalized)


def grams(title, terms):
    def bag(line):
        w = [v for v in words(line) if 2 < len(v) <= 48 and not v.isdigit()][:180]
        return Counter(w + [" ".join(a) for a in zip(w, w[1:])])

    head = bag(title)
    return head + head + bag(terms)


def conceitos(titulo, termos, labels):
    head = " " + " ".join(words(titulo)) + " "
    body = " " + " ".join(words(termos)) + " "
    values = []
    for k in labels:
        keys = [k.replace("_", " ")] + VOCABULARIO.get(k, "").split("|")
        keys = {" " + a + " " for a in keys if a}
        th = any(w in head for w in keys)
        ct = sum(min(3, body.count(w)) for w in keys)
        values.append(1.4 * th + min(1.5, 0.75 * (ct > 0) + 0.25 * max(0, ct - 1)))
    return values


def assunto(title, context):
    """Look for direct subjects, separating the observing mission and its target."""
    focus = {}
    # Titles and descriptions can include data credits. An observer in a credit
    # does not resolve which body the image depicts.
    observer = re.compile(
        r" (?:as |when )?(?:taken|seen|observed|captured|photographed|imaged|viewed|recorded) (?:by|from|with) | (?:obtida|vista|registrada|fotografada) (?:por|pela|pelo) "
    )
    subject = observer.split(title, maxsplit=1)[0] + " "
    worlds = {
        "saturno": "saturn|saturno",
        "jupiter": "jupiter",
        "marte": "mars|martian|marte",
        "venus": "venus|venusian",
        "lua": "moon|lunar surface|lua",
        "terra": "earth|terra",
        "mercurio": "mercury|mercurio",
        "netuno": "neptune|netuno",
        "urano": "uranus|urano",
    }
    vehicle = (
        r" (?:probe|spacecraft|rover|orbiter|module|lander|shuttle|astronauts?|nave|sonda|astronautas?) "
    )
    for planet, names in worlds.items():
        if not re.search(rf" (?:{names}) ", subject):
            continue
        if re.search(vehicle, subject) or re.search(
            r" (?:moon of|s moon|satellite of|flyby of|en route to|like planet|super earth) ", subject
        ):
            continue
        if re.search(
            rf"^(?: the | full | )(?:{names}) | (?:photo|portrait|mosaic|view|surface|storms|atmosphere|rings|clouds) (?:of|on|at) (?:the )?(?:{names}) ",
            subject,
        ):
            focus[planet] = 1.15
        elif re.search(observer, title):
            focus[planet] = 0.95
    # Distinguish a launch from a portrait of the payload and hardware being
    # assembled from an astronomical observation made with the same instrument.
    if re.search(
        r" (?:rocket lifts off|rocket launch|rollout for launch|liftoff|lift off|lancamento do foguete) ",
        title,
    ):
        focus["foguete"] = 1.75
    if re.search(
        r" (?:gamma ray large area space telescope|glast|sirtf|chandra x ray observatory|space infrared telescope facility) ",
        context,
    ) and re.search(
        r" (?:assembly|assembly building|processing|technicians?|testing|checkout|clean room|payload bay|transported) ",
        context,
    ):
        focus["telescopio"] = 1.9
    if re.search(
        r" (?:messenger|mariner|grail|lisa pathfinder|bepicolombo) (?:twin )?(?:spacecraft|mission|probe) ",
        context,
    ):
        focus["sonda"] = 1.75
    if re.search(r" (?:perseverance|mars 2020) (?:mars )?rover ", title) and not re.search(
        r" (?:route|traverse|panorama|camera view) ", title
    ):
        focus["perseverance"] = 1.4
    if re.search(r" astronauts? [a-z]+ [a-z]+ ", title):
        focus["astronauta"] = 1.55
    if re.search(r" (?:buckyballs?|fullerenes?|molecule[s]? of|molecular model|moleculas?) ", context):
        focus["molecula"] = 1.55
    if re.search(
        r" (?:exoplanet|extrasolar planet|earth like planet|super earth|alien planet|planet outside (?:our|the) solar system) ",
        context,
    ):
        focus["exoplaneta"] = 1.3
    if re.search(
        r" (?:cargo|resupply) (?:vehicle|spacecraft|ship|craft) | (?:cygnus|dragon) (?:cargo|resupply) ",
        title,
    ):
        focus["nave"] = 1.75
    if re.search(r" (?:milky way|via lactea) ", subject) and not re.search(
        r" (?:similar to|than|beyond|like|compared to|to the) (?:the )?milky way ", subject
    ):
        focus["via_lactea"] = 1.3
    return focus


def especificidade(titulo, termos, labels):
    """Favor explicit physical events and named subjects over a generic host or instrument."""
    title = " " + " ".join(words(titulo)) + " "
    context = title + " ".join(words(termos)) + " "
    cues = {
        "colisao": r" (?:interacting|colliding|merging) (?:pair of |group of |spiral )?galaxies | galax(?:y|ies) (?:merger|mergers|collision|merging|colliding) | (?:merger|collision) (?:of|between) (?:two )?(?:spiral )?galaxies ",
        "buraco_negro": r" black holes? | accretion disk | buraco negro ",
        "estrela": r" (?:star|globular|stellar|open) clusters? | cluster of (?:newborn |young )?stars | binary star | neutron star | white dwarf | red giant | pulsar | protostar | star birth | newborn stars ",
        "astronauta": r" astronauts? | (?:crewmembers|crew members) (?:train|practice|perform|participate) | spacewalks? ",
        "curiosity": r" curiosity (?:mars )?rover | rover curiosity ",
        "perseverance": r" perseverance (?:mars )?rover | rover perseverance ",
        "nave": r" space shuttle | (?:crew|cargo) dragon | dragon (?:cargo )?(?:capsule|spacecraft) | (?:cygnus|orion|soyuz) (?:cargo )?(?:capsule|spacecraft) | command (?:service )?module ",
        "exoplaneta": r" exoplanet[s]? | super earth | extrasolar planet[s]? | planet orbiting another star ",
        "supernova": r" supernova remnants? | remnants? of (?:a |an )?(?:exploded star|supernova) ",
        "satelite": r" satellite (?:deployment|assembly|testing) | (?:communications|weather|navigation) satellite ",
        "sonda": r" (?:messenger|mariner|pioneer|lisa pathfinder|dawn|bepicolombo) (?:spacecraft|mission|probe) | space probe ",
        "telescopio": r" gamma ray (?:large area )?space telescope | (?:infrared|radio|optical) telescope | x ray observatory (?:rests|arrives|is lowered) ",
        "foguete": r" rocket (?:stage|booster|lifts off|launches) | (?:primary|first|second|third|upper) stage of (?:the )?[a-z0-9 ]{1,50} rocket ",
        "terra": r" earth observations? | (?:airglow|city lights) | earth s (?:surface|horizon|crescent) | horizon of (?:the )?earth ",
        "gravidade": r" gravitational (?:lens|lensing|wave|waves) | gravity of .{1,50} acts as a lens ",
        "agua": r" ocean (?:currents|salinity|waves|waters) | coral reef | open ocean | internal waves | river delta | sunglint | hurricane | typhoon | oceanic ",
        "sistema": r" solar system (?:planets|portrait|montage|comparison) | planets of (?:the |our )?solar system | nine planets | celestial body size comparison | compared to (?:our )?solar system | solar system compared ",
        "io": r" jovian moon io | (?:jupiter s |jupiter )?moon io | io (?:s |plume |volcano|in infrared)| lava flows? .{1,32} on io ",
        "juno": r" juno (?:spacecraft|arrival|approaches|mission|probe|flyby) | sonda juno ",
        "cassini": r" cassini (?:spacecraft|mission|orbiter|flyby) | sonda cassini ",
        "new_horizons": r" new horizons (?:spacecraft|mission|flyby|probe|approaches) ",
        "materia_escura": r" dark matter | materia escura | dark mass ",
        "via_lactea": r" milky way (?:galaxy|core|galactic|center|centre|spans) | galactic centre | galactic center | via lactea ",
        "tempo": r" time (?:travel|traveler|traveller|dilation) | dilatacao do tempo | zeitdilatation | viagem no tempo ",
        "gps": r" global positioning system | gps satellite | navstar ",
        "asteroide": r" asteroid (?:vesta|bennu|eros|ceres|ryugu|itokawa) | asteroid belt ",
        "cometa": r" comet (?:nucleus|neowise|halley|lovejoy) | cometary nucleus ",
        "vulcao": r" volcanic eruption | (?:active|erupting) volcano | volcano eruption ",
    }
    priority = {}
    for k, pattern in cues.items():
        if re.search(pattern, title):
            priority[k] = 1.0
        elif re.search(pattern, context):
            priority[k] = 0.6
    # Distinguish the subject of a photo from a platform observing it.
    if re.search(r" earth observations? | view of earth | earth from (?:orbit|space) ", title):
        priority["terra"] = 1.5
        priority.pop("nave", None)
    if re.search(r" (?:rover|rover s) (?:camera view|planned route|traverse) ", title):
        priority.pop("curiosity", None)
        priority.pop("perseverance", None)
    if re.search(
        r" (?:cargo|supply|resupply) (?:ship|craft|vehicle|spacecraft) | cygnus | command service module ",
        title,
    ):
        priority["nave"] = 1.5
    if re.search(r" (?:merging|interacting|colliding) (?:group of |pair of )?galaxies ", context):
        priority["colisao"] = 1.7
    if re.search(
        r" (?:gravitational waves?|gravitational lensing|gravity field|weak lensing|ondas gravitacionais) ",
        title,
    ):
        priority["gravidade"] = 1.6
    if re.search(
        r" (?:galactic (?:merger|pile up|collision|train wrecks?)|collision between galaxies|galaxies collide|neutron stars? (?:collide|merge)) ",
        title,
    ):
        priority["colisao"] = 1.7
    if re.search(r" (?:dark matter|materia escura) ", title):
        priority["materia_escura"] = 1.6
    if re.search(r" (?:io|titan|enceladus|europa) ", title):
        for moon, key in [("io", "io"), ("titan", "tita"), ("enceladus", "encelado"), ("europa", "europa")]:
            if f" {moon} " in title and not re.search(r" (?:titan (?:ii|iii|iv)|europa clipper) ", title):
                priority[key] = 1.3
    if re.search(
        r" (?:the |a |an )?(?:chandra x ray observatory|spitzer space telescope|space infrared telescope facility|gamma ray large area space telescope) (?:is|in|during|on|before|at|ready|testing|illustration|rolls|sits) ",
        context,
    ):
        priority["telescopio"] = 1.6
    if re.search(
        r" (?:satellite|probe) (?:in orbit|before deployment|deployment|in space|after deployment) ", title
    ):
        priority["satelite" if " satellite " in title else "sonda"] = 1.3
    if re.search(
        r" (?:cargo|resupply|supply) (?:ship|craft|vehicle|spacecraft) | cygnus | command service module ",
        context,
    ):
        priority["nave"] = max(priority.get("nave", 0), 0.95)
    for key, score in assunto(title, context).items():
        priority[key] = max(priority.get(key, 0.0), score)
    return [priority.get(k, 0.0) for k in labels]


def representar(titulo, termos, labels):
    return grams(titulo, termos), conceitos(titulo, termos, labels), especificidade(titulo, termos, labels)


def matriz(docs, vocab, idf):
    x = np.zeros((len(docs), len(vocab)), dtype="f")
    for i, (doc, _, _) in enumerate(docs):
        for word, n in doc.items():
            if word in vocab:
                x[i, vocab[word]] = min(n, 5) ** 0.65
    return vis.normalizar(x * idf)


def ajustar(docs, y):
    """Fit both the vocabulary and its two regressors inside the training fold."""
    if len(docs) > 3072:
        # Bound the Gram matrix and memory used by the vocabulary.
        ids = np.linspace(0, len(docs) - 1, 3072, dtype=int)
        docs = [docs[i] for i in ids]
        y = y[ids]
    df = Counter(w for doc, _, _ in docs for w in doc)
    keys = sorted((w for w, ct in df.items() if 2 <= ct <= len(docs) * 0.7), key=lambda w: (-df[w], w))[:8192]
    vocab = {w: i for i, w in enumerate(keys)}
    idf = np.array([np.log((len(docs) + 1) / (df[k] + 1)) ** 0.65 for k in keys], dtype="f")
    x = matriz(docs, vocab, idf)
    g = x @ x.T
    g.flat[:: len(g) + 1] += 0.1
    coef = x.T @ np.linalg.solve(g, y)
    a = np.asarray([v for _, v, _ in docs], dtype="f")
    concepts = np.linalg.solve(a.T @ a + 4 * np.eye(a.shape[1], dtype="f"), a.T @ y)
    return dict(
        vocabulario=np.asarray(keys, dtype=str),
        idf=idf,
        lexico=coef,
        conceitos=concepts,
        peso_visual=np.float32(1.8),
    )


def prever(docs, modelo, pixels):
    """Return separate source-only and combined predictions, plus a text availability mask."""
    vocab = {w: i for i, w in enumerate(modelo["vocabulario"].tolist())}
    signal = np.zeros_like(pixels)
    for start in range(0, len(docs), 256):
        part = docs[start : start + 256]
        x = matriz(part, vocab, modelo["idf"])
        a = np.asarray([v for _, v, _ in part], dtype="f")
        focus = np.asarray([v for _, _, v in part], dtype="f")
        signal[start : start + 256] = (
            13 * (x @ modelo["lexico"]) + 7 * (a @ modelo["conceitos"] + 0.25 * a) + 6 * focus
        )
    present = np.any(signal != 0, axis=1)
    combined = pixels.copy()
    # Use a softer scale for the two correlated channels. Missing descriptions
    # preserve the original visual probabilities and uncertainty exactly.
    weight = float(modelo.get("peso_visual", 1))
    combined[present] = vis.softmax(
        (weight * np.log(np.maximum(1e-25, pixels[present])) + signal[present]) / (1 + weight)
    )
    return vis.softmax(signal / 2), combined, present


def treinar(rows, meta, labels, pixels):
    valid, _, fold, masks = vis.grupos(rows, meta)
    target = np.array([labels.index(r["tema"]) if ok else -1 for ok, r in zip(valid, rows, strict=True)])
    y = np.eye(len(labels), dtype="f")[target]
    docs = [representar(r.get("titulo", ""), r.get("termos", ""), labels) for r in rows]

    def subset(mask):
        return [docs[j] for j in np.flatnonzero(mask)]

    covered = np.zeros(len(rows), bool)
    scores = pixels.copy()
    text = np.zeros_like(pixels)
    assessed = valid & (pixels.sum(1) > 0)
    for k in range(5):
        train, test = valid & (fold != k), assessed & (fold == k)
        if train.any() and test.any():
            fit = ajustar(subset(train), y[train])
            text[test], scores[test], covered[test] = prever(subset(test), fit, pixels[test])
    model = ajustar(subset(valid), y[valid])
    pending = (~valid) & (pixels.sum(1) > 0)
    if pending.any():
        text[pending], scores[pending], covered[pending] = prever(subset(pending), model, pixels[pending])
    groups = {
        k: v[assessed]
        for k, v in {
            **masks,
            "todos": valid,
            "reserva": fold == 4,
            "acervo_reserva": masks["acervo"] & (fold == 4),
            "com_texto": covered,
        }.items()
    }
    stats = {}
    for key, s in (("contexto", scores), ("texto", text)):
        use = assessed & covered if key == "texto" else assessed
        scope = {k: v[use[assessed]] for k, v in groups.items()}
        stats[key] = vis.avaliar(target[use], s[use], labels, scope, vis.confianca(s[use]))
    return scores, covered, model, stats
