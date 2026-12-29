"""Resolve narration into a visual cue. Never change the spoken text or a supplied source."""

import re

from cosmos_busca import atributos, nomes, canonico
from cosmos_catalogo import PLANETAS, temas
from cosmos_importar import normal


REFERENCIA = re.compile(
    r"\b(?:igual (?:a|ao|aquela)|(?:a )?mesm[ao] que|semelhante (?:a|ao)|comparad[ao] (?:a|com)|"
    r"em comparacao com|(?:maior|menor|mais alta|mais baixa) (?:do )?que|vezes (?:a|o|maior|menor)|"
    r"same as|similar to|compared (?:to|with)|(?:higher|lower|greater) than|as (?:high|low) as)\b"
)
PROPRIEDADE = re.compile(
    r"\b(?:pressao|altitude|temperatur\w*|graus|calor|frio|ventos?|vento\w*|composicao|densidade|"
    r"atmosfer\w*|nevoa|nuvens?|nuvem|solo|superficie|chao|gas|gases|camadas?|acido sulfurico|"
    r"chove|derreteria|derreteriam|melt here|chuvas?|descemos|mergulhamos|aqui embaixo|bem acima|ce[u]|profundidade|raio|massa|"
    r"pressure|atmospher\w*|clouds?|winds?|density|degrees|heat|surface|ground|gravity here|we descend)\b"
)
MUNDO = set(PLANETAS) | {"tita", "io", "europa", "encelado", "plutao", "exoplaneta"}
MUDANCA = re.compile(r"\b(?:agora (?:vamos|seguimos|viajamos|mostre)|corte para|mude para|cut to|now show)\b")


def orientar(texto, anterior):
    s = canonico(normal(texto))
    avisos = []
    if (
        re.search(
            r"\b(?:sem|without)\s+(?:um |uma |a |an )?(?:disco|nuvens|clouds|rings|accretion disk)\b", s
        )
        or re.search(r"\bno (?:clouds|rings|accretion disk)\b", s)
        or re.search(
            r"\b(?:nao (?:tem|possui|ha|quero|mostre|exiba|incluir)|evite|exclua|do not show|exclude|except)\b",
            s,
        )
    ):
        raise ValueError("COSMOS_EXCLUSAO: não posso assegurar esta exclusão. Indique uma mídia compatível.")
    if re.search(
        r"\b(?:nao|nunca|not|never|cannot|wont)\b.*\b(?:explode|explod\w*|explosion|supernova|colid\w*|collide\w*)\b",
        s,
    ):
        antes = re.split(r"\b(?:nao|nunca|not|never|cannot|wont)\b", s, 1)[0].strip()
        if not temas(antes) & MUNDO or temas(antes) & {"ruptura", "supernova", "colisao"}:
            raise ValueError("COSMOS_NEGACAO: indique o que deve ser mostrado.")
        s = antes
        avisos.append("Somente o astro. O evento foi negado na narração.")
    if re.search(r"\b(?:mostre|exiba|filme|show|film)\b.*\b(?:derret\w+|melt\w*)\b", s):
        raise ValueError("COSMOS_ACAO: forneça a mídia da fusão do material.")
    if (
        nomes(s)
        and re.search(r"\b(?:gira\w*|rotacao|rotate\w*|rotating|spins?|spinning)\b", s)
        and ("asteroide" in temas(s) or "bennu" in s or "ryugu" in s)
    ):
        raise ValueError("COSMOS_ROTACAO: falta um mapa global validado para a rotação desse asteroide.")
    if re.search(r"\b(?:sonda|probe) (?:pous\w*|aterriss\w*|lands?|landing)\b", s) and re.search(
        r"\b(?:marte|mars)\b", s
    ):
        s = re.sub(r"\b(?:sonda|probe) (?:pous\w*|aterriss\w*|lands?|landing)\b", "pouso", s)
    # Compare a measure with a second planet without teleporting the camera there.
    if PROPRIEDADE.search(s) and not MUDANCA.search(s):
        m = REFERENCIA.search(s)
        if m and (temas(s[: m.start()]) & MUNDO or anterior in MUNDO) and temas(s[m.end() :]) & MUNDO:
            s = s[: m.start()].strip()
            avisos.append("A comparação de medidas mantém o cenário de origem.")
    t = temas(s)
    if "lua" in t and re.search(r"\b(?:tita|titan|io|europa|encelado|enceladus)\b", s):
        s = re.sub(r"\b(?:lua|moon) (?:de )?(tita|titan|io|europa|encelado|enceladus)\b", r"\1", s)
    if re.search(r"\b(?:tita|titan|encelado|enceladus|europa|io|plutao|pluto)\b", s) and re.search(
        r"\b(?:erupcao|erupting|vulcao|vulcoes|volcanic|volcano)\b", s
    ):
        avisos.append("O arquivo mostra um registro do fenômeno. Não simula uma erupção.")
    if anterior in MUNDO - {"exoplaneta"} and not t & MUNDO and not nomes(s) and not MUDANCA.search(s):
        if (PROPRIEDADE.search(s) and not t - {"nascimento", "planeta", "nave", "satelite", "gravidade"}) or (
            re.search(r"\b(?:ao seu redor|em torno dele|em torno dela|around it|seus aneis|its rings)\b", s)
            and not t - {"satelite", "anel", "nave"}
        ):
            s += " " + anterior
            avisos.append("Continuidade de cenário com a tomada anterior.")
    return s, avisos


def especifico(s):
    return bool(nomes(s) or atributos(s) & {"mancha", "eclipse_solar", "eclipse_lunar", "pilares", "divisao"})
