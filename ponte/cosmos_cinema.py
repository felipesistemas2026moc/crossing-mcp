"""Declarative CPU cinema planner. Only known subjects and read-only local data."""

from functools import lru_cache
import hashlib
import json
import re

from cosmos_catalogo import PLANETAS, normal, raiz, resumo

NOTICE = "Reconstrução artística. Trajetória, distância e tempo ilustrativos."
SCENES = {
    "curvatura": "Espaço-tempo se curvando ao redor de uma estrela",
    "fotosfera": "Sobrevoo da superfície do Sol com granulação e proeminências",
    "binario": "Duas estrelas de nêutrons em órbita até a colisão e quilonova",
    "planetas": "Colisão entre a Terra e Marte vista do lado da Lua",
    "geiser": "Gêiseres de Encélado vistos de perto",
    "orbital": "Satélite 3D sobre Marte visto de trás",
    "modelo": "Estação espacial internacional vista de baixo",
    "aterrissagem": "Uma nave pousa na Lua levantando poeira",
    "terreno": "Sobrevoo do cânion Valles Marineris em Marte",
    "entrada": "Da órbita de Vênus através das nuvens até os vulcões",
    "gelo": "Uma nave atravessa os anéis de Saturno e desvia de blocos de gelo",
    "decolagem": "Um foguete decola e entra em órbita da Terra",
    "desdobrar": "James Webb abre os espelhos e desdobra o escudo solar",
    "lente": "Buraco negro com disco de acreção visto de cima",
    "remanescente": "Supernova com filamentos e ondas de choque",
    "bancada": "Experimento de dupla fenda em laboratório 3D",
    "interferometro": "Interferômetro de Mach Zehnder",
    "bose": "Condensado de Bose Einstein",
    "chip": "Computador quântico supercondutor",
    "molecula3d": "Molécula de água em 3D",
    "camara": "Colisão de prótons com rastros no detector de partículas",
    "fusao": "Fusão nuclear no interior do Sol",
    "impacto": "Choque de dois asteroides com fragmentos e detritos",
    "viagem": "Viagem pelo interior dos braços da Via Láctea",
}
VIEWS = {
    "perfil": "de perfil|de lado|lateral|side view|edge on",
    "topo": "de cima|de frente para o disco|por cima|from above|overhead|face on|top view",
    "baixo": "de baixo|por baixo|from below|low angle|vista inferior",
    "tras": "por tras|de tras|from behind|rear view|vista traseira",
    "frente": "de frente|front view|from the front",
}
SOURCES = {
    "lua": "https://svs.gsfc.nasa.gov/4720/",
    "marte": "https://pds-geosciences.wustl.edu/mgs/mgs-m-mola-5-megdr-l3-v1/mgsl_300x/meg016/",
    "juno": "https://science.nasa.gov/resource/juno-3d-model/",
    "iss": "https://science.nasa.gov/resource/international-space-station-3d-model/",
}


@lru_cache(maxsize=384)
def _digest(path, modified, size):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def asset(key, frame=None):
    base = raiz() / "cinema-v1"
    if key not in SOURCES:
        raise ValueError("COSMOS_ATLAS: modelo desconhecido.")
    if key in ("lua", "marte"):
        name = key + ".png"
    else:
        if not isinstance(frame, int) or not 0 <= frame < 96:
            raise ValueError("COSMOS_ATLAS: vista fora da faixa.")
        name = f"{key}/{frame:03}.png"
    path = base / name
    index = base / "index.json"
    if (
        path.resolve() != path
        or index.resolve() != index
        or not path.is_file()
        or not index.is_file()
        or index.stat().st_size > 100000
        or path.stat().st_size > 50000000
    ):
        raise ValueError(f"COSMOS_ATLAS: instale o recurso {key} da biblioteca 3D.")
    meta = json.loads(index.read_text("utf-8"))
    st = path.stat()
    if _digest(path, st.st_mtime_ns, st.st_size) != meta.get(name):
        raise ValueError("COSMOS_ATLAS: arquivo alterado.")
    return path


