"""Precompute visual evidence for camera requests. No image model is needed at query time."""

import numpy as np

# Contrast each visual intent with a plausible wrong shot of the same subject.
PLANOS = {
    "global": (
        "the entire round disk of a planet or moon isolated in space",
        "a closeup of a landscape showing the surface, rocky ground or clouds",
    ),
    "horizonte": (
        "the curved horizon of a planet seen from orbit with a thin atmospheric layer",
        "the complete globe of a planet against black space",
    ),
    "noturno": (
        "city lights at night on the dark side of Earth seen from orbit",
        "sunlit blue oceans continents and clouds on Earth in daylight",
    ),
    "tempestade": (
        "clear view of the eye of a storm, a giant spiral cyclone seen from space",
        "solar panels of the space station in front of the clouds",
    ),
    "gelo": (
        "snow capped mountains and a glacier seen from space",
        "a dry desert landscape from orbit",
    ),
    "superficie": (
        "a close view of the rocky surface, craters, sandy hills or rocks on the ground",
        "the complete spherical disk of a planet in space or a spacecraft in a laboratory",
    ),
    "atmosfera": (
        "a planet covered in swirling clouds and thick atmospheric haze",
        "a radar map of rough rocky planetary terrain and craters",
    ),
    "anel": (
        "a detailed photograph of the rings of Saturn",
        "a small isolated moon in the darkness of space",
    ),
    "lancamento": (
        "a rocket lifting off with a bright fiery exhaust plume and clouds of smoke",
        "a rocket waiting on its pad or under assembly in a building",
    ),
    "plataforma": (
        "a rocket on a launch pad next to a tower before liftoff",
        "a rocket flying in the sky leaving a trail of smoke",
    ),
    "pouso": (
        "a space shuttle with landing gear touching down on a runway",
        "a space shuttle in orbit high above Earth",
    ),
    "orbita": (
        "a spacecraft flying in outer space above a planet against a black background",
        "people working on spacecraft and equipment inside a laboratory or hangar",
    ),
    "extraveicular": (
        "an astronaut in a white spacesuit and helmet performing a spacewalk outside in space",
        "crew members wearing shirts inside the cabin of the space station",
    ),
    "interior": (
        "the interior of a spacecraft with astronauts floating in a cabin",
        "an astronaut in a white spacesuit outdoors against black space",
    ),
    "espiral": (
        "a spiral galaxy seen face on with curved arms",
        "a smooth elliptical galaxy or distant galaxies",
    ),
    "lava": (
        "a volcano erupting with fiery red lava or a tall ash plume",
        "a dormant solid volcanic crater seen from space",
    ),
    "instrumento": (
        "technicians in a clean room assembling a space instrument",
        "a spacecraft flying through outer space or a view of stars",
    ),
    "erupcao_solar": (
        "a solar prominence, a loop of fiery plasma erupting on the edge of the Sun",
        "a simple round image of the Sun with dark spots",
    ),
    "poeira": (
        "a colorful diffuse interstellar cloud of gas and dust in deep space",
        "a cluster of stars against a clear black sky",
    ),
    "dunas": (
        "patterns of rippled sand dunes in a desert",
        "a rough terrain covered with boulders",
    ),
    "estrelas": (
        "a star cluster with hundreds of sharp bright points on a dark sky",
        "diffuse clouds of gas and dust in space",
    ),
    "solo_rover": (
        "a selfie showing a six wheeled Mars rover with a camera mast on rocky ground",
        "a photograph of a barren desert landscape on Mars, only rocks and sand",
    ),
    "cauda": (
        "a bright comet with a long luminous tail across the sky",
        "an irregular rocky asteroid in space",
    ),
}


def vetores(modelos):
    from cosmos_atlas import encoder

    prompts = [s for pair in PLANOS.values() for s in pair]
    emb = encoder(
        modelos / "clip.onnx",
        modelos / "tokenizer.json",
        dict(enumerate(prompts)),
        somente_texto=True,
    )
    return emb[::2] - emb[1::2]


def medir(x, contrastes, rows, meta):
    """Center cosine differences on the searchable archive. Never fit on private exemplars."""
    if contrastes.shape != (len(PLANOS), x.shape[1]) or not np.isfinite(contrastes).all():
        raise ValueError("COSMOS_PLANOS: incompatible descriptors")
    usable = np.array([r["classe"] not in ("referencia", "textura") for r in rows], dtype=bool)
    if not usable.any():
        return
    val = x[usable] @ contrastes.T
    # Remove the inherent preference of the text encoder for one side of each pair.
    lo, mid, hi = np.percentile(val, [10, 50, 90], axis=0)
    strength = np.tanh((val - mid) / np.maximum(0.025, (hi - lo) / 2))
    # Within-topic contrasts preserve subtle differences among otherwise similar views.
    topics = np.array([r["tema"] for r, ok in zip(rows, usable, strict=True) if ok])
    for topic in np.unique(topics):
        same = topics == topic
        if same.sum() >= 8:
            q1, median, q3 = np.percentile(val[same], [25, 50, 75], axis=0)
            delta = (val[same] - median) / np.maximum(0.012, (q3 - q1) / 2)
            strength[same] = 0.35 * strength[same] + 0.65 * np.tanh(delta)
    for i, evidence in zip(np.flatnonzero(usable), strength, strict=True):
        meta[i]["planos"] = {k: round(float(s), 4) for k, s in zip(PLANOS, evidence, strict=True)}
