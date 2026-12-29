"""Small bilingual shot intent classifier. Explicit catalog names always take precedence."""

import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from cosmos_importar import normal
from cosmos_vocabulario import FRASES

# Short labeled descriptions. The trained network is optional and belongs to the operator.
EXEMPLOS = {
    "marte": "planeta vermelho|planeta avermelhado|solo marciano|dunas marcianas|crateras marcianas|paisagem marciana|montanhas de marte|superfície marciana|red planet|martian terrain|martian dunes|martian landscape",
    "lua": "satélite natural da terra|face oculta da lua|solo selenita|poeira selenita|regolito lunar|mar da tranquilidade|alunissagem apollo|natural satellite of earth|sea of tranquility|moonwalk|moonscape",
    "jupiter": "grande mancha vermelha|tempestades jovianas|atmosfera joviana|gigante joviano|nuvens de júpiter|vórtice joviano|great red spot|jovian storm|jovian clouds",
    "saturno": "senhor dos anéis planetários|hexágono de saturno|hexágono do polo norte saturniano|gigante anelado|disco saturniano|anéis saturnianos|ringed giant|saturnian rings|saturnian hexagon",
    "terra": "planeta azul|globo terrestre|nosso planeta|planeta visto do espaço|mármore azul|luzes das cidades vistas do espaço|blue marble|our home planet|earthrise|blue planet",
    "sol": "astro rei|manchas solares|proeminências solares|tempestade solar|ejeção de massa coronal|disco solar|labaredas solares|clarão solar|eclipse solar|sunspots|solar prominence|coronal mass ejection|solar eclipse",
    "galaxia": "braços espirais|braços galácticos|espiral barrada|núcleo galáctico|aglomerado galáctico|sistemas galácticos|spiral arms|galactic core|barred spiral|galactic cluster",
    "nebulosa": "pilares da criação|berçário estelar|berçários estelares|nuvens interestelares|nuvem de poeira e gás|gás e poeira cósmica|formação estelar|poeira e gás|stellar nursery|star forming region|pillars of creation|interstellar clouds",
    "estrela": "aglomerado globular|aglomerado aberto|aglomerado estelar|enxame de estrelas|gigante vermelha|anã branca|sistema estelar binário|globular cluster|stellar cluster|red giant|white dwarf",
    "supernova": "restos da explosão estelar|remanescente de supernova|morte explosiva de uma estrela|colapso estelar explosivo|morte estelar explosiva|explosive stellar death|exploding star|stellar detonation",
    "buraco_negro": "singularidade gravitacional|matéria em acreção|disco de matéria em acreção|abismo gravitacional|jatos de acreção|luz aprisionada pelo horizonte de eventos|accretion disk|gravitational singularity|accretion jets",
    "aurora": "luzes do norte|luzes do sul|luzes polares|cortinas luminosas polares|luzes boreais|brilho auroral|northern lights|southern lights|auroral lights|polar lights",
    "foguete": "veículo lançador|decolando da plataforma de lançamento|ignição na plataforma de lançamento|lançamento espacial|lançador orbital|ignição dos propulsores|rocket liftoff|launch vehicle|orbital launch|launch pad ignition",
    "astronauta": "caminhada espacial|atividade extraveicular|passeio espacial|cosmonauta|explorador em traje espacial|traje pressurizado no espaço|extravehicular activity|space walk|cosmonaut|space suit",
    "iss": "laboratório orbital|laboratório em órbita|estação orbital internacional|módulos da estação em órbita|orbital laboratory|orbiting outpost|international orbital station",
    "vulcao": "fluxo de lava|rocha derretida|coluna de cinzas vulcânicas|erupção vulcânica|atividade vulcânica|magma incandescente|volcanic ash|volcanic eruption|molten rock|molten lava",
    "meteoro": "perseidas|gemínidas|leônidas|chuva de estrelas cadentes|riscos de meteoros|estrelas cadentes|perseids|leonids|geminids|shooting stars",
    "cometa": "cauda cometária|núcleo cometário|cauda de íons|viajante de gelo com cauda|cometary nucleus|cometary tail|dust and ion tail",
    "fora": "rei medieval|astronomia desconhecida|viagem de carro|céu azul|futebol|cavalo na praia|animais|floresta|cidade|luzes de festa|lançamento de produto|mergulho no mar|pessoa caminhando|cinema|tecnologia|casa|lâmpada|livro|computador|receita|voo de avião|carro vermelho|animação de criança|gigante de pedra|blue car|soccer field|birds|movie star|street lights|forest",
}


# Contextual examples help distinguish an observation from a single isolated adjective.
for _label, _context in {
    "marte": "relevo marciano|paisagens marcianas|vales marcianos|solo avermelhado marciano|gelo marciano|deserto marciano|martian surface|martian valleys",
    "jupiter": "nuvens jovianas|bandas jovianas|cinturões jovianos|vórtices jovianos|ciclone joviano|jovian cloud bands",
    "saturno": "atmosfera saturniana|luas saturnianas|tempestades saturnianas|saturnian atmosphere",
    "lua": "crateras selenitas|relevo selenita|montanhas selenitas|solo da lua|lunar terrain",
    "aurora": "luzes do sul vistas de cima|luzes do norte vistas da órbita|cortinas de luz polar|luz verde sobre o ártico|céu verde no círculo polar|polar skies northern lights",
    "nebulosa": "berçário de estrelas|nuvens de formação estelar|pilares de poeira interestelar|stellar nurseries",
    "terra": "curvatura do nosso planeta|oceanos do planeta azul|hemisfério da terra|earth from orbit",
    "fora": "cortinas verdes na sala|luz verde no semáforo|luz de palco|teatro de luzes|relevo do mapa|nuvens de chuva|festa das luzes|iluminação verde|berçário de bebês|gramado verde|filme de marcianos|personagem marciano",
}.items():
    EXEMPLOS[_label] += "|" + _context


