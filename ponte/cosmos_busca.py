"""Search intents shared by archive discovery and shot planning. Identity precedes similarity."""

from contextlib import closing
from functools import lru_cache
import json
import re
import sqlite3

from cosmos_importar import normal

# Names that cannot be substituted with another example from the same category.
NOMES = {
    "asteroide": "apophis|apofis|bennu|ryugu|vesta|ceres|toutatis|eros|didymos|dimorphos|itokawa|psyche",
    "cometa": "halley|neowise|ison|hale bopp|churyumov gerasimenko|67p",
    "voyager": "voyager 1|voyager 2",
    "lua": "apollo 11|apollo 12|apollo 14|apollo 15|apollo 16|apollo 17",
    "foguete": "falcon 9|saturn v",
}
NOME = {n: k for k, terms in NOMES.items() for n in terms.split("|")}
NOME_RE = re.compile(r"\b(?:" + "|".join(map(re.escape, NOME)) + r")\b")
ASSUNTOS = {
    "boreal": r"boreal|boreais|borealis|luzes do norte|northern lights",
    "austral": r"austral|austrais|australis|luzes do sul|southern lights",
    "pluma": r"plumes?|plumas?",
    "divisao": r"divisao de cassini|cassini division",
    "pilares": r"pilares da criacao|pillars of creation",
    "eclipse_solar": r"solar eclipse|eclipse solar|eclipse do sol|totalidade solar",
    "eclipse_lunar": r"lunar eclipse|eclipse lunar|eclipse da lua|blood moon|lua de sangue",
    "mancha": r"great red spot|grande mancha vermelha|red spot|mancha vermelha",
    "equipe": r"briefing|interview|press conference|coletiva|portrait|meeting|conference|visita|equipe",
    "amostra": r"laboratorio|laboratory|lab|amostras?|samples?|clean room|sala limpa|glovebox",
    "instrumento": r"instrumentos?|instruments?|espelhos?|mirrors?|assembly|montagem|assembly room|testing|teste",
    "lancamento": r"lancamentos?|launch(?:es|ing)?|liftoff|lift off|decol\w*|ignicao|ignition",
    "pouso": r"landing|touchdown|pous\w*|descent|descida|alunissagem",
    "orbita": r"orbita\w*|orbit\w*|flyby|sobrevo\w*|voando|em voo|in flight",
    "superficie": r"superfic\w*|surface|solo|terreno|terrain|crater\w*|dun[ea]s?|regio|hemisphere close up|planit\w*|mons|canyon\w*|topogra\w*|montanh\w*",
    "atmosfera": r"atmospher\w*|atmosfer\w*|nuvens?|nuvem|cloud\w*|nevoa|cloudscape|vento\w*|wind\w*",
    "tempestade": r"storm\w*|tempestad\w*|furac\w*|hurricane\w*|cyclon\w*|ciclon\w*|vortex|vortice\w*",
    "anel": r"rings?|aneis|anel",
    "noturno": r"noite|noturn\w*|night\w*|city lights",
    "anotacao": r"annotated|labeled|labelled|diagram\w*|anotad\w*|infographic\w*|infografico|mapa|map",
    "global": r"full disk|globo|globe|hemispheric|whole planet|global|disco inteiro|lua cheia|full moon|planeta inteiro",
    "horizonte": r"horizonte(?! de eventos)|limb|(?<!event )horizon",
    "plataforma": r"plataforma|launch pad|launchpad",
    "extraveicular": r"extraveicular|caminhada espacial|spacewalk\w*|extravehicular|eva",
    "interior": r"dentro da (?:estacao|nave|iss)|interior da (?:estacao|nave|iss)|inside the (?:iss|space station|spacecraft)|cabin",
    "erupcao_solar": r"erup\w* solar\w*|protuberancia\w* solar\w*|solar (?:flare|prominence|eruption)s?",
    "dunas": r"dun[ea]s?",
    "cauda": r"cauda|tail",
    "detalhe": r"detalhe\w*|close up|closeup|close|zoom|recorte",
    "panoramica": r"panoram\w*|wide field|wide view|campo amplo",
    "espiral": r"espira\w*|spiral\w*",
    "gelo": r"ice|gelo|glacier\w*|geleira\w*|congelad\w*",
    "lava": r"lava|erup\w*|erupt\w*|magma|vulca\w*|volcan\w*",
    "poeira": r"dust|poeira|gas e poeira",
    "lua": r"lunar|moon|lua",
    "estrelas": r"star cluster|aglomerado estelar|stars|estrelas",
}
PADROES = {k: re.compile(r"\b(?:" + v + r")\b") for k, v in ASSUNTOS.items()}


@lru_cache(maxsize=256)
def atributos(s):
    return frozenset(k for k, p in PADROES.items() if p.search(s))


def canonico(s):
    s = re.sub(r"\bapolo (?=1[124567]\b)", "apollo ", s)
    s = re.sub(r"\bvoyager (?:um|one)\b", "voyager 1", s)
    return re.sub(r"\bvoyager (?:dois|two)\b", "voyager 2", s)


def nomes(s):
    return [n if n != "apofis" else "apophis" for n in NOME_RE.findall(s)]


def registro(item, visual):
    title = normal(item["titulo"])
    tags = atributos(title)
    topic = item["tema"]
    orientation = (
        "vertical"
        if item["altura"] > item["largura"]
        else ("horizontal" if item["altura"] < item["largura"] else "quadrado")
    )
    roles = ["plano_geral"]
    if tags & {"instrumento", "amostra", "equipe"}:
        roles = ["bastidores"]
    elif tags & {"pouso", "lancamento", "orbita"}:
        roles = ["manobra"]
    elif tags & {"detalhe", "superficie"}:
        roles = ["detalhe"]
    if item["classe"] == "textura":
        roles = ["mapa"]
    return dict(
        colecao=f"{topic}/{item['classe']}/{roles[0]}",
        enquadramento=orientation,
        nomes=nomes(title),
        marcas=sorted(tags),
        **visual,
    )


