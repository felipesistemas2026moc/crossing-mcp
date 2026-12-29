"""Offline image analysis and bounded, declarative camera tracks. No executable media scripts."""

import math
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

# Short labels for the optional frozen CLIP encoder. Scores are similarities, not probabilities.
CENAS = {
    "galaxia": "a telescope photograph of a distant spiral galaxy or a galaxy cluster",
    "nebulosa": "deep space photograph of a colorful nebula of dust and gas",
    "estrela": "a telescope image of a star cluster in deep space",
    "supernova": "a glowing supernova remnant in space",
    "via_lactea": "Milky Way arching across the night sky",
    "sol": "a closeup of the sun, sun spots or a solar flare",
    "eclipse": "a solar or lunar eclipse in the dark sky",
    "buraco_negro": "a black hole with a glowing accretion disk in space",
    "cometa": "a comet with a luminous tail or meteors in the night sky",
    "asteroide": "a rough irregular asteroid seen in space",
    "lua": "the Moon seen in space or its cratered gray lunar surface",
    "venus": "Venus seen from space",
    "marte": "the planet Mars or its rocky surface with red cliffs and sand dunes",
    "jupiter": "Jupiter and its swirling clouds and storms",
    "saturno": "the planet Saturn or Saturn's rings in space",
    "netuno": "Uranus or Neptune, blue planet in space",
    "mundo": "the cratered surface of a planet or moon in space",
    "exoplaneta": "an artist's depiction of an alien planet in space",
    "terra": "the Earth or the curvature of the Earth seen from space",
    "noite": "city lights on the night side of Earth from orbit",
    "costa": "an orbital view of ocean coastlines or river deltas",
    "gelo": "a glacier or snow covered mountains viewed from orbit",
    "tempestade": "satellite photo of clouds, a storm or a hurricane",
    "aurora": "aurora lights on Earth in the night sky",
    "vulcao": "an erupting volcano, volcanic ash or flowing lava",
    "foguete": "a photograph of a rocket lifting off with an exhaust plume",
    "plataforma": "a space rocket on the launch pad",
    "nave": "a space shuttle or a space capsule in flight",
    "iss": "the international space station orbiting Earth",
    "satelite": "an artificial satellite or spacecraft with solar panels in space",
    "webb": "the golden hexagonal mirrors of the James Webb space telescope",
    "telescopio": "a telescope or astronomical observatory",
    "sonda": "a space probe with antennas exploring a planet",
    "rover": "a Mars rover on the surface of Mars",
    "apollo": "Apollo lunar module or astronaut on the surface of the Moon",
    "astronauta": "astronaut in a space suit during a spacewalk",
    "meteorito": "a meteorite rock sample",
    "microscopio": "a microscope or microscopic view of crystals",
    "rejeitar_cartaz": "a poster, banner, stamp or promotional graphic with text and logos",
    "rejeitar_diagrama": "an infographic, annotated diagram, map, arrows, or a chart with labels",
    "rejeitar_gente": "a portrait, group photograph, spectators or people at an event",
    "rejeitar_sala": "a photograph of engineers indoors working in a laboratory or workshop",
    "rejeitar_evento": "a press conference, a speaker on stage or a business meeting",
    "rejeitar_predio": "a building, museum, parking lot, exhibit or a sign",
    "rejeitar_arte": "a cartoon, logo or collage with multiple panels",
}