CLASSES_V1 = sorted(EXEMPLOS)
for _label, _phrases in FRASES.items():
    EXEMPLOS[_label] = "|".join(
        dict.fromkeys(p for p in (EXEMPLOS.get(_label, "") + "|" + _phrases).split("|") if p)
    )


def termos(s):
    words = [w for w in normal(s).split() if len(w) > 2]
    return {"w:" + w for w in words} | {
        "g:" + w[i : i + 4] for w in words if len(w) >= 5 for i in range(len(w) - 3)
    }


def vetor(s, vocab, idf):
    a = np.zeros(len(vocab), np.float32)
    for k in termos(s):
        if k in vocab:
            a[vocab[k]] = (2 if k.startswith("w:") else 0.65) * idf[vocab[k]]
    return a / max(1e-6, np.linalg.norm(a))


def treinar():
    labels = sorted(EXEMPLOS)
    pairs = [(s, i) for i, k in enumerate(labels) for s in EXEMPLOS[k].split("|")]
    doc = [termos(s) for s, _ in pairs]
    vocab = {w: j for j, w in enumerate(sorted(set.union(*doc)))}
    idf = np.float32([1 + np.log(len(doc) / (1 + sum(w in d for d in doc))) for w in vocab])
    x = np.stack([vetor(s, vocab, idf) for s, _ in pairs])
    y = np.eye(len(labels), dtype=np.float32)[[i for _, i in pairs]]
    rng = np.random.default_rng(492)
    a = rng.normal(0, 0.05, (len(vocab), 48)).astype("f")
    b = rng.normal(0, 0.10, (48, len(labels))).astype("f")
    for _ in range(300):
        h = np.tanh(x @ a)
        logits = h @ b
        pred = np.exp(logits - logits.max(axis=1, keepdims=True))
        err = (pred / pred.sum(axis=1, keepdims=True) - y) / len(y)
        da = x.T @ ((err @ b.T) * (1 - h**2))
        b -= 4.0 * (h.T @ err + 0.0001 * b)
        a -= 4.0 * (da + 0.0001 * a)
    return vocab, idf, a, b, labels


def salvar(path):
    vocab, idf, a, b, labels = treinar()
    with Path(path).open("xb") as f:
        np.savez(f, vocab=list(vocab), idf=idf, a=a, b=b, labels=labels)
    return sum(len(s.split("|")) for s in EXEMPLOS.values())


@lru_cache(maxsize=2)
def carregar(path, stamp):
    with np.load(path, allow_pickle=False) as f:
        labels = f["labels"].tolist()
        if labels not in (sorted(EXEMPLOS), CLASSES_V1):
            raise ValueError("COSMOS_MODELO: classes incompatíveis.")
        return {w: j for j, w in enumerate(f["vocab"].tolist())}, f["idf"], f["a"], f["b"], labels


@lru_cache(maxsize=1)
def _expressoes():
    return sorted(
        ((normal(e), k) for k, v in EXEMPLOS.items() for e in v.split("|") if len(normal(e).split()) >= 2),
        key=lambda z: -len(z[0]),
    )


def expressao(s, raiz):
    """Known compound descriptions. Never report a phrase match as neural inference."""
    if not (raiz / "intencao-v2.npz").is_file() or re.search(
        r"\b(nao|sem|exceto|not|without|except|evite|ignore|nunca)\b", s
    ):
        return None
    for phrase, label in _expressoes():
        if " " + phrase + " " in " " + s + " ":
            return None if label == "fora" else dict(tema=label, modelo="frase", expressao=phrase)
    return None


def inferir(s, raiz):
    path = raiz / "intencao-v2.npz"
    if not path.is_file():
        path = raiz / "intencao-v1.npz"
    if not path.is_file():
        return None
    if path.resolve() != path or path.stat().st_size > 4 * 1024**2:
        raise ValueError("COSMOS_MODELO: arquivo inválido.")
    if re.search(r"\b(nao|sem|exceto|not|without|except|evite|ignore|nunca)\b", s):
        return None
    if re.search(r"\bluzes (no norte|no sul|da cidade)\b", s):
        return None
    vocab, idf, a, b, labels = carregar(path, path.stat().st_mtime_ns)
    words = {w for w in termos(s) if w in vocab and w.startswith("w:")}
    if len(words) < 2 and not words & {
        "w:geminidas",
        "w:leonidas",
        "w:perseids",
        "w:cosmonauta",
        "w:earthrise",
        "w:sunspots",
        "w:geminids",
    }:
        return None
    logits = np.tanh(vetor(s, vocab, idf) @ a) @ b
    i = int(np.argmax(logits))
    label = labels[i]
    score = 1.0 / float(np.exp(logits - logits[i]).sum())
    if label == "fora" or score < 0.72:
        return None
    # Disallow guesses based on loose fragments from unrelated subjects.
    if not any(len(words & termos(e)) >= min(2, len(words)) for e in EXEMPLOS[label].split("|")):
        return None
    return dict(
        tema=label, modelo="intencao-v2" if labels != CLASSES_V1 else "intencao-v1", indice=round(score, 4)
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description="Train a candidate, never overwrite a live checkpoint.")
    cli.add_argument("destino", type=Path)
    print("examples", salvar(cli.parse_args().destino))