@lru_cache(maxsize=2)
def _indice(path, stamp):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] not in (2, 3, 4, 5):
            raise ValueError("COSMOS_INDICE: incompatible schema")
        return {sha: json.loads(d) for sha, d in db.execute("SELECT sha,dados FROM busca")}


@lru_cache(maxsize=2)
def _cobertura(path, stamp):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] not in (3, 4, 5):
            return {}
        row = db.execute("SELECT avaliacao FROM classificador").fetchone()
        return json.loads(row[0]).get("exemplos", {}) if row else {}


def _arquivo(root):
    for version in (5, 4, 3):
        path = root / f"busca-v{version}.sqlite"
        if path.exists():
            return path
    return root / "busca-v2.sqlite"


def cobertura(root):
    path = _arquivo(root)
    if not path.is_file() or path.resolve() != path:
        return {}
    st = path.stat()
    return dict(_cobertura(path, (st.st_ino, st.st_mtime_ns, st.st_size)))


def indice(root):
    path = _arquivo(root)
    if not path.is_file():
        return {}
    if path.resolve() != path:
        raise ValueError("COSMOS_INDICE: invalid path")
    st = path.stat()
    return _indice(path, (st.st_ino, st.st_mtime_ns, st.st_size))


def enquadrar(tema, query, planos):
    """Bound visual preferences independently of query length. Hard filters run first."""
    if not planos:
        return 0
    wanted = query.intersection(planos)
    if "superficie" in wanted and tema in ("perseverance", "curiosity") and "solo_rover" in planos:
        wanted = (wanted - {"superficie"}) | {"solo_rover"}
    if "erupcao_solar" in wanted:
        wanted = wanted - {"lava"}
    if "dunas" in wanted:
        wanted = wanted - {"superficie"}
    if "plataforma" in wanted and "lancamento" in wanted:
        wanted = wanted - {"lancamento"}
    if not wanted:
        return 0
    return 7 * sum(max(-1, min(1, planos[k])) for k in sorted(wanted)) / len(wanted)


def pontuar(item, s, meta, estrito=False):
    title = normal(item["titulo"])
    query = atributos(s)
    tags = atributos(title)
    text = title + " " + normal(item.get("termos", ""))
    ids = nomes(s)
    if ids and not all(n in nomes(text) for n in ids):
        return None
    if (query & {"eclipse_solar", "eclipse_lunar", "mancha", "divisao", "pilares"}) - tags:
        return None
    if item["tema"] == "aurora" and (query & {"boreal", "austral"}) - tags:
        return None
    if item["tema"] == "io" and "lava" in query and not tags & {"lava", "pluma"}:
        return None
    if ids and "amostra" in query and "amostra" not in tags:
        return None
    if ids and "amostra" in tags and "amostra" not in query:
        return None
    if (
        "voyager" in s
        and re.search(r"\b(alcanca|passa|chega|reaches|flies|passes)\b", s)
        and "instrumento" in tags
    ):
        return None
    if "orbita" in query and tags & {"amostra", "equipe", "lancamento", "instrumento"} - query:
        return None
    if (
        item["tema"] == "venus"
        and "atmosfera" in query
        and "atmosfera" not in tags
        and "superficie" not in query
    ):
        return None
    if "equipe" in tags and "equipe" not in query and estrito:
        return None
    if estrito and "anotacao" in tags and "anotacao" not in query:
        return None
    score = 8 * len(tags & query) + 2 * len(query & atributos(text))
    if item["tema"] in {"io", "lua", "tita", "europa", "encelado"} and not (
        item["tema"] == "lua" and "global" in query and meta and meta.get("planos")
    ):
        score += 8 * (item["tema"] in title.split())
    score += 12 * len(set(ids) & set(nomes(title)))
    score -= 6 * len((tags - query) & {"equipe", "instrumento", "anotacao", "amostra"})
    if meta:
        planos = meta.get("planos")
        if planos and "global" in query and "disco_inteiro" in meta:
            # A circular crater can resemble a planet in a square center crop.
            # Verify the limb in the original aspect ratio before rewarding a full disk.
            from cosmos_movimento import DISCOS

            if item["tema"] in DISCOS.split():
                limb = 1 if meta["disco_inteiro"] else -0.5
                planos = {**planos, "global": 0.75 * limb + 0.25 * planos.get("global", 0)}
        score += enquadrar(item["tema"], query, planos)
        labels = meta.get("visuais", [])
        for q in query:
            if q in labels:
                score += 1.5 / (1 + labels.index(q))
        if "atmosfera" in query and "tempestade" in labels:
            score += 1.0
        # Cross-fitted visual score is only a tie-breaker. It cannot override explicit identities.
        score += 2 * max(-1, min(1, meta.get("afinidade", 0)))
        audit = meta.get("classificacao", {})
        if audit.get("motivo") == "conflito_visual" and item.get("status") == "validado_auto":
            score -= 2
        if audit.get("motivo") == "divergencia" and item.get("status") == "validado_auto":
            # Preserve hard matches (identity, exact asset, mission) and manual reviews.
            score -= min(3, 0.5 + 3 * max(0, audit.get("margem", 0)))
        if meta.get("visuais", [""])[0].startswith("rejeitar_") and not query & {
            "instrumento",
            "equipe",
            "amostra",
            "anotacao",
        }:
            score -= 5
    return score
