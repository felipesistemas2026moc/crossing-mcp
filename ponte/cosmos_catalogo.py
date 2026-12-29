"""Read-only local science archive and bilingual shot selection for Crossing."""

import csv
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from cosmos_importar import TEMAS, normal, pasta

PLANETAS = {
    "mercurio": "mercury",
    "venus": "venus",
    "terra": "earth",
    "marte": "mars",
    "jupiter": "jupiter",
    "saturno": "saturn",
    "urano": "uranus",
    "netuno": "neptune",
    "lua": "moon",
    "sol": "sun",
}
GIGANTES = {"jupiter", "saturno", "urano", "netuno"}
PROBES = {
    "juno",
    "voyager",
    "cassini",
    "galileo",
    "new_horizons",
    "parker",
    "osiris",
    "perseverance",
    "curiosity",
    "sonda",
}
ALIAS = {
    "webb": "james webb|jwst|webb",
    "hubble": "hubble",
    "osiris": "osiris rex|bennu",
    "parker": "parker solar probe|sonda parker",
    "andromeda": "andromeda|m31",
    "via_lactea": "via lactea|milky way",
    "new_horizons": "new horizons",
    "iss": "iss|estacao espacial|space station",
    "foguete": "foguete|foguetes|artemis|falcon 9|rocket|rockets|decolagem",
    "nave": "nave|naves|spacecraft|spaceship|onibus espacial|capsula orion",
    "sonda": "sonda|sondas|probe",
    "astronauta": "astronauta|astronautas|astronaut|spacewalk",
    "buraco_negro": "buraco negro|buracos negros|horizonte de eventos|black hole|event horizon|disco de acrecao",
    "supernova": "supernova|supernovas|supernovae|explosao estelar",
    "galaxia": "galaxia|galaxias|galaxy|galaxies",
    "nebulosa": "nebulosa|nebulosas|nebula|poeira cosmica|poeira interestelar|gases interestelares|nuvem de gas|gas cosmico|cosmic dust",
    "sol": "sol|solar flare|erupcao solar|superficie solar|coroa solar|sun",
    "estrela": "estrela|estrelas|star|stars|superficie estelar|fusao nuclear",
    "satelite": "satelite|satelites|satellite",
    "materia_escura": "materia escura|dark matter",
    "multiverso": "multiverso|multiverse|universos paralelos",
    "tempo": "viagem no tempo|viagem temporal|time travel",
    "tunel": "buraco de minhoca|buracos de minhoca|wormhole",
    "gravidade": "gravidade|gravitacao|espaco tempo|espaçotempo|relatividade|gravity|spacetime|space time|ondas gravitacionais",
    "magnetismo": "eletromagnetismo|campo magnetico|magnetosfera|magnetismo|electromagnetism",
    "fraca": "energia fraca|forca fraca|interacao fraca|decaimento beta|weak interaction",
    "emaranhado": "entrelacamento|emaranhamento|entanglement|foton emaranhado",
    "acelerador": "acelerador|lhc|cern|particle collider|colisao de particulas",
    "molecula": "molecula|moleculas|molecule|molecules|orbital atomico|quimica quantica|molecular",
    "atomica": "explosao atomica|explosao nuclear|bomba atomica|nuclear explosion",
    "meteoro": "chuva de meteoros|meteoro|meteoros|perseidas|geminidas|leonidas|meteor shower|geminids|leonids|estrela cadente|estrelas cadentes|shooting star|shooting stars",
    "meteorito": "meteorito|meteoritos|meteorite|meteorites",
    "asteroide": "asteroide|asteroides|asteroid",
    "cometa": "cometa|comet",
    "vulcao": "vulcao|vulcoes|erupcao vulcanica|lava|volcano",
    "olhar": "mapa mundi|mapa mundial|world map|mapa da terra",
    "luz": "velocidade da luz|speed of light|voo de luz",
    "universo": "universo|cosmos|universe|big bang|expansao cosmica|teia cosmica",
    "telescopio_dados": "campo profundo|deep field|smacs 0723|abell 1689",
    "nascimento": "nuvens de gas|gases|gas interestelar|poeira estelar|nuvem molecular",
    "plutao": "plutao|pluto",
    "tita": "tita|titan",
    "encelado": "encelado|enceladus",
    "terra": "terra|terrestre|earth",
    "lua": "lua|luar|moon|lunar|apollo 11|apollo 17",
    "sistema": "sistema solar|solar system",
    "exoplaneta": "exoplaneta|exoplanetas|exoplanet",
    "planeta": "planeta|planetas|planet|planets",
    "aurora": "aurora|auroras|luzes do norte|luzes do sul|northern lights|southern lights",
    "microscopio": "microscopio|microscope",
    "telescopio": "telescopio|telescope",
    "anel": "aneis de saturno|saturn rings|aneis planetarios|anéis|rings",
    "gps": "gps|sistema de posicionamento global",
    "colisao": "colisao|colisoes|colidem|collision|colidindo",
    "agua": "oceano pacifico|oceanos terrestres|pacific ocean",
    "europa": "lua europa|europa de jupiter|europa clipper",
    "io": "lua io|io de jupiter|vulcoes de io",
    "ruptura": "despedacando|despedaca|se parte|fragmentacao|explode|explodindo|explosao|destruicao|shatters|explosion",
}


