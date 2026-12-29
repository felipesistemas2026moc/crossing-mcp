"""Visual descriptions for the frozen CLIP encoder. Never read file names or credits here."""

DESCRICOES = {
    "terra": "planet Earth photographed from orbit, blue oceans and continents|aerial photograph of Earth's landscape, landforms, glaciers, rivers and clouds from space",
    "marte": "barren surface of Mars, cratered desert sand dunes and rocky terrain|NASA photograph of the red planet Mars from orbit",
    "foguete": "a tall space rocket standing on a launch pad|a rocket launching with a huge plume of fire and smoke",
    "nave": "NASA space shuttle orbiter with wings, landing gear or open cargo bay|a manned space capsule docking or flying through space",
    "astronauta": "a person in a spacesuit performing a spacewalk|astronauts floating inside a spacecraft or training for a mission",
    "nebulosa": "a telescope picture of a colorful diffuse glowing nebula of cosmic gas and dust|dark pillars of dust and gas forming stars",
    "iss": "the International Space Station with a long truss and large rectangular solar arrays above Earth|orbital station modules and solar panels against the black of space",
    "lua": "Moon surface with an Apollo lunar lander and astronauts|the gray cratered surface of the Moon, lunar landscape|a photograph of the Moon",
    "aurora": "green and red curtains of aurora borealis in the night sky|luminous bands of polar aurora above Earth's limb photographed from space",
    "galaxia": "a telescope photograph of a distant spiral galaxy seen face on|colliding galaxies or a bright elliptical galaxy among stars",
    "vulcao": "a volcanic eruption with molten lava|satellite view of a volcano with a plume of ash",
    "sol": "solar flares erupting on the surface of the Sun|the bright disk of the Sun and its corona during a solar eclipse",
    "jupiter": "the planet Jupiter with striped orange clouds and the great red spot|turbulent swirls in the atmosphere of Jupiter",
    "hubble": "the cylindrical shiny silver Hubble Space Telescope with two rectangular panels|NASA technicians working on the Hubble space telescope",
    "supernova": "a supernova remnant with a circular shell of glowing filaments seen in X rays|an expanding star explosion with bright irregular colored ejecta",
    "agua": "the Pacific Ocean with islands, water and coastal patterns viewed from space|clouds over open water seen from orbit",
    "estrela": "telescope image of a dense star cluster full of sparkling points of light|a photograph of bright stars in deep space",
    "via_lactea": "a long exposure of the Milky Way across the night sky above a landscape|the dusty band of the Milky Way galaxy",
    "venus": "the yellow-white clouded planet Venus|a radar image or topographic reconstruction of the surface of Venus",
    "cometa": "a comet with a luminous tail in the night sky",
    "telescopio": "large observatory telescopes, domes and radio telescope dishes on Earth",
    "curiosity": "Mars Science Laboratory Curiosity rover selfie with wheels on Mars",
    "buraco_negro": "a black hole surrounded by a glowing ring and a warped accretion disk",
    "exoplaneta": "artist illustration of alien planets orbiting a distant sun",
    "andromeda": "the elongated tilted Andromeda galaxy M31 with a bright bulge and dark dust lanes",
    "perseverance": "Perseverance Mars rover and Ingenuity helicopter on Mars|Mars 2020 rover with six wheels in a clean room",
    "asteroide": "a rocky irregular asteroid with craters floating in space",
    "satelite": "an artificial satellite with solar panels orbiting the Earth",
    "saturno": "the planet Saturn and its rings|a detailed photograph of the icy bands of Saturn's rings",
    "webb": "James Webb Space Telescope with a golden hexagonal mirror and a silver sunshield",
    "mercurio": "cratered planet Mercury seen from space",
    "osiris": "OSIRIS REx asteroid sample return capsule, clean room and sample container",
    "sonda": "a robotic space probe traveling through the solar system",
    "galileo": "the Galileo spacecraft with its antenna studying Jupiter",
    "juno": "the Juno spacecraft with three radial solar panels approaching Jupiter",
    "materia_escura": "a deep field image of a galaxy cluster and gravitational lensing arcs",
    "meteoro": "a meteor shower with bright streaks crossing the night sky",
    "netuno": "Neptune, a deep blue planet with storm clouds",
    "cassini": "the Cassini space probe flying by Saturn",
    "encelado": "the white icy moon Enceladus with geysers",
    "io": "the volcanic yellow and red moon Io",
    "meteorito": "scientists collecting meteorite rocks on the ground",
    "microscopio": "a microscope in a laboratory",
    "new_horizons": "New Horizons space probe flying past Pluto",
    "tita": "Titan, an orange hazy moon of Saturn",
    "europa": "the cracked icy surface of Jupiter's moon Europa",
    "parker": "Parker Solar Probe approaching the fiery sun",
    "urano": "Uranus, a pale cyan planet with thin rings",
    "acelerador": "the circular tunnel of a particle accelerator",
    "atomica": "a mushroom cloud from an atomic explosion",
    "colisao": "a cinematic illustration of planets colliding and shattering",
    "emaranhado": "diagram showing quantum entanglement of two quantum particles",
    "fraca": "a particle physics diagram of beta decay and weak nuclear interaction",
    "gps": "a constellation of GPS satellites surrounding Earth",
    "gravidade": "a curved space time grid showing gravity and a massive sphere",
    "luz": "radial star streaks from a spacecraft traveling at light speed",
    "magnetismo": "illustration of magnetic field lines and a magnetosphere",
    "molecula": "a molecular model with atoms and chemical bonds",
    "multiverso": "many separate bubble universes in the multiverse",
    "olhar": "a flat world map of Earth's continents",
    "plutao": "Pluto, a small brown dwarf planet with a bright heart-shaped patch",
    "sistema": "illustration of planets of the solar system in their orbits around the sun",
    "tempo": "a science fiction illustration of time travel and a clock",
    "tunel": "a wormhole tunnel through space",
    "universo": "the large scale cosmic web with bright filaments",
    "voyager": "Voyager space probe, large parabolic radio dish and long antenna boom",
}