def encoder(modelo, tokenizer, classes=None, *, somente_texto=False):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    op = ort.SessionOptions()
    op.intra_op_num_threads = 3
    op.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(modelo), sess_options=op, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(str(tokenizer))
    tok.enable_truncation(max_length=77)
    tok.enable_padding(length=77, pad_id=49407, pad_token="<|endoftext|>")
    enc = tok.encode_batch(list((classes or CENAS).values()))
    dtype = {v.name: np.int32 if "int32" in v.type else np.int64 for v in sess.get_inputs()}
    ids = np.array([a.ids for a in enc], dtype["input_ids"])
    mask = np.array([a.attention_mask for a in enc], dtype["attention_mask"])

    def vetor(pix, texto=False):
        # Avoid running the full batch of text queries again for each new picture.
        n = len(enc) if texto else 1
        data = dict(pixel_values=pix, input_ids=ids[:n], attention_mask=mask[:n])
        out = sess.run(["text_embeds" if texto else "image_embeds"], data)[0]
        return out / np.maximum(1e-7, np.linalg.norm(out, axis=-1, keepdims=True))

    labels = vetor(np.zeros((1, 3, 224, 224), np.float32), True)

    if somente_texto:
        return labels

    def analisar(batch):
        emb = vetor(np.stack(batch))
        return emb, emb @ labels.T

    return analisar


def pixel_clip(rgb):
    pix = np.asarray(rgb, np.float32) / 255
    pix -= np.float32([0.48145466, 0.4578275, 0.40821073])
    pix /= np.float32([0.26862954, 0.26130258, 0.27577711])
    return np.ascontiguousarray(pix.transpose(2, 0, 1))


def amostra(path, *, completa=False):
    from cosmos_movimento import circulo

    with Image.open(Path(path), formats=["JPEG", "PNG"]) as im:
        w, h = im.size
        if not (0 < w * h <= 48_000_000):
            raise ValueError("COSMOS_LIMITE")
        im.draft("RGB", (384, 384))
        im.thumbnail((640, 640))
        img = ImageOps.exif_transpose(im)
        if "A" in img.getbands() or "transparency" in img.info:
            # Transparent scientific diagrams often use black ink.
            img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img.convert("RGBA"))
        img = img.convert("RGB")
    crop = ImageOps.fit(img, (224, 224), method=Image.Resampling.BICUBIC)
    pix = pixel_clip(crop)
    if completa:
        # Include context outside the square crop. Only the encoder sees this resize.
        pix = [pix, pixel_clip(img.resize((224, 224), Image.Resampling.BICUBIC))]
    luminance = np.asarray(img.convert("L"))
    gray = cv.resize(luminance, (128, 128), interpolation=cv.INTER_AREA).astype("f")
    freq = cv.dct(gray)[:8, :8].flatten()
    phash = np.packbits(freq > np.median(freq[1:])).tobytes().hex()
    # Local contrast and detail guide framing. Limit the influence of overlaid labels at the edges.
    edges = cv.magnitude(cv.Sobel(gray, -1, 1, 0), cv.Sobel(gray, -1, 0, 1))
    local = np.abs(gray - cv.GaussianBlur(gray, (0, 0), 9))
    weight = (edges + 4 * local + 0.01) * cv.createHanningWindow((128, 128), cv.CV_32F)
    mm = cv.moments(weight)
    x, y = [round(float(mm[k] / mm["m00"] / 127), 4) for k in ("m10", "m01")]
    return pix, dict(
        centro=[x, y],
        disco_inteiro=circulo(luminance) is not None,
        phash=phash,
        contraste=round(float(gray.std()), 2),
        detalhe=round(float(edges.mean()), 2),
        brilho=round(float(gray.mean()), 2),
    )


def trilha(item, perfil, formato, semente):
    """Normalized focus and zoom keyframes, derived from content, aspect and direction."""
    tema = item["tema"]
    x, y = perfil["centro"]
    ratio = item["largura"] / item["altura"]
    tela = {"vertical": 9 / 16, "quadrado": 1.0}.get(formato, 16 / 9)
    direcao = 1 if (int(item["sha"][:6], 16) + semente) % 2 else -1
    escala = min(1.0, max(0.45, perfil["detalhe"] / 48))
    dx, dy = 0, 0
    a, b = 1.012, 1.012 + 0.115 * escala
    modo = "aproximacao"
    if tema == "foguete":
        modo, dy = "ascensao", -0.13
    elif ratio > tela * 1.28:
        modo, dx, b = "panorama", 0.17 * direcao, 1.037
    elif ratio * 1.28 < tela:
        modo, dy, b = "elevacao", -0.14, 1.037
    elif tema in {"lua", "marte", "terra", "vulcao", "aurora", "agua", "iss", "nave"}:
        modo, dx, dy, a = "travessia", 0.063 * direcao, -0.023, 1.09
    elif tema in {"galaxia", "andromeda", "supernova", "nebulosa", "estrela"}:
        modo, a, b = "revelacao", b, a
    else:
        dx = (x - 0.5) * 0.3
    return dict(
        modo=modo,
        chaves=[[round(x + dx * u, 5), round(y + dy * u, 5), round(z, 5)] for u, z in ((-0.5, a), (0.5, b))],
    )