def raiz():
    return (
        Path(os.environ["CROSSING_COSMOS_ARCHIVE"]).resolve()
        if os.environ.get("CROSSING_COSMOS_ARCHIVE")
        else pasta()
    )


def ler(query, args=()):
    root = raiz()
    path = root / "catalogo.sqlite"
    if not path.exists():
        return []
    if path.resolve() != path:
        raise ValueError("COSMOS_ARQUIVO: índice redirecionado.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(query, args)]


def caminho(item):
    root = raiz()
    arq = root / item["arquivo"]
    if not re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{64}\.(jpg|png|mp4)", item["arquivo"]) or arq.resolve() != arq:
        raise ValueError("COSMOS_ARQUIVO: referência inválida.")
    if not arq.is_file() or arq.stat().st_size != item["bytes"] or arq.stat().st_size > 400 * 1024**2:
        raise ValueError("COSMOS_ARQUIVO: mídia incompleta.")
    with arq.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != item["sha"]:
            raise ValueError("COSMOS_ARQUIVO: conteúdo alterado.")
    return arq


def por_sha(sha):
    r = ler("SELECT * FROM itens WHERE sha=?", (sha,))
    if not r:
        raise ValueError("COSMOS_ARQUIVO: item indisponível.")
    return r[0]


def mapas():
    return {it["tema"]: it for it in ler("SELECT * FROM itens WHERE classe='textura' AND status='mapa'")}


@lru_cache(maxsize=2)
def _extras(path, mtime):
    with open(path, encoding="utf-8-sig") as src:
        return {normal(r["pl_name"]): r for r in csv.DictReader(src) if r.get("pl_name")}


def extras():
    p = raiz() / "exoplanetas.csv"
    return _extras(p, p.stat().st_mtime_ns) if p.is_file() and p.resolve() == p else {}


def exoplaneta(s):
    parts = s.split()
    catalogo = extras()
    for n in range(min(8, len(parts)), 1, -1):
        for i in range(len(parts) - n + 1):
            row = catalogo.get(" ".join(parts[i : i + n]))
            if row:
                return row
    return None


def temas(s):
    t = " " + s + " "
    return {
        k
        for k in set(TEMAS) | set(ALIAS)
        if any(
            " " + normal(a) + " " in t
            for a in (ALIAS.get(k, k.replace("_", " ")) + "|" + PLANETAS.get(k, "")).split("|")
            if a
        )
    }


def assuntos(s):
    found = temas(s)
    if found == {"estrela"} and re.search(r"\b(bercario de estrelas|star nursery|stellar nursery)\b", s):
        return {"nebulosa"}, None
    if "sonda" in found and re.search(
        r"\b(sonda|probe) (fotografa|registra|observa|captures|photographs)\b", s
    ):
        # The object of the observation is the subject. Never drop a named mission.
        if (found - {"sonda"}) & (PLANETAS.keys() | {"planeta"}):
            found.remove("sonda")
    if found and found != {"planeta"}:
        return found, None
    from cosmos_idioma import inferir

    pred = inferir(s, raiz())
    if found and pred and pred["tema"] not in PLANETAS:
        return found, None
    return ({pred["tema"]}, pred) if pred else (found, None)


def perfil(sha):
    if not ler("SELECT 1 FROM sqlite_master WHERE type='table' AND name='perfil_atlas'"):
        return None
    rows = ler("SELECT dados FROM perfil_atlas WHERE sha=?", (sha,))
    if rows:
        return json.loads(rows[0]["dados"])


DETALHES = {
    "dunas": "dunes|sand dune",
    "cratera": "crater",
    "crateras": "crater",
    "tempestade": "storm|hurricane|cyclone",
    "furacao": "hurricane|typhoon|cyclone",
    "noite": "night|city lights",
    "noturno": "night",
    "noturna": "night",
    "amanhecer": "sunrise|dawn",
    "por do sol": "sunset",
    "gelo": "ice|glacier",
    "geleira": "glacier",
    "oceano": "ocean",
    "eclipse": "eclipse",
    "mancha vermelha": "red spot",
    "aneis": "rings|ring",
    "nuvens": "clouds",
    "lava": "lava",
    "erupcao": "eruption|erupting",
    "espiral": "spiral",
    "bracos espirais": "spiral",
    "aglomerado": "cluster",
    "pilares da criacao": "pillars of creation",
    "bercario": "nursery|star forming|star formation",
    "espelhos": "mirror",
    "espelho": "mirror",
    "lancamento": "launch|liftoff",
    "decolagem": "liftoff|launch",
    "pouso": "landing|touchdown",
    "caminhada": "spacewalk|eva",
    "solar": "solar",
    "rover": "rover",
    "panoramica": "panorama|panoramic",
}


def detalhes(s):
    return [v.split("|") for k, v in DETALHES.items() if " " + k + " " in " " + s + " "]


def candidatos(tema, s, usados=(), so_video=False, revisados=False, semente=0, formato=""):
    # Only named topics, curate unknown assets before using them as actual footage.
    rows = ler(
        "SELECT * FROM itens WHERE tema=? AND classe IN ('filmagem','imagem','ilustracao','arte') AND status IN ('revisado','candidato','validado_auto')",
        (tema,),
    )
    words = set(s.split()) - {
        "sobre",
        "a",
        "e",
        "de",
        "no",
        "o",
        "em",
        "uma",
        "do",
        "da",
        "com",
        "na",
        "the",
        "of",
        "for",
    }
    out = []
    especificos = detalhes(s)
    perfis = {}
    if rows and ler("SELECT 1 FROM sqlite_master WHERE type='table' AND name='perfil_atlas'"):
        perfis = {
            r["sha"]: json.loads(r["dados"])
            for r in ler("SELECT sha,dados FROM perfil_atlas JOIN itens USING(sha) WHERE tema=?", (tema,))
        }
    for it in rows:
        if (
            revisados
            and it["status"] not in ("revisado", "validado_auto")
            or so_video
            and it["classe"] != "filmagem"
        ):
            continue
        title = normal(it["titulo"])
        tags = normal(it["termos"])
        if not title:
            continue
        hit = words.intersection(title.split())
        score = (
            4 * len(hit) + len(words.intersection(tags.split())) + min(3, it["largura"] * it["altura"] / 2e6)
        )
        score += (
            15 * (it["status"] in ("revisado", "validado_auto"))
            + 3 * (it["classe"] == "filmagem")
            - 5 * (it["classe"] == "ilustracao")
        )
        for group in especificos:
            score += max(9 if t in title else 5 if t in tags else 0 for t in group)
        info = perfis.get(it["sha"], {})
        score += 2 * (info.get("aptidao", 0.5) - 0.5)
        if tema in info.get("rotulos", ()):
            score += 0.55
        it["_perfil"] = info
        if formato:
            ratio = it["largura"] / max(1, it["altura"])
            target = {"vertical": 9 / 16, "quadrado": 1}.get(formato, 16 / 9)
            score += 2 * min(ratio, target) / max(ratio, target)
        if semente:
            # Select among comparable takes without letting random noise outweigh a subject match.
            key = f"{semente}:{it['sha']}".encode()
            score += int(hashlib.sha256(key).hexdigest()[:8], 16) / 2**31
        score -= 40 * (it["sha"] in usados)
        out.append((score, it))
    return [it for _, it in sorted(out, key=lambda t: (-t[0], t[1]["sha"]))]


def resumo(item):
    return {
        k: item[k]
        for k in (
            "sha",
            "tema",
            "titulo",
            "classe",
            "autor",
            "pagina",
            "largura",
            "altura",
            "status",
            "duracao",
        )
    }


def catalogo_cosmos(busca: str = "", limite: int = 8) -> dict:
    """Inventário de mídias científicas locais e créditos. Candidatos exigem revisão. Busca por assunto ou nome de missão."""
    from cosmos_movimento import TEMAS, opcoes
    from cosmos_atmosfera import PERFIS

    if not 1 <= limite <= 50 or len(busca) > 300:
        raise ValueError("COSMOS_BUSCA: use limite de 1 a 50 e até 300 caracteres.")
    s = normal(busca)
    stats = ler(
        "SELECT tema,classe,status,count(*) AS total,sum(bytes) AS bytes FROM itens GROUP BY tema,classe,status ORDER BY tema"
    )
    hits, pred = assuntos(s) if s else (set(), None)
    lista = []
    for t in sorted(hits):
        lista += candidatos({"telescopio_dados": "materia_escura", "nascimento": "nebulosa"}.get(t, t), s)[
            :limite
        ]
    if s and not lista:
        lista = ler(
            "SELECT * FROM itens WHERE (lower(titulo) LIKE ? OR termos LIKE ?) AND status IN ('revisado','candidato','validado_auto') ORDER BY status='candidato',largura DESC LIMIT ?",
            ("%" + s + "%", "%" + s + "%", limite),
        )
    return dict(
        total=sum(x["total"] for x in stats),
        bytes_total=sum(x["bytes"] for x in stats),
        efeitos=[*TEMAS, "imersao"],
        imersao=dict(mundos=list(PERFIS), uso="Voo procedural sem fonte e com câmera móvel."),
        interpretacao=pred,
        temas=stats if not s else [x for x in stats if x["tema"] in hits],
        exoplanetas=len(extras()),
        exoplaneta=exoplaneta(s) if s else None,
        itens=[
            dict(
                resumo(x),
                perfil=x["_perfil"] if "_perfil" in x else perfil(x["sha"]),
                efeitos_possiveis=opcoes(x["tema"]) if x["classe"] not in ("filmagem", "textura") else [],
            )
            for x in lista[:limite]
        ],
        aviso="O catálogo da NASA inclui fotos processadas e ilustrações. Confira a página e os créditos de cada item antes da publicação.",
    )