# A second angle for visually diverse categories. Blend per topic, never per file.
OUTRAS_VISTAS = {
    "agua": "satellite photograph of lakes rivers deltas, sea and ocean water currents",
    "andromeda": "the Andromeda galaxy, Messier 31, in ultraviolet light",
    "asteroide": "detailed close up of the rocky crater covered surface of an asteroid",
    "astronauta": "an astronaut performing a science experiment inside the ISS laboratory",
    "aurora": "aurora australis on the dark horizon from the space station",
    "buraco_negro": "artist impression of a supermassive black hole and relativistic jets",
    "cassini": "Cassini Huygens spacecraft in a cleanroom at NASA",
    "cometa": "the nucleus of a comet with jets of gas and dust in deep space",
    "curiosity": "NASA's Mars Curiosity rover robotic arm with a drill sampling Martian rocks",
    "encelado": "Cassini image of the icy fractured terrain of Enceladus",
    "estrela": "a globular star cluster, thousands of stars observed with Hubble",
    "europa": "Europa the icy moon with intersecting brown lines",
    "exoplaneta": "artist concept of a distant extrasolar planet",
    "foguete": "a launch vehicle booster in the rocket assembly building",
    "galaxia": "galaxies in deep space photographed by a space telescope",
    "galileo": "Galileo spacecraft antenna",
    "hubble": "Hubble Space Telescope servicing mission in space",
    "io": "close up photograph of volcanoes and calderas on Io",
    "iss": "a view of the international space station from an approaching shuttle",
    "juno": "Juno Jupiter mission spacecraft being assembled",
    "jupiter": "the giant planet Jupiter imaged by JunoCam",
    "lua": "the Moon during Apollo lunar exploration missions",
    "marte": "Mars orbiter image of the Martian surface from above",
    "nebulosa": "a star forming region full of clouds of interstellar dust",
    "nave": "NASA photograph of a Space Shuttle gliding along the runway or a cargo spacecraft in orbit",
    "osiris": "OSIRIS-REx spacecraft collecting an asteroid sample",
    "perseverance": "the NASA Perseverance rover and its Mars helicopter",
    "satelite": "a spacecraft with solar panels undergoing testing in the cleanroom",
    "saturno": "Cassini photograph of the ringed planet Saturn",
    "sol": "a NASA image of the solar surface, sunspots and solar eruptions",
    "sonda": "a robotic space probe in a laboratory",
    "supernova": "a Chandra X-ray image of a supernova remnant",
    "telescopio": "a large telescope on a mountain under a night sky",
    "terra": "an orbital photograph of the curved blue horizon of planet Earth",
    "venus": "Venus atmosphere from space",
    "via_lactea": "panoramic map of the center of the Milky Way",
    "vulcao": "aerial photograph of the crater and lava flows of a volcanic mountain",
    "webb": "James Webb Space Telescope being assembled with its gold mirror",
}


def vetores(modelos):
    import numpy as np
    from cosmos_atlas import encoder

    labels = sorted(DESCRICOES)
    prompts = [(k, s) for k in labels for s in DESCRICOES[k].split("|")]
    emb = encoder(
        modelos / "clip.onnx",
        modelos / "tokenizer.json",
        dict(enumerate(s for _, s in prompts)),
        somente_texto=True,
    )
    v = np.stack([emb[[i for i, (t, _) in enumerate(prompts) if t == k]].mean(axis=0) for k in labels])
    v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-7)
    outros = encoder(
        modelos / "clip.onnx",
        modelos / "tokenizer.json",
        OUTRAS_VISTAS,
        somente_texto=True,
    )
    for tema, alt in zip(OUTRAS_VISTAS, outros, strict=True):
        i = labels.index(tema)
        v[i] = 0.6 * v[i] + 0.4 * alt
    return labels, v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-7)