def camera(script, t, sw, sh, w, h):
    u = 0.5 - 0.5 * math.cos(math.pi * t)
    x, y, z = [a + (b - a) * u for a, b in zip(*script["chaves"], strict=True)]
    scale = max(w / sw, h / sh) * z

    def origem(c, src, dst):
        return max(dst - src * scale, min(0, dst / 2 - src * scale * c))

    return scale, origem(x, sw, w), origem(y, sh, h)


# A visual family can corroborate the metadata. It cannot identify a particular mission.
FAMILIAS = {
    "terra agua": "terra gelo costa noite tempestade aurora",
    "lua": "lua apollo mundo",
    "marte perseverance curiosity": "marte rover mundo",
    "venus mercurio": "venus mundo lua marte",
    "jupiter": "jupiter",
    "saturno": "saturno",
    "urano netuno": "netuno",
    "sol": "sol eclipse",
    "galaxia andromeda materia_escura": "galaxia estrela nebulosa",
    "nebulosa estrela supernova": "estrela nebulosa supernova galaxia",
    "via_lactea": "via_lactea estrela galaxia nebulosa",
    "aurora": "aurora",
    "vulcao": "vulcao terra gelo costa tempestade",
    "asteroide": "asteroide lua mundo",
    "cometa": "cometa asteroide via_lactea",
    "meteoro": "cometa via_lactea",
    "meteorito": "meteorito",
    "telescopio": "telescopio webb satelite",
    "astronauta": "astronauta apollo",
    "webb": "webb telescopio satelite",
    "hubble iss": "satelite telescopio iss astronauta nave",
    "nave": "nave satelite iss apollo",
    "satelite gps": "satelite sonda iss",
    "foguete": "foguete plataforma nave",
    "juno cassini galileo parker osiris new_horizons sonda voyager": "sonda satelite",
    "tita encelado europa io plutao": "mundo lua venus netuno marte",
    "buraco_negro": "buraco_negro",
    "microscopio": "microscopio",
    "exoplaneta": "exoplaneta",
}
COMPATIVEL = {k: v.split() for keys, v in FAMILIAS.items() for k in keys.split()}


def validar(item, perfil, anteriores):
    """Conservative automatic gate for a private still queue. Never marks a human review."""
    if item["classe"] not in {"imagem", "ilustracao"} or item["tema"] not in COMPATIVEL:
        return "categoria"
    if min(item["largura"], item["altura"]) < 960 or max(item["largura"], item["altura"]) < 1800:
        return "resolucao"
    if perfil["contraste"] < 6 or perfil["detalhe"] < 3 or perfil["brilho"] > 243:
        return "contraste"
    scores = perfil["scores"]
    best = max(scores, key=scores.get)
    allowed = max(scores[k] for k in COMPATIVEL[item["tema"]])
    if best.startswith("rejeitar"):
        return "editorial"
    if allowed < 0.207 or scores[best] - allowed > 0.022:
        return "semantica"
    phash = int(perfil["phash"], 16)
    if any((phash ^ p).bit_count() <= 6 for p in anteriores):
        return "semelhante"
    return "validado_auto"


