"""Operator-only importer. No network requests from the renderer or MCP client."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from PIL import Image

TEMAS = {
    "mercurio": "Mercury MESSENGER|Mercury planet Mariner",
    "venus": "Venus Magellan|Venus clouds planet",
    "terra": "Earth blue marble|Earth limb space station|Earth full disk",
    "lua": "Apollo lunar surface|Moon LRO crater|Apollo 11 moonwalk|Lunar module Apollo",
    "marte": "Mars Curiosity panorama|Mars Perseverance landscape|Mars Viking planet|Mars dunes",
    "jupiter": "Jupiter JunoCam|Jupiter Red Spot|Jupiter Hubble",
    "saturno": "Saturn rings Cassini|Saturn Cassini planet|Saturn north pole",
    "urano": "Uranus Voyager|Uranus Webb",
    "netuno": "Neptune Voyager|Neptune Webb",
    "sol": "solar flare SDO|sun corona eclipse|solar prominence",
    "andromeda": "Andromeda Galaxy|M31 galaxy",
    "via_lactea": "Milky Way galaxy|Galactic Center",
    "galaxia": "spiral galaxy Hubble|galaxies Webb|colliding galaxies|galaxy cluster",
    "nebulosa": "nebula Webb|Hubble nebula|star forming region|cosmic dust nebula",
    "supernova": "supernova remnant|Cassiopeia A Chandra|crab nebula",
    "buraco_negro": "black hole accretion|supermassive black hole",
    "estrela": "stars cluster Hubble|binary star|neutron star|star cluster Webb",
    "multiverso": "universe expansion",
    "materia_escura": "dark matter lensing|gravitational lensing",
    "webb": "James Webb space telescope|Webb telescope mirrors",
    "hubble": "Hubble space telescope orbit|Hubble servicing mission",
    "juno": "Juno spacecraft|Juno launch",
    "iss": "International Space Station orbit|ISS solar array",
    "astronauta": "spacewalk astronaut EVA|Apollo astronaut Moon",
    "foguete": "Artemis I liftoff|Saturn V launch|Falcon 9 liftoff|space shuttle liftoff",
    "nave": "Orion spacecraft|space shuttle orbit|Crew Dragon spacecraft",
    "satelite": "satellite orbit Earth|Landsat satellite|weather satellite",
    "gps": "GPS satellite",
    "meteoro": "Perseid meteor|meteor shower",
    "meteorito": "meteorite Antarctica|meteorite collection|meteorite sample",
    "asteroide": "asteroid Bennu|asteroid Vesta|asteroid surface",
    "cometa": "comet nucleus|comet tail",
    "vulcao": "volcano eruption|lava flows|volcanic plume",
    "aurora": "aurora space station|aurora borealis",
    "exoplaneta": "exoplanet planet|TRAPPIST-1 planet",
    "plutao": "Pluto New Horizons",
    "europa": "Europa moon Jupiter",
    "tita": "Titan Saturn moon",
    "encelado": "Enceladus plumes",
    "io": "Io volcano Jupiter",
    "voyager": "Voyager spacecraft",
    "cassini": "Cassini spacecraft",
    "galileo": "Galileo spacecraft",
    "new_horizons": "New Horizons spacecraft",
    "parker": "Parker Solar Probe",
    "osiris": "OSIRIS-REx sample",
    "perseverance": "Perseverance rover",
    "curiosity": "Curiosity rover",
    "sonda": "space probe spacecraft|Mariner spacecraft|Pioneer spacecraft|Dawn spacecraft",
    "telescopio": "Chandra observatory|Spitzer telescope|space telescope",
    "microscopio": "electron microscope",
    "magnetismo": "magnetosphere magnetic field",
    "agua": "Earth ocean Pacific",
    "colisao": "DART asteroid impact|impact crater Earth",
    "gravidade": "gravity waves|gravitational waves",
    "molecula": "molecules space",
}
MAPS = {
    "sol": "2k_sun",
    "mercurio": "2k_mercury",
    "venus": "2k_venus_atmosphere",
    "venus_solo": "2k_venus_surface",
    "terra": "8k_earth_daymap",
    "noite": "8k_earth_nightmap",
    "nuvens": "2k_earth_clouds",
    "lua": "8k_moon",
    "marte": "8k_mars",
    "jupiter": "8k_jupiter",
    "saturno": "8k_saturn",
    "urano": "2k_uranus",
    "netuno": "2k_neptune",
    "estrelas": "8k_stars_milky_way",
}
NASA = "https://images-api.nasa.gov"
USO = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
SSS = "https://www.solarsystemscope.com/textures/"
MIB = 1024**2
HOSTS = {
    "images-api.nasa.gov",
    "images-assets.nasa.gov",
    "www.solarsystemscope.com",
    "exoplanetarchive.ipac.caltech.edu",
}


def normal(s):
    return " ".join(
        re.findall(
            "[a-z0-9]+", unicodedata.normalize("NFKD", str(s).lower()).encode("ascii", "ignore").decode()
        )
    )


def pasta():
    return (
        Path(os.environ.get("TRAVESSIA_MCP_HOME") or Path(__file__).resolve().parents[1] / "Filmes")
        / "cosmos"
    )


def conectar(root):
    root.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(root / "catalogo.sqlite", timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("""CREATE TABLE IF NOT EXISTS itens(
        sha TEXT PRIMARY KEY,id TEXT UNIQUE, tema TEXT, titulo TEXT, classe TEXT,
        autor TEXT, pagina TEXT, url TEXT, termos TEXT, data TEXT, arquivo TEXT,
        largura INTEGER,altura INTEGER,bytes INTEGER,duracao REAL, status TEXT)""")
    c.execute("CREATE INDEX IF NOT EXISTS assunto ON itens(tema,status)")
    c.commit()
    return c


def registrar(c, root, info, blob, ext, w, h, dur=0.0):
    sha = hashlib.sha256(blob).hexdigest()
    rel = Path(sha[:2]) / (sha + ext)
    arq = root / rel
    if c.execute("SELECT 1 FROM itens WHERE sha=? OR id=?", (sha, info["id"])).fetchone():
        return False
    arq.parent.mkdir(exist_ok=True)
    if arq.parent.is_symlink():
        raise ValueError("symlink")
    if not arq.exists():
        with tempfile.NamedTemporaryFile(dir=arq.parent, delete=False) as f:
            f.write(blob)
        os.replace(f.name, arq)
    if arq.is_symlink() or hashlib.sha256(arq.read_bytes()).hexdigest() != sha:
        raise ValueError("digest")
    with c:
        c.execute(
            "INSERT INTO itens VALUES(" + ",".join("?" * 16) + ")",
            (
                sha,
                *(
                    info.get(k, "")
                    for k in ["id", "tema", "titulo", "classe", "autor", "pagina", "url", "termos", "data"]
                ),
                rel.as_posix(),
                w,
                h,
                len(blob),
                dur,
                info.get("status", "candidato"),
            ),
        )
    return True


def baixar(http, url, limite=16 * MIB):
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc not in HOSTS:
        raise ValueError("invalid host")
    with http.stream("GET", url) as r:
        if r.status_code == 429:
            time.sleep(3)
        r.raise_for_status()
        if int(r.headers.get("Content-Length", 0)) > limite:
            raise ValueError("size")
        buf = bytearray()
        for bloco in r.iter_bytes(65536):
            if len(buf) + len(bloco) > limite:
                raise ValueError("size")
            buf.extend(bloco)
        return bytes(buf)


def foto(http, info):
    b = baixar(http, info["url"], 32 * MIB)
    with Image.open(io.BytesIO(b), formats=["JPEG", "PNG"]) as im:
        w, h = im.size
        if w * h > 48_000_000 or max(w, h) < 1024 or min(w, h) < 500:
            raise ValueError("dimensions")
        ext = ".jpg" if im.format == "JPEG" else ".png"
        im.load()
        if im.mode not in ("L", "RGB", "RGBA"):
            raise ValueError("colour")
        if max(im.convert("L").resize((64, 64)).getextrema()) < 12:
            raise ValueError("empty")
    return info, b, ext, w, h


def buscar(http, q, tipo="image"):
    url = str(httpx.URL(NASA + "/search", params={"q": q, "media_type": tipo, "page_size": 100}))
    return json.loads(baixar(http, url, 6 * MIB))["collection"]["items"]


def metadado(item, tema):
    d = item["data"][0]
    nid = d["nasa_id"]
    if not re.fullmatch(r"[\w .()_\u2019-]{1,200}", nid) or ".." in nid:
        raise ValueError("id")
    title = d.get("title", "")[:290]
    desc = normal(d.get("description", "")[:1100])
    tags = normal(" ".join(d.get("keywords") or [])[:750])
    text = normal(title) + " " + desc
    if re.search(
        r"artist s|artist concept|artist impression|concept art|illustration|rendering|animation|simulated|simulation|computer generated|composite illustration",
        text,
    ):
        classe = "ilustracao"
    elif re.search(r"diagram|chart|infographic|graph of|spectrum of|map of|poster|logo|illustrated", text):
        classe = "grafico"
    else:
        classe = "imagem"
    return dict(
        id=nid,
        tema=tema,
        titulo=title,
        classe=classe,
        autor="NASA / "
        + str(d.get("center", ""))
        + " "
        + str(d.get("secondary_creator") or d.get("photographer") or "")[:220],
        pagina="https://images.nasa.gov/details/" + quote(nid, safe=""),
        termos=tags[:480] + " " + desc[:400],
        data=str(d.get("date_created", ""))[:10],
    )


def candidatos(http, q, tema, known, alta=False):
    items = buscar(http, q)

    def rank(item):
        title = normal(item["data"][0]["title"])
        return sum(w in title.split() for w in normal(q).split())

    for item in sorted(items, key=rank, reverse=True):
        try:
            info = metadado(item, tema)
        except (ValueError, KeyError):
            continue
        if info["id"] in known or info["classe"] == "grafico":
            continue
        if alta:
            originals = [
                link
                for link in item.get("links", [])
                if link.get("rel") == "canonical"
                and link.get("href", "").lower().endswith((".jpg", ".png"))
                and (link.get("size") or 0) <= 32 * MIB
                and (link.get("width") or 1) * (link.get("height") or 1) <= 48_000_000
            ]
            if originals:
                yield dict(info, url=originals[0]["href"])
                continue
        op = [
            a
            for a in item.get("links", [])
            if a.get("href", "").lower().endswith((".jpg", ".png"))
            and 1024 <= max(a.get("width") or 0, a.get("height") or 0) <= 9000
            and (a.get("size") or 0) <= 10 * MIB
            and min(a.get("width") or 0, a.get("height") or 0) >= 500
        ]
        if not op:
            continue
        a = max(
            op,
            key=lambda a: (
                min(a["width"], a["height"]) >= 1000,
                min(a["width"], a["height"]) >= 840,
                -abs(2400 - max(a["width"], a["height"])),
            ),
        )
        yield dict(info, url=a["href"])


def espaco(root, reserva):
    if shutil.disk_usage(root).free < reserva:
        raise RuntimeError("Free disk reserve reached")


def curar(args):
    """Explicit operator review. No directory scans and no curator rights over MCP."""
    from contextlib import closing

    root = pasta()
    with closing(conectar(root)) as db:
        if args.listar:
            for row in db.execute(
                "select sha,tema,classe,titulo,arquivo from itens where status='candidato' order by tema"
            ):
                print(json.dumps(row, ensure_ascii=True))
        elif args.aprovar:
            with db:
                for digest in args.aprovar:
                    changed = db.execute(
                        "update itens set status='revisado' where sha=? and status in ('candidato','validado_auto')",
                        (digest,),
                    )
                    if changed.rowcount != 1:
                        raise ValueError("Candidate missing, invalid or already reviewed")
        else:
            src = Path(args.arte)
            if not args.titulo or not args.autor or not args.assunto:
                raise ValueError("Supply --assunto, --titulo and --autor")
            if not 0 < src.stat().st_size <= 32 * MIB:
                raise ValueError("Image size")
            blob = src.read_bytes()
            with Image.open(io.BytesIO(blob), formats=["JPEG", "PNG"]) as im:
                w, h = im.size
                if w * h > 48000000 or min(w, h) < 500:
                    raise ValueError("Image dimensions")
                im.load()
                ext = ".jpg" if im.format == "JPEG" else ".png"
            info = dict(
                id="art-" + hashlib.sha256(blob).hexdigest(),
                tema=args.assunto,
                classe="arte",
                titulo=args.titulo[:280],
                autor=args.autor[:200],
                status="revisado",
            )
            print("Added" if registrar(db, root, info, blob, ext, w, h) else "Duplicate")
        db.execute("PRAGMA journal_mode=DELETE")


def importar(args):
    root = pasta()
    db = conectar(root)
    known = {r[0] for r in db.execute("SELECT id FROM itens")}
    lock = threading.Lock()
    with httpx.Client(
        timeout=22,
        headers={
            "User-Agent": "Crossing-Archive/1.0 (+https://github.com/felipesistemas2026moc/crossing-mcp)"
        },
    ) as http:
        if args.exoplanetas:
            url = httpx.URL(
                "https://exoplanetarchive.ipac.caltech.edu/TAP/sync",
                params={
                    "query": "select pl_name,pl_rade,pl_bmasse,pl_eqt,pl_orbper,hostname from pscomppars",
                    "format": "csv",
                },
            )
            blob = baixar(http, str(url), 8 * MIB)
            rows = list(csv.DictReader(io.StringIO(blob.decode("utf-8-sig"))))
            if not rows or not all(r.get("pl_name") and "pl_rade" in r for r in rows):
                raise ValueError("Invalid planet catalog")
            with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
                f.write(blob)
            os.replace(f.name, root / "exoplanetas.csv")

        def incluir(info):
            with lock:
                if info["id"] in known:
                    return False
                known.add(info["id"])
                espaco(root, args.reserva_gib * 1024 * MIB)
            try:
                a = foto(http, info)
            except (OSError, httpx.HTTPError, ValueError, Image.DecompressionBombError):
                return False
            with lock:
                with closing(sqlite3.connect(root / "catalogo.sqlite", timeout=30)) as conn:
                    return registrar(conn, root, *a)

        def job(tema):
            total = db_counts.get(tema, 0)
            pending = args.por_tema - total
            for q in TEMAS[tema].split("|"):
                if pending <= 0:
                    break
                try:
                    for info in candidatos(http, q, tema, known, args.alta):
                        if incluir(info):
                            pending -= 1
                        if pending <= 0:
                            break
                except (httpx.HTTPError, ValueError, KeyError) as err:
                    print(tema, type(err).__name__, flush=True)
            return tema, args.por_tema - pending

        db_counts = dict(
            db.execute(
                "SELECT tema,count(*) FROM itens WHERE classe in ('imagem','ilustracao') GROUP BY tema"
            )
        )
        with ThreadPoolExecutor(max_workers=5) as pool:
            if not args.sem_mapas:

                def mapa(k):
                    for nome in dict.fromkeys([MAPS[k], MAPS[k].replace("8k_", "2k_")]):
                        url = SSS + "download/" + nome + ".jpg"
                        v = dict(
                            id="sss-" + k,
                            tema=k,
                            titulo=nome,
                            classe="textura",
                            autor="Solar System Scope, CC BY 4.0",
                            pagina=SSS,
                            url=url,
                            status="mapa",
                        )
                        if "sss-" + k in known:
                            return k, "cached"
                        if incluir(v):
                            return k, "map"
                        with lock:
                            known.discard("sss-" + k)
                    return k, "missing"

                print(list(pool.map(mapa, MAPS)), flush=True)
            for r in as_completed([pool.submit(job, t) for t in args.temas or TEMAS]):
                print(*r.result(), flush=True)
    print("Total, bytes", db.execute("SELECT count(*),sum(bytes) FROM itens").fetchone())
    db.execute("PRAGMA journal_mode=DELETE")
    db.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--por-tema", type=int, default=0)
    cli.add_argument("--alta", action="store_true", help="Prefer the canonical NASA JPEG or PNG.")
    cli.add_argument("--exoplanetas", action="store_true")
    cli.add_argument("--reserva-gib", type=float, default=10)
    cli.add_argument("--sem-mapas", action="store_true")
    cli.add_argument("--temas", nargs="+", choices=list(TEMAS))
    modo = cli.add_mutually_exclusive_group()
    modo.add_argument("--listar", action="store_true")
    modo.add_argument("--aprovar", nargs="+", metavar="SHA256")
    modo.add_argument("--arte", metavar="IMAGE")
    cli.add_argument(
        "--assunto",
        choices=sorted(
            set(TEMAS)
            | {
                "tunel",
                "tempo",
                "fraca",
                "atomica",
                "emaranhado",
                "acelerador",
                "sistema",
                "luz",
                "universo",
                "olhar",
            }
        ),
    )
    cli.add_argument("--titulo")
    cli.add_argument("--autor")
    args = cli.parse_args()
    if not 0 <= args.por_tema <= 100 or not 0 <= args.reserva_gib <= 1024:
        cli.error("invalid limits")
    if args.listar or args.aprovar or args.arte:
        curar(args)
    else:
        importar(args)