def catalogo():
    prontos = []
    for key in SOURCES:
        try:
            asset(key, 0)
            prontos.append(key)
        except (OSError, ValueError):
            pass
    return {
        "recursos_locais": prontos,
        "audio": "Peça com som de propulsão em decolagem, entrada, anéis ou pouso.",
        "exemplos": list(SCENES.values()),
        "uso": "Envie um exemplo a produzir_cosmos. Use perfil, de cima, por trás ou de baixo nos planos orbitais. Confira direcao e avisos.",
        "limites": "Pré-renderizações têm um arco de câmera limitado. Terrenos da Lua e Marte exigem mapas locais. Laboratórios são esquemáticos.",
    }


def planejar(texto, estilo, movimento, fixa, mapas):
    from cosmos_movimento import RESTRITO

    s = normal(texto)

    def has(regex):
        return bool(re.search(r"\b(?:" + regex + r")\b", s))

    view = [v for v, rx in VIEWS.items() if has(rx)]
    if "topo" in view and "frente" in view:
        view.remove("frente")
    camera = view[0] if view else "tres_quartos"
    is3d = has("3d|tridimensional|cinematografic[oa]")
    world = next((t for t, alias in PLANETAS.items() if has(t + "|" + alias)), "")
    night = has("noturn[oa]|noite|night|dark side")
    clouds = has("nuvens|nuvem|atmosfera|clouds|atmosphere")
    landing = has("pous\\w*|aterriss\\w*|aluniss\\w*|land(?:ing|s)?|touchdown")
    vehicle = has("nave|espaconave|lander|modulo lunar|spacecraft|ship|foguete|rocket")
    mode = None
    subject = world
    stages = []
    resource = ""
    if landing and world in ("sol", "saturno", "urano", "netuno", "jupiter"):
        raise ValueError("COSMOS_CINEMA: sem superfície sólida de pouso. Solicite entrada na atmosfera.")
    if has("espaco tempo|spacetime") and has("deform\\w*|curv\\w*") and has("estrela|star"):
        mode, subject = "curvatura", "gravidade"
    elif (
        world == "sol"
        and has("granulacao|granulation|proeminencias|prominences")
        and has("sobrevoo|superficie|surface|flyover")
    ):
        mode, subject = "fotosfera", "sol"
    elif has("estrelas de neutrons|neutron stars") and has("colisao|quilonova|merger|kilonova"):
        mode, subject = "binario", "quilonova"
    elif (
        has("colisao|choque|collision")
        and has("terra|earth")
        and has("marte|mars")
        and has("lado da lua|visto da lua|from the moon")
    ):
        mode, subject = "planetas", "colisao"
    elif has("encelado|enceladus") and has("geiser\\w*|geysers?|plumes?") and has("perto|close"):
        mode, subject = "geiser", "encelado"
    elif has("buraco negro|black hole") and (
        view or has("inclinacao|inclinad[oa]|girar a camera|camera orbita")
    ):
        mode, subject = "lente", "buraco_negro"
    elif has("supernova") and has("filamentos?|choque|shells?|shock ?waves?|filaments?|detritos"):
        mode, subject = "remanescente", "supernova"
    elif has("dupla fenda|duas fendas|double slit|fenda dupla") and (
        is3d or has("laboratorio|laboratory|laser e detector")
    ):
        mode, subject = "bancada", "double"
    elif has("mach zehnder"):
        mode, subject = "interferometro", "mach_zehnder"
    elif has("condensado de bose einstein|bose einstein condensate"):
        mode, subject = "bose", "bose"
    elif has("computador quantico|quantum computer|qubits? supercondutor\\w*|superconducting qubits?"):
        mode, subject = "chip", "qubits"
    elif has("molecula de agua|water molecule") and is3d:
        mode, subject = "molecula3d", "molecula"
    elif has("protons?|particulas|particles") and has("detector|rastros?|tracks?"):
        mode, subject = "camara", "acelerador"
    elif has("fusao nuclear|nuclear fusion") and world == "sol":
        mode, subject = "fusao", "sol"
    elif (
        has("asteroides?|asteroids?")
        and has("choque|colisa[o]|batem|colidem|collision|collide|smash")
        and not world
    ):
        mode, subject = "impacto", "colisao"
    elif has("via lactea|milky way") and has("interior|viaj\\w*|through|inside|fly"):
        mode, subject = "viagem", "via_lactea"
    elif has("james webb|jwst|webb") and has("abr\\w*|desdobr\\w*|deploy\\w*|unfold\\w*"):
        mode, subject = "desdobrar", "webb"
        stages = ["escudo", "espelho", "alinhamento"]
    elif (has("juno") or has("estacao espacial internacional|iss|international space station")) and (
        view or is3d or has("contorn\\w*|passa\\w*|flyby|aproxima\\w*|sobrevo\\w*")
    ):
        resource = "juno" if has("juno") else "iss"
        mode, subject = "modelo", resource
        world = world or ("jupiter" if resource == "juno" else "terra")
    elif (
        world == "saturno"
        and has("aneis|rings")
        and has("desvi\\w*|entre|atravess\\w*|mergulho|through|fly|dodge|dive")
    ):
        mode = "gelo"
        stages = ["aproximacao", "passagem"]
        if has("desvi\\w*|dodge"):
            stages.append("desvio")
        if clouds:
            stages.append("atmosfera")
    elif (
        world
        and has("satelite|satellite")
        and (is3d or view or night)
        and not (
            world == "terra"
            and not view
            and not night
            and has("satelite 3d sobre a terra|3d satellite over earth")
        )
    ):
        mode, subject = "orbital", "satelite"
    elif (
        world
        and clouds
        and (landing or has("orbita|orbit"))
        and has(
            "atravess\\w*|desc\\w*|entrada|pous\\w*|mergulh\\w*|atraves|through|down|from orbit|landing"
        )
    ):
        mode = "entrada"
        stages = ["orbita", "atmosfera"]
        if landing or has("vulc\\w*|solo|surface"):
            stages.append("solo")
    elif world in ("marte", "lua") and (
        has("cani\\w*|valles marineris|canyon|sobrevo\\w*|cratera\\w*|flyover") or (landing and vehicle)
    ):
        mode = "aterrissagem" if landing else "terreno"
        resource = world
        stages = ["aproximacao", "contato", "repouso"] if landing else ["relevo"]
    elif (
        has("foguete|rocket|nave|spacecraft")
        and has("decol\\w*|lift off|liftoff|launch\\w*")
        and not has("explosao|explode|explosion|falha|artemis|falcon")
    ):
        mode = "decolagem"
        world = world or "terra"
        subject = "foguete"
        stages = ["ignicao", "ascensao"] + (["orbita"] if has("orbita|orbit") else [])
    if not mode:
        return None
    if mode == "decolagem" and world not in ("terra", "marte", "venus", "lua"):
        raise ValueError("COSMOS_CINEMA: sem perfil de lançamento para esse destino.")
    if mode == "decolagem" and clouds and world == "lua":
        raise ValueError("COSMOS_CINEMA: sem atmosfera lunar para essa passagem.")
    if view and mode not in (
        "lente",
        "orbital",
        "modelo",
        "terreno",
        "aterrissagem",
        "desdobrar",
        "bancada",
        "interferometro",
        "chip",
        "molecula3d",
    ):
        raise ValueError("COSMOS_CINEMA: esta cena ainda não controla o ângulo solicitado.")
    if mode == "modelo" and camera in ("frente", "tras"):
        raise ValueError("COSMOS_ATLAS: esta trajetória não contém vista frontal/traseira calibrada.")
    if mode in ("terreno", "aterrissagem") and camera not in ("topo", "tres_quartos"):
        raise ValueError("COSMOS_CINEMA: peça sobrevoo ou vista de cima.")
    if mode == "lente" and camera in ("tras", "frente"):
        raise ValueError("COSMOS_CINEMA: peça perfil, de baixo ou de cima.")
    if estilo in ("filmagem", "observacional", "acervo") or has(
        "foto real|filmagem real|registro real|actual photograph|real footage"
    ):
        if mode in ("bose", "interferometro", "bancada", "chip", "fusao", "camara", "molecula3d"):
            raise ValueError(
                "COSMOS_CINEMA: o laboratório oferece modelos didáticos, sem filmagem real."
            )
        if estilo == "acervo" and mode == "orbital" and world == "terra" and (view or night):
            raise ValueError("COSMOS_CINEMA: o clipe original não possui essa câmera. Use simulacao.")
        return None
    if len(view) > 1:
        raise ValueError("COSMOS_CINEMA: use | entre diferentes vistas.")
    if movimento not in ("automatico", "obrigatorio") or re.search(RESTRITO, s):
        raise ValueError(
            "COSMOS_CINEMA: escolha movimento automático sem efeito de foto para esta ação."
        )
    if fixa and mode not in (
        "camara",
        "chip",
        "interferometro",
        "bose",
        "bancada",
        "molecula3d",
        "impacto",
        "fusao",
        "remanescente",
        "desdobrar",
    ):
        raise ValueError("COSMOS_CINEMA: a trajetória exige uma câmera móvel.")
    if mode == "modelo" and (world != ("terra" if subject == "iss" else "jupiter")):
        raise ValueError("COSMOS_CINEMA: modelo de missão incompatível com o destino.")
    if mode == "entrada" and has("sem corte|sem cortes|uncut"):
        raise ValueError("COSMOS_CINEMA: a descida utiliza corte oculto nas nuvens.")
    if mode == "entrada" and (
        world in ("lua", "sol", "mercurio")
        or (world in ("jupiter", "saturno", "urano", "netuno") and "solo" in stages)
    ):
        raise ValueError(
            "COSMOS_CINEMA: sem perfil para essa descida e superfície. Solicite somente a travessia de nuvens de um planeta com atmosfera."
        )
    if mode in (
        "fotosfera",
        "binario",
        "planetas",
        "geiser",
        "lente",
        "remanescente",
        "orbital",
        "modelo",
        "gelo",
        "entrada",
        "terreno",
        "aterrissagem",
        "decolagem",
        "desdobrar",
        "impacto",
        "viagem",
    ):
        classe = "Reconstrução artística"
    else:
        classe = "Demonstração esquemática"
        if has("fotorrealista|photorealistic"):
            raise ValueError("COSMOS_CINEMA: laboratório esquemático, sem versão fotorrealista.")
    needs = mode in ("modelo", "orbital", "entrada", "gelo", "aterrissagem", "terreno", "decolagem")
    if needs and world not in mapas:
        raise ValueError(f"COSMOS_CINEMA: instale a textura global de {world}.")
    if resource:
        for frame in range(96 if mode == "modelo" else 1):
            asset(resource, frame)
    sound = has("som de propulsao|som dos motores|engine sound|thruster sound") and not has(
        "sem som|no sound"
    )
    if sound and mode not in ("entrada", "decolagem", "aterrissagem", "gelo"):
        raise ValueError("COSMOS_CINEMA: som de propulsão indisponível nesta cena.")
    warnings = [NOTICE]
    if sound:
        warnings.append("Propulsão sintetizada, efeito de cabine.")
    if resource:
        warnings.append("Origem da geometria ou elevação: " + SOURCES[resource])
    if mode == "modelo":
        warnings.append("Arco pré-renderizado de 96 vistas. Não reproduz trajetórias de missão.")
    if mode == "entrada":
        warnings.append(
            "Passagem por nuvens com corte oculto. Solo ilustrativo, sem georreferenciamento."
        )
    if mode == "lente":
        warnings.append("Projeção artística do disco e do anel, sem integração relativística.")
    if mode == "desdobrar":
        warnings.append("Sequência esquemática condensada, sem escala temporal de engenharia.")
    if mode in ("aterrissagem", "terreno"):
        warnings.append(
            "Relevo global com detalhe procedural local. Não representa coordenadas de pouso."
        )
    if mode == "bose":
        warnings.append("Perfil de densidade ilustrativo, sem simulação de muitos corpos.")
    if mode == "orbital" and night and world != "terra":
        warnings.append("Hemisfério escuro ilustrativo, sem mapa de luzes.")
    bases = [world] if needs else []
    if mode == "planetas":
        bases = ["terra", "marte", "lua"]
        if not all(z in mapas for z in bases):
            raise ValueError("COSMOS_CINEMA: texturas da Terra, Marte e Lua necessárias.")
        warnings.append("Vista artística com horizonte lunar. Escalas e colisão idealizadas.")
    if world == "terra" and needs:
        bases.extend(z for z in ("noite", "nuvens") if z in mapas)
    return dict(
        motor="cinema",
        tema=subject,
        classe=classe,
        mundo=world,
        avisos=warnings,
        mapas=[resumo(mapas[z]) for z in bases],
        direcao=dict(
            cena=mode,
            som=sound,
            camera=camera,
            etapas=stages or [mode],
            noite=night,
            nave=vehicle,
            atlas=resource,
            fixa=fixa,
            pouso=landing,
            nuvens=clouds,
            caminho=has("qual caminho|marcacao de caminho|which path|detector de caminho"),
            jatos=has("jatos|jets"),
            vulcao=has("vulc\\w*|volcano\\w*"),
        ),
    )