def ajustar_seletor(vetores, alvos):
    """Balanced linear readout of a frozen visual encoder. No source images in the weights."""
    x = np.asarray(vetores, dtype=np.float64)
    y = np.asarray(alvos)
    if x.shape != (len(y), 512) or set(y) != {0, 1} or not np.isfinite(x).all():
        raise ValueError("COSMOS_AMOSTRAS")
    x = np.column_stack((x, np.ones(len(x))))
    weights = np.where(y, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    xt = x.T * weights
    reg = 0.25 * np.eye(x.shape[1])
    reg[-1, -1] = 0
    return np.linalg.solve(xt @ x + reg, xt @ (2 * y - 1)).astype("f")


def aptidao(vetor, pesos):
    if pesos.shape != (513,) or not np.isfinite(pesos).all():
        raise ValueError("COSMOS_PESOS")
    return round(float(np.clip((vetor @ pesos[:-1] + pesos[-1] + 1) / 2, 0, 1)), 4)


def registrar_perfil(db, sha, perfil):
    import json

    scores = perfil.get("scores", {})
    labels = sorted(scores, key=scores.get, reverse=True)[:3]
    dados = {k: perfil[k] for k in ("centro", "detalhe", "phash", "contraste", "brilho")}
    dados.update(rotulos=labels, origem="clip" if labels else "contraste")
    if "aptidao" in perfil:
        dados["aptidao"] = perfil["aptidao"]
    db.execute(
        "CREATE TABLE IF NOT EXISTS perfil_atlas(sha TEXT PRIMARY KEY REFERENCES itens(sha), dados TEXT NOT NULL)"
    )
    db.execute("INSERT OR REPLACE INTO perfil_atlas VALUES(?,?)", (sha, json.dumps(dados)))


def indexar(root, modelos=None, auto=False, seletor=None):
    import sqlite3
    from contextlib import closing
    from collections import Counter
    from cosmos_catalogo import caminho, raiz

    if (
        root != raiz()
        or root.is_symlink()
        or (root / "catalogo.sqlite").resolve() != root / "catalogo.sqlite"
    ):
        raise ValueError("COSMOS_ARQUIVO")
    if (auto or seletor) and not modelos:
        raise ValueError("Automatic validation requires a CLIP encoder.")
    pesos = np.load(seletor, allow_pickle=False) if seletor else None
    pred = encoder(modelos / "clip.onnx", modelos / "tokenizer.json") if modelos else None
    stats = Counter()
    with closing(sqlite3.connect((root / "catalogo.sqlite").as_uri() + "?mode=rw", uri=True)) as db:
        db.row_factory = sqlite3.Row
        items = db.execute("""SELECT * FROM itens WHERE classe IN ('imagem','arte','ilustracao')
          AND status IN ('revisado','candidato','validado_auto')
          ORDER BY status='candidato', largura*altura DESC,sha""").fetchall()
        anteriores = set()
        with db:
            for item in items:
                pix, perfil = amostra(caminho(item))
                if pred:
                    emb, scores = pred([pix])
                    perfil["scores"] = dict(zip(CENAS, scores[0]))
                    if pesos is not None:
                        perfil["aptidao"] = aptidao(emb[0], pesos)
                estado = item["status"]
                if estado == "candidato" and auto:
                    estado = validar(item, perfil, anteriores)
                    if estado == "validado_auto":
                        db.execute("UPDATE itens SET status=? WHERE sha=?", (estado, item["sha"]))
                stats[estado] += 1
                if estado in ("revisado", "validado_auto"):
                    anteriores.add(int(perfil["phash"], 16))
                    registrar_perfil(db, item["sha"], perfil)
    return dict(stats)


if __name__ == "__main__":
    from argparse import ArgumentParser
    from cosmos_catalogo import raiz

    cli = ArgumentParser(description="Index an offline, writable Cosmos catalog before deployment.")
    cli.add_argument("--modelos", type=Path)
    cli.add_argument("--seletor", type=Path)
    cli.add_argument("--validar-auto", action="store_true")
    op = cli.parse_args()
    print(indexar(raiz(), op.modelos, op.validar_auto, op.seletor))
